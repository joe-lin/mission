"""add composite index for audit_log chat history lookup

聊天历史读回按 action + target_type + target_id 过滤、id 倒序取最近 N 条，
但 audit_log 仅有 ix_audit_log_event_occurred，未覆盖这三个字段。生产
audit_log 为 append-only 全量表（聊天/工作流/事件全写入），数据量大后
该查询退化为全表扫描 + 排序，导致 GET /agents/chat/history 超时（>30s），
前端历史读不回来。新增复合索引覆盖过滤与排序字段。

Revision ID: b2c3d4e5f6a7
Revises: a3b4c5d6e7f8
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a3b4c5d6e7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEX = 'ix_audit_log_chat_history'
_COLUMNS = ['action', 'target_type', 'target_id', 'id']


def upgrade() -> None:
    op.create_index(_INDEX, 'audit_log', _COLUMNS, unique=False)


def downgrade() -> None:
    op.drop_index(_INDEX, table_name='audit_log')
