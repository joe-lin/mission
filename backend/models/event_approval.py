"""事件人工审批决策（append-only，撤销通过新增 decision='revoked' 行）。"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class EventApproval(Base):
    __tablename__ = "event_approval"
    __table_args__ = (
        Index("ix_event_approval_event_decided", "event_id", "decided_at"),
        CheckConstraint(
            "decision IN ('pending','waiting','approved','rejected','cancelled','reopened','revoked')",
            name="ck_event_approval_ck_event_approval_decision",
        ),
        CheckConstraint("version >= 1", name="ck_event_approval_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    approver_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_at: Mapped[str] = mapped_column(Text, nullable=False)
