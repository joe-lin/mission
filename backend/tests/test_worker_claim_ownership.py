"""§9 / §7.1 P1 ①：Worker 全局领取但入队/打点必带归属字段，跨租户不串读。"""
from __future__ import annotations

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.principal import Principal, principal_scope
from app.repositories import event_action_repo, event_repo
from app.services import event_worker
from models.event_action_log import EventActionLog


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM event_action_log WHERE event_id LIKE 'evt-owner-%' "
            "OR event_id LIKE 'evt-worker-owner-%'"
        ))
        await s.execute(text(
            "DELETE FROM event WHERE event_id LIKE 'evt-owner-%' "
            "OR event_id LIKE 'evt-worker-owner-%'"
        ))
        await s.execute(text(
            "DELETE FROM audit_log WHERE event_id LIKE 'evt-owner-%' "
            "OR event_id LIKE 'evt-worker-owner-%'"
        ))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_action_log_keeps_worker_principal_and_owner_ref_separate(db_session):
    p = Principal(kind="sys", id="worker", actor_ref="sys:worker", on_behalf_of="user:a")
    token = principal_scope.bind(p)
    try:
        await event_action_repo.record(
            db_session, event_id="evt-owner-scope-1", action="dispatch",
            actor_type="system", actor_ref="sys:worker", detail={"principal": "sys:worker"},
        )
        await db_session.commit()
    finally:
        principal_scope.reset(token)

    row = (await db_session.execute(
        select(EventActionLog).where(EventActionLog.event_id == "evt-owner-scope-1")
    )).scalar_one()
    assert row.actor_ref == "sys:worker"
    assert row.owner_ref == "user:a"
    assert row.detail_json and "sys:worker" in row.detail_json


@pytest.mark.asyncio
async def test_worker_claim_preserves_event_owner_ref_across_tenants(db_session, monkeypatch):
    # 隔离：清掉其他用例遗留的 pending 事件，保证本用例只领取自己的两条
    await db_session.execute(text("DELETE FROM event WHERE status = 'pending'"))
    await db_session.execute(text("DELETE FROM event_action_log WHERE event_id LIKE 'evt-worker-owner-%'"))
    await db_session.commit()

    for eid, owner in (("evt-worker-owner-a", "user:a"), ("evt-worker-owner-b", "user:b")):
        await event_repo.append_event(
            db_session, event_id=eid, source="webhook", type="any.event",
            status="pending", payload={},
        )
        await db_session.execute(text(
            "INSERT INTO audit_log (version, event_id, action, target_type, occurred_at, "
            "owner_ref, visibility, before_json, after_json) "
            "VALUES (1, :eid, 'group_chat_turn', 'group_chat', '2026-01-01 00:00:00', "
            ":owner, 'private', '{}', '{}')"
        ), {"eid": eid, "owner": owner})
    await db_session.commit()

    from models.event import Event
    claimed = (await db_session.execute(
        select(Event).where(Event.event_id.in_(("evt-worker-owner-a", "evt-worker-owner-b")))
    )).scalars().all()
    assert {r.event_id for r in claimed} == {"evt-worker-owner-a", "evt-worker-owner-b"}

    owners = {}
    for row in claimed:
        owners[row.event_id] = await event_worker._event_owner_ref(db_session, row)
    assert owners == {"evt-worker-owner-a": "user:a", "evt-worker-owner-b": "user:b"}

    async def fake_invoke(ctx):
        return {"reply": "ok", "usage": {}}

    monkeypatch.setattr(event_worker, "_invoke_agent", fake_invoke)
    processed = await event_worker.run_once(db_session, limit=2)
    assert processed == 2

    rows = (await db_session.execute(
        select(EventActionLog).where(EventActionLog.event_id.in_(list(owners)))
    )).scalars().all()
    assert rows
    for r in rows:
        assert r.owner_ref == owners[r.event_id]  # 各事件的归属互不串读
        if r.action == "dispatch":
            assert '"principal": "sys:worker"' in (r.detail_json or "")
