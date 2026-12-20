"""add composite index for audit_log chain-trace replay queries

复盘分析（GET /trace/chains、/trace/cases）按 action + target_type 过滤、id 倒序
取最近 N 条。已有 ix_audit_log_chat_history=(action, target_type, target_id, id)
的第三列 target_id 未参与等值过滤，ORDER BY id 无法走该索引，退化为
"USE TEMP B-TREE FOR ORDER BY"：线上 audit_log 体量大时案例分析页加载缓慢。
新增 (action, target_type, id) 索引，使过滤与倒序均走索引，消除临时排序。

Revision ID: d7e8f9a0b1c2
Revises: c9d0e1f2a3b4
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'd7e8f9a0b1c2'
down_revision: Union[str, None] = 'c9d0e1f2a3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEX = 'ix_audit_log_action_type_id'
_COLUMNS = ['action', 'target_type', 'id']


def upgrade() -> None:
    op.create_index(_INDEX, 'audit_log', _COLUMNS, unique=False)


def downgrade() -> None:
    op.drop_index(_INDEX, table_name='audit_log')
