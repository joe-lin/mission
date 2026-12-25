"""§7.1 P3 ① 回归门禁：用户数据导出/删除、WORM 重放与备份 TTL。"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.principal import Principal
from app.repositories import audit_repo
from app.services import privacy_service
from models.event import Event


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type IN ('privacy', 'chain_trace')"))
        await s.execute(text("DELETE FROM event WHERE event_id LIKE 'p3-privacy-%'"))
        await s.commit()
        yield s


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


@pytest.mark.asyncio
async def test_export_scoped_by_owner_and_redacts_secrets(db_session):
    for owner in ("user:p3-u1", "user:p3-u2"):
        await audit_repo.insert_audit(db_session, {
            "event_id": f"p3-{owner}", "action": "chain_probe", "target_type": "chain_trace",
            "target_id": f"probe:{owner}", "occurred_at": _now(),
            "before_json": "{}",
            "after_json": json.dumps({"owner": owner, "api_key": "sk-topsecret-999"}, ensure_ascii=False),
            "actor_ref": owner, "owner_ref": owner, "request_id": "req-p3",
        })
    await db_session.commit()

    exported = await privacy_service.export_user_data(db_session, owner_ref="user:p3-u1")
    assert exported["owner_ref"] == "user:p3-u1"
    assert exported["counts"]["audit_log"] >= 1
    blob = json.dumps(exported, ensure_ascii=False)
    assert "user:p3-u2" not in blob
    assert "sk-topsecret-999" not in blob
    assert "<redacted>" in blob


@pytest.mark.asyncio
async def test_delete_marker_overwrites_mutable_and_blocks_new_writes(db_session):
    await audit_repo.insert_audit(db_session, {
        "event_id": "p3-privacy-evt", "action": "chain_probe", "target_type": "chain_trace",
        "target_id": "probe:p3", "occurred_at": _now(),
        "before_json": "{}", "after_json": json.dumps({"message": "私有正文"}, ensure_ascii=False),
        "actor_ref": "user:p3-del", "owner_ref": "user:p3-del",
    })
    db_session.add(Event(
        event_id="p3-privacy-evt", source="webhook", type="test", status="pending",
        subject="私有主题", tx="私有正文", payload_json='{"secret": "abc"}',
        actor_ref="user:p3-del", created_at=_now(), updated_at=_now(),
    ))
    await db_session.commit()

    result = await privacy_service.request_deletion(db_session, owner_ref="user:p3-del")
    await db_session.commit()
    assert result["status"] == "scheduled" and result["marker_id"] > 0
    assert result["overwritten"]["event"] == 1
    assert await privacy_service.is_deleted(db_session, "user:p3-del") is True
    with pytest.raises(PermissionError):
        await privacy_service.assert_not_deleted(db_session, "user:p3-del")

    evt = (await db_session.execute(text("SELECT status, payload_json, subject FROM event WHERE event_id='p3-privacy-evt'"))).first()
    assert evt[0] == "dropped" and evt[1] == '{"deleted": true}' and evt[2] == ""

    # 幂等重复提交
    again = await privacy_service.request_deletion(db_session, owner_ref="user:p3-del")
    assert again["status"] == "already_scheduled" and again["marker_id"] == result["marker_id"]

    # WORM 审计行不改写，但重放产出脱敏重建副本
    scrubbed = await privacy_service.scrubbed_worm_rows(db_session, owner_ref="user:p3-del")
    assert scrubbed["audit_log"] and scrubbed["audit_log"][0]["after_json"] == '{"deleted": true}'
    audit_row = (await db_session.execute(text(
        "SELECT after_json FROM audit_log WHERE id = :i"), {"i": result["marker_id"] - 1}
    )).first()
    assert "私有正文" in (audit_row[0] or "")


@pytest.mark.asyncio
async def test_privacy_api_derives_owner_from_server_principal(app_client, monkeypatch):
    import settings
    import app.api.v1.privacy as privacy_api

    principal = Principal(kind="user", id="p3-api", actor_ref="user:p3-api",
                          scopes=frozenset({"data:export"}))
    async def _fake_freshness(request):
        return principal
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(privacy_api, "enforce_principal_freshness", _fake_freshness)

    resp = await app_client.get("/api/v1/privacy/export?owner_ref=user:someone-else")
    assert resp.status_code == 200
    assert resp.json()["data"]["owner_ref"] == "user:p3-api"

    resp2 = await app_client.request("DELETE", "/api/v1/privacy/me", json={"reason": "测试"})
    assert resp2.status_code == 200
    assert resp2.json()["data"]["owner_ref"] == "user:p3-api"
    assert resp2.json()["data"]["status"] == "scheduled"


@pytest.mark.asyncio
async def test_admin_security_audit_view_requires_config_global(app_client, db_session, monkeypatch):
    import settings
    import app.main as main_module
    from app.core import principal as principal_mod

    monkeypatch.setattr(main_module, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "mission_policy_startup_check", True)

    async def _deny(request):
        return None
    monkeypatch.setattr("app.core.principal_invalidation.enforce_principal_freshness", _deny)

    holder: dict[str, Principal] = {}
    monkeypatch.setattr(principal_mod, "principal_from_session",
                        lambda session, *, sid="", via="bff_cookie": holder.get("current"))

    holder["current"] = Principal(kind="user", id="p3-admin", actor_ref="user:p3-admin",
                                  scopes=frozenset({"config:global"}))
    resp = await app_client.get("/api/v1/runtime/security-audit")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert "privacy_delete" in data["actions"] and "auth_denied" in data["actions"]
    # 全量验链为 O(N)，默认不随管理视图执行（共享测试库存在夹具清理审计行）。
    assert data["chain_ok"] is None and data["chain_errors"] == []

    # 仅在显式 ?verify_chain=true 时触发全量验链；链完整性由 test_audit_integrity.py 独立覆盖。
    import app.core.audit_hash as audit_hash

    calls: list[bool] = []

    async def _verify_chain(session):
        calls.append(True)
        return True, []

    monkeypatch.setattr(audit_hash, "verify_audit_chain", _verify_chain)
    checked = await app_client.get("/api/v1/runtime/security-audit?verify_chain=true")
    assert checked.status_code == 200, checked.text
    assert checked.json()["data"]["chain_ok"] is True
    assert len(calls) == 1

    holder["current"] = Principal(kind="user", id="p3-normal", actor_ref="user:p3-normal",
                                  scopes=frozenset({"tool:call"}))
    denied = await app_client.get("/api/v1/runtime/security-audit")
    assert denied.status_code == 403


def test_backup_prune_ttl(tmp_path):
    from scripts.backup_mission_db import prune_expired

    old = tmp_path / "mission_20200101_000000.db"
    fresh = tmp_path / "mission_20990101_000000.db"
    old.write_bytes(b"old")
    fresh.write_bytes(b"fresh")
    (tmp_path / "backup_register.jsonl").write_text('{"action": "backup"}\n', encoding="utf-8")

    now = time.time()
    os.utime(old, (now - 60 * 86400, now - 60 * 86400))
    dry = prune_expired(tmp_path, retention_days=30, now=now, apply=False)
    assert dry["expired"] == 1 and dry["deleted"] == [] and old.exists()

    applied = prune_expired(tmp_path, retention_days=30, now=now, apply=True)
    assert applied["expired"] == 1 and applied["deleted"] == [old.name]
    assert not old.exists() and fresh.exists()
    assert "backup_prune" in (tmp_path / "backup_register.jsonl").read_text(encoding="utf-8")
