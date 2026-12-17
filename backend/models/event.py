"""事件主表（event-centric 唯一主体）。

全局 event_id 是业务主键；不再有 mission_id 与议题作用域。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class Event(Base):
    __tablename__ = "event"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_event_event_id"),
        Index("ix_event_status_available", "status", "available_at"),
        Index("ix_event_source_type", "source", "type"),
        CheckConstraint(
            "status IN ('pending','processing','waiting','done','failed','dropped')",
            name="ck_event_status",
        ),
        CheckConstraint("version >= 1", name="ck_event_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tx: Mapped[str] = mapped_column(Text, nullable=False, default="")
    payload_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    agent_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    available_at: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Autoloop 内核：同事件合并键、Agent 互唤跳数、父事件（熔断/溯源）。
    dedupe_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    graph_hops: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    parent_event_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 审批门禁：waiting 表示挂起等人工拍板（挂起零消耗）。
    blocked_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
