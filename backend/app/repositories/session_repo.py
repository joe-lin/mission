"""会话时间线投影（append-only，零新增表）：session 是跨 run 的持续状态载体。

session 保存消息与工具调用的完整记录，一个 session 可跨多次 run；
run 只引用 session_id。这里把三类事件挂到同一条时间线：
- message：chat_turn（用户/Mission 消息）
- tool：工具调用审计
- run：run 状态迁移（start / waiting / resume / terminal）
- event：外部事件入账本（归一化后）

事实源仍是 audit_log 的 append-only 投影；本 repo 只 INSERT/SELECT。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from app.repositories import audit_repo

TARGET_TYPE = "session"
ACTION = "session_event"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def append(
    session: AsyncSession,
    session_id: str,
    kind: str,
    data: dict[str, Any],
    *,
    event_id: str | None = None,
    actor_ref: str = "",
    request_id: str = "",
) -> AuditLog:
    if not session_id:
        raise ValueError("session_id required")
    return await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": ACTION,
        "target_type": TARGET_TYPE,
        "target_id": session_id,
        "occurred_at": _now(),
        "before_json": "{}",
        "after_json": json.dumps(
            {"session_id": session_id, "kind": kind, "data": data, "at": _now()},
            ensure_ascii=False,
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def timeline(
    session: AsyncSession, session_id: str, *, limit: int = 500,
) -> list[dict[str, Any]]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.target_type == TARGET_TYPE,
               AuditLog.action == ACTION,
               AuditLog.target_id == session_id)
        .order_by(AuditLog.id)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()
    out: list[dict[str, Any]] = []
    for row in rows:
        try:
            data = json.loads(row.after_json or "{}")
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict):
            out.append({
                "seq": row.id, "kind": data.get("kind", ""),
                "data": data.get("data") or {}, "at": data.get("at") or row.occurred_at,
            })
    return out


async def latest_run(session: AsyncSession, session_id: str) -> dict[str, Any] | None:
    runs = [e for e in await timeline(session, session_id) if e["kind"] == "run"]
    return runs[-1]["data"] if runs else None
