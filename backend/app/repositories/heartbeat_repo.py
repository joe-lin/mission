"""服务心跳读写（service_heartbeat 单一事实源，不写 audit_log）。"""
from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.service_heartbeat import ServiceHeartbeat


def _now_str() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _dumps(payload: dict[str, Any]) -> str:
    from app.core.redaction import redact_json
    return redact_json(payload, max_str=4000) or "{}"


async def latest_heartbeat(session: AsyncSession, target_id: str) -> dict[str, Any] | None:
    """读最新心跳快照；不存在返回 None。"""
    row = (await session.execute(
        select(ServiceHeartbeat).where(ServiceHeartbeat.target_id == str(target_id or ""))
    )).scalars().first()
    if row is None:
        return None
    try:
        data = json.loads(row.payload_json or "{}")
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


async def upsert_heartbeat(
    session: AsyncSession, target_id: str, data: dict[str, Any], *,
    actor_ref: str = "", request_id: str = "",
) -> ServiceHeartbeat:
    """覆盖写当前心跳（可变状态，允许 UPDATE，不走 append-only 审计链）。"""
    clean_target = str(target_id or "")
    if not clean_target:
        raise ValueError("心跳 target_id 不能为空")
    snap = dict(data or {})
    snap["published_at"] = float(snap.get("published_at") or time.time())
    payload = _dumps(snap)
    row = (await session.execute(
        select(ServiceHeartbeat).where(ServiceHeartbeat.target_id == clean_target)
    )).scalars().first()
    if row is None:
        row = ServiceHeartbeat(
            target_id=clean_target,
            action=str(snap.get("action") or "status"),
            payload_json=payload,
            actor_ref=str(actor_ref or ""),
            published_at=float(snap["published_at"]),
            occurred_at=_now_str(),
        )
        session.add(row)
    else:
        row.action = str(snap.get("action") or "status")
        row.payload_json = payload
        row.actor_ref = str(actor_ref or "")
        row.published_at = float(snap["published_at"])
        row.occurred_at = _now_str()
    await session.flush()
    return row
