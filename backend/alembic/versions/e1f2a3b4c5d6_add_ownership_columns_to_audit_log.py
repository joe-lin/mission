"""add owner_ref / org_id / team_id / visibility to audit_log

权限管控 Blocker 4/7（docs/permission-control-plan.md §8.1）：
- 新增归属列与可见性列；历史行 visibility 一律保持 private，不自动放大可见面；
- owner_ref 按历史归属回填：先取 actor_ref，无法归因标 legacy:unowned；
- 灰度期 LEGACY_EMPTY_VISIBILITY=shared 由应用层派生分支驱动本人捞回，
  不修改历史 after_json。
- 列一步到位，回填分批逻辑（request_id / run_id / session_id / event_id）由应用层补齐。

Revision ID: e1f2a3b4c5d6
Revises: d7e8f9a0b1c2
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e1f2a3b4c5d6'
down_revision: Union[str, None] = 'd7e8f9a0b1c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('audit_log', sa.Column('owner_ref', sa.Text(), nullable=True))
    op.add_column('audit_log', sa.Column('org_id', sa.Text(), nullable=True))
    op.add_column('audit_log', sa.Column('team_id', sa.Text(), nullable=True))
    op.add_column(
        'audit_log',
        sa.Column('visibility', sa.Text(), nullable=False, server_default='private'),
    )
    op.create_index(
        'ix_audit_log_owner_team_visibility', 'audit_log',
        ['owner_ref', 'team_id', 'visibility'], unique=False,
    )
    op.create_index(
        'ix_audit_log_team_visibility_occurred', 'audit_log',
        ['team_id', 'visibility', 'occurred_at'], unique=False,
    )
    # 历史归属回填：不改 after_json；无法归因行标 legacy:unowned
    op.execute(sa.text(
        "UPDATE audit_log SET owner_ref = actor_ref "
        "WHERE owner_ref IS NULL AND actor_ref IS NOT NULL AND actor_ref != ''"
    ))
    op.execute(sa.text(
        "UPDATE audit_log SET owner_ref = 'legacy:unowned' WHERE owner_ref IS NULL"
    ))


def downgrade() -> None:
    op.drop_index('ix_audit_log_team_visibility_occurred', table_name='audit_log')
    op.drop_index('ix_audit_log_owner_team_visibility', table_name='audit_log')
    op.drop_column('audit_log', 'visibility')
    op.drop_column('audit_log', 'team_id')
    op.drop_column('audit_log', 'org_id')
    op.drop_column('audit_log', 'owner_ref')
