"""聊天共享内核：两条聊天入口共用的纯逻辑。

- build_chat_prompt：按人设/访谈/普通聊天口径构造 prompt（不联网、不落库）；
- record_turns：把一轮 user/assistant 消息按 group_chat_turn 审计契约落盘；
- read_turns：从审计事实源按 group_id 读回消息。

主聊天（agent_chat_service）与事件追问（chat_service）都经此模块，
保证「prompt 口径 / 历史 action / 隔离方式」只有一份事实源。
零新增表：全部落在 audit_log。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import chat_agent


def now() -> str:
    """毫秒精度：同一秒内多条消息（user/agent/卡片）需要稳定排序。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def build_chat_prompt(
    *,
    mode: str,
    message: str,
    memory_text: str = "",
    model_name: str = "",
    persona: str = "",
    agent_name: str = "",
    transcript: list[dict] | None = None,
    grill: bool = False,
    grill_state_packet: str = "",
    adapter_bound: bool = False,
) -> str:
    """按统一口径构造 prompt；与具体入口（主聊天/事件追问）无关。

    - grill：加载访谈状态包 + grill-me 协议（逐轮追问、TOPIC_BRIEF 标记）；
    - persona：注入人设，群内 @ 口径；
    - 其余：普通自然问答，禁结构化输出。
    adapter_bound 时补一句工具执行许可（CLI 分支自身无工具提示词）。
    """
    window = list(transcript or [])
    if grill:
        prompt = chat_agent.build_prompt(
            grill_state_packet, window, message, memory_text
        )
    elif (persona or "").strip():
        prompt = chat_agent.build_agent_chat_prompt(
            message, persona, agent_name, window, memory_text
        )
    else:
        prompt = chat_agent.build_plain_chat_prompt(
            message, model_name, window, memory_text
        )
    if adapter_bound:
        prompt += (
            "\n\n【工具执行许可】用户明确要求读取图片、执行命令或联网检索时，"
            "请直接使用你可用的工具完成；不要以角色职责或缺乏上下文为由拒绝，"
            "也不要编造未经验证的结果；工具确实不可用时说明具体原因。"
        )
    return prompt


async def _insert_turn(
    session: AsyncSession,
    *,
    payload: dict,
    group_id: str,
    event_id: str | None,
    actor_ref: str,
    request_id: str,
    at: str,
) -> None:
    from app.repositories import audit_repo

    await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": group_id,
        "occurred_at": at,
        "before_json": "{}",
        "after_json": json.dumps(payload, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


def _turn_base(*, at: str, group_id: str, event_id: str | None, agent_id: str,
               agent_name: str, session_id: str) -> dict:
    base = {
        "at": at, "group_id": group_id, "agent_id": agent_id,
        "agent_name": agent_name, "session_id": str(session_id or ""),
    }
    if event_id:
        base["event_id"] = str(event_id)
    return base


async def record_user_turn(
    session: AsyncSession,
    *,
    group_id: str,
    event_id: str | None,
    actor_ref: str,
    request_id: str,
    user_text: str,
    agent_id: str = "",
    agent_name: str = "",
    session_id: str = "",
    user_extra: dict | None = None,
    at: str = "",
) -> str:
    """请求到达即落用户消息，避免长 LLM 在途/中断时切页重载把提问冲掉。"""
    at = at or now()
    payload = _turn_base(at=at, group_id=group_id, event_id=event_id,
                         agent_id=agent_id, agent_name=agent_name, session_id=session_id)
    payload["role"] = "user"
    payload["text"] = user_text
    if user_extra:
        payload.update(user_extra)
    await _insert_turn(
        session, payload=payload, group_id=group_id, event_id=event_id,
        actor_ref=actor_ref, request_id=request_id, at=at,
    )
    await session.commit()
    return at


async def record_assistant_turn(
    session: AsyncSession,
    *,
    group_id: str,
    event_id: str | None,
    actor_ref: str,
    request_id: str,
    reply_text: str,
    agent_id: str = "",
    agent_name: str = "",
    session_id: str = "",
    at: str = "",
) -> str:
    """回复生成后落 assistant 行，与用户行共用同一时间戳与 event_id。"""
    at = at or now()
    payload = _turn_base(at=at, group_id=group_id, event_id=event_id,
                         agent_id=agent_id, agent_name=agent_name, session_id=session_id)
    payload["role"] = "assistant"
    payload["text"] = reply_text
    await _insert_turn(
        session, payload=payload, group_id=group_id, event_id=event_id,
        actor_ref=actor_ref, request_id=request_id, at=at,
    )
    await session.commit()
    return at


async def record_turns(
    session: AsyncSession,
    *,
    group_id: str,
    event_id: str | None,
    actor_ref: str,
    request_id: str,
    user_text: str,
    reply_text: str,
    agent_id: str = "",
    agent_name: str = "",
    session_id: str = "",
    user_extra: dict | None = None,
) -> str:
    """写入一轮 user + assistant 审计行，返回 occurred_at。

    统一 action=group_chat_turn / target_type=group_chat / target_id=group_id，
    两条消息共用同一时间戳与 event_id（事件追问时带事件号，主聊天为 None）。
    """
    at = now()
    await record_user_turn(
        session, group_id=group_id, event_id=event_id, actor_ref=actor_ref,
        request_id=request_id, user_text=user_text, agent_id=agent_id,
        agent_name=agent_name, session_id=session_id, user_extra=user_extra, at=at,
    )
    await record_assistant_turn(
        session, group_id=group_id, event_id=event_id, actor_ref=actor_ref,
        request_id=request_id, reply_text=reply_text, agent_id=agent_id,
        agent_name=agent_name, session_id=session_id, at=at,
    )
    return at


def parse_brief(text: str):
    """brief 解析统一走 chat_agent（含 readiness 硬校验）。"""
    return chat_agent.parse_brief(text)
