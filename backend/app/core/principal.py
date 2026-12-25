"""Principal 单一身份模型（§3.3，P1 贯通前的基座）。

身份原料来自 Logto JWT / BFF 会话；本模块只提供不可变快照与 ContextVar 作用域，
不自建角色表。`capture()` 在拿不到 principal 时 fail-closed，禁止退化为无作用域查询。
"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field


class PrincipalMissingError(RuntimeError):
    """拿不到已验证 Principal；必须 fail-closed（401/403 或 SSE 不建流）。"""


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
    session_ordinal: int = 0    # BFF 在登录/刷新/角色变更时单调递增
    on_behalf_of: str = ""      # RFC 8693 act 双身份，永不与 actor_ref 合并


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
