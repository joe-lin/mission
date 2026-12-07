"""allow waiting event status (approval gate)

审批门禁挂起需要 waiting 状态。原 ck_event_status 约束缺少该值，
导致 event_worker._gate 写 waiting 时抛 CheckViolation。

Revision ID: f7a2c9d4e8b1
Revises: 29abf28eb91b
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'f7a2c9d4e8b1'
down_revision: Union[str, None] = '29abf28eb91b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW = "status IN ('pending','processing','waiting','done','failed','dropped')"
_OLD = "status IN ('pending','processing','done','failed','dropped')"


def upgrade() -> None:
    # SQLite 不支持 ALTER CONSTRAINT，batch 模式重建表并显式指定命名约束。
    with op.batch_alter_table('event', schema=None) as batch_op:
        batch_op.drop_constraint('ck_event_status', type_='check')
        batch_op.create_check_constraint('ck_event_status', _NEW)


def downgrade() -> None:
    with op.batch_alter_table('event', schema=None) as batch_op:
        batch_op.drop_constraint('ck_event_status', type_='check')
        batch_op.create_check_constraint('ck_event_status', _OLD)
