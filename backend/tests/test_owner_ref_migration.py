"""§8.1 / §7.1 P1 ④ 回归门禁：归属列迁移、回填幂等与哈希链一致性。"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, select, text

from app.core.audit_hash import verify_audit_chain
from models.audit_log import AuditLog


def _seed(conn):
    rows = [
        # (request_id, action, target_type, target_id, owner_ref, before_json, after_json)
        ("req:r1", "workflow_start", "workflow_run_state", "run-1", "user:a", "{}", json.dumps({"session_id": "s1"})),
        ("req:r1", "agent_run", "agent_run", "run-1", None, "{}", "{}"),  # 按 request_id 传播
        ("req:r2", "workflow_start", "workflow_run_state", "run-1", None, "{}", "{}"),  # 按 run_id 传播
        ("req:r3", "group_chat_turn", "group_chat_turn", "g1", "user:b", "{}", json.dumps({"session_id": "s1"})),
        ("req:r4", "group_chat_turn", "group_chat_turn", "g1", None, "{}", json.dumps({"session_id": "s1"})),
        ("req:r5", "event_append", "event", "evt-1", "user:c", "{}", "{}", "evt-1"),
        ("req:r5b", "event_dispatch", "event_action_log", "evt-1", None, "{}", "{}", "evt-1"),
        ("req:r6", "agent_run", "agent_run", "run-x", None, "{}", "{}", None),  # 无法归因
    ]
    for item in rows:
        rid, action, tt, tid, owner, before, after = item[:7]
        eid = item[7] if len(item) > 7 else None
        conn.execute(sa_insert(), {
            "request_id": rid, "action": action, "target_type": tt,
            "target_id": tid, "event_id": eid,
            "owner_ref": owner, "before_json": before, "after_json": after,
        })


def sa_insert():
    from sqlalchemy import text
    return text(
        "INSERT INTO audit_log "
        "(version, event_id, action, target_type, occurred_at, target_id, before_json, "
        "after_json, actor_ref, request_id, owner_ref, visibility) "
        "VALUES (1, :event_id, :action, :target_type, '2026-01-01 00:00:00', :target_id, "
        ":before_json, :after_json, NULL, :request_id, :owner_ref, 'private')"
    )


@pytest.mark.asyncio
async def test_backfill_is_idempotent_and_keeps_hash_chain(tmp_path):
    from scripts.backfill_audit_ownership import _plan, _recompute_chain, _select_all

    db = tmp_path / "backfill.db"
    engine = create_engine(f"sqlite:///{db}")
    AuditLog.metadata.create_all(engine)
    with engine.begin() as conn:
        _seed(conn)
        _recompute_chain(conn)

    with engine.connect() as conn:
        first, stats = _plan(_select_all(conn))
    assert stats["request_id"] >= 1
    assert stats["workflow_run_state:run_id"] >= 1
    assert stats["group_chat_turn:(group_id,session_id)"] >= 1
    assert stats["event_id"] >= 1
    assert stats["legacy:unowned"] >= 1
    assert first

    with engine.begin() as conn:
        for rid, owner in first.items():
            conn.execute(text("UPDATE audit_log SET owner_ref = :o WHERE id = :id"), {"o": owner, "id": rid})
        _recompute_chain(conn)

    with engine.connect() as conn:
        second, stats2 = _plan(_select_all(conn))
    assert second == {}
    assert stats2["legacy:unowned"] == 0
    assert stats2.get("request_id", 0) == 0

    # 验证回填后哈希链仍完整
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    aengine = create_async_engine(f"sqlite+aiosqlite:///{db}")
    async with async_sessionmaker(aengine)() as s:
        ok, errors = await verify_audit_chain(s)
        assert ok, errors
    await aengine.dispose()
    engine.dispose()


def test_audit_log_ownership_columns_default_private():
    from sqlalchemy import inspect
    engine = create_engine("sqlite:///:memory:")
    AuditLog.metadata.create_all(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("audit_log")}
    assert {"owner_ref", "org_id", "team_id", "visibility", "prev_hash", "row_hash"}.issubset(cols)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO audit_log (version, action, target_type, occurred_at) "
            "VALUES (1, 'probe', 'test', '2026-01-01 00:00:00')"
        ))
        row = conn.execute(text("SELECT owner_ref, visibility, prev_hash, row_hash FROM audit_log")).one()
        assert row[0] is None and row[1] == "private" and row[2] is None and row[3] is None
    engine.dispose()
