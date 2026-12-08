"""通用命令行 Agent 适配器。

- 命令模板支持 {prompt} / {session} / {program} / {cwd} / {model} / {access}
  占位符；用字面替换而非 str.format，prompt 自带花括号也不会被误解析。
- argv 由 shlex.split 切分且不经 shell，prompt 永远是一个独立参数，杜绝命令注入。
- `access` 是声明式约束（MVP 不做沙箱）：CLI 内部的文件/命令操作不受 mission
  guard 约束，生产应默认 read 并走人工审批。
"""
from __future__ import annotations

import json
import re
import shlex
import shutil
from dataclasses import dataclass, field

from agent.adapters.base import AgentAdapter, AgentReading, AgentTurn
from agent.adapters.receipt import parse_cli_json, parse_receipt
from agent.runtime.contracts import AgentRunError
from agent.adapters.receipt import ALLOWED_FIELDS

# 供 `--json-schema` 使用：正文 text 必填，回执字段按白名单收敛。
MISSION_RECEIPT_SCHEMA = json.dumps({
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        **{key: {"type": "string"} for key in ALLOWED_FIELDS
           if key not in ("events", "approval_request")},
        "events": {"type": "array", "items": {"type": "object"}},
        "approval_request": {
            "type": "object",
            "properties": {
                "action_type": {"type": "string"},
                "reason": {"type": "string"},
                "requested_access": {"type": "string", "enum": ["read", "edit", "full"]},
            },
            "required": ["action_type"],
        },
    },
    "required": ["text"],
}, ensure_ascii=False, separators=(",", ":"))

# CodeBuddy 限流时 exit code 常为 0，提示只写在 stderr。
_RATE_LIMIT_HINTS = ("429", "rate limit", "quota", "使用量已超出", "频率限制", "已达上限")
_RESET_RE = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")


def detect_rate_limit(stderr: str) -> tuple[bool, str]:
    text = (stderr or "").strip()
    if not text or not any(hint in text.lower() for hint in _RATE_LIMIT_HINTS):
        return False, ""
    match = _RESET_RE.search(text)
    return True, match.group(0).replace("T", " ") if match else ""


def render(template: str, turn: AgentTurn) -> str:
    values = {
        "prompt": turn.prompt, "session": turn.session, "resume": turn.resume or "",
        "program": "", "cwd": turn.cwd, "model": turn.model, "access": turn.access,
    }
    out = str(template or "")
    for key, value in values.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def render_argv(template: str, turn: AgentTurn, *, program: str = "") -> str:
    """命令模板渲染：占位符先按 shell 语义引用，切分后仍是单个 argv 元素。"""
    from app.services import attachment_service  # 延迟导入，避免 services ↔ adapters 循环

    raw = {
        "prompt": turn.prompt, "session": turn.session, "resume": turn.resume or "",
        "program": program, "cwd": turn.cwd, "model": turn.model, "access": turn.access,
        "schema": MISSION_RECEIPT_SCHEMA,
        "attachment_dir": attachment_service.directory(),
    }
    values = {key: (shlex.quote(value) if value else "") for key, value in raw.items()}
    out = str(template or "")
    for key, value in values.items():
        out = out.replace("{" + key + "}", value)
    return out


@dataclass
class CommandAgentAdapter:
    """由配置构造的适配器实例：命令模板 + 程序 + 检测信息。"""
    name: str = "command"
    command_template: str = ""
    resume_template: str = ""
    program: str = ""
    cwd: str = ""
    access: str = "read"
    link_template: str = ""
    # 把声明式 access 映射为 CLI 的真实权限参数（CodeBuddy 预设使用）。
    permission_args: dict[str, str] = field(default_factory=dict)
    # 独立于用户可编辑的命令模板注入：即使模板被覆盖，附件目录授权也不会丢。
    dir_args: str = ""

    def command(self, turn: AgentTurn) -> list[str]:
        template = self.resume_template if (turn.resume and self.resume_template) else self.command_template
        if not str(template).strip():
            raise AgentRunError(f"agent adapter {self.name} 未配置命令模板")
        argv = shlex.split(render_argv(template, turn, program=self.program))
        if not argv:
            raise AgentRunError(f"agent adapter {self.name} 命令模板解析为空")
        extra = str((self.permission_args or {}).get(self.access, "") or "").strip()
        if extra:
            argv.extend(shlex.split(extra))
        if self.dir_args:
            argv.extend(shlex.split(render_argv(self.dir_args, turn, program=self.program)))
        return argv

    def read(self, stdout: str, code: int | None, stderr: str) -> AgentReading:
        error = (stderr or "").strip()
        limited, reset_at = detect_rate_limit(stderr)
        parsed = parse_cli_json(stdout)
        if parsed is not None:
            text, receipt, meta = parsed
            if code not in (None, 0) and not text:
                error = error or f"exit code {code}"
            return AgentReading(
                text=text, session=meta.get("session", ""), usage=meta.get("usage", {}),
                receipt=receipt, error=error, finished=True, started=bool(text),
                limited_until=reset_at if limited and not text else "",
            )
        text, receipt = parse_receipt(stdout or "")
        if code not in (None, 0) and not text:
            error = error or f"exit code {code}"
        return AgentReading(
            text=text, receipt=receipt, error=error,
            finished=True, started=bool(text),
            limited_until=reset_at if limited and not text else "",
        )

    def check(self, program: str = "") -> str | None:
        target = str(program or self.program or "").strip()
        if not target:
            return "未配置可执行程序"
        argv = shlex.split(target)
        if not argv:
            return "未配置可执行程序"
        if shutil.which(argv[0]) is None:
            return f"未找到程序 {argv[0]}（请确认已安装并在 PATH 中）"
        return None

    def link(self, session: str) -> str:
        if not self.link_template:
            return ""
        return render(self.link_template, AgentTurn(prompt="", session=session))
