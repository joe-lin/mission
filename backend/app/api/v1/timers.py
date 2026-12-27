"""定时器 API：follow-up（一次性）/ schedule（周期），零新增表。

到期由 event_worker 扫描 → event_log inbox + outbox(timer_fired) → Worker 统一处理。
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.errors import ValidationError
from app.core.responses import success
from app.services import timer_service
from dependencies import get_session

router = APIRouter(prefix="/timers", tags=["timers"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


@router.post("")
async def create_timer(request: Request, body: dict, session: AsyncSession = Depends(get_session)):
    """创建定时器；timer_id 可指定，未指定时自动生成。"""
    actor_ref, request_id = _ctx(request)
    timer_id = str(body.get("timer_id") or "").strip() or f"timer-{uuid.uuid4().hex[:12]}"
    try:
        out = await timer_service.set_timer(
            session, timer_id=timer_id,
            kind=str(body.get("kind") or "follow_up"),
            due_at=str(body.get("due_at") or ""),
            prompt=str(body.get("prompt") or ""),
            event_id=body.get("event_id"),
            interval_s=int(body.get("interval_s") or 0),
            run_id=str(body.get("run_id") or ""),
            workflow_id=str(body.get("workflow_id") or ""),
            actor_ref=actor_ref, request_id=request_id,
        )
    except ValueError as exc:
        raise ValidationError(str(exc))
    await session.commit()
    from app.services import event_worker
    event_worker.notify()
    return success(out)


@router.get("")
async def list_timers(
    request: Request, event_id: int | None = None,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, _request_id = _ctx(request)
    return success({"timers": await timer_service.list_timers(
        session, event_id=event_id, actor_ref=actor_ref,
    )})


@router.post("/{timer_id}/cancel")
async def pause_timer(
    timer_id: str, request: Request, session: AsyncSession = Depends(get_session)
):
    """取消（暂停）定时任务：保留配置与历史，可恢复。"""
    actor_ref, request_id = _ctx(request)
    try:
        out = await timer_service.pause_timer(
            session, timer_id=timer_id, actor_ref=actor_ref, request_id=request_id,
        )
    except ValueError as exc:
        raise ValidationError(str(exc))
    await session.commit()
    return success(out)


@router.post("/{timer_id}/resume")
async def resume_timer(
    timer_id: str, request: Request, session: AsyncSession = Depends(get_session)
):
    """恢复已取消（暂停）的定时任务。"""
    actor_ref, request_id = _ctx(request)
    try:
        out = await timer_service.resume_timer(
            session, timer_id=timer_id, actor_ref=actor_ref, request_id=request_id,
        )
    except ValueError as exc:
        raise ValidationError(str(exc))
    await session.commit()
    from app.services import event_worker
    event_worker.notify()
    return success(out)


@router.delete("/{timer_id}")
async def cancel_timer(
    timer_id: str, request: Request, session: AsyncSession = Depends(get_session)
):
    actor_ref, request_id = _ctx(request)
    try:
        out = await timer_service.cancel_timer(
            session, timer_id=timer_id, actor_ref=actor_ref, request_id=request_id,
        )
    except ValueError as exc:
        raise ValidationError(str(exc))
    await session.commit()
    return success(out)


@router.post("/scan")
async def scan_timers(session: AsyncSession = Depends(get_session)):
    """手动触发到期扫描（供 cron 或测试；Worker 也会每轮自动扫描）。"""
    out = await timer_service.dispatch_due_timers(session)
    from app.services import event_worker
    event_worker.notify()
    return success(out)
