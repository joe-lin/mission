"""统一 timeline 投影（§6.2 / §7.1 P2 ③ 单一事实源）。

消除 `run_timeline_service.build_timeline` 与 `audit_repo.list_trace_rows` 两套关联口径：
- 关联优先级：trace_id（载荷 / request_id / target_id）> request_id > event_id > target_id；
- action 白名单覆盖意图、链路汇总、技能、工具调用、审批、工作流状态/门控/制品、
  outbox、外发投递、401/403、管理员操作等全部环节；
- 主聊天工具调用（event_id=None）通过 trace_id / request_id / target_id 汇入回放。
"""
from __future__ import annotations

from sqlalchemy import Text, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog

TIMELINE_ACTIONS: frozenset[str] = frozenset({
    "intent_trace", "chat_chain_summary", "skill_invocation", "case_label",
    "agent_tool_call", "agent_process", "agent_diff",
    "tool_approval_request", "tool_approval_decision", "tool_approval_use",
    "tool_approval_revoke", "agent_approval_claim",
    "workflow_gate_decision", "workflow_run_state", "workflow_artifact",
    "workflow_definition", "workflow_deleted",
    "outbox_task_state", "outbound_delivery",
    "group_chat_turn", "chat_turn", "event_ask_notified",
    "auth_denied", "admin_action", "revoke_always", "allowlist_config",
    "privacy_delete", "status",
})

SECURITY_ACTIONS: frozenset[str] = frozenset({
    "auth_denied", "admin_action", "tool_approval_decision",
    "tool_approval_revoke", "revoke_always", "outbound_delivery",
    "privacy_delete",
})


def _like_trace(key: str):
    """匹配 after_json 中 chain_trace 写入的 trace_id（兼容紧凑/带空格 JSON）。

    cast(..., Text) 绕开 JSONText 对 LIKE 模式串的 JSON 合法性校验。
    """
    raw = cast(AuditLog.after_json, Text)
    return or_(
        raw.like(f'%"trace_id": "{key}"%'),
        raw.like(f'%"trace_id":"{key}"%'),
    )


def _action_stmt():
    return select(AuditLog).where(AuditLog.action.in_(sorted(TIMELINE_ACTIONS)))


async def list_timeline_rows(
    session: AsyncSession, *, run_key: str = "", trace_id: str = "",
    event_id: str = "", request_id: str = "", limit: int = 500,
) -> list[AuditLog]:
    """按 trace_id 优先、其次 request_id / event_id / target_id 取审计行。"""
    keys = [str(k).strip() for k in (run_key, trace_id, event_id, request_id) if str(k or "").strip()]
    if not keys:
        return []
    clean_trace = str(trace_id or run_key or "").strip()

    rows: dict[int, AuditLog] = {}
    # ① trace_id 优先：request_id / target_id / 载荷 trace_id 命中
    if clean_trace:
        stmt = _action_stmt().where(or_(
            AuditLog.request_id == clean_trace,
            AuditLog.target_id == clean_trace,
            _like_trace(clean_trace),
        )).order_by(AuditLog.id).limit(limit)
        for row in (await session.execute(stmt)).scalars().all():
            rows[int(row.id)] = row

    # ② 其余关联键（event_id / request_id / target_id）
    if len(rows) < limit:
        conds = []
        for key in keys:
            conds.extend((
                AuditLog.event_id == key,
                AuditLog.target_id == key,
                AuditLog.request_id == key,
            ))
        stmt = _action_stmt().where(or_(*conds)).order_by(AuditLog.id).limit(limit)
        for row in (await session.execute(stmt)).scalars().all():
            rows[int(row.id)] = row

    return [rows[i] for i in sorted(rows)[:limit]]
