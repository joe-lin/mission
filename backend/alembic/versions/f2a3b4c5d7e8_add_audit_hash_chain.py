"""add prev_hash / row_hash append-only chain to audit_log

§7.1 P1 ⑦：
- 新增 prev_hash / row_hash 列并按 id 顺序回填哈希链（幂等可复跑）；
- `AUDIT_WORM_ENABLED=true` 或生产环境时安装数据库级禁 UPDATE/DELETE 触发器；
- 测试/开发环境默认不安装 DELETE 触发器，避免隔离夹具清理审计行失败。

Revision ID: f2a3b4c5d7e8
Revises: e1f2a3b4c5d6
"""
from __future__ import annotations

import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core.audit_hash import CHAIN_FIELDS, compute_row_hash, drop_worm_triggers, install_worm_triggers

revision: str = 'f2a3b4c5d7e8'
down_revision: Union[str, None] = 'e1f2a3b4c5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _worm_enabled() -> bool:
    flag = os.getenv("AUDIT_WORM_ENABLED", "").strip().lower()
    if flag in ("true", "1", "yes", "on"):
        return True
    if flag in ("false", "0", "no", "off"):
        return False
    return os.getenv("MISSION_ENV", "").strip().lower() in ("prod", "production")


def upgrade() -> None:
    op.add_column('audit_log', sa.Column('prev_hash', sa.Text(), nullable=True))
    op.add_column('audit_log', sa.Column('row_hash', sa.Text(), nullable=True))

    conn = op.get_bind()
    cols = ", ".join(CHAIN_FIELDS)
    prev = ""
    offset = 0
    chunk = 1000
    while True:
        rows = conn.execute(sa.text(f"SELECT id, {cols} FROM audit_log ORDER BY id LIMIT :lim OFFSET :off"), {
            "lim": chunk, "off": offset,
        }).mappings().all()
        if not rows:
            break
        for row in rows:
            data = {k: row[k] for k in CHAIN_FIELDS}
            digest = compute_row_hash(data, prev)
            conn.execute(sa.text(
                "UPDATE audit_log SET prev_hash = :prev, row_hash = :hash WHERE id = :id"
            ), {"prev": prev, "hash": digest, "id": row["id"]})
            prev = digest
        offset += len(rows)
        if len(rows) < chunk:
            break

    if _worm_enabled():
        install_worm_triggers(conn)


def downgrade() -> None:
    conn = op.get_bind()
    drop_worm_triggers(conn)
    op.drop_column('audit_log', 'row_hash')
    op.drop_column('audit_log', 'prev_hash')
