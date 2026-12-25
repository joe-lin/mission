"""阶段 2 · 工具/技能 manifest 注册表（零新增表，内置常量即事实源）。

职责：
- 声明工具的 name/version/permissions/executor/timeout/retry/sha256；
- 校验 agent 配置只能引用已启用 manifest；
- 统一 agent prompt 中的能力描述（带版本）；
- 通过 guard.check_capability 拦截未声明/禁用工具，并写工具级审计。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from agent.runtime import metrics
from app.schemas.agent_catalog import CapabilityManifest

_BACKEND_ROOT = Path(__file__).resolve().parents[2]

MANIFESTS: dict[str, CapabilityManifest] = {
    m.name: m
    for m in [
        CapabilityManifest(
            name="web_search", kind="tool", version="1.0",
            description="公开网页检索，返回标题/链接/摘要",
            permissions=["network_read"], enabled=True,
            executor_binding="tools.chat_tools.dispatch_chat_tool",
            timeout_s=30, retry=1,
        ),
        CapabilityManifest(
            name="stock_data_search", kind="tool", version="1.0",
            description="股票行情/财报/新闻的定向网页检索（非实时行情终端）",
            permissions=["network_read"], enabled=True,
            executor_binding="tools.chat_tools.dispatch_chat_tool",
            timeout_s=30, retry=1,
        ),
        CapabilityManifest(
            name="memory_write", kind="tool", version="1.0",
            description="把长期有用的信息写入全局记忆（偏好/纠正/决策/身份），跨议题持续生效",
            permissions=["memory_write"], enabled=True,
            executor_binding="tools.chat_tools.dispatch_chat_tool",
            timeout_s=5, retry=0,
        ),
        CapabilityManifest(
            name="start_workflow", kind="tool", version="1.0",
            description="启动工作流处理复杂任务（股票投资分析/代码交付）；进度与结论会回推到聊天，等待审批时可直接决策",
            permissions=["workflow_write"], enabled=True,
            executor_binding="tools.chat_tools.dispatch_chat_tool",
            timeout_s=5, retry=0,
        ),
        CapabilityManifest(
            name="timer_create", kind="tool", version="1.0",
            description="创建自动化任务（一次性提醒或周期任务，如「每天9点生成日报」）；任务归属当前用户，只在该用户的自动化模块可见",
            permissions=["workflow_write"], enabled=True,
            executor_binding="tools.chat_tools.dispatch_chat_tool",
            timeout_s=5, retry=0,
        ),
        CapabilityManifest(
            name="grill-me", kind="skill", version="1.0",
            description="按设计树逐轮追问，直到边界条件全部明确",
            icon="🔥", permissions=[], enabled=True,
            executor_binding="prompt_only", timeout_s=1, retry=0,
        ),
        CapabilityManifest(
            name="wechat-publisher", kind="skill", version="1.1.6",
            description="把含 Mermaid 的 Markdown 文章一键排版并发布到微信公众号（草稿箱/群发）",
            icon="📣", permissions=["network_write"], enabled=True,
            executor_binding="agent.tools.wechat_publisher.publish_wechat_oa",
            timeout_s=600, retry=0,
            risk_level="high", approval_required=True,
        ),
        CapabilityManifest(
            name="frontend-design", kind="skill", version="1.0",
            description="创建高设计质量的前端页面/组件，遵循独特字体、配色与动效等设计原则",
            icon="🎨", permissions=[], enabled=True,
            executor_binding="prompt_only", timeout_s=1, retry=0,
        ),
        CapabilityManifest(
            name="workflow", kind="skill", version="1.0",
            description="把入参已明确的任务交给 Mission 后台工作流执行；入参缺失时先在对话里追问，不得直接启动工作流。",
            icon="⚡", permissions=[], enabled=True,
            executor_binding="prompt_only", timeout_s=1, retry=0,
        ),
    ]
}


_SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"
_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.S)
_FIELD_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")


def parse_skill_frontmatter(text: str) -> dict[str, str]:
    """解析 SKILL.md 的极简 YAML frontmatter（只需 key: value，避免引入 PyYAML）。"""
    m = _FRONTMATTER_RE.match(text or "")
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        f = _FIELD_RE.match(line.strip())
        if f:
            out[f.group(1)] = f.group(2).strip().strip('"').strip("'")
    return out


def _frontmatter_value(raw: str) -> object:
    """解析 frontmatter 标量或内联列表（permissions: [network_write]）。"""
    text = str(raw or "").strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
    low = text.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    return text.strip('"').strip("'")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skill_directory_sha256(path: Path) -> str:
    """对技能目录内全部文件计算稳定 sha256（防落盘篡改，含脚本与正文）。"""
    h = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if not item.is_file() or "__pycache__" in item.parts:
            continue
        h.update(str(item.relative_to(path)).encode("utf-8"))
        h.update(b"\0")
        h.update(item.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _file_for_binding(binding: str) -> Path | None:
    """把 executor_binding 的模块路径映射到源码文件（不导入，避免重依赖）。"""
    clean = str(binding or "").strip()
    if not clean or clean == "prompt_only":
        return None
    module = clean.split(":", 1)[0].rsplit(".", 1)[0]
    rel = Path(*module.split(".")).with_suffix(".py")
    for root in (_BACKEND_ROOT, _BACKEND_ROOT / "agent"):
        candidate = root / rel
        if candidate.is_file():
            return candidate
    return None


def _manifest_source_path(manifest: CapabilityManifest) -> Path | None:
    if manifest.source_path:
        p = Path(manifest.source_path)
        return p if p.exists() else None
    return _file_for_binding(manifest.executor_binding)


def verify_manifest_sha256(manifest: CapabilityManifest) -> bool:
    """运行期比对 manifest sha256；缺失或文件不一致一律 False（enforce 时 fail-closed）。"""
    expected = str(getattr(manifest, "sha256", "") or "")
    if not expected:
        return False
    path = _manifest_source_path(manifest)
    if path is None:
        return False
    actual = skill_directory_sha256(path) if path.is_dir() else _sha256_file(path)
    return hmac.compare_digest(expected, actual)


def _seal_builtin_manifests() -> None:
    """为内置 manifest 绑定源码 hash，使 enforce 模式下无「仅声明不校验」的例外。"""
    for m in MANIFESTS.values():
        if m.sha256:
            continue
        path = _SKILLS_DIR / m.name
        if m.kind == "skill" and path.is_dir():
            m.source_path = str(path)
            m.sha256 = skill_directory_sha256(path)
        else:
            src = _file_for_binding(m.executor_binding)
            if src is not None:
                m.source_path = str(src)
                m.sha256 = _sha256_file(src)


_seal_builtin_manifests()

_parse_frontmatter = parse_skill_frontmatter  # 兼容既有调用


def read_skill_md(path: Path) -> tuple[dict[str, str], str]:
    """统一解析 SKILL.md 的极简 YAML frontmatter 与正文（单一事实源）。

    兼容 CRLF、引号包裹与缺失 frontmatter；
    agent_factory 与 tool_registry 的技能清单/正文注入都复用本函数。
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}, ""
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}, text.strip()
    return parse_skill_frontmatter(text), text[m.end():].strip()


def scan_skill_directory(*, enabled: bool | None = None) -> list[CapabilityManifest]:
    """扫描 agent/skills/*/SKILL.md，生成受控登记的 skill manifest。

    enabled 取值优先级：显式参数 > SKILL.md frontmatter `enabled` > 默认 True。
    把 SKILL.md 放进 skills 目录即表示要使用它，故默认启用；如需停用可在
    frontmatter 写 `enabled: false`。这样「面板可见」「保存校验」「prompt 注入」
    三处对同一个 skill 的 enabled 判断一致，避免勾选了却不可用/不注入。
    """
    if not _SKILLS_DIR.is_dir():
        return []
    found: list[CapabilityManifest] = []
    for d in sorted(_SKILLS_DIR.iterdir()):
        if not d.is_dir():
            continue
        skill_file = d / "SKILL.md"
        if not skill_file.is_file():
            continue
        fm, _ = read_skill_md(skill_file)
        name = fm.get("name") or d.name
        if name in MANIFESTS:  # 已由内置常量登记（如 grill-me），不重复
            continue
        if enabled is not None:
            is_enabled = enabled
        else:
            raw_enabled = str(fm.get("enabled", "true")).strip().lower()
            is_enabled = raw_enabled not in ("false", "0", "no", "off")
        raw_permissions = fm.get("permissions")
        parsed_permissions = _frontmatter_value(raw_permissions) if raw_permissions is not None else []
        permissions = [str(x) for x in parsed_permissions] if isinstance(parsed_permissions, list) else []
        parsed_risk = str(fm.get("risk_level") or "low").strip().lower()
        if parsed_risk not in ("low", "medium", "high", "critical"):
            parsed_risk = "high"  # 风险等级非法按 high fail-closed
        raw_approval = _frontmatter_value(fm.get("approval_required", "false"))
        approval_required = raw_approval is True
        raw_binding = str(fm.get("executor_binding") or "prompt_only").strip()
        raw_timeout = str(fm.get("timeout_s") or "1").strip()
        try:
            timeout_s = max(1, min(600, int(raw_timeout)))
        except ValueError:
            timeout_s = 1
        found.append(CapabilityManifest(
            name=name, kind="skill", version=fm.get("version", "0.1"),
            description=(fm.get("description") or f"目录技能 {name}")[:200],
            icon=fm.get("icon", ""), permissions=permissions, enabled=is_enabled,
            executor_binding=raw_binding, timeout_s=timeout_s, retry=0,
            sha256=skill_directory_sha256(d),
            risk_level=parsed_risk, approval_required=approval_required,
            permissions_declared=raw_permissions is not None,
            source_path=str(d),
        ))
    return found


def register_discovered_skills(*, enabled: bool | None = None) -> list[str]:
    """把扫描到的技能登记进 MANIFESTS，返回本次新增的名称。"""
    added = []
    for m in scan_skill_directory(enabled=enabled):
        if m.name not in MANIFESTS:
            MANIFESTS[m.name] = m
            added.append(m.name)
    return added


@dataclass
class ToolInvocation:
    name: str
    version: str
    output: str
    error: str = ""
    duration_ms: int = 0
    request_id: str = ""
    invocation_id: str = ""


def iter_manifests(kind: str = "") -> list[CapabilityManifest]:
    return [m for m in MANIFESTS.values() if not kind or m.kind == kind]


def list_manifests(kind: str = "") -> list[dict]:
    return [m.model_dump() for m in iter_manifests(kind)]


def get_manifest(name: str, kind: str = "") -> CapabilityManifest | None:
    m = MANIFESTS.get(str(name or "").strip())
    if m is None:
        return None
    return m if not kind or m.kind == kind else None


def resolve_approvable(name: str) -> CapabilityManifest | None:
    """统一「可审批实体」resolver：tool / skill 共用，别名表来自 permissions.yaml。

    修复 `_approver` 只查 `kind=tool` 导致 `wechat-publisher` skill 审批跳过的问题。
    """
    clean = str(name or "").strip()
    if not clean:
        return None
    alias: dict = {}
    try:
        from app.core import policy
        entities = (policy.load_permissions().get("resources") or {}).get("approvable_entities") or {}
        alias = entities.get(clean) or {}
        # 反向索引：PraisonAI function calling 传入的是 Python callable 名
        # （如 publish_wechat_article），需映射回实体名 wechat-publisher。
        if not alias:
            for entity_name, spec in entities.items():
                if not isinstance(spec, dict):
                    continue
                if clean in (str(spec.get("callable") or ""), str(spec.get("guard_alias") or "")):
                    alias = spec
                    candidates_entity = str(entity_name)
                    break
            else:
                candidates_entity = ""
        else:
            candidates_entity = clean
    except policy.PolicySchemaError:
        candidates_entity = ""
    candidates = [clean]
    if candidates_entity and candidates_entity not in candidates:
        candidates.append(candidates_entity)
    for key in ("callable", "guard_alias"):
        if alias.get(key) and str(alias[key]) not in candidates:
            candidates.append(str(alias[key]))
    for candidate in candidates:
        for kind in ("tool", "skill"):
            m = get_manifest(candidate, kind)
            if m is not None:
                return m
    return None


def validate_declared(tools: list[str], skills: list[str]) -> list[str]:
    """返回非法配置引用；未知或 disabled manifest 都视为错误。"""
    errors: list[str] = []
    for kind, names in (("tool", tools or []), ("skill", skills or [])):
        for name in names:
            m = get_manifest(name, kind)
            if m is None:
                errors.append(f"未登记的 {kind}: {name}")
            elif not m.enabled:
                errors.append(f"已禁用的 {kind}: {name}")
    return errors


def _prompt_only_skill_body(name: str) -> str:
    """读取 prompt_only 技能的 SKILL.md 正文（剥 frontmatter），供 prompt 注入。

    grill-me 的 SKILL.md 只是入口别名（"Call the Skill tool with grilling"），
    PraisonAI 无 Skill 工具，原样注入等于没注入：必须走 load_grill_me_skill()
    解析到 vendored 的 grilling 访谈协议全文，技能才真正生效。
    """
    clean = str(name or "").strip()
    if clean == "grill-me":
        # 延迟导入避免 agent.tools.grill_me 与注册表相互依赖。
        from agent.tools.grill_me import load_grill_me_skill
        return load_grill_me_skill()
    _, body = read_skill_md(_SKILLS_DIR / clean / "SKILL.md")
    return body


def capability_prompt(tools: list[str], skills: list[str]) -> str:
    parts: list[str] = []
    for kind, names in (("tool", tools or []), ("skill", skills or [])):
        enabled = [get_manifest(n, kind) for n in names]
        enabled = [m for m in enabled if m and m.enabled]
        if not enabled:
            continue
        parts.append(f"【已配置{kind.upper()}】" + "；".join(
            f"{m.name}@{m.version}：{m.description}" for m in enabled
        ))
        if kind == "skill":
            for m in enabled:
                # 纯提示词技能注入完整规则，使 agent 真按技能执行。
                # grill-me 另有专用全文加载，避免重复注入。
                if m.executor_binding == "prompt_only" and m.name != "grill-me":
                    body = _prompt_only_skill_body(m.name)
                    if body:
                        parts.append(f"\n【技能规则：{m.name}（请严格遵循）】\n{body}\n")
    return "\n".join(parts)


def detect_requested_skills(text: str) -> list[str]:
    """从用户消息里确定性识别「明确要求使用的技能」，返回已启用的技能名列表。

    只认 manifest 里已启用的技能，且必须在文本中完整出现技能名（大小写不敏感），
    避免把普通词或模型臆造的技能名当成技能意图。覆盖三种常见表达：
      - 利用技能/frontend-design、使用 skill frontend-design
      - 用 frontend-design 技能、frontend-design 技能
      - /frontend-design（slash 形式，前端常把命令原文留在消息里）

    这是意图识别的结构化产物：下游据此把 SKILL.md 正文真正注入执行节点 prompt，
    而不是靠模型在自由文本里"读懂"技能意图后自行发挥。
    """
    body = str(text or "")
    if not body:
        return []
    lowered = body.lower()
    found: list[str] = []
    for m in iter_manifests("skill"):
        if not m.enabled:
            continue
        name = m.name
        if name.lower() in lowered:
            found.append(name)
    return found


def prompt_only_skill_prompt(skills: list[str]) -> str:
    """生成「指定技能规则」提示块：只包含 prompt_only 技能，注入完整 SKILL.md 正文。

    工作流 agent 节点用它把用户当轮指定的技能真正变成 prompt 规则。有外部副作用
    的技能（如 wechat-publisher）会被排除，避免仅凭文本注入就诱导模型宣称执行副作用。
    """
    names: list[str] = []
    for raw in (skills or []):
        name = str(raw or "").strip()
        m = get_manifest(name, "skill")
        if m and m.enabled and m.executor_binding == "prompt_only" and name not in names:
            names.append(name)
    if not names:
        return ""
    blocks: list[str] = []
    for name in names:
        body = _prompt_only_skill_body(name)
        if body:
            blocks.append(f"【技能规则：{name}（用户明确要求，必须严格遵循）】\n{body}")
    if not blocks:
        return ""
    return "\n\n".join(blocks)


async def invoke_tool(
    name: str,
    arguments: dict | None,
    *,
    agent_id: str,
    declared_tools: list[str],
    mode: str = "live",
    event_id: str = "",
    run_id: str = "",
    actor_ref: str = "",
    request_id: str = "",
    session=None,
) -> ToolInvocation:
    """受控调用工具：guard 校验 → 超时/重试 → 工具级审计。"""
    from app.contracts import get_permission_provider
    from app.repositories import chat_repo
    from tools.chat_tools import dispatch_chat_tool

    manifest = get_manifest(name, "tool")
    invocation_id = uuid.uuid4().hex[:12]
    started = time.monotonic()
    if manifest is None:
        return ToolInvocation(
            name=str(name or ""), version="", output="", error=f"未登记的工具: {name}",
            request_id=request_id, invocation_id=invocation_id,
        )
    verdict = get_permission_provider().check_capability(manifest, declared_tools, mode=mode)
    if not verdict.allowed:
        return ToolInvocation(
            name=manifest.name, version=manifest.version, output="",
            error=verdict.reason, request_id=request_id, invocation_id=invocation_id,
        )
    if mode != "live":
        output = f"[dry_run] {manifest.name}@{manifest.version} 未出域，参数: {arguments or {}}"
        error = ""
    else:
        output, error = "", ""
        for attempt in range(manifest.retry + 1):
            try:
                output = await asyncio.wait_for(
                    asyncio.to_thread(dispatch_chat_tool, manifest.name, arguments or {}),
                    timeout=manifest.timeout_s,
                )
                error = ""
                break
            except asyncio.TimeoutError:
                error = f"timeout:{manifest.timeout_s}s"
            except Exception as exc:  # noqa: BLE001 - 工具失败降级不中断主流程
                error = f"{type(exc).__name__}: {exc}"
            if attempt < manifest.retry:
                await asyncio.sleep(0)
    duration_ms = int((time.monotonic() - started) * 1000)
    metrics.inc("tool.call_total")
    metrics.observe("tool.call_duration_ms", duration_ms / 1000)
    if error:
        metrics.inc("tool.call_failed")
    result = ToolInvocation(
        name=manifest.name, version=manifest.version, output=output,
        error=error, duration_ms=duration_ms,
        request_id=request_id, invocation_id=invocation_id,
    )
    if session is not None:
        await chat_repo.insert_tool_call_audit(
            session, event_id=event_id, run_id=run_id, agent_id=agent_id,
            tool_name=manifest.name, version=manifest.version,
            request_id=request_id, actor_ref=actor_ref,
            invocation_id=invocation_id, status="failed" if error else "succeeded",
            duration_ms=duration_ms, error=error,
        )
    return result
