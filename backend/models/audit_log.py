"""真实副作用前后镜像与请求追踪。

event_id 是逻辑外键（nullable：系统级配置行无事件归属）；
append-only 由 prev_hash/row_hash 哈希链与可选数据库 WORM 触发器共同保证。
"""
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base
from .types import JSONText


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_event_occurred", "event_id", "occurred_at"),
        # 聊天历史读回：按 action + target_type + target_id 过滤、id 倒序取最近 N 条
        Index("ix_audit_log_chat_history", "action", "target_type", "target_id", "id"),
        # 链路复盘 / 案例库：按 action + target_type 过滤、id 倒序；id 紧随前导列，
        # 避免 ORDER BY id DESC 触发临时排序（案例分析页加载慢的根因）。
        Index("ix_audit_log_action_type_id", "action", "target_type", "id"),
        # 归属隔离与团队可见（§3.3 / §7.0 Blocker 7）
        Index("ix_audit_log_owner_team_visibility", "owner_ref", "team_id", "visibility"),
        Index("ix_audit_log_team_visibility_occurred", "team_id", "visibility", "occurred_at"),
        CheckConstraint("version >= 1", name="ck_audit_log_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    before_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    after_json: Mapped[Optional[str]] = mapped_column(JSONText, nullable=True)
    actor_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    owner_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    org_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    team_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    visibility: Mapped[str] = mapped_column(Text, nullable=False, default="private", server_default="private")
    # append-only 哈希链（§7.1 P1 ⑦）：prev_hash 指向上一条 row_hash
    prev_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    row_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
