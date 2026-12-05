"""drop exec_step table

5 步编排下线：exec_step 表仅服务 /advance 推进脚本，已无生产读写方。
mission.exec_step 标量列保留（审批收件箱/进度快照仍用），仅删独立脚本表。

Revision ID: d4f6a8b0c2e3
Revises: c1e2f3a4b5d6
Create Date: 2026-12-03
"""
from __future__ import annotations

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "d4f6a8b0c2e3"
down_revision: Union[str, None] = "c1e2f3a4b5d6"
branch_labels: Union[str, tuple[str, ...], None] = None
depends_on: Union[str, tuple[str, ...], None] = None


def upgrade() -> None:
    op.drop_table("exec_step")


def downgrade() -> None:
    op.create_table(
        "exec_step",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("mission_id", sa.Integer(), nullable=False),
        sa.Column("step_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("log_text", sa.Text(), nullable=False),
        sa.Column("gate", sa.String(), nullable=True),
        sa.Column("upd_json", sa.Text(), nullable=True),
        sa.Column("alt_kind", sa.String(), nullable=True),
        sa.Column("alt_log_text", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("alt_kind IS NULL OR alt_kind IN ('info','ok','warn','gate')",
                           name=op.f("ck_exec_step_alt_kind")),
        sa.CheckConstraint("kind IN ('info','ok','warn','gate')",
                           name=op.f("ck_exec_step_kind")),
        sa.CheckConstraint("step_no BETWEEN 1 AND 8", name=op.f("ck_exec_step_step_no")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_exec_step_version")),
        sa.ForeignKeyConstraint(["mission_id"], ["mission.id"],
                                name=op.f("fk_exec_step_mission_id_mission"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exec_step")),
        sa.UniqueConstraint("mission_id", "step_no", name="uq_exec_step_mission_step"),
    )
