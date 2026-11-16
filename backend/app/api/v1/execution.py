"""B08 · 执行推进端点。

端点：
- POST /missions/{id}/plan/confirm         Gate 1 计划确认派发（幂等落 task_runtime）
- POST /missions/{id}/execution-authorize  申请 D4 执行授权票据（一次性、有 TTL）
- POST /missions/{id}/execution-revoke    作废执行授权票据
- POST /missions/{id}/advance              推进 1 步（可透传 execution_auth 走真实执行）

控制器只解析请求、调服务、格式化响应，不承载业务规则。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.responses import success
from app.schemas.execution import (
    AdvanceRequest,
    ExecutionAuthorizeRequest,
    ExecutionRevokeRequest,
    PlanConfirmRequest,
    PlanGenerateRequest,
)
from app.services import execution_service, plan_service

router = APIRouter(prefix="/missions", tags=["execution"])


@router.post("/{mission_id}/plan/confirm")
async def confirm_plan(
    mission_id: int,
    body: PlanConfirmRequest,
    session: AsyncSession = Depends(get_session),
):
    out = await execution_service.confirm_plan(
        session, mission_id,
        codes=body.codes, items=body.items,
        actor_ref=body.actor_ref, request_id=body.request_id,
    )
    return success(out.model_dump())


@router.post("/{mission_id}/plan/generate")
async def generate_plan(
    mission_id: int,
    body: PlanGenerateRequest,
    session: AsyncSession = Depends(get_session),
):
    """按议题 + 议事共识生成计划项草稿（不落库；确认时才落）。

    mode=live 需一次性票据（approval_ref），经 runner → guard 唯一闸门调用 LLM；
    mode=dry_run 走不出网的规则草拟。LLM 失败自动降级到规则草拟，不让 Stage 03 卡死。
    """
    out = await plan_service.generate_plan(
        session, mission_id,
        mode=body.mode, approval_ref=body.approval_ref,
        actor_ref=body.actor_ref, request_id=body.request_id,
    )
    return success(out)


@router.post("/{mission_id}/execution-authorize")
async def execution_authorize(
    mission_id: int,
    body: ExecutionAuthorizeRequest,
    session: AsyncSession = Depends(get_session),
):
    out = await execution_service.authorize_execution(
        session, mission_id,
        tasks=body.tasks, actor_ref=body.actor_ref, request_id=body.request_id,
    )
    return success(out)


@router.post("/{mission_id}/execution-revoke")
async def execution_revoke(
    mission_id: int,
    body: ExecutionRevokeRequest,
    session: AsyncSession = Depends(get_session),
):
    out = await execution_service.revoke_execution(
        session, mission_id, body.approval_ref,
        actor_ref=body.actor_ref, request_id=body.request_id, reason=body.reason,
    )
    return success(out)


@router.post("/{mission_id}/advance")
async def advance_mission(
    mission_id: int,
    request: Request,
    body: AdvanceRequest | None = None,
    session: AsyncSession = Depends(get_session),
):
    auth = body.execution_auth.model_dump() if body and body.execution_auth else None
    # RequestIDMiddleware 注入的 request_id 透传到审计行，使 access log 与 audit_log 可对账。
    rid = getattr(request.state, "request_id", None)
    out = await execution_service.advance(
        session, mission_id, execution_auth=auth, request_id=rid
    )
    return success(out.model_dump())
