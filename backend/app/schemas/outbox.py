"""Outbox topic payload 契约。

dispatch() 在把任务交给 handler 前按 topic 校验 payload；
校验失败视为永久错误，由调用方 dead-letter（不重试、不污染主链路）。
字段以 Optional 为主，兼容既有任务与灰度数据；只做类型/结构约束，不引入新表。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class WorkflowAdvancePayload(BaseModel):
    run_id: str = ""
    workflow_id: str = ""
    input: dict[str, Any] = Field(default_factory=dict)


class NotifyDeliveryPayload(BaseModel):
    text: str = ""
    run_id: str = ""
    workflow_id: str = ""
    status: str = ""
    event_id: str = ""
    session_id: str = ""
    title: str = ""
    channel: str = ""


class EventInboxPayload(BaseModel):
    event_id: str = ""
    session_id: str = ""
    answer: str = ""


class MemoryDreamingPayload(BaseModel):
    """记忆整理任务参数；缺省时退化为原来的全量确定性整理，行为逐字不变。

    since_id=0 表示从水位读起；force=True 忽略水位重扫；mode 仅 live 允许 LLM 抽取。
    """
    since_id: int = 0
    force: bool = False
    mode: str = "dry_run"
    limit: int = 200


class TimerFiredPayload(BaseModel):
    timer_id: str = ""
    due_at: str = ""
    prompt: str = ""
    run_id: str = ""
    workflow_id: str = ""


class EventDispatchPayload(BaseModel):
    """事件→Agent 分派（规则驱动）；context 是资料数据，不进 prompt 指令位。"""
    event_id: str = ""
    source: str = ""
    type: str = ""
    subject: str = ""
    link: str = ""
    agent_id: str = ""
    mode: str = "live"
    group_id: str = ""
    context: dict[str, Any] = Field(default_factory=dict)
    rule: dict[str, Any] = Field(default_factory=dict)  # 命中的分流规则快照


TOPIC_PAYLOADS: dict[str, type[BaseModel]] = {
    "workflow_advance": WorkflowAdvancePayload,
    "notify_delivery": NotifyDeliveryPayload,
    "event_inbox": EventInboxPayload,
    "memory_dreaming": MemoryDreamingPayload,
    "timer_fired": TimerFiredPayload,
    "event_dispatch": EventDispatchPayload,
}
