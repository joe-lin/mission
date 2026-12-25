"""事件处理打点仓库（append-only：只 INSERT，不改历史行）。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.event_action_log import EventActionLog


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def record(
    session: AsyncSession, *, event_id: str, action: str,
    actor_type: str = "system", actor_ref: str = "", status: str = "started",
    detail: dict[str, Any] | None = None, request_id: str = "",
    owner_ref: str = "",
) -> EventActionLog:
    if not owner_ref:
        try:
            from app.core.principal import principal_scope
            p = principal_scope.current()
            owner_ref = str(getattr(p, "owner_ref", "") or "")
        except Exception:  # noqa: BLE001 - 无 principal 上下文时保持空归属
            owner_ref = ""
    seq = (await session.execute(
        select(func.coalesce(func.max(EventActionLog.seq), 0) + 1)
        .where(EventActionLog.event_id == event_id)
    )).scalar_one()
    row = EventActionLog(
        event_id=event_id, seq=int(seq), action=action,
        actor_type=actor_type, actor_ref=actor_ref or None,
        owner_ref=owner_ref or None,
        status=status,
        detail_json=json.dumps(detail, ensure_ascii=False) if detail else None,
        request_id=request_id or None,
        occurred_at=_now(),
    )
    session.add(row)
    await session.flush()
    return row


async def timeline(
    session: AsyncSession, event_id: str, *, limit: int = 500,
) -> list[dict[str, Any]]:
    rows = (await session.execute(
        select(EventActionLog)
        .where(EventActionLog.event_id == event_id)
        .order_by(EventActionLog.seq)
        .limit(limit)
    )).scalars().all()
    out: list[dict[str, Any]] = []
    for row in rows:
        try:
            detail = json.loads(row.detail_json or "{}")
        except (ValueError, TypeError):
            detail = {}
        out.append({
            "seq": row.seq,
            "action": row.action,
            "actor_type": row.actor_type,
            "actor_ref": row.actor_ref or "",
            "status": row.status,
            "detail": detail if isinstance(detail, dict) else {},
            "request_id": row.request_id or "",
            "at": row.occurred_at,
        })
    return out
