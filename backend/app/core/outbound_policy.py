"""OutboundPolicy：外发通道风险门禁与外发正文绑定审批（§7.1 P2 ①）。

- 通道风险 / scope / approval 语义真源在 permissions.yaml:outbound，default_effect: deny；
- 外发正文通过 approval_args_canonical.yaml 参与审批 hash，防止「批的是 A 正文、发的是 B 正文」；
- 高风险通道未取得 `outbound:send` scope 或未获批时一律拒绝（fail-closed）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core import approval_args, policy


@dataclass(frozen=True)
class OutboundVerdict:
    allowed: bool
    channel: str
    risk: str = "high"
    scope: str = "outbound:send"
    approval: str = "always"
    context_id: str = ""
    approval_id: str = ""
    reason: str = ""


def _cfg(permissions: dict[str, Any] | None = None) -> dict[str, Any]:
    perms = permissions or policy.load_permissions()
    return perms.get("outbound") or {}


def channel_spec(channel: str, *, permissions: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = _cfg(permissions)
    channels = cfg.get("channels") or {}
    spec = channels.get(str(channel or ""))
    return spec if isinstance(spec, dict) else {}


def body_context_id(
    channel: str, message: Any, *, owner_ref: str = "",
    permissions: dict[str, Any] | None = None,
) -> str:
    """按规范化规则计算外发正文审批上下文（正文与标题参与 hash）。"""
    spec = channel_spec(channel, permissions=permissions)
    args = {
        "channel": str(channel or ""),
        "title": str(getattr(message, "title", "") or ""),
        "text": str(getattr(message, "text", "") or ""),
        "event_id": str(getattr(message, "event_id", "") or ""),
        "run_id": str(getattr(message, "run_id", "") or ""),
        "session_id": str(getattr(message, "session_id", "") or ""),
        "extra": getattr(message, "extra", None) or {},
    }
    return approval_args.context_id_for(
        "outbound:send", str(channel or ""), args,
        owner_ref=owner_ref, risk_level=str(spec.get("risk") or "high"),
    )


def _required_scopes(spec: dict[str, Any]) -> list[str]:
    raw = spec.get("scopes")
    if isinstance(raw, list) and raw:
        return [str(s) for s in raw if s]
    single = spec.get("scope")
    return [str(single)] if single else ["outbound:send"]


def check(
    channel: str, message: Any, *, principal: Any = None,
    approval_granted: bool = False, permissions: dict[str, Any] | None = None,
) -> OutboundVerdict:
    """纯策略判定（无 DB）；供网关层前置快速拒绝与单测使用。"""
    perms = permissions or policy.load_permissions()
    cfg = _cfg(perms)
    spec = channel_spec(channel, permissions=perms)
    risk = str(spec.get("risk") or "high")
    scopes = _required_scopes(spec) if spec else ["outbound:send"]
    scope = scopes[0]
    approval = str(spec.get("approval") or "always")
    ctx_id = body_context_id(channel, message, owner_ref=str(getattr(principal, "owner_ref", "") or ""), permissions=perms)

    def deny(reason: str) -> OutboundVerdict:
        return OutboundVerdict(False, channel, risk, scope, approval, ctx_id, "", reason)

    if not spec:
        return deny(f"外发通道 {channel} 未在 permissions.yaml 登记（default_effect: deny）")
    if cfg.get("body_binding") is not True:
        return deny("外发正文绑定未启用（fail-closed）")
    if str(cfg.get("default_effect") or "deny") != "allow" and str(spec.get("enabled", True)).lower() == "false":
        return deny(f"外发通道 {channel} 已禁用")
    max_chars = int(cfg.get("max_body_chars") or 0)
    text = str(getattr(message, "text", "") or "")
    if max_chars > 0 and len(text) > max_chars:
        return deny(f"外发正文超过 {max_chars} 字符上限")
    if principal is not None:
        for required in scopes:
            if not principal.has_scope(required):
                return deny(f"Principal 缺少外发 scope: {required}")
    if approval != "none" and not approval_granted:
        return deny(f"外发通道 {channel} 需绑定正文审批票据（context_id={ctx_id}）")
    return OutboundVerdict(True, channel, risk, scope, approval, ctx_id, "", "")


async def authorize(
    session, channel: str, message: Any, *, actor_ref: str = "",
    request_id: str = "", principal: Any = None,
    permissions: dict[str, Any] | None = None,
) -> OutboundVerdict:
    """结合审批服务的外发授权：无批准则写审批请求卡并 fail-closed 拒绝投递。"""
    from app.services import approval_service

    perms = permissions or policy.load_permissions()
    spec = channel_spec(channel, permissions=perms)
    owner = str(getattr(principal, "owner_ref", "") or actor_ref or "")
    args = {
        "channel": str(channel or ""),
        "title": str(getattr(message, "title", "") or ""),
        "text": str(getattr(message, "text", "") or ""),
        "event_id": str(getattr(message, "event_id", "") or ""),
        "run_id": str(getattr(message, "run_id", "") or ""),
        "session_id": str(getattr(message, "session_id", "") or ""),
        "extra": getattr(message, "extra", None) or {},
    }
    cfg = _cfg(perms)
    if not spec or cfg.get("body_binding") is not True:
        return OutboundVerdict(False, channel, "high", "outbound:send", "always", "", "", "外发通道未登记或未启用正文绑定（fail-closed）")
    risk = str(spec.get("risk") or "high")
    scopes = _required_scopes(spec)
    scope = scopes[0]
    approval = str(spec.get("approval") or "always")
    ctx_id = body_context_id(channel, message, owner_ref=owner, permissions=perms)

    if principal is not None:
        for required in scopes:
            if not principal.has_scope(required):
                return OutboundVerdict(False, channel, risk, scope, approval, ctx_id, "", f"Principal 缺少外发 scope: {required}")
    max_chars = int(cfg.get("max_body_chars") or 0)
    if max_chars > 0 and len(str(getattr(message, "text", "") or "")) > max_chars:
        return OutboundVerdict(False, channel, risk, scope, approval, ctx_id, "", f"外发正文超过 {max_chars} 字符上限")
    if approval == "none":
        return OutboundVerdict(True, channel, risk, scope, approval, ctx_id, "", "")

    result = await approval_service.check_or_request(
        session, tool_name=f"outbound:{channel}", args=args, action="outbound:send",
        risk_level=risk, actor_ref=actor_ref, request_id=request_id,
    )
    if not result.get("approved"):
        return OutboundVerdict(
            False, channel, risk, scope, approval, ctx_id,
            str(result.get("approval_id") or ""), "外发正文待人工审批",
        )
    return OutboundVerdict(True, channel, risk, scope, approval, ctx_id, "", "")
