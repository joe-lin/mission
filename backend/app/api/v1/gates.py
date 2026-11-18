"""B12-#7 · 跨议题待我处理收件箱（Gate 审批聚合，只读）。

端点：
- GET /gates/pending  聚合所有 gate_open==1 的议题（默认排除已归档）

待处理事实源是 mission.gate_open；gate_approval 只记决策历史，无 pending 态。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.responses import success
from app.services import audit_service

router = APIRouter(prefix="/gates", tags=["gates"])


@router.get("/pending")
async def list_pending_gates(
    include_archived: bool = Query(False),
    session: AsyncSession = Depends(get_session),
):
    out = await audit_service.list_pending_gates(
        session, include_archived=include_archived
    )
    return success(out.model_dump())
