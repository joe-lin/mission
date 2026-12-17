"""事件事实源仓库（append-only 语义：只 INSERT，状态更新写 event_action_log 投影）。"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope as actor_scope
from models.event import Event


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _scope(actor_ref: str | None = None) -> str:
    return actor_scope.resolve_actor_ref(actor_ref)


def _scoped(stmt, actor_ref: str):
    if not actor_ref:
        return stmt
    return stmt.where(or_(
        Event.actor_ref == actor_ref,
        Event.actor_ref == "",
        Event.actor_ref.is_(None),
    ))


async def append_event(
    session: AsyncSession, *, event_id: str, source: str, type: str,
    subject: str = "", link: str = "", tx: str = "", payload: dict | None = None,
    status: str = "pending", session_id: str = "", actor_ref: str = "",
    request_id: str = "", dedupe_key: str = "", graph_hops: int = 0,
    parent_event_id: str = "",
) -> Event:
    """新增事件；event_id 全局唯一，重复返回已存在行。"""
    existing = await get_event(session, event_id, actor_ref="")
    if existing is not None:
        return existing
    now = _now()
    row = Event(
        event_id=event_id, source=source, type=type, subject=subject,
        link=link, tx=tx,
        payload_json=json.dumps(payload, ensure_ascii=False) if payload else None,
        status=status, session_id=session_id or None,
        actor_ref=actor_ref or None,
        dedupe_key=dedupe_key or None, graph_hops=int(graph_hops or 0),
        parent_event_id=parent_event_id or None,
        created_at=now, updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def get_event(
    session: AsyncSession, event_id: str, actor_ref: str | None = None,
) -> Event | None:
    if not event_id:
        return None
    stmt = _scoped(select(Event).where(Event.event_id == event_id), _scope(actor_ref))
    return (await session.execute(stmt)).scalars().first()


def _event_filter(stmt, *, status: str, source: str, search: str, actor_ref: str):
    """构建收件箱过滤条件，供 list/count 共用，保证分页与总数口径一致。"""
    stmt = _scoped(stmt, _scope(actor_ref))
    if status and status != "all":
        stmt = stmt.where(Event.status == status)
    if source:
        stmt = stmt.where(Event.source == source)
    query = str(search or "").strip().lower()
    if query:
        # search 下推 SQL（原先逐行 Python 过滤，导致必须拉全表再切片）。
        like = f"%{query}%"
        stmt = stmt.where(or_(
            Event.event_id.ilike(like), Event.subject.ilike(like),
            Event.tx.ilike(like), Event.type.ilike(like),
        ))
    return stmt


async def count_events(
    session: AsyncSession, *, status: str = "all", source: str = "",
    search: str = "", actor_ref: str | None = None,
) -> int:
    """收件箱总数（与 list_events 同过滤口径），走 count 查询而非拉全表。"""
    stmt = _event_filter(
        select(func.count()).select_from(Event),
        status=status, source=source, search=search, actor_ref=actor_ref,
    )
    return int((await session.execute(stmt)).scalar() or 0)


async def list_events(
    session: AsyncSession, *, status: str = "all", source: str = "",
    search: str = "", limit: int = 2000, offset: int = 0,
    actor_ref: str | None = None,
) -> list[Event]:
    stmt = _event_filter(
        select(Event), status=status, source=source, search=search, actor_ref=actor_ref,
    )
    # 收件箱按时间倒序：id 递增即创建顺序，最新事件排最前。分页下推 SQL。
    stmt = stmt.order_by(Event.id.desc()).limit(limit).offset(max(0, int(offset)))
    rows = (await session.execute(stmt)).scalars().all()
    return list(rows)


async def claim_pending_events(
    session: AsyncSession, *, worker_id: str, limit: int = 8,
    source: str = "", lease_s: int = 600,
) -> list[Event]:
    """抢占事件：pending + 租约超时的 processing（worker 崩溃/reload 后自愈）。

    available_at 存「租约到期时间」：认领时设为 now+lease_s；崩掉的 worker
    不会续租，租约过期后事件重新变回可认领，避免永久卡在 processing。
    """
    from datetime import datetime, timedelta, timezone
    now_dt = datetime.now(timezone.utc)
    now = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    cutoff = (now_dt - timedelta(seconds=max(1, lease_s))).strftime("%Y-%m-%d %H:%M:%S")
    lease_until = (now_dt + timedelta(seconds=max(1, lease_s))).strftime("%Y-%m-%d %H:%M:%S")

    # 租约过期的 processing → 重置为 pending（available_at 是上次认领的到期时间）。
    stale = (await session.execute(
        select(Event).where(
            Event.status == "processing",
            Event.available_at.is_not(None),
            Event.available_at <= cutoff,
        )
    )).scalars().all()
    for row in stale:
        row.status = "pending"
        row.updated_at = now
    if stale:
        await session.flush()

    stmt = select(Event).where(Event.status == "pending").order_by(Event.id).limit(limit)
    if source:
        stmt = stmt.where(Event.source == source)
    rows = (await session.execute(stmt)).scalars().all()
    for row in rows:
        row.status = "processing"
        row.attempts = int(row.attempts or 0) + 1
        row.available_at = lease_until  # 租约到期时间
        row.updated_at = now
    if rows:
        await session.flush()
    return list(rows)


async def set_status(
    session: AsyncSession, event_id: str, status: str, *, resolved: int | None = None,
    agent_id: str | None = None, blocked_reason: str | None = None,
    graph_hops: int | None = None,
) -> Event | None:
    row = await get_event(session, event_id)
    if row is None:
        return None
    row.status = status
    row.updated_at = _now()
    if resolved is not None:
        row.resolved = int(resolved)
    if agent_id is not None:
        row.agent_id = agent_id
    if blocked_reason is not None:
        row.blocked_reason = blocked_reason or None
    if graph_hops is not None:
        row.graph_hops = int(graph_hops)
    await session.flush()
    return row


async def set_payload_field(
    session: AsyncSession, event_id: str, key: str, value,
) -> Event | None:
    """在 payload_json 上写一个字段（审批后记录 approved_access / action_type）。"""
    import json

    row = await get_event(session, event_id)
    if row is None:
        return None
    payload: dict = {}
    if row.payload_json:
        try:
            parsed = json.loads(row.payload_json)
            if isinstance(parsed, dict):
                payload = parsed
        except (ValueError, TypeError):
            pass
    payload[key] = value
    row.payload_json = json.dumps(payload, ensure_ascii=False)
    row.updated_at = _now()
    await session.flush()
    return row


async def find_pending_by_dedupe(
    session: AsyncSession, dedupe_key: str, *, window_s: int = 60,
) -> list[Event]:
    """查窗口内相同 dedupe_key 的 pending/processing 事件（用于合并成一轮）。"""
    if not dedupe_key:
        return []
    from datetime import datetime, timedelta, timezone
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=max(1, window_s))).strftime("%Y-%m-%d %H:%M:%S")
    stmt = select(Event).where(
        Event.dedupe_key == dedupe_key,
        Event.status.in_(["pending", "processing"]),
        Event.created_at >= cutoff,
    ).order_by(Event.id)
    return list((await session.execute(stmt)).scalars().all())
