"""单议题主表 · prd.md 2.1 / arch.md 5.1 · A-PLAN.md 9.3.4 A 组。"""
from typing import Optional

from sqlalchemy import CheckConstraint, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class Mission(Base):
    __tablename__ = "mission"
    __table_args__ = (
        CheckConstraint("stage BETWEEN 1 AND 5", name="ck_mission_stage_range"),
        CheckConstraint("max_stage BETWEEN 1 AND 5", name="ck_mission_max_stage_range"),
        CheckConstraint("stage <= max_stage", name="ck_mission_stage_le_max"),
        CheckConstraint("exec_step BETWEEN 0 AND 8", name="ck_mission_exec_step_range"),
        CheckConstraint(
            "gate_open IN (0,1) AND gate_done IN (0,1) AND gate_manual IN (0,1) "
            "AND verified IN (0,1) AND auto IN (0,1) AND auto_running IN (0,1) "
            "AND auto_paused_by_gate IN (0,1)",
            name="ck_mission_bool_flags",
        ),
        CheckConstraint("version >= 1", name="ck_mission_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    budget: Mapped[str] = mapped_column(Text, nullable=False)
    deadline: Mapped[str] = mapped_column(Text, nullable=False)
    forbid: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    roles_json: Mapped[str] = mapped_column(JSONText, nullable=False)
    stage: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_stage: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    clock: Mapped[int] = mapped_column(Integer, nullable=False, default=542)
    exec_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    gate_open: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gate_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gate_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verified: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_running: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_paused_by_gate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
