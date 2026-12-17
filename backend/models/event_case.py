"""事件案例标记（goodcase/badcase）。

对已处理事件的处理过程做人工标记，供案例库展示与后续优化 worker 调度规则。
一个事件至多一条案例记录（可反复更新标记/备注）。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class EventCase(Base):
    __tablename__ = "event_case"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_event_case_event_id"),
        Index("ix_event_case_label", "label"),
        CheckConstraint("label IN ('goodcase','badcase')", name="ck_event_case_label"),
        CheckConstraint("version >= 1", name="ck_event_case_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_id: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    operator: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 标记时快照：规则版本 / agent / 目录，供规则优化聚合。
    rule_versions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    agent_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cwd: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
