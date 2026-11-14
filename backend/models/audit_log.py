"""真实副作用前后镜像与请求追踪 · ADR-012 · 9.3.4 C 组。

append-only 由应用层保证（B04 不暴露改删 / B09 只 INSERT / B11 断言），
不建数据库触发器：autogenerate 不覆盖这类 DDL 语句（待拍板项 ⑨）。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_mission_occurred", "mission_id", "occurred_at"),
        CheckConstraint("version >= 1", name="ck_audit_log_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mission_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("mission.id", ondelete="RESTRICT"), nullable=True
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    before_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    after_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
