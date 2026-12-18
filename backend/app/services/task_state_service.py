"""对话级任务状态（零新增表，事实源=audit_log 的 append-only 快照）。

同一范式见 outbox_service._append_state：按 target_id 取最新一条 task_state 行。
用于「那海外呢？」这类指代——把 active_task / known_slots 补回上下文，
而不是每轮重新判断意图。写入由调用方统一 session.commit()。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope as actor_scope
from app.repositories import audit_repo
from app.repositories.chat_repo import payload
from models.audit_log import AuditLog

ACTION = "task_state"
TARGET_TYPE = "task_state"


def chat_key(
    group_id: str = "", session_id: str = "", actor_ref: str | None = None,
) -> str:
    """会话级键：群优先，其次单聊 session；登录用户再叠加 actor_ref 前缀。"""
    base = str(group_id or session_id or "ungrouped")
    actor = actor_scope.resolve_actor_ref(actor_ref)
    return f"{actor}:{base}" if actor else base


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


async def load(session: AsyncSession, key: str) -> dict[str, Any]:
    """读取最新快照；无快照或解析失败返回空字典（不抛给主链路）。"""
    stmt = (select(AuditLog)
            .where(AuditLog.target_type == TARGET_TYPE,
                   AuditLog.action == ACTION,
                   AuditLog.target_id == str(key or "ungrouped"))
            .order_by(AuditLog.id.desc())
            .limit(1))
    row = (await session.execute(stmt)).scalars().first()
    if not row:
        return {}
    state = payload(row)
    return state if isinstance(state, dict) else {}


async def save(
    session: AsyncSession, key: str, *, active_task: str = "",
    current_topic: str = "", known_slots: dict | None = None,
    pending_slots: list[str] | None = None,
    grill: dict | None = None,
    actor_ref: str = "", request_id: str = "",
) -> dict[str, Any]:
    """追加一条全量快照（不 commit，由 chat() 在末尾统一提交）。"""
    state = {
        "active_task": str(active_task or ""),
        "current_topic": str(current_topic or ""),
        "known_slots": known_slots or {},
        "pending_slots": [str(s) for s in (pending_slots or [])],
        "updated_at": _now(),
    }
    if grill is not None:
        # grill 访谈状态：{topic, settled, asked, round_index, last_answers}
        state["grill"] = grill
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": ACTION,
        "target_type": TARGET_TYPE,
        "target_id": str(key or "ungrouped"),
        "occurred_at": state["updated_at"],
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(state, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    return state
