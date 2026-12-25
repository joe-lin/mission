"""可变运行状态心跳（从 audit_log 剥离，避免污染不可变业务审计）。

心跳是「当前状态」而非「历史事件」，高频覆盖写独立表；
audit_log 保持 append-only + 哈希链语义，不再承载 status 心跳。
"""
from __future__ import annotations

from sqlalchemy import Float, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class ServiceHeartbeat(Base):
    __tablename__ = "service_heartbeat"
    __table_args__ = (
        UniqueConstraint("target_id", name="uq_service_heartbeat_target"),
        Index("ix_service_heartbeat_published_at", "published_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False, default="status")
    payload_json: Mapped[str] = mapped_column(JSONText, nullable=False, default="{}")
    actor_ref: Mapped[str] = mapped_column(Text, nullable=False, default="")
    published_at: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    occurred_at: Mapped[str] = mapped_column(Text, nullable=False, default="")
