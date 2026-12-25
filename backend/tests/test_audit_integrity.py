"""§7.1 P1 ⑦ 回归门禁：审计 append-only 哈希链、WORM 触发器与 refresh rotation。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1 import auth as auth_module
from app.core.audit_hash import install_worm_triggers, verify_audit_chain
from app.repositories import audit_repo
from models.audit_log import AuditLog


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        yield s


@pytest.mark.asyncio
async def test_audit_hash_chain_valid_and_detects_tampering(db_session):
    marker = "audit-integrity-chain-test"
    for i in range(2):
        await audit_repo.insert_audit(db_session, {
            "event_id": marker, "action": "chain_probe", "target_type": "chain_trace",
            "target_id": f"{marker}:{i}", "occurred_at": "2026-01-01 00:00:00",
            "before_json": "{}", "after_json": f'{{"seq": {i}}}',
            "actor_ref": "user:u1", "request_id": "req-chain",
        })
    await db_session.commit()

    rows = (await db_session.execute(
        select(AuditLog).where(AuditLog.event_id == marker).order_by(AuditLog.id)
    )).scalars().all()
    assert len(rows) == 2
    assert rows[0].row_hash and rows[1].row_hash
    assert rows[1].prev_hash == rows[0].row_hash

    ok, errors = await verify_audit_chain(db_session, start_id=int(rows[0].id), limit=2)
    assert ok, errors

    # 篡改历史载荷后哈希链必须报错
    rows[0].after_json = '{"seq": 999}'
    await db_session.commit()
    ok, errors = await verify_audit_chain(db_session, start_id=int(rows[0].id), limit=2)
    assert not ok
    assert any("row_hash" in e for e in errors)

    # 清理隔离数据（先回滚未提交状态后再删）
    await db_session.rollback()
    await db_session.execute(text("DELETE FROM audit_log WHERE event_id = :m"), {"m": marker})
    await db_session.commit()


def test_worm_triggers_block_update_and_delete():
    engine = create_engine("sqlite:///:memory:")
    AuditLog.metadata.create_all(engine)
    install_worm_triggers(engine.connect())
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO audit_log (version, action, target_type, occurred_at, visibility) "
            "VALUES (1, 'probe', 'test', '2026-01-01 00:00:00', 'private')"
        ))
        with pytest.raises(IntegrityError):
            conn.execute(text("UPDATE audit_log SET action = 'tampered'"))
        with pytest.raises(IntegrityError):
            conn.execute(text("DELETE FROM audit_log"))
    engine.dispose()


@pytest.mark.asyncio
async def test_refresh_rotation_invalidates_old_principal_and_bumps_ordinal(monkeypatch):
    class _Claims:
        sub = "logto-sub-refresh"
        name = "Joe"
        username = "joe"
        email = ""
        picture = ""
        organizations = []
        organization_roles = []

    class _FakeClient:
        def getIdTokenClaims(self):
            return _Claims()

        async def getAccessToken(self, resource=""):
            return "rotated-access-token"

    rotated: list[dict] = []
    monkeypatch.setattr(auth_module, "_client", lambda sid: _FakeClient())
    monkeypatch.setattr(auth_module, "sid_from_request", lambda req: "sid-refresh")
    monkeypatch.setattr(auth_module, "set_cookie", lambda resp, sid: None)

    session = {
        "exp": 0, "user": {"actor_ref": "user:logto-sub-refresh"},
        "session_ordinal": 3, "logto": {},
    }
    monkeypatch.setattr(auth_module, "session_from_request", lambda req: session)

    async def _fake_invalidate(s, **kwargs):
        rotated.append(kwargs)

    monkeypatch.setattr("app.core.principal_invalidation.invalidate", _fake_invalidate)

    request = SimpleNamespace(state=SimpleNamespace(principal=SimpleNamespace(actor_ref="user:logto-sub-refresh")))
    resp = await auth_module.refresh(request)
    assert resp.status_code == 200
    assert session["session_ordinal"] == 4
    assert session["user"]["scopes"] == []
    assert session["user"]["has_api_token"] is True
    assert rotated and rotated[0]["reason"] == "refresh_rotation"
