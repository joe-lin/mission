"""B07 · 单议题读写与会话重组（D2 服务端为事实源 + 刷新对账）。

端点：
- POST   /missions                 创建议题
- GET    /missions                 历史提案列表（分页，含最近一轮验收结论）
- GET    /missions/{id}/flows      该议题全部编排轮次（历史结论入口）
- DELETE /missions/{id}            自动分流删除：无审计/闸门→物理删；有记录→软删归档
- GET    /missions/{id}            重组对账：一次拉齐 mission+plan_item+task_runtime+event_log
- PUT    /missions/{id}            更新议题（乐观锁：须带 version）
- POST   /missions/{id}/events     追加一条事件（append-only）

控制器只解析请求、调服务、格式化响应，不承载业务规则。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from agent.runtime import mission_flow
from agent.runtime.contracts import AgentRunError
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError
from app.core.responses import success
from app.schemas.mission import (
    EventCreate,
    FlowRoundOut,
    MissionCreate,
    MissionFlowsOut,
    MissionUpdate,
)
from app.services import mission_service

router = APIRouter(prefix="/missions", tags=["missions"])


@router.post("")
async def create_mission(
    body: MissionCreate, session: AsyncSession = Depends(get_session)
):
    out = await mission_service.create_mission(session, body.model_dump())
    return success(out.model_dump())


@router.get("")
async def list_missions(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    out = await mission_service.list_missions(session, limit, offset)
    return success(out.model_dump())


@router.get("/{mission_id}/delivery")
async def get_delivery_record(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    """#6 交付记录（只读）：requirement_id 别名 + 结论 + 派发 + token 用量。"""
    out = await mission_service.get_delivery_record(session, mission_id)
    return success(out.model_dump())


@router.get("/{mission_id}/flows")
async def list_mission_flows(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    try:
        data = await mission_flow.read_all(session, mission_id)
    except AgentRunError as exc:
        raise NotFoundError(str(exc)) from exc
    out = MissionFlowsOut(
        mission_id=mission_id,
        source=data.get("source", "audit"),
        total=data.get("total", 0),
        flows=[FlowRoundOut.model_validate(f) for f in data.get("flows", [])],
    )
    return success(out.model_dump())


@router.delete("/{mission_id}")
async def delete_mission(
    mission_id: int, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """按记录自动分流：未编排可物理删；有审计/闸门记录只追加归档审计。"""
    out = await mission_service.delete_mission(
        session, mission_id,
        actor_ref=server_actor_ref(request),
        request_id=request.headers.get("x-request-id", ""),
    )
    return success(out)


@router.post("/{mission_id}/archive")
async def archive_mission(
    mission_id: int, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """逻辑删除：仅追加 lifecycle 审计行，历史列表不再展示该议题。"""
    await mission_service.archive_mission(
        session, mission_id,
        actor_ref=server_actor_ref(request),
        request_id=request.headers.get("x-request-id", ""),
    )
    return success({"mission_id": mission_id, "archived": True})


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
