"""add mission.template_code (nullable) for topic-template provenance

Revision ID: 7f3a9c2e1b04
Revises: b6b92619cbcd
Create Date: 2026-11-19 20:00:00.000000

记录议题套用的模板 code（nullable，历史/手写议题为 NULL）。前端刷新据此
回填「议题模板」下拉，模板内容本身仍以四字段为准。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7f3a9c2e1b04'
down_revision: Union[str, None] = 'b6b92619cbcd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('mission', sa.Column('template_code', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('mission') as batch_op:
        batch_op.drop_column('template_code')
