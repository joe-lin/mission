"""阶段 3 · 单机 durable outbox（零新增表，状态写 audit_log 快照）。

任务状态按 task_id 的**最新一条** `outbox_task_state` 审计行解释：
pending → leased → succeeded / dead；失败但未达上限时按指数退避回到 pending。
进程重启后没有内存态依赖，直接扫描最新状态即可恢复 pending/过期 leased。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from app.repositories import audit_repo
from app.repositories.chat_repo import payload

# 租约需覆盖单个 LLM 节点（如 AgentFlow 辩论）的耗时，否则长任务执行中
# 任务会被再次认领并并发推进；状态投影另有乐观并发校验兜底。
LEASE_S = 600
MAX_ATTEMPTS = 5
BACKOFF_BASE_S = 2


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return _now()


async def _latest_states(session: AsyncSession) -> dict[str, dict[str, Any]]:
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "outbox_task",
            AuditLog.action == "outbox_task_state",
        ).order_by(AuditLog.id)
    )).scalars().all()
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        state = payload(row)
        task_id = str(state.get("task_id") or row.target_id or "")
        if task_id:
            latest[task_id] = state
    return latest


async def _append_state(session: AsyncSession, state: dict[str, Any]) -> None:
    await audit_repo.insert_audit(session, {
        "event_id": state.get("event_id"),
        "action": "outbox_task_state",
        "target_type": "outbox_task",
        "target_id": state["task_id"],
        "occurred_at": _fmt(_now()),
        "before_json": json.dumps({"task_id": state["task_id"]}, ensure_ascii=False),
        "after_json": json.dumps(state, ensure_ascii=False),
        "actor_ref": state.get("actor_ref", ""),
        "request_id": state.get("request_id", ""),
    })
    await session.commit()


def backoff_seconds(attempt: int) -> int:
    """attempt 从 1 开始：2 / 4 / 8 / 16 / 32 秒。"""
    return BACKOFF_BASE_S ** max(1, attempt)


async def enqueue(
    session: AsyncSession, *, topic: str, task_id: str,
    run_id: str = "", node_id: str = "", payload_data: dict | None = None,
    idempotency_key: str = "", event_id: str = "",
    actor_ref: str = "", request_id: str = "",
) -> dict[str, Any]:
    latest = await _latest_states(session)
    if idempotency_key:
        for state in latest.values():
            if state.get("idempotency_key") == idempotency_key:
                return state
    state = {
        "task_id": task_id, "topic": topic, "run_id": run_id, "node_id": node_id,
        "payload": payload_data or {}, "idempotency_key": idempotency_key,
        "status": "pending", "attempt": 0, "available_at": _fmt(_now()),
        "lease_until": "", "worker_id": "", "last_error": "",
        "event_id": event_id, "actor_ref": actor_ref, "request_id": request_id,
        "created_at": _fmt(_now()), "updated_at": _fmt(_now()),
    }
    await _append_state(session, state)
    # 写即唤醒：后台 Worker 空闲时立即被叫醒（无 Worker 时无副作用）。
    try:
        from app.services.event_worker import notify
        notify()
    except ImportError:  # pragma: no cover - 模块缺失不应阻断 enqueue
        pass
    return state


async def claim(
    session: AsyncSession, *, worker_id: str, limit: int = 4, lease_s: int = LEASE_S,
) -> list[dict[str, Any]]:
    latest = await _latest_states(session)
    now = _now()
    claimed: list[dict[str, Any]] = []
    for state in sorted(latest.values(), key=lambda s: str(s.get("created_at", ""))):
        if len(claimed) >= limit:
            break
        status = state.get("status")
        due = _parse(str(state.get("available_at") or "")) <= now
        expired = status == "leased" and _parse(str(state.get("lease_until") or "")) <= now
        if status not in {"pending", "leased"}:
            continue
        if status == "pending" and not due:
            continue
        if status == "leased" and not expired:
            continue
        updated = dict(state)
        updated.update({
            "status": "leased", "attempt": int(state.get("attempt") or 0) + 1,
            "worker_id": worker_id, "lease_until": _fmt(now + timedelta(seconds=lease_s)),
            "updated_at": _fmt(now),
        })
        await _append_state(session, updated)
        claimed.append(updated)
    return claimed


async def complete(session: AsyncSession, task_id: str, result: dict | None = None) -> None:
    latest = await _latest_states(session)
    state = dict(latest.get(task_id) or {"task_id": task_id})
    state.update({
        "status": "succeeded", "result": result or {}, "last_error": "",
        "lease_until": "", "updated_at": _fmt(_now()),
    })
    await _append_state(session, state)


async def fail(session: AsyncSession, task_id: str, error: str, *, dead_letter: bool = False) -> dict[str, Any]:
    latest = await _latest_states(session)
    state = dict(latest.get(task_id) or {"task_id": task_id, "attempt": 0})
    attempt = int(state.get("attempt") or 0)
    if dead_letter or attempt >= MAX_ATTEMPTS:
        updated = dict(state)
        updated.update({
            "status": "dead", "last_error": error, "lease_until": "",
            "updated_at": _fmt(_now()), "dead_letter_at": _fmt(_now()),
        })
    else:
        updated = dict(state)
        updated.update({
            "status": "pending", "last_error": error, "lease_until": "",
            "attempt": attempt,
            "available_at": _fmt(_now() + timedelta(seconds=backoff_seconds(attempt))),
            "updated_at": _fmt(_now()),
        })
    await _append_state(session, updated)
    return updated


async def cancel(session: AsyncSession, task_id: str, reason: str = "user_cancel") -> None:
    latest = await _latest_states(session)
    state = dict(latest.get(task_id) or {"task_id": task_id})
    state.update({
        "status": "cancelled", "last_error": reason,
        "lease_until": "", "updated_at": _fmt(_now()),
    })
    await _append_state(session, state)


async def list_tasks(session: AsyncSession, status: str = "") -> list[dict[str, Any]]:
    states = await _latest_states(session)
    result = sorted(states.values(), key=lambda s: str(s.get("created_at", "")))
    return [s for s in result if not status or s.get("status") == status]
