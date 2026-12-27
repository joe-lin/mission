"""add partial expression index for workflow run list

工作流实例列表按 after_json->>'workflow_id' 过滤，原查询须扫描全部
workflow_run_state 行并在 Python 逐行反序列化。此部分表达式索引让
SQL 直接按 workflow_id + id DESC 定位，避免随审计表增长线性变慢。

Revision ID: a9f3e2d1c4b5
Revises: c3d4e5f6a7b8
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = 'a9f3e2d1c4b5'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = 'ix_audit_log_workflow_run_wf_id'
WHERE = "action = 'workflow_run_state' AND target_type = 'workflow_run'"


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == 'postgresql':
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} ON audit_log "
            f"((CAST(after_json AS JSON) ->> 'workflow_id'), id DESC) WHERE {WHERE}"
        )
    elif dialect == 'sqlite':
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} ON audit_log "
            f"(json_extract(after_json, '$.workflow_id'), id DESC) WHERE {WHERE}"
        )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX_NAME}")
