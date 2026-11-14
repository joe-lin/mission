"""B07 · 单议题读写与会话重组（D2 服务端为事实源 + 刷新对账）。

端点：
- POST   /missions                 创建议题
- GET    /missions/{id}            重组对账：一次拉齐 mission+plan_item+task_runtime+event_log
- PUT    /missions/{id}            更新议题（乐观锁：须带 version）
- POST   /missions/{id}/events     追加一条事件（append-only）

控制器只解析请求、调服务、格式化响应，不承载业务规则。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.errors import NotFoundError
from app.core.responses import success
from app.schemas.mission import EventCreate, MissionCreate, MissionUpdate
from app.services import mission_service

router = APIRouter(prefix="/missions", tags=["missions"])


@router.post("")
async def create_mission(
    body: MissionCreate, session: AsyncSession = Depends(get_session)
):
    out = await mission_service.create_mission(session, body.model_dump())
    return success(out.model_dump())


@router.get("/{mission_id}")
async def reconcile_mission(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    out = await mission_service.reconcile(session, mission_id)
    return success(out.model_dump())


@router.put("/{mission_id}")
async def update_mission(
    mission_id: int, body: MissionUpdate, session: AsyncSession = Depends(get_session)
):
    data = body.model_dump(exclude_unset=True)
    expected_version = data.pop("version")
    out = await mission_service.update_mission(session, mission_id, data, expected_version)
    return success(out.model_dump())


@router.post("/{mission_id}/events")
async def append_event(
    mission_id: int, body: EventCreate, session: AsyncSession = Depends(get_session)
):
    out = await mission_service.append_event(session, mission_id, body.model_dump())
    return success(out.model_dump())
