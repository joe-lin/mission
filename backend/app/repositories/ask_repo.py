"""事件→Agent 的「需澄清」挂起状态（append-only，零新增表）。

事实源是 audit_log：
- event_ask_pending：ask 发出时追加一行（target_id=ask_id，after_json 带完整上下文）；
- event_ask_answered：用户回答后追加一行（指向 ask_id，带 answer）。

「是否已回答」由「是否存在 answered 行」投影得出，从不 UPDATE 历史。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import audit_repo
from models.audit_log import AuditLog

_PENDING = "event_ask_pending"
_ANSWERED = "event_ask_answered"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def new_ask_id(event_id: str) -> str:
    safe = "".join(c for c in str(event_id or "") if c.isalnum() or c in "-_")[:60]
    return f"ask-{safe or _now().replace(' ', '').replace(':', '')}"


async def create_pending(
    session: AsyncSession, *, ask_id: str, event_id: str, ask: str,
    source: str = "", ev_type: str = "",
    subject: str = "", link: str = "", agent_id: str = "", mode: str = "live",
    group_id: str = "", context: dict[str, Any] | None = None,
    actor_ref: str = "", request_id: str = "",
) -> dict[str, Any]:
    """追加 ask_pending 行；重复 ask_id 由 after_json 幂等键去重。"""
    data = {
        "action": _PENDING,
        "ask_id": ask_id, "event_id": event_id, "ask": str(ask or "")[:2000],
        "source": source, "type": ev_type,
        "subject": subject, "link": link, "agent_id": agent_id, "mode": mode,
        "group_id": group_id, "context": context or {}, "status": "pending",
        "created_at": _now(),
    }
    # 幂等：同 ask_id 已存在则不重复追加
    existing = await get_pending(session, ask_id)
    if existing is not None:
        return existing
    await audit_repo.insert_audit(session, {
        "event_id": event_id, "action": _PENDING,
        "target_type": "event_ask", "target_id": ask_id,
        "occurred_at": data["created_at"],
        "before_json": "{}", "after_json": json.dumps(data, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id or event_id,
    })
    return data


async def get_pending(session: AsyncSession, ask_id: str) -> dict[str, Any] | None:
    """读取 ask_pending 行；若已有 answered 行则返回 None（视作已完结）。"""
    stmt = (
        select(AuditLog)
        .where(AuditLog.target_type == "event_ask", AuditLog.target_id == ask_id,
               AuditLog.action.in_((_PENDING, _ANSWERED)))
        .order_by(AuditLog.id.desc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    for row in rows:  # 最新一行若是 answered，表示已回答
        data = json.loads(row.after_json or "{}")
        if row.action == _ANSWERED:
            return None
        if row.action == _PENDING:
            return data
    return None


async def latest_row(session: AsyncSession, ask_id: str) -> dict[str, Any] | None:
    """读取 ask_id 最新一行（pending 或 answered），用于区分「已回答」与「不存在」。"""
    stmt = (
        select(AuditLog)
        .where(AuditLog.target_type == "event_ask", AuditLog.target_id == ask_id,
               AuditLog.action.in_((_PENDING, _ANSWERED)))
        .order_by(AuditLog.id.desc())
        .limit(1)
    )
    row = (await session.execute(stmt)).scalars().first()
    if row is None:
        return None
    return {"action": row.action, **json.loads(row.after_json or "{}")}


async def is_answered(session: AsyncSession, ask_id: str) -> bool:
    """ask_id 是否已回答（存在 answered 行）。"""
    row = await latest_row(session, ask_id)
    return bool(row and row.get("action") == _ANSWERED)


async def latest_pending(session: AsyncSession) -> dict[str, Any] | None:
    """取最近一条未回答的 ask（无 token 时的兜底匹配；只取一条避免串任务）。"""
    stmt = (
        select(AuditLog)
        .where(AuditLog.target_type == "event_ask", AuditLog.action == _PENDING)
        .order_by(AuditLog.id.desc())
    )
    for row in (await session.execute(stmt)).scalars().all():
        data = await get_pending(session, str(row.target_id or ""))
        if data is not None:
            return data
    return None


async def mark_answered(
    session: AsyncSession, *, ask_id: str, answer: str,
    actor_ref: str = "", request_id: str = "",
) -> bool:
    """追加 answered 行（幂等）；返回 True 表示本次新增，False 表示已回答过。"""
    if await get_pending(session, ask_id) is None:
        return False
    await audit_repo.insert_audit(session, {
        "event_id": None, "action": _ANSWERED,
        "target_type": "event_ask", "target_id": ask_id,
        "occurred_at": _now(),
        "before_json": "{}",
        "after_json": json.dumps({
            "action": _ANSWERED, "ask_id": ask_id, "answer": str(answer or "")[:4000],
            "answered_at": _now(), "status": "answered",
        }, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id,
    })
    return True
