"""事件处理环节打点（append-only，action 枚举由 registry_item 字典配置）。

每条记录描述事件生命周期中的一个环节；action / actor_type 不做数据库
CheckConstraint，新增环节只需在 registry_item 插 kind='event_action' 的行。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class EventActionLog(Base):
    __tablename__ = "event_action_log"
    __table_args__ = (
        UniqueConstraint("event_id", "seq", name="uq_event_action_log_event_seq"),
        Index("ix_event_action_log_event_occurred", "event_id", "occurred_at"),
        Index("ix_event_action_log_event_action", "event_id", "action"),
        Index("ix_event_action_log_action_status", "action", "status"),
        Index("ix_event_action_log_owner_event", "owner_ref", "event_id"),
        CheckConstraint(
            "status IN ('started','succeeded','failed','waiting','skipped')",
            name="ck_event_action_log_status",
        ),
        CheckConstraint("version >= 1", name="ck_event_action_log_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    actor_type: Mapped[str] = mapped_column(Text, nullable=False, default="system", server_default="system")
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 事件归属（§9 test_worker_claim_ownership）：与 actor_ref=sys:worker 分开保留
    owner_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="started", server_default="started")
    detail_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[str] = mapped_column(Text, nullable=False)
