"""圆桌议事 4 条真实发言 · prd.md 2.3 · A-PLAN.md 9.3.4 A 组。"""
from sqlalchemy import CheckConstraint, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class DiscussionItem(Base):
    __tablename__ = "discussion_item"
    __table_args__ = (
        UniqueConstraint("mission_id", "sort_order", name="uq_discussion_item_mission_sort"),
        CheckConstraint("version >= 1", name="ck_discussion_item_version"),
        CheckConstraint(
            "tm GLOB '[0-9][0-9]:[0-9][0-9]' AND tm <= '23:59'",
            name="ck_discussion_item_tm_format",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), nullable=False
    )
    tm: Mapped[str] = mapped_column(Text, nullable=False)
    role_code: Mapped[str] = mapped_column(Text, nullable=False)
    stance: Mapped[str] = mapped_column(Text, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
