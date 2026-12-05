"""聊天服务（event-centric）：消息存审计投影，按 event_id 关联。"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import chat_agent
from app.repositories import audit_repo, event_action_repo, event_repo
from app.schemas.chat import (
    ChatMessage, ChatStateOut, ChatTurnIn, ChatTurnOut, TopicBrief,
)
from app.core.errors import NotFoundError


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def get_chat(session: AsyncSession, event_id: str) -> ChatStateOut:
    event = await event_repo.get_event(session, event_id)
    if event is None:
        raise NotFoundError(f"event {event_id} 不存在")
    rows = await audit_repo.list_for_event(
        session, event_id, actions=("chat_turn",), limit=500,
    )
    messages = []
    for r in rows:
        try:
            d = json.loads(r.after_json or "{}")
        except (ValueError, TypeError):
            continue
        if isinstance(d, dict) and d.get("text"):
            messages.append(ChatMessage(
                role=str(d.get("role") or "user"),
                text=str(d.get("text") or ""),
                at=str(d.get("at") or r.occurred_at),
                agent_id=str(d.get("agent_id") or ""),
            ))
    return ChatStateOut(event_id=event_id, messages=messages, status=event.status)


async def chat(session: AsyncSession, event_id: str, body: ChatTurnIn) -> ChatTurnOut:
    event = await event_repo.get_event(session, event_id)
    if event is None:
        raise NotFoundError(f"event {event_id} 不存在")
    now = _now()
    await audit_repo.insert_audit(session, {
        "event_id": event_id, "action": "chat_turn",
        "target_type": "group_chat", "target_id": body.session_id or event_id,
        "occurred_at": now, "before_json": "{}",
        "after_json": json.dumps({
            "role": "user", "text": body.text, "at": now,
            "agent_id": body.agent_id, "session_id": body.session_id,
        }, ensure_ascii=False),
        "actor_ref": body.actor_ref, "request_id": body.request_id,
    })
    prompt = body.text
    reply, brief, usage = await chat_agent.run(
        prompt, mode=body.mode, allow_brief=True, session_id=body.session_id,
    )
    await audit_repo.insert_audit(session, {
        "event_id": event_id, "action": "chat_turn",
        "target_type": "group_chat", "target_id": body.session_id or event_id,
        "occurred_at": _now(), "before_json": "{}",
        "after_json": json.dumps({
            "role": "assistant", "text": reply, "at": _now(),
            "agent_id": body.agent_id,
        }, ensure_ascii=False),
        "actor_ref": body.agent_id, "request_id": body.request_id,
    })
    await event_action_repo.record(
        session, event_id=event_id, action="chat", status="succeeded",
        actor_type="agent", actor_ref=body.agent_id or "",
        detail={"agent_id": body.agent_id, "reply": reply[:1000]},
        request_id=body.request_id,
    )
    await session.commit()
    return ChatTurnOut(
        reply=reply, agent_id=body.agent_id,
        agent_name=str(usage.get("agent_name") or ""),
        token_usage=usage if isinstance(usage, dict) else {},
        brief=brief, event_id=event_id,
    )


async def confirm_intake(session: AsyncSession, event_id: str, reason: str = "") -> dict:
    event = await event_repo.get_event(session, event_id)
    if event is None:
        raise NotFoundError(f"event {event_id} 不存在")
    await event_action_repo.record(
        session, event_id=event_id, action="intake_confirmed",
        actor_type="human", status="succeeded", detail={"reason": reason},
    )
    await session.commit()
    return {"event_id": event_id, "reason": reason}
