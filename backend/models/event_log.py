"""事件流 · FR-09 / prd.md 2.2 事件级别 · 9.3.4 C 组。

业务约束为追加型（append-only）：运行时只 INSERT，不暴露改删入口。
"""
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class EventLog(Base):
    __tablename__ = "event_log"
    __table_args__ = (
        UniqueConstraint("mission_id", "seq", name="uq_event_log_mission_seq"),
        CheckConstraint(
            "kind IN ('info','ok','warn','gate')", name="ck_event_log_kind"
        ),
        Index("ix_event_log_mission_seq", "mission_id", "seq"),
        CheckConstraint("version >= 1", name="ck_event_log_version"),
        CheckConstraint(
            "tm GLOB '[0-9][0-9]:[0-9][0-9]' AND tm <= '23:59'",
            name="ck_event_log_tm_format",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    tm: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    tx: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
