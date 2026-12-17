"""add actor_ref scope columns to event tables

用户自建事件、案例、审批与分流规则需要按登录用户隔离；系统/webhook 写入
actor_ref 为空，保持全局可见。零新增表，只加可空列与索引。

Revision ID: c9d0e1f2a3b4
Revises: b2c3d4e5f6a7
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c9d0e1f2a3b4'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('event', sa.Column('actor_ref', sa.Text(), nullable=True))
    op.create_index('ix_event_actor_ref', 'event', ['actor_ref'], unique=False)
    op.add_column('event_case', sa.Column('actor_ref', sa.Text(), nullable=True))
    op.create_index('ix_event_case_actor_ref', 'event_case', ['actor_ref'], unique=False)
    op.add_column('event_approval', sa.Column('actor_ref', sa.Text(), nullable=True))
    op.create_index('ix_event_approval_actor_ref', 'event_approval', ['actor_ref'], unique=False)
    op.add_column('event_route_rule', sa.Column('actor_ref', sa.Text(), nullable=True))
    op.create_index('ix_event_route_rule_actor_ref', 'event_route_rule', ['actor_ref'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_event_route_rule_actor_ref', table_name='event_route_rule')
    op.drop_column('event_route_rule', 'actor_ref')
    op.drop_index('ix_event_approval_actor_ref', table_name='event_approval')
    op.drop_column('event_approval', 'actor_ref')
    op.drop_index('ix_event_case_actor_ref', table_name='event_case')
    op.drop_column('event_case', 'actor_ref')
    op.drop_index('ix_event_actor_ref', table_name='event')
    op.drop_column('event', 'actor_ref')
