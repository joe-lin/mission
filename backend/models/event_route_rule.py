"""事件分流规则（落库，替代环境变量 EVENT_ROUTES）。"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class EventRouteRule(Base):
    __tablename__ = "event_route_rule"
    __table_args__ = (
        Index("ix_event_route_rule_lookup", "enabled", "source", "priority"),
        CheckConstraint("enabled IN (0,1)", name="ck_event_route_rule_enabled"),
        CheckConstraint("version >= 1", name="ck_event_route_rule_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    types_json: Mapped[str] = mapped_column(JSONText, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    target_agent_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_mode: Mapped[str] = mapped_column(Text, nullable=False, default="live", server_default="live")
    target_group_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
