"""副作用审计仓库（append-only，event_id 逻辑分区）。"""
from __future__ import annotations

import json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog


def _payload(row: AuditLog) -> dict:
    raw = row.after_json
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


async def insert_audit(session: AsyncSession, data: dict) -> AuditLog:
    row = AuditLog(
        event_id=data.get("event_id"),
        action=data["action"],
        target_type=data["target_type"],
        occurred_at=data["occurred_at"],
        target_id=data.get("target_id"),
        before_json=data.get("before_json"),
        after_json=data.get("after_json"),
        actor_ref=data.get("actor_ref"),
        request_id=data.get("request_id"),
    )
    session.add(row)
    await session.flush()
    return row


async def list_for_event(
    session: AsyncSession, event_id: str, *, actions: tuple[str, ...] = (),
    limit: int = 500,
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.event_id == event_id)
    if actions:
        stmt = stmt.where(AuditLog.action.in_(actions))
    stmt = stmt.order_by(AuditLog.id).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def list_by_action(
    session: AsyncSession, action: str, *, limit: int = 500,
) -> list[AuditLog]:
    rows = (await session.execute(
        select(AuditLog).where(AuditLog.action == action)
        .order_by(AuditLog.id).limit(limit)
    )).scalars().all()
    return list(rows)
