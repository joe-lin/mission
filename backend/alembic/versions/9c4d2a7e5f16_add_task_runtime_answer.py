"""add task_runtime.answer (nullable) for real-agent output persistence

Revision ID: 9c4d2a7e5f16
Revises: 7f3a9c2e1b04
Create Date: 2026-11-19 21:30:00.000000

真实 Agent 执行返回的正文落点（nullable，脚本演示/未执行为 NULL）。
使产出刷新可复原，并随 advance 回执 / reconcile 返回前端展示。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9c4d2a7e5f16'
down_revision: Union[str, None] = '7f3a9c2e1b04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('task_runtime', sa.Column('answer', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('task_runtime') as batch_op:
        batch_op.drop_column('answer')
