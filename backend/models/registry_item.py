"""9 类枚举字典 · prd.md 2.2 · A-PLAN.md 9.3.4 A 组。

kind 的 9 类取值由 B05 seed 写入（角色 / 子 Agent / 类型 / 权限 / 状态 /
立场 / 事件级别 / 阶段 / 闸门），此处不硬编码事实基线，避免两个事实源。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class RegistryItem(Base):
    __tablename__ = "registry_item"
    __table_args__ = (
        UniqueConstraint("kind", "code", name="uq_registry_item_kind_code"),
        CheckConstraint("version >= 1", name="ck_registry_item_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    extra_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
