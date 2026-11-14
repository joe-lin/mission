"""P1-P5 契约种子与用户新增项 · prd.md 2.4 / FR-04 · 9.3.4 B 组。

枚举逐字取自 prd.md 2.2 与 PLAN_SEED：
type 5 值 / level 3 值 / agent 5 值 / fail_strategy「重试」「转人工」。
字段名映射：is_on ≡ 前端 on；is_parallel ≡ parallel；fail_strategy ≡ fail。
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
from .types import JSONText


class PlanItem(Base):
    __tablename__ = "plan_item"
    __table_args__ = (
        UniqueConstraint("mission_id", "code", name="uq_plan_item_mission_code"),
        UniqueConstraint("mission_id", "seq", name="uq_plan_item_mission_seq"),
        CheckConstraint(
            "type IN ('research','compliance','build','content','analytics')",
            name="ck_plan_item_type",
        ),
        CheckConstraint(
            "level IN ('read','sandbox','external')", name="ck_plan_item_level"
        ),
        CheckConstraint(
            "agent IN ('research','eng','legal','content','data')",
            name="ck_plan_item_agent",
        ),
        CheckConstraint(
            "fail_strategy IN ('重试','转人工')", name="ck_plan_item_fail_strategy"
        ),
        CheckConstraint(
            "is_parallel IN (0,1) AND is_on IN (0,1)",
            name="ck_plan_item_bool_flags",
        ),
        Index("ix_plan_item_mission_seq", "mission_id", "seq"),
        CheckConstraint("version >= 1", name="ck_plan_item_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    deps_json: Mapped[str] = mapped_column(JSONText, nullable=False)
    dod: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    agent: Mapped[str] = mapped_column(Text, nullable=False)
    fail_strategy: Mapped[str] = mapped_column(Text, nullable=False)
    is_parallel: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_on: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
