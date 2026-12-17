"""事件人工审批仓库（append-only）。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope as actor_scope
from models.event_approval import EventApproval


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _scope(actor_ref: str | None = None) -> str:
    return actor_scope.resolve_actor_ref(actor_ref)


def _scoped(stmt, actor_ref: str):
    if not actor_ref:
        return stmt
    return stmt.where(or_(
        EventApproval.actor_ref == actor_ref,
        EventApproval.actor_ref == "",
        EventApproval.actor_ref.is_(None),
    ))


async def request(
    session: AsyncSession, *, event_id: str, action_type: str,
    reason: str = "", requested_access: str = "", approver_ref: str = "",
    actor_ref: str | None = None,
) -> EventApproval:
    """创建待审批请求（decision=pending），由 worker 在 Agent 请求副作用时调用。"""
    row = EventApproval(
        event_id=event_id, action_type=action_type, decision="pending",
        approver_ref=approver_ref or None, actor_ref=_scope(actor_ref) or None,
        reason=(f"[requested_access={requested_access}] " if requested_access else "") + (reason or ""),
        decided_at=_now(),
    )
    session.add(row)
    await session.flush()
    return row


async def decide(
    session: AsyncSession, *, event_id: str, action_type: str, decision: str,
    approver_ref: str = "", reason: str = "", actor_ref: str | None = None,
) -> EventApproval:
    row = EventApproval(
        event_id=event_id, action_type=action_type, decision=decision,
        approver_ref=approver_ref or None, actor_ref=_scope(actor_ref) or None,
        reason=reason or None,
        decided_at=_now(),
    )
    session.add(row)
    await session.flush()
    return row


async def list_for_event(
    session: AsyncSession, event_id: str, *, limit: int = 100,
    actor_ref: str | None = None,
) -> list[EventApproval]:
    stmt = _scoped(
        select(EventApproval).where(EventApproval.event_id == event_id),
        _scope(actor_ref),
    )
    rows = (await session.execute(
        stmt.order_by(EventApproval.id).limit(limit)
    )).scalars().all()
    return list(rows)
