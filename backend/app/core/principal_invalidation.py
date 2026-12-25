"""即时撤销共享存储与优先级判定（§3.3 / §7.0 Blocker 6）。

多副本一致性：撤销票据写共享 DB（audit_log 投影，append-only），不依赖进程内存；
键为 `principal + session_ordinal`，同一用户在登录/刷新/角色变更升 ordinal 后
旧票据自然失效。优先级 deny wins：

    invalidate() 显式撤销 > bff_sid 失效 / session_ordinal 不匹配 > token_exp 自然过期

短 TTL 与 refresh rotation 仅作显式撤销不可达时的兜底上限，不是撤销主机制；
共享存储不可用时一律 fail-closed（抛 PrincipalInvalidationStoreError）。
"""
from __future__ import annotations

import time
from typing import Any

from sqlalchemy import select

from app.core.principal import Principal, PrincipalScopeError, principal_scope
from app.repositories import audit_repo
from models.audit_log import AuditLog

TARGET_TYPE = "principal_invalidation"
ACTION = "principal_invalidate"


class PrincipalInvalidationStoreError(RuntimeError):
    """撤销共享存储不可用；敏感操作必须 fail-closed。"""


def invalidation_key(principal: Any, session_ordinal: int | None = None) -> str:
    actor = getattr(principal, "actor_ref", None) or str(principal or "")
    ordinal = session_ordinal if session_ordinal is not None else int(getattr(principal, "session_ordinal", 0) or 0)
    return f"{actor}:{int(ordinal)}"


async def invalidate(
    session, *, principal: Any, session_ordinal: int | None = None,
    reason: str = "", actor_ref: str = "", request_id: str = "",
) -> dict:
    """写入一条共享撤销票据（append-only，多副本立即可见）。"""
    key = invalidation_key(principal, session_ordinal)
    data = {
        "principal": getattr(principal, "actor_ref", None) or str(principal or ""),
        "session_ordinal": int(session_ordinal if session_ordinal is not None
                               else getattr(principal, "session_ordinal", 0) or 0),
        "key": key,
        "reason": str(reason or "")[:500],
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
    }
    await audit_repo.insert_audit(session, {
        "action": ACTION,
        "target_type": TARGET_TYPE,
        "target_id": key,
        "occurred_at": data["at"],
        "before_json": "{}",
        "after_json": __import__("json").dumps(data, ensure_ascii=False),
        "actor_ref": actor_ref or data["principal"],
        "request_id": request_id or None,
    })
    await session.commit()
    return data


async def is_invalidated(session, *, principal: Any) -> bool:
    """查共享撤销存储；任何存储异常都 fail-closed（不降级为未撤销）。"""
    key = invalidation_key(principal)
    try:
        row = (await session.execute(
            select(AuditLog.id).where(
                AuditLog.target_type == TARGET_TYPE,
                AuditLog.action == ACTION,
                AuditLog.target_id == key,
            ).limit(1)
        )).first()
        return row is not None
    except Exception as exc:  # noqa: BLE001 - fail-closed
        raise PrincipalInvalidationStoreError(
            f"principal_invalidation 共享存储不可用（fail-closed）: {type(exc).__name__}: {exc}"
        ) from exc


def check_principal_freshness(
    principal: Principal | None, *, request_sid: str = "", now: float | None = None,
) -> None:
    """优先级 deny wins：invalidate（由调用方先查）> bff_sid / session_ordinal > token_exp。"""
    if principal is None:
        raise PrincipalScopeError("缺少已验证 Principal，拒绝敏感操作（fail-closed）")
    if principal.bff_sid and request_sid and principal.bff_sid != request_sid:
        raise PrincipalScopeError("BFF sid 已失效，请重新登录")
    exp = int(principal.token_exp or 0)
    if exp and exp <= (now if now is not None else time.time()):
        raise PrincipalScopeError("访问令牌已过期，请重新登录")


async def enforce_principal_freshness(request) -> Principal | None:
    """敏感操作统一前置校验；AUTH_ENABLED=false 时保持兼容（返回 None）。"""
    import settings
    from app.core.auth_session import sid_from_request

    if not settings.AUTH_ENABLED:
        return None
    principal = getattr(request.state, "principal", None) or principal_scope.current()
    if principal is None:
        raise PrincipalScopeError("缺少已验证 Principal，拒绝敏感操作（fail-closed）")
    check_principal_freshness(principal, request_sid=sid_from_request(request))
    if settings.principal_invalidation_enabled:
        from models import AsyncSessionFactory
        async with AsyncSessionFactory() as session:
            if await is_invalidated(session, principal=principal):
                raise PrincipalScopeError("Principal 已被撤销，拒绝敏感操作（fail-closed）")
    return principal
