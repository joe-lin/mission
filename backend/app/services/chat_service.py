"""事件追问服务（event-centric）：薄入口，实际编排复用主聊天链路。

- 路由入口保留 /events/{event_id}/chat，语义仍是「针对某个事件的追问」；
- prompt/工具/技能/历史审计统一走 agent_chat_service，避免两套口径；
- 追问消息按 group_id=f"event:{event_id}" 分桶（group_chat_turn），
  并在审计行保留 event_id，供事件时间线回看；
- 每轮额外写一条 event_action("chat")，这是事件维度独有的步骤记录。
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.repositories import event_action_repo, event_repo
from app.schemas.agent_catalog import AgentChatIn
from app.schemas.chat import (
    ChatMessage, ChatStateOut, ChatTurnIn, ChatTurnOut, TopicBrief,
)

EVENT_GROUP_PREFIX = "event:"


def event_group_id(event_id: str) -> str:
    """事件追问的历史分桶键：与主聊天的 ungrouped / 群聊隔离。"""
    return f"{EVENT_GROUP_PREFIX}{event_id}"


async def get_chat(session: AsyncSession, event_id: str) -> ChatStateOut:
    event = await event_repo.get_event(session, event_id)
    if event is None:
        raise NotFoundError(f"event {event_id} 不存在")
    # 历史口径统一：读 group_chat_turn，按 event 分桶；不再读旧 chat_turn。
    from app.services import agent_chat_service
    history = await agent_chat_service.get_history(
        session, event_group_id(event_id), limit=500,
    )
    messages = [
        ChatMessage(
            role=m.role, text=m.text, at=m.at, agent_id=m.agent_id,
        )
        for m in history.messages
        if m.text
    ]
    return ChatStateOut(event_id=event_id, messages=messages, status=event.status)


async def chat(session: AsyncSession, event_id: str, body: ChatTurnIn) -> ChatTurnOut:
    event = await event_repo.get_event(session, event_id)
    if event is None:
        raise NotFoundError(f"event {event_id} 不存在")

    # ChatTurnIn → AgentChatIn 适配：事件追问复用主链路的全部能力
    # （技能注入、工具门禁、附件、工作流派发、brief 解析），仅差异在 group_id 分桶。
    agent_body = AgentChatIn(
        message=body.text,
        agent_id=body.agent_id,
        window=list(body.window or []),
        mode=body.mode,
        group_id=event_group_id(event_id),
        session_id=body.session_id,
        skill=body.skill,
        image=body.image,
        file=body.file,
        actor_ref=body.actor_ref,
        request_id=body.request_id,
    )
    from app.services import agent_chat_service
    out = await agent_chat_service.chat(
        session, agent_body,
        actor_ref=body.actor_ref, request_id=body.request_id,
        allow_brief=True,  # 保留事件追问的 TOPIC_BRIEF 契约
    )

    # 事件维度步骤记录（主链路不写 event_action，这里补上）。
    await event_action_repo.record(
        session, event_id=event_id, action="chat", status="succeeded",
        actor_type="agent", actor_ref=body.agent_id or "",
        detail={"agent_id": body.agent_id, "reply": out.reply[:1000]},
        request_id=body.request_id,
    )
    await session.commit()

    brief = None
    raw_brief = (out.token_usage or {}).get("topic_brief")
    if isinstance(raw_brief, dict):
        try:
            brief = TopicBrief.model_validate(raw_brief)
        except Exception:  # noqa: BLE001 - 非法 brief 不阻断追问
            brief = None
    return ChatTurnOut(
        reply=out.reply, agent_id=body.agent_id,
        agent_name=out.agent_name,
        token_usage=out.token_usage if isinstance(out.token_usage, dict) else {},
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
