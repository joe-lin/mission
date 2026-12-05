"""事件案例标记仓库（goodcase/badcase）。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.event_case import EventCase


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def upsert(
    session: AsyncSession, *, event_id: str, label: str, note: str = "",
    operator: str = "", rule_versions: str = "", agent_id: str = "", cwd: str = "",
) -> EventCase:
    row = (await session.execute(
        select(EventCase).where(EventCase.event_id == event_id)
    )).scalars().first()
    now = _now()
    if row is None:
        row = EventCase(
            version=1, event_id=event_id, label=label, note=note, operator=operator,
            rule_versions=rule_versions, agent_id=agent_id, cwd=cwd,
            created_at=now, updated_at=now,
        )
        session.add(row)
    else:
        row.version = int(row.version or 1) + 1
        row.label = label
        row.note = note
        row.operator = operator
        row.rule_versions = rule_versions
        row.agent_id = agent_id
        row.cwd = cwd
        row.updated_at = now
    await session.flush()
    return row


async def get(session: AsyncSession, event_id: str) -> EventCase | None:
    return (await session.execute(
        select(EventCase).where(EventCase.event_id == event_id)
    )).scalars().first()


async def list_cases(
    session: AsyncSession, *, label: str = "", search: str = "", limit: int = 500,
) -> list[EventCase]:
    stmt = select(EventCase)
    if label in ("goodcase", "badcase"):
        stmt = stmt.where(EventCase.label == label)
    rows = (await session.execute(stmt.order_by(EventCase.updated_at.desc()).limit(limit))).scalars().all()
    query = str(search or "").strip().lower()
    if query:
        rows = [r for r in rows if query in " ".join(
            (r.event_id, r.note, r.operator, r.agent_id)
        ).lower()]
    return list(rows)


async def delete(session: AsyncSession, event_id: str) -> bool:
    row = await get(session, event_id)
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    return True
