"""聊天 ↔ 工作流桥接：工具启动 / worker 推进 / 终态回推聊天卡片。

零新增表：卡片是 audit_log 的 group_chat_turn 行，after_json.workflow_card
携带 workflow_id/run_id/status/node_id，前端据此渲染可审批卡片；历史读回
API 原样透传该字段。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime.workflow_engine import engine
from app.repositories import audit_repo
from app.schemas.workflow import WorkflowRunState
from models.audit_log import AuditLog

TERMINAL_STATUSES = ("succeeded", "failed", "cancelled", "rejected")

# 只有「聊天窗口触发」的 run 才回推聊天卡片。管理页/API 直接启动的 run 不带此标记。
CHAT_SOURCE_KEY = "workflow_chat_source"
CHAT_SOURCE_VALUE = "chat"


def is_chat_source(inputs: dict | None) -> bool:
    """判断 run 是否来自聊天窗口（含 CLI 走 launch 的显式 chat 投递）。"""
    return str((inputs or {}).get(CHAT_SOURCE_KEY) or "") == CHAT_SOURCE_VALUE
_STATUS_TEXT = {
    "running": "工作流执行中",
    "waiting": "等待人工审批",
    "succeeded": "工作流已完成",
    "failed": "工作流执行失败",
    "cancelled": "工作流已取消",
    "rejected": "工作流已驳回",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _dicts(items) -> list[dict]:
    return [
        x.model_dump() if hasattr(x, "model_dump") else dict(x)
        for x in (items or [])
    ]


async def get_run_state(session: AsyncSession, run_id: str) -> WorkflowRunState | None:
    """读取 run 的最新状态快照（audit_log append-only，取最后一条）。"""
    row = (await session.execute(
        select(AuditLog)
        .where(AuditLog.action == "workflow_run_state")
        .where(AuditLog.target_type == "workflow_run")
        .where(AuditLog.target_id == run_id)
        .order_by(AuditLog.id.desc())
        .limit(1)
    )).scalars().first()
    if row is None:
        return None
    data = audit_repo.chat_message_payload(row)
    try:
        return WorkflowRunState.model_validate(data.get("state") or {})
    except (ValueError, TypeError):
        return None


def build_card(state: WorkflowRunState, *, title: str = "") -> dict:
    """从 run 状态构造聊天卡片载荷。"""
    nodes = _dicts(state.node_states)
    waiting = next((n for n in nodes if n.get("status") == "waiting"), None)
    node_id = str(waiting.get("node_id") or "") if waiting else ""
    events = _dicts(state.events)
    last_event = ""
    for ev in reversed(events):
        name = str(ev.get("event") or "")
        if name and name != "run_started":
            last_event = name
            break
    summary = _STATUS_TEXT.get(state.status, f"状态：{state.status}")
    if node_id:
        summary += f"（节点 {node_id}）"
    return {
        "workflow_id": state.workflow_id,
        "run_id": state.run_id,
        "status": state.status,
        "title": title or state.workflow_id,
        "node_id": node_id,
        "summary": summary,
        "last_event": last_event,
        "approved": list(state.approved or []),
        "rejected": list(state.rejected or []),
    }


async def post_card(
    session: AsyncSession, state: WorkflowRunState, *, group_id: str = "",
    chat_session_id: str = "", actor_ref: str = "", request_id: str = "",
    title: str = "", text: str = "",
) -> dict:
    """把一条工作流卡片写进聊天（复用 group_chat_turn 写入约定）。"""
    gid = str(group_id or state.session_id or "ungrouped")
    card = build_card(state, title=title)
    at = _now()
    after = {
        "at": at, "group_id": gid, "agent_id": "", "agent_name": "Mission",
        "session_id": str(chat_session_id or ""),
        "role": "assistant", "text": text or card["summary"],
        "workflow_card": card,
    }
    await audit_repo.insert_audit(session, {
        "event_id": state.event_id or None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": at,
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()
    return card


async def launch(
    session: AsyncSession, *, workflow_id: str, request: str, symbol: str = "",
    group_id: str = "", chat_session_id: str = "", actor_ref: str = "",
    request_id: str = "", mode: str = "live",
) -> dict:
    """从聊天启动工作流：登记 run + outbox，写启动卡片，唤醒 worker。"""
    from app.api.v1.workflow import _resolve_definition
    from app.services import event_worker, outbox_service

    definition = await _resolve_definition(session, workflow_id, prefer_builtin=True)
    run_id = uuid.uuid4().hex[:16]
    payload_data = {
        "request": str(request or ""),
        "chat_session_id": str(chat_session_id or ""),
        CHAT_SOURCE_KEY: CHAT_SOURCE_VALUE,
    }
    if str(symbol or "").strip():
        payload_data["symbol"] = str(symbol).strip()
    state = await engine.start(
        session, definition, workflow_id, inputs=payload_data,
        actor_ref=actor_ref, request_id=request_id, run_id=run_id,
        session_id=group_id, mode=mode,
    )
    await outbox_service.enqueue(
        session, topic="workflow_advance", task_id=f"run-{run_id}", run_id=run_id,
        payload_data={
            "workflow_id": workflow_id, "run_id": run_id, "mode": mode,
            "input": payload_data, "group_id": group_id,
            "chat_session_id": str(chat_session_id or ""),
        },
        idempotency_key=f"run:{run_id}",
        actor_ref=actor_ref, request_id=request_id,
    )
    await post_card(
        session, state, group_id=group_id, chat_session_id=chat_session_id,
        actor_ref=actor_ref, request_id=request_id, title=definition.name,
        text=f"已启动工作流「{definition.name}」，正在执行…",
    )
    event_worker.notify()
    return {
        "run_id": run_id, "workflow_id": workflow_id,
        "status": state.status, "title": definition.name,
    }


async def advance(
    session: AsyncSession, task: dict, *, actor_ref: str = "", request_id: str = "",
) -> dict:
    """消费 workflow_advance：推进一步并把最新状态回推聊天。"""
    from app.api.v1.workflow import _resolve_definition

    payload = task.get("payload") if isinstance(task.get("payload"), dict) else {}
    run_id = str(payload.get("run_id") or "")
    workflow_id = str(payload.get("workflow_id") or "")
    group_id = str(payload.get("group_id") or "")
    chat_session_id = str(payload.get("chat_session_id") or "")
    if not run_id or not workflow_id:
        return {"skipped": "missing run_id/workflow_id"}
    state = await get_run_state(session, run_id)
    if state is None:
        return {"skipped": "run not found"}
    # 只给聊天窗口触发的 run 回推卡片；管理页/API 启动的 run 不写聊天消息。
    run_inputs = payload.get("input") if isinstance(payload.get("input"), dict) else {}
    chat_source = is_chat_source(run_inputs) or is_chat_source(state.inputs)
    if state.status in TERMINAL_STATUSES or state.status == "waiting":
        if chat_source:
            await post_card(session, state, group_id=group_id,
                            chat_session_id=chat_session_id,
                            actor_ref=actor_ref, request_id=request_id)
        return {"status": state.status, "advanced": False, "card_posted": bool(chat_source)}
    definition = await _resolve_definition(session, workflow_id, prefer_builtin=True)
    state = await engine.run(
        session, definition, state, workflow_id=workflow_id,
        inputs=run_inputs or {}, actor_ref=actor_ref, request_id=request_id,
    )
    if chat_source:
        await post_card(
            session, state, group_id=group_id, chat_session_id=chat_session_id,
            actor_ref=actor_ref, request_id=request_id, title=definition.name,
        )
    return {"status": state.status, "advanced": True, "card_posted": bool(chat_source)}
