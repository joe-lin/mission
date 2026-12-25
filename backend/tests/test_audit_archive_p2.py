"""§7.1 P2 ② 回归门禁：心跳拆表、version 递增、归档与安全告警演练。"""
from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import audit_archive, audit_hash
from app.core.audit_hash import install_worm_triggers
from app.repositories import audit_repo, heartbeat_repo
from models import Base


@pytest.fixture
async def isolated_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(lambda c: install_worm_triggers(c))
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


def _row(seq: int, **overrides) -> dict:
    return {
        "event_id": f"evt-{seq}", "action": "chain_probe", "target_type": "chain_trace",
        "target_id": f"probe:{seq}", "occurred_at": "2026-01-01 00:00:00",
        "before_json": "{}", "after_json": json.dumps({"seq": seq}),
        "actor_ref": "user:u1", "request_id": "req-p2", **overrides,
    }


@pytest.mark.asyncio
async def test_version_monotonic_and_chain_detects_version_tamper(isolated_session):
    for i in range(3):
        await audit_repo.insert_audit(isolated_session, _row(i))
    await isolated_session.commit()

    rows = (await isolated_session.execute(text("SELECT id, version FROM audit_log ORDER BY id"))).all()
    assert [r[1] for r in rows] == [1, 2, 3]
    ok, errors = await audit_hash.verify_audit_chain(isolated_session)
    assert ok, errors

    # 通过 WORM 触发器拒绝直接改写；演练脚本在内存模拟 version 断档
    with pytest.raises(Exception):
        await isolated_session.execute(text("UPDATE audit_log SET version = 99 WHERE id = :i"), {"i": rows[0][0]})
    await isolated_session.rollback()

    assert await audit_archive.worm_trigger_status(isolated_session) == {
        "no_update": True, "no_delete": True,
    }


@pytest.mark.asyncio
async def test_archive_writes_manifest_and_refuses_broken_chain(isolated_session, tmp_path):
    for i in range(2):
        await audit_repo.insert_audit(isolated_session, _row(i))
    await isolated_session.commit()

    result = await audit_archive.verify_and_archive(isolated_session, archive_dir=tmp_path)
    assert result["archived"] == 2
    jsonl, manifest_file = result["files"]
    manifest = json.loads(open(manifest_file, encoding="utf-8").read())
    assert manifest["rows"] == 2 and manifest["chain_valid"] is True
    assert manifest["first_version"] == 1 and manifest["last_version"] == 2
    assert manifest["last_row_hash"]
    assert manifest["jsonl_sha256"] == hashlib.sha256(open(jsonl, "rb").read()).hexdigest()

    # 演练：内存篡改一条行 → 验链检出 → 产出安全告警事件
    drill = await audit_archive.alert_drill(isolated_session)
    assert drill["detected"] is True and drill["reason"] == "simulated_tamper"
    assert drill["event"]["rule_id"] == "audit_chain_broken"
    assert drill["event"]["type"] == "security.alert"


@pytest.mark.asyncio
async def test_archive_refuses_when_worm_triggers_missing(isolated_session, tmp_path):
    await isolated_session.execute(text("DROP TRIGGER trg_audit_log_no_update"))
    await isolated_session.execute(text("DROP TRIGGER trg_audit_log_no_delete"))
    await audit_repo.insert_audit(isolated_session, _row(0))
    await isolated_session.commit()
    with pytest.raises(audit_archive.AuditChainError, match="WORM 触发器缺失"):
        await audit_archive.verify_and_archive(isolated_session, archive_dir=tmp_path)


def test_security_alert_rules_cover_all_required_categories():
    rules = audit_archive.load_alert_rules()
    ids = {r["id"] for r in rules}
    assert {
        "unauthorized_access", "approval_timeout", "dead_letter",
        "outbound_delivery_failed", "audit_write_failed", "audit_chain_broken",
        "sandbox_fail_closed", "abnormal_failure_rate",
    } <= ids
    assert any(h["id"] == "outbound_delivery_failed" for h in audit_archive.match_alert_rules("outbound_policy_denied"))
    assert any(h["id"] == "sandbox_fail_closed" for h in audit_archive.match_alert_rules("landlock fail-closed"))
    event = audit_archive.build_alert_event("audit_chain_broken", "id=1 row_hash 不匹配")
    assert event["type"] == "security.alert" and event["rule_id"] == "audit_chain_broken"
    assert "不匹配" in event["summary"]


@pytest.mark.asyncio
async def test_heartbeat_upsert_isolated_from_audit_chain(isolated_session):
    from app.services import dingtalk_stream

    await heartbeat_repo.upsert_heartbeat(isolated_session, dingtalk_stream.STATUS_TARGET_ID, {
        "action": "status", "state": "connected", "running": True, "published_at": 1000.0,
    })
    await heartbeat_repo.upsert_heartbeat(isolated_session, dingtalk_stream.STATUS_TARGET_ID, {
        "action": "status", "state": "reconnecting", "running": True, "published_at": 1030.0,
    })
    await isolated_session.commit()
    snap = await heartbeat_repo.latest_heartbeat(isolated_session, dingtalk_stream.STATUS_TARGET_ID)
    assert snap["state"] == "reconnecting" and snap["published_at"] == 1030.0
    assert (await isolated_session.execute(text("SELECT COUNT(*) FROM audit_log"))).scalar() == 0
    assert (await isolated_session.execute(text("SELECT COUNT(*) FROM service_heartbeat"))).scalar() == 1
