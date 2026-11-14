"""Gate 2 决策记录 · FR-06 / ADR-012 · 9.3.4 C 组。

撤销是新增一行 decision='revoked'，不是改删历史行。
actor_ref 仅为占位：用户体系属 Out of Scope 3，鉴权方案待拍板项 ③。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class GateApproval(Base):
    __tablename__ = "gate_approval"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('approved','rejected','cancelled','reopened','revoked')",
            name="ck_gate_approval_decision",
        ),
        Index("ix_gate_approval_mission_decided", "mission_id", "decided_at"),
        CheckConstraint("version >= 1", name="ck_gate_approval_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    plan_item_code: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    impact_scope: Mapped[str] = mapped_column(Text, nullable=False)
    dod_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    dep_state: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[str] = mapped_column(Text, nullable=False)
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    revoked_at: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
