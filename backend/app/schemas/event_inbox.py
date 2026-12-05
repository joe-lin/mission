"""Event inbox 管理出入参（event-centric）。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

EVENT_STATUSES = ("pending", "processing", "done", "failed", "dropped")

EventStatusIn = Literal["pending", "done", "dropped", "failed"]


class EventStatusUpdateIn(BaseModel):
    status: EventStatusIn
    reason: str = Field(default="", max_length=500)


class EventInboxItem(BaseModel):
    key: str
    event_id: str = ""
    source: str = ""
    type: str = ""
    subject: str = ""
    link: str = ""
    tx: str = ""
    status: str
    resolved: bool = False
    overdue: bool = False
    processed: bool = False
    session_id: str = ""
    agent_id: str = ""
    attempts: int = 0
    created_at: str = ""
    updated_at: str = ""


class EventInboxListOut(BaseModel):
    items: list[EventInboxItem] = Field(default_factory=list)
    total: int = 0
    status: str = "all"
    page: int = 1
    page_size: int = 20
    pages: int = 1


class EventTimelineItem(BaseModel):
    seq: int
    action: str
    actor_type: str = "system"
    actor_ref: str = ""
    status: str = "started"
    detail: dict[str, Any] = Field(default_factory=dict)
    request_id: str = ""
    at: str = ""


class EventTimelineOut(BaseModel):
    event_key: str
    status: str = ""
    events: list[EventTimelineItem] = Field(default_factory=list)
