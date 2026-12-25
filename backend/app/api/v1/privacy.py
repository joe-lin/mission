"""用户数据导出/删除 API（§5.3 留存与删除 / §7.1 P3 ①）。

owner_ref 只从服务端 Principal 派生，绝不采信客户端自报身份；
删除为逻辑标记 + 可变表敏感字段覆写，append-only 审计由定期重放产出脱敏副本。
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.principal import PrincipalScopeError, principal_scope
from app.core.principal_invalidation import enforce_principal_freshness
from app.core.responses import success
from app.services import privacy_service
from dependencies import get_session

router = APIRouter(prefix="/privacy", tags=["privacy"])


async def _owner(request: Request) -> tuple[str, str, str]:
    import settings

    principal = await enforce_principal_freshness(request)
    if settings.AUTH_ENABLED and principal is None:
        raise PrincipalScopeError("缺少已验证 Principal，拒绝隐私数据操作（fail-closed）")
    if principal is None:
        principal = getattr(request.state, "principal", None) or principal_scope.current()
    owner = privacy_service.validate_owner(
        principal.owner_ref if principal is not None else server_actor_ref(request)
    )
    actor_ref = principal.actor_ref if principal is not None else ""
    request_id = getattr(request.state, "request_id", "")
    return owner, actor_ref, request_id


@router.get("/export")
async def export_my_data(
    request: Request, limit: int = 5000,
    session: AsyncSession = Depends(get_session),
):
    """导出当前登录用户本人的全部数据（按 owner_ref 隔离，载荷已脱敏）。"""
    owner, _actor, _rid = await _owner(request)
    return success(await privacy_service.export_user_data(session, owner_ref=owner, limit=limit))


@router.delete("/me")
async def delete_my_data(
    request: Request,
    body: dict | None = Body(default=None),
    session: AsyncSession = Depends(get_session),
):
    """提交本人数据删除：append-only 逻辑标记 + 可变表敏感字段覆写。"""
    owner, actor_ref, request_id = await _owner(request)
    reason = str((body or {}).get("reason") or "")[:500]
    result = await privacy_service.request_deletion(
        session, owner_ref=owner, actor_ref=actor_ref,
        request_id=request_id, reason=reason,
    )
    await session.commit()
    return success(result)
