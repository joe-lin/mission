"""D1 只读议题模板 · A-PLAN.md 第 6 节 D1 · 9.3.4 A 组。

B06 只提供 GET 端点，本表不提供任何写入入口；模板文本不触发 Agent 执行。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class TopicTemplate(Base):
    __tablename__ = "topic_template"
    __table_args__ = (
        UniqueConstraint("code", name="uq_topic_template_code"),
        CheckConstraint("is_enabled IN (0,1)", name="ck_topic_template_is_enabled"),
        Index("ix_topic_template_enabled_code", "is_enabled", "code"),
        CheckConstraint("version >= 1", name="ck_topic_template_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    budget: Mapped[str] = mapped_column(Text, nullable=False)
    deadline: Mapped[str] = mapped_column(Text, nullable=False)
    forbid: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    roles_json: Mapped[str] = mapped_column(JSONText, nullable=False)
    is_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
