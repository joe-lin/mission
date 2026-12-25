"""Principal 单一身份模型（§3.3，P1 贯通前的基座）。

身份原料来自 Logto JWT / BFF 会话；本模块只提供不可变快照与 ContextVar 作用域，
不自建角色表。`capture()` 在拿不到 principal 时 fail-closed，禁止退化为无作用域查询。
"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from typing import Any


class PrincipalMissingError(RuntimeError):
    """拿不到已验证 Principal；必须 fail-closed（401/403 或 SSE 不建流）。"""


class PrincipalScopeError(PermissionError):
    """Principal 身份 / scope / 代操作越权；必须 fail-closed。"""


@dataclass(frozen=True)
class Principal:
    kind: str          # user | svc | agent | sys
    id: str            # Logto sub / source_id / agent_id / worker
    actor_ref: str     # user:<sub> | svc:<source> | agent:<id> | sys:worker
    roles: frozenset[str] = field(default_factory=frozenset)
    scopes: frozenset[str] = field(default_factory=frozenset)
    org_id: str = ""
    team_id: str = ""
    token_exp: int = 0
    via: str = "bff_cookie"     # bff_cookie | bearer_jwt | m2m | webhook_sig | internal
    bff_sid: str = ""           # BFF 签名 Cookie 的 sid；与当前 sid 不一致即失效
    session_ordinal: int = 0    # BFF 在登录/刷新/角色变更时单调递增
    on_behalf_of: str = ""      # RFC 8693 act 双身份，永不与 actor_ref 合并

    @property
    def owner_ref(self) -> str:
        """资源归属：代操作时取被代理人，永不与 actor_ref 合并。"""
        return self.on_behalf_of or self.actor_ref

    def has_scope(self, scope: str) -> bool:
        return str(scope or "") in self.scopes


def _cfg_on_behalf_of() -> dict:
    try:
        from app.core import policy
        return (policy.load_permissions().get("on_behalf_of") or {})
    except Exception:  # noqa: BLE001 - 策略不可用时按默认拒绝（fail-closed）
        return {"default": "deny", "require_act_claim": True, "allowed_tools": [],
                "forbidden_scopes": ["approval:grant_always", "approval:revoke",
                                     "config:global", "script:net_whitelist"]}


def clip_scopes(scopes, *, kind: str) -> frozenset[str]:
    """M2M 双保险：Logto 侧不绑敏感 scope，应用按 kind=='svc' 二次裁剪。"""
    raw = frozenset(str(s) for s in (scopes or ()) if s)
    if str(kind or "").lower() != "svc":
        return raw
    forbidden = set(_cfg_on_behalf_of().get("forbidden_scopes") or [])
    return frozenset(s for s in raw if s not in forbidden)


def validate_on_behalf_of(principal: Principal, *, tool_name: str = "") -> None:
    """on_behalf_of 硬约束：默认禁、须 RFC 8693 sub+act 双身份、工具白名单、禁敏感 scope。"""
    cfg = _cfg_on_behalf_of()
    forbidden = set(cfg.get("forbidden_scopes") or [])
    if principal.kind == "svc" and (principal.scopes & forbidden):
        raise PrincipalScopeError("M2M 身份不得持有敏感 scope（已双保险裁剪）")
    if not principal.on_behalf_of:
        return
    if str(cfg.get("default", "deny")).lower() != "allow":
        raise PrincipalScopeError("默认禁止 on_behalf_of 代用户操作")
    if cfg.get("require_act_claim", True) and not principal.on_behalf_of:
        raise PrincipalScopeError("代操作必须携带 RFC 8693 act 双身份")
    if principal.scopes & forbidden:
        raise PrincipalScopeError("代操作不得持有敏感 scope")
    allowed = {str(t) for t in (cfg.get("allowed_tools") or [])}
    if tool_name and tool_name not in allowed:
        raise PrincipalScopeError(f"工具 {tool_name} 不在 on_behalf_of 白名单内")
    if not allowed:
        raise PrincipalScopeError("on_behalf_of 工具白名单为空，代操作默认拒绝")


def require_scopes(principal: Principal, required: str | set[str] | frozenset[str]) -> None:
    """P1 迁移 is_admin 的统一 scope 校验入口；缺项即 fail-closed。"""
    need = {required} if isinstance(required, str) else set(required or ())
    missing = sorted(s for s in need if s not in principal.scopes)
    if missing:
        raise PrincipalScopeError(f"Principal 缺少 scope: {', '.join(missing)}")


def _act_subject(raw: Any) -> str:
    """解析 RFC 8693 act claim（字符串或 {'sub': ...}）。"""
    if isinstance(raw, dict):
        sub = str(raw.get("sub") or "").strip()
        return f"user:{sub}" if sub else ""
    text = str(raw or "").strip()
    if not text:
        return ""
    return text if ":" in text else f"user:{text}"


def principal_from_session(session: dict | None, *, sid: str = "", via: str = "bff_cookie") -> Principal | None:
    """从 Logto BFF 会话构造不可变 Principal；不采信客户端自报身份。"""
    data = session or {}
    user = data.get("user") or {}
    if not isinstance(user, dict):
        return None
    sub = str(user.get("sub") or "").strip()
    kind = str(user.get("kind") or "user").strip().lower()
    actor_ref = str(user.get("actor_ref") or "").strip()
    if not actor_ref:
        if sub:
            actor_ref = f"{kind}:{sub}" if kind != "user" else f"user:{sub}"
        elif kind == "svc":
            actor_ref = "svc:cli"
    if not actor_ref:
        return None
    scopes = clip_scopes(user.get("scopes") or data.get("scopes") or [], kind=kind)
    roles = frozenset(str(r) for r in (user.get("roles") or []) if r)
    on_behalf_of = _act_subject(user.get("act") or data.get("act") or user.get("on_behalf_of"))
    principal = Principal(
        kind=kind,
        id=sub or actor_ref.split(":", 1)[-1],
        actor_ref=actor_ref,
        roles=roles,
        scopes=scopes,
        org_id=str(user.get("org_id") or "").strip(),
        team_id=str(user.get("team_id") or "").strip(),
        token_exp=int(user.get("token_exp") or 0),
        via=str(user.get("via") or via).strip(),
        bff_sid=str(sid or "").strip(),
        session_ordinal=int(user.get("session_ordinal") or data.get("session_ordinal") or 0),
        on_behalf_of=on_behalf_of,
    )
    validate_on_behalf_of(principal)
    return principal


_var: contextvars.ContextVar[Principal | None] = contextvars.ContextVar(
    "mission_principal", default=None
)


class PrincipalScope:
    def bind(self, principal: Principal | None):
        return _var.set(principal)

    def reset(self, token) -> None:
        _var.reset(token)

    def current(self) -> Principal | None:
        return _var.get()

    def capture(self) -> Principal:
        """只读快照；拿不到 principal 时抛 PrincipalMissingError（fail-closed）。"""
        principal = _var.get()
        if principal is None:
            raise PrincipalMissingError("缺少已验证 Principal，禁止无作用域查询")
        return principal


principal_scope = PrincipalScope()
