"""8 步执行脚本 · prd.md 2.5 · 9.3.4 B 组。

alt_log_text 是 FR-13 / BR-13 白名单例外：仅在 gate_done=0 或任务 escalated
的分支条件读取，日志原文逐字 =「P4 事件字典就绪；P5 未获授权，跳过发布」。
seed 数据不在此文件硬编码，由 B05 独立幂等脚本写入。
"""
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


class ExecStep(Base):
    __tablename__ = "exec_step"
    __table_args__ = (
        UniqueConstraint("mission_id", "step_no", name="uq_exec_step_mission_step"),
        CheckConstraint("step_no BETWEEN 1 AND 8", name="ck_exec_step_step_no"),
        CheckConstraint(
            "kind IN ('info','ok','warn','gate')", name="ck_exec_step_kind"
        ),
        CheckConstraint(
            "alt_kind IS NULL OR alt_kind IN ('info','ok','warn','gate')",
            name="ck_exec_step_alt_kind",
        ),
        CheckConstraint("version >= 1", name="ck_exec_step_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    log_text: Mapped[str] = mapped_column(Text, nullable=False)
    gate: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    upd_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    alt_kind: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    alt_log_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
