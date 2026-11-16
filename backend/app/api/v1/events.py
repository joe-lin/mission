"""B09 · Gate 2 授权决策端点（事件 / 授权审计 / 可撤销）。

端点：
- POST /missions/{id}/gates   五态决策（approve / reject / cancel / reopen / revoke）
- GET  /missions/{id}/gates   决策历史（供 F04 前端 gateAudit 读取）

控制器只解析请求、调服务、格式化响应，不承载业务规则。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.actor_ref import server_actor_ref
from app.core.responses import success
from app.schemas.gate import GateDecisionIn
from app.services import audit_service

router = APIRouter(prefix="/missions", tags=["gates"])


@router.post("/{mission_id}/gates")
async def decide_gate(
    mission_id: int,
    body: GateDecisionIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    # ② A：统一服务端签发（请求级），不采信请求体自报。历史 gate_approval 行保留原值。
    out = await audit_service.decide_gate(
        session, mission_id, body.decision, server_actor_ref(request), body.reason
    )
    return success(out.model_dump())


@router.get("/{mission_id}/gates")
async def list_gates(mission_id: int, session: AsyncSession = Depends(get_session)):
    rows = await audit_service.list_gate_approvals(session, mission_id)
    return success(rows)
