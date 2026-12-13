"""运行级统一时间线：把 event_action_log / audit_log 聚合成一条可回放的 run timeline。

数据源（全部 append-only，零新增表）：
- event_action_log：事件派发/执行/审批/终态步骤（event_id 分区）
- audit_log(action=agent_tool_call)：工具调用（event_id 或 target_id 关联）
- audit_log(action=workflow_run_state / chat_turn)：工作流状态与对话轮次

按 run_key（event_id / workflow run_id / session_id）过滤，输出统一结构供前端回放。
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from models.event_action_log import EventActionLog


def _loads(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


async def build_timeline(
    session: AsyncSession, *, run_key: str, limit: int = 500,
) -> dict[str, Any]:
    """聚合一次 run 的全部步骤，按时间排序返回。"""
    steps: list[dict[str, Any]] = []

    # ① event_action_log：事件步骤
    action_rows = (await session.execute(
        select(EventActionLog).where(EventActionLog.event_id == run_key)
        .order_by(EventActionLog.seq).limit(limit)
    )).scalars().all()
    for row in action_rows:
        steps.append({
            "seq": row.seq, "at": row.occurred_at, "source": "event",
            "kind": row.action, "status": row.status,
            "actor": f"{row.actor_type}:{row.actor_ref}" if row.actor_ref else row.actor_type,
            "detail": _loads(row.detail_json),
            "request_id": row.request_id or "",
        })

    # ② audit_log：工具调用 / 工作流状态 / 对话轮次（按 event_id 或 target_id）
    audit_rows = (await session.execute(
        select(AuditLog).where(
            (AuditLog.event_id == run_key) | (AuditLog.target_id == run_key)
        ).where(
            AuditLog.action.in_((
                "agent_tool_call", "workflow_run_state", "chat_turn",
                "group_chat_turn", "agent_diff",
            ))
        ).order_by(AuditLog.id).limit(limit)
    )).scalars().all()
    for idx, row in enumerate(audit_rows, start=len(steps) + 1):
        payload = _loads(row.after_json)
        steps.append({
            "seq": idx, "at": row.occurred_at, "source": "audit",
            "kind": row.action, "status": str(payload.get("status") or ""),
            "actor": row.actor_ref or "", "detail": payload,
            "request_id": row.request_id or "",
        })

    steps.sort(key=lambda s: (str(s.get("at") or ""), int(s.get("seq") or 0)))
    return {
        "run_key": run_key,
        "total": len(steps),
        "steps": steps[:limit],
    }
