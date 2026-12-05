"""add Event inbox fields to event_log (event_id/status/session_id/attempts/available_at)

Revision ID: c1e2f3a4b5d6
Revises: 9c4d2a7e5f16
Create Date: 2026-12-03 12:00:00.000000

Reference: Event inbox pattern (Handler -> inbox -> Worker -> Run).
All columns are nullable/defaulted so existing rows and写入路径 stay compatible.
- event_id: caller-supplied idempotency key; duplicate (mission_id, event_id) is dropped.
- status: done (default, existing semantics) / pending / dropped / failed.
- session_id: logical session routing key (chat session / group / run).
- attempts / available_at: worker claim scheduling fields.

Zero new tables; extends the existing append-only event_log only.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c1e2f3a4b5d6'
down_revision: Union[str, None] = '9c4d2a7e5f16'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('event_log') as batch_op:
        batch_op.add_column(sa.Column('event_id', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('status', sa.Text(), nullable=False, server_default='done'))
        batch_op.add_column(sa.Column('session_id', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('available_at', sa.Text(), nullable=True))
        batch_op.create_unique_constraint(
            'uq_event_log_mission_event_id', ['mission_id', 'event_id']
        )
        batch_op.create_index('ix_event_log_status_available', ['status', 'available_at'])


def downgrade() -> None:
    with op.batch_alter_table('event_log') as batch_op:
        batch_op.drop_index('ix_event_log_status_available')
        batch_op.drop_constraint('uq_event_log_mission_event_id', type_='unique')
        batch_op.drop_column('available_at')
        batch_op.drop_column('attempts')
        batch_op.drop_column('session_id')
        batch_op.drop_column('status')
        batch_op.drop_column('event_id')
