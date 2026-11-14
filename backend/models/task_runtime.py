"""任务运行时状态 · arch.md 5.1 / FR-05 · 9.3.4 B 组。"""
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class TaskRuntime(Base):
    __tablename__ = "task_runtime"
    __table_args__ = (
        UniqueConstraint("mission_id", "plan_item_id", name="uq_task_runtime_mission_plan"),
        CheckConstraint(
            "status IN ('queued','assigned','running','review','blocked','done','escalated')",
            name="ck_task_runtime_status",
        ),
        CheckConstraint("progress BETWEEN 0 AND 100", name="ck_task_runtime_progress"),
        CheckConstraint("version >= 1", name="ck_task_runtime_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    plan_item_id: Mapped[int] = mapped_column(
        ForeignKey("plan_item.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    out_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
