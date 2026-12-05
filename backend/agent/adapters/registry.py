"""Agent 适配器注册表：内置 preset + 配置覆盖 + 代码注册扩展。

插件发现：内置 `command` / `codebuddy` 预设，配置可覆盖模板，
自定义后端实现 `AgentAdapter` 后 `register_agent_adapter()` 即可注入。
进程执行只发生在本模块的 `invoke()`；SDK 后端不经过这里（仍走 LLMService）。
"""
from __future__ import annotations

import shlex
import subprocess
from typing import Any, Callable

from agent.adapters.base import AgentAdapter, AgentTurn
from agent.adapters.command import CommandAgentAdapter, detect_rate_limit
from agent.runtime.contracts import AgentRateLimitError, AgentRunError

# 内置预设：codebuddy 只是 command 的一个模板。
# 本机 `codebuddy --help` 已核实：-p/--print 非交互输出；-r/--resume <sessionId> 续接；
# --resume-create-missing 在目标会话不存在时按同一 id 新建（专为 worker 恢复设计），
# 因此 mission 的 session_id 可同时用于首次创建与跨轮续接，无需区分两种命令。
# access 不再是纯声明：映射为 CodeBuddy 的真实权限参数，UI 里的选择才真正生效。
_CODEBUDDY_PERMISSIONS: dict[str, str] = {
    "read": "--permission-mode plan",
    "edit": "--permission-mode acceptEdits",
    "full": "-y",
}
_PRESETS: dict[str, dict[str, Any]] = {
    "command": {
        "kind": "command", "command": "{program} {prompt}", "program": "",
        "timeout_s": 600, "cwd": "", "access": "read",
    },
    "codebuddy": {
        "kind": "command", "command": "codebuddy -p {prompt}", "program": "codebuddy",
        "resume": "codebuddy -p {prompt} --resume {session} --resume-create-missing",
        "timeout_s": 600, "cwd": "", "access": "read",
        "permission_args": dict(_CODEBUDDY_PERMISSIONS),
        "dir_args": "--add-dir {attachment_dir}",
    },
    # 可选：--output-format json + --json-schema 强制结构化回执，字段以实际返回为准做容错解析。
    "codebuddy-json": {
        "kind": "command",
        "command": "codebuddy -p {prompt} --output-format json --json-schema {schema}",
        "program": "codebuddy",
        "resume": "codebuddy -p {prompt} --resume {session} --resume-create-missing --output-format json --json-schema {schema}",
        "timeout_s": 600, "cwd": "", "access": "read",
        "permission_args": dict(_CODEBUDDY_PERMISSIONS),
        "dir_args": "--add-dir {attachment_dir}",
    },
}

Factory = Callable[[str, dict[str, Any]], AgentAdapter]
_factories: dict[str, Factory] = {}
_registry: dict[str, AgentAdapter] = {}


def _command_factory(name: str, cfg: dict[str, Any]) -> CommandAgentAdapter:
    return CommandAgentAdapter(
        name=name,
        command_template=str(cfg.get("command") or ""),
        resume_template=str(cfg.get("resume") or ""),
        program=str(cfg.get("program") or ""),
        cwd=str(cfg.get("cwd") or ""),
        access=str(cfg.get("access") or "read"),
        link_template=str(cfg.get("link") or ""),
        permission_args=dict(cfg.get("permission_args") or {})
        if isinstance(cfg.get("permission_args"), dict) else {},
        dir_args=str(cfg.get("dir_args") or ""),
    )


def _load_builtins() -> None:
    if not _factories:
        register_factory("command", _command_factory)


def register_factory(kind: str, factory: Factory) -> None:
    """按 kind 注册构造器；自定义 kind 无需改注册表代码。"""
    _factories[str(kind)] = factory


def register_agent_adapter(adapter: AgentAdapter) -> None:
    """注册/替换一个具名适配器实例（同名覆盖，便于测试注入）。"""
    name = str(getattr(adapter, "name", "") or "")
    if not name:
        raise ValueError("agent adapter requires a name")
    _registry[name] = adapter


def preset(name: str) -> dict[str, Any]:
    return dict(_PRESETS.get(str(name), {}))


def names() -> list[str]:
    return sorted(set(_PRESETS) | set(_registry))


def is_sdk(name: str) -> bool:
    """SDK 后端没有 CLI 适配器，保持原有 LLMService 调用链。"""
    return str(name or "").strip() in ("", "sdk", "sdk-praison", "sdk-langchain")


def merge(name: str, *overrides: dict[str, Any] | None) -> dict[str, Any]:
    """按 内置 preset ← settings ← audit_log 覆盖 的顺序合并配置。"""
    cfg = preset(name)
    for override in overrides:
        if isinstance(override, dict):
            cfg.update({k: v for k, v in override.items() if k != "agents"})
    cfg["name"] = str(name)
    cfg.setdefault("kind", "command")
    return cfg


def build(config: dict[str, Any]) -> AgentAdapter:
    _load_builtins()
    name = str(config.get("name") or "command")
    if name in _registry:
        return _registry[name]
    kind = str(config.get("kind") or preset(name).get("kind") or "command")
    factory = _factories.get(kind)
    if factory is None:
        raise AgentRunError(f"未知 agent adapter kind: {kind}")
    return factory(name, config)


def preview_command(
    name: str, prompt: str, *, session_id: str = "", config: dict[str, Any] | None = None
) -> str:
    """只渲染命令、不启动进程；供 dry_run / 前端试运行预览。"""
    cfg = merge(name, config)
    turn = AgentTurn(prompt=prompt, session=session_id, resume=session_id or None,
                     cwd=str(cfg.get("cwd") or ""), access=str(cfg.get("access") or "read"))
    return shlex.join(build(cfg).command(turn))


def invoke(
    name: str, turn: AgentTurn, *, config: dict[str, Any] | None = None
) -> Any:
    """启动进程并读取结果；超时/程序缺失统一收敛为 AgentRunError。"""
    cfg = merge(name, config)
    adapter = build(cfg)
    argv = adapter.command(turn)
    try:
        proc = subprocess.run(
            argv, cwd=str(cfg.get("cwd") or "") or None,
            capture_output=True, text=True,
            timeout=int(cfg.get("timeout_s") or 600), check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentRunError(
            f"agent adapter {name} 执行超时（{cfg.get('timeout_s') or 600}s）"
        ) from exc
    except FileNotFoundError as exc:
        raise AgentRunError(f"agent adapter {name} 程序不存在：{argv[0]}") from exc
    reading = adapter.read(proc.stdout, proc.returncode, proc.stderr)
    limited, reset_at = detect_rate_limit(reading.error)
    if limited and not reading.text:
        # 限流是用户可处置的状态，不是服务端故障；保留 CLI 给出的重置时间供前端展示。
        detail = f"，{reset_at} 后重试" if reset_at else "，请稍后重试或切换模型"
        raise AgentRateLimitError(
            f"agent adapter {name} 使用量已达上限{detail}", limited_until=reset_at,
        )
    if reading.error and not reading.text:
        raise AgentRunError(f"agent adapter {name} 执行失败：{reading.error[:300]}")
    return reading


def check(name: str, config: dict[str, Any] | None = None) -> str | None:
    """可用性检测：返回人类可读的问题，或 None 表示可用。"""
    cfg = merge(name, config)
    if cfg.get("enabled") is False:
        return "已停用"
    return build(cfg).check(str(cfg.get("program") or ""))


def run(
    name: str, prompt: str, *, mode: str = "live", session_id: str = "",
    config: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """统一执行入口：返回 (正文, usage, 结构回执)；dry_run 只渲染命令不启动进程。"""
    if str(mode) == "dry_run":
        preview = preview_command(name, prompt, session_id=session_id, config=config)
        return f"[dry_run] 未启动 CLI Agent（命令：{preview}）", {}, {}
    cfg = merge(name, config)
    turn = AgentTurn(
        prompt=prompt, session=session_id, resume=session_id or None,
        cwd=str(cfg.get("cwd") or ""), access=str(cfg.get("access") or "read"),
    )
    reading = invoke(name, turn, config=cfg)
    usage = dict(reading.usage or {})
    if reading.receipt:
        usage["agent_receipt"] = reading.receipt
    return reading.text, usage, reading.receipt or {}
