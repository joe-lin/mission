"""split service heartbeat from audit_log and make version monotonic

§7.1 P2 ②：
- 新建 service_heartbeat 表承载高频状态心跳（可变状态，允许覆盖写）；
- 将 audit_log 中历史 status 心跳的最新快照迁移到新表（不删除审计行，保持哈希链完整）；
- audit_log.version 从恒为 1 回填为全局单调递增序号，并重算哈希链；
- 回填期间临时摘除 WORM 触发器，结束后按环境配置恢复。

Revision ID: c3d4e5f6a7b8
Revises: a2b3c4d5e6f7
"""
from __future__ import annotations

import json
import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core.audit_hash import (
    CHAIN_FIELDS,
    compute_row_hash,
    drop_worm_triggers,
    install_worm_triggers,
)

revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'a2b3c4d5e6f7'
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
    op.create_table(
        'service_heartbeat',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('target_id', sa.Text(), nullable=False),
        sa.Column('action', sa.Text(), nullable=False, server_default='status'),
        sa.Column('payload_json', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('actor_ref', sa.Text(), nullable=False, server_default=''),
        sa.Column('published_at', sa.Float(), nullable=False, server_default='0'),
        sa.Column('occurred_at', sa.Text(), nullable=False, server_default=''),
        sa.UniqueConstraint('target_id', name='uq_service_heartbeat_target'),
    )
    op.create_index('ix_service_heartbeat_published_at', 'service_heartbeat', ['published_at'])

    conn = op.get_bind()
    # 历史心跳快照迁到新表（保留原 audit_log 行，避免破坏哈希链与 WORM）
    cols = ", ".join(CHAIN_FIELDS)
    legacy = conn.execute(sa.text(
        f"SELECT id, target_id, actor_ref, occurred_at, after_json FROM audit_log "
        f"WHERE action = 'status' AND target_type = 'app_config' ORDER BY id"
    )).mappings().all()
    latest: dict[str, dict] = {}
    for row in legacy:
        tid = str(row["target_id"] or "")
        if not tid:
            continue
        try:
            payload = json.loads(row["after_json"] or "{}")
        except (ValueError, TypeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        latest[tid] = {
            "payload": payload,
            "actor_ref": str(row["actor_ref"] or ""),
            "occurred_at": str(row["occurred_at"] or ""),
        }
    for tid, item in latest.items():
        payload = item["payload"]
        conn.execute(sa.text(
            "INSERT INTO service_heartbeat (target_id, action, payload_json, actor_ref, published_at, occurred_at) "
            "VALUES (:tid, 'status', :payload, :actor, :published, :occurred) "
            "ON CONFLICT (target_id) DO NOTHING"
        ), {
            "tid": tid,
            "payload": json.dumps(payload, ensure_ascii=False),
            "actor": item["actor_ref"],
            "published": float(payload.get("published_at") or 0),
            "occurred": item["occurred_at"],
        })

    # 回填单调递增 version，并重算 prev_hash/row_hash（仅在有旧行时执行）
    total = conn.execute(sa.text("SELECT COUNT(*) FROM audit_log")).scalar() or 0
    if total:
        worm = _worm_enabled()
        if worm:
            drop_worm_triggers(conn)
        prev = ""
        offset = 0
        chunk = 1000
        while True:
            rows = conn.execute(sa.text(
                f"SELECT id, {cols} FROM audit_log ORDER BY id LIMIT :lim OFFSET :off"
            ), {"lim": chunk, "off": offset}).mappings().all()
            if not rows:
                break
            for idx, row in enumerate(rows):
                data = {k: row[k] for k in CHAIN_FIELDS}
                data["version"] = offset + idx + 1
                digest = compute_row_hash(data, prev)
                conn.execute(sa.text(
                    "UPDATE audit_log SET version = :version, prev_hash = :prev, row_hash = :hash WHERE id = :id"
                ), {"version": data["version"], "prev": prev, "hash": digest, "id": row["id"]})
                prev = digest
            offset += len(rows)
            if len(rows) < chunk:
                break
        if worm:
            install_worm_triggers(conn)


def downgrade() -> None:
    op.drop_index('ix_service_heartbeat_published_at', 'service_heartbeat')
    op.drop_table('service_heartbeat')
