"""聊天 schema（event-centric）。"""
from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Any


class ChatFile(BaseModel):
    name: str = ""
    mime: str = ""
    content: str = ""


class TopicBrief(BaseModel):
    readiness: bool = False
    topic: str = ""
    goals: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: str = "user"
    text: str = ""
    at: str = ""
    agent_id: str = ""


class ChatTurnIn(BaseModel):
    text: str = ""
    event_id: str = ""          # 关联事件（替代 mission_id）
    session_id: str = ""
    agent_id: str = ""
    mode: str = "live"
    window: list[dict] = Field(default_factory=list)
    image: str | None = None
    file: ChatFile | None = None
    skill: str = ""
    group_id: str = ""
    actor_ref: str = ""
    request_id: str = ""


class ChatTurnOut(BaseModel):
    reply: str = ""
    agent_id: str = ""
    agent_name: str = ""
    token_usage: dict = Field(default_factory=dict)
    brief: TopicBrief | None = None
    event_id: str = ""


class ChatStateOut(BaseModel):
    event_id: str = ""
    messages: list[ChatMessage] = Field(default_factory=list)
    status: str = ""
    brief: TopicBrief | None = None


class IntakeConfirmIn(BaseModel):
    event_id: str = ""
    reason: str = ""


class DeliberationConfirmIn(BaseModel):
    event_id: str = ""
    reason: str = ""
