"""add owner_ref to event_action_log

§9 test_worker_claim_ownership：worker 全局领取但入队/打点必带归属字段，
actor_ref=sys:worker 与 owner_ref 分列保留，不合并。

Revision ID: a2b3c4d5e6f7
Revises: f2a3b4c5d7e8
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a2b3c4d5e6f7'
down_revision: Union[str, None] = 'f2a3b4c5d7e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('event_action_log', sa.Column('owner_ref', sa.Text(), nullable=True))
    op.create_index(
        'ix_event_action_log_owner_event', 'event_action_log',
        ['owner_ref', 'event_id'], unique=False,
    )
    # 历史行按同 event_id 的 audit_log.owner_ref 回填，不改 detail_json
    op.execute(sa.text(
        "UPDATE event_action_log SET owner_ref = ("
        "  SELECT a.owner_ref FROM audit_log a "
        "  WHERE a.event_id = event_action_log.event_id "
        "    AND a.owner_ref IS NOT NULL AND a.owner_ref != '' "
        "    AND a.owner_ref != 'legacy:unowned' "
        "  ORDER BY a.id LIMIT 1"
        ") WHERE owner_ref IS NULL"
    ))


def downgrade() -> None:
    op.drop_index('ix_event_action_log_owner_event', table_name='event_action_log')
    op.drop_column('event_action_log', 'owner_ref')
