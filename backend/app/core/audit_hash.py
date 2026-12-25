"""审计 append-only 哈希链与 WORM 触发器（§7.1 P1 ⑦ / §9）。

`row_hash = sha256(prev_hash + canonical(row_fields))`，仅允许追加：
- 应用层 `insert_audit` 统一写入 prev_hash / row_hash；
- `verify_audit_chain` 逐行复算，发现断链或篡改即报错；
- 数据库层 WORM 触发器按 `AUDIT_WORM_ENABLED` 在迁移中安装，禁止 UPDATE/DELETE。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select, text

CHAIN_FIELDS = (
    "version", "event_id", "action", "target_type", "occurred_at", "target_id",
    "before_json", "after_json", "actor_ref", "request_id",
    "owner_ref", "org_id", "team_id", "visibility",
)


def canonical_row(row: dict[str, Any]) -> str:
    return json.dumps(
        {k: row.get(k) for k in CHAIN_FIELDS},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    )


def compute_row_hash(row: dict[str, Any], prev_hash: str = "") -> str:
    payload = (str(prev_hash or "") + "\n" + canonical_row(row)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


async def latest_row_hash(session) -> str:
    row = (await session.execute(
        text("SELECT row_hash FROM audit_log ORDER BY id DESC LIMIT 1")
    )).first()
    return str(row[0] or "") if row else ""


def latest_row_hash_sync(conn) -> str:
    row = conn.execute(text("SELECT row_hash FROM audit_log ORDER BY id DESC LIMIT 1")).first()
    return str(row[0] or "") if row else ""


async def latest_version(session) -> int:
    """返回 audit_log 当前最大 version（单调递增的审计行序号）。"""
    row = (await session.execute(
        text("SELECT COALESCE(MAX(version), 0) FROM audit_log")
    )).first()
    return int(row[0] or 0) if row else 0


async def verify_audit_chain(
    session, *, start_id: int = 0, limit: int = 0,
) -> tuple[bool, list[str]]:
    """按 id 正序复算哈希链；返回 (是否完整, 断链错误列表)。

    start_id>0 时从该行起验证（以该行 prev_hash 为链起点），用于测试夹具
    按条件清理历史审计行后的局部校验；生产全量校验不传 start_id。
    """
    from models.audit_log import AuditLog

    stmt = select(AuditLog).order_by(AuditLog.id)
    if start_id > 0:
        stmt = stmt.where(AuditLog.id >= start_id)
    if limit > 0:
        stmt = stmt.limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    prev = str(getattr(rows[0], "prev_hash", "") or "") if (start_id > 0 and rows) else ""
    expected_version = int(getattr(rows[0], "version", 1) or 1) if (start_id > 0 and rows) else 1
    errors: list[str] = []
    for row in rows:
        data = {k: getattr(row, k, None) for k in CHAIN_FIELDS}
        expected = compute_row_hash(data, prev)
        if str(getattr(row, "prev_hash", "") or "") != prev:
            errors.append(f"id={row.id} prev_hash 断链")
        if str(getattr(row, "row_hash", "") or "") != expected:
            errors.append(f"id={row.id} row_hash 不匹配")
        if int(getattr(row, "version", 1) or 0) != expected_version:
            errors.append(f"id={row.id} version 未递增（期望 {expected_version}）")
        prev = expected
        expected_version += 1
    return (not errors), errors


_WORM_SQLITE = (
    "CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_update "
    "BEFORE UPDATE ON audit_log BEGIN "
    "SELECT RAISE(ABORT, 'audit_log is append-only (WORM)'); END",
    "CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_delete "
    "BEFORE DELETE ON audit_log BEGIN "
    "SELECT RAISE(ABORT, 'audit_log is append-only (WORM)'); END",
)

_WORM_PG = (
    "CREATE OR REPLACE FUNCTION mission_audit_log_append_only() RETURNS trigger AS $$ "
    "BEGIN RAISE EXCEPTION 'audit_log is append-only (WORM)'; END; $$ LANGUAGE plpgsql",
    "DROP TRIGGER IF EXISTS trg_audit_log_no_update ON audit_log",
    "CREATE TRIGGER trg_audit_log_no_update BEFORE UPDATE ON audit_log "
    "FOR EACH ROW EXECUTE FUNCTION mission_audit_log_append_only()",
    "DROP TRIGGER IF EXISTS trg_audit_log_no_delete ON audit_log",
    "CREATE TRIGGER trg_audit_log_no_delete BEFORE DELETE ON audit_log "
    "FOR EACH ROW EXECUTE FUNCTION mission_audit_log_append_only()",
)


def install_worm_triggers(conn, dialect: str | None = None) -> None:
    """安装数据库级禁 UPDATE/DELETE 触发器（仅生产 WORM 开启时调用）。"""
    name = str(dialect or conn.dialect.name).lower()
    for stmt in _WORM_SQLITE if name.startswith("sqlite") else _WORM_PG:
        conn.execute(text(stmt))


def drop_worm_triggers(conn, dialect: str | None = None) -> None:
    name = str(dialect or conn.dialect.name).lower()
    if name.startswith("sqlite"):
        for trg in ("trg_audit_log_no_update", "trg_audit_log_no_delete"):
            conn.execute(text(f"DROP TRIGGER IF EXISTS {trg}"))
    else:
        for trg in ("trg_audit_log_no_update", "trg_audit_log_no_delete"):
            conn.execute(text(f"DROP TRIGGER IF EXISTS {trg} ON audit_log"))
        conn.execute(text("DROP FUNCTION IF EXISTS mission_audit_log_append_only()"))
