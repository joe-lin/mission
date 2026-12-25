"""§7.1 P0 ① 回归门禁：删除自报身份、CLI 收敛为 svc:cli。"""
from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import event_repo
from models.event_action_log import EventActionLog


def _session_factory(migrated_engine):
    return async_sessionmaker(migrated_engine, expire_on_commit=False)


async def _seed_event(migrated_engine, event_id: str, status: str = "waiting"):
    async with _session_factory(migrated_engine)() as s:
        await event_repo.append_event(
            s, event_id=event_id, source="webhook", type="any.event",
            status=status, payload={}, actor_ref="",
        )
        await s.commit()


@pytest.mark.asyncio
async def test_webhook_ingest_ignores_x_actor_ref(app_client, migrated_engine):
    r = await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": "evt-no-spoof-1", "type": "any.event",
    }, headers={"x-actor-ref": "user:spoofed"})
    assert r.status_code == 200, r.text
    event_id = r.json()["data"]["events"][0]["event_id"]
    async with _session_factory(migrated_engine)() as s:
        rows = (await s.execute(
            select(EventActionLog.actor_ref).where(EventActionLog.event_id == event_id)
        )).scalars().all()
    assert rows
    assert "svc:webhook" in rows
    assert "user:spoofed" not in rows


@pytest.mark.asyncio
async def test_cli_approve_uses_svc_cli(app_client, migrated_engine):
    await _seed_event(migrated_engine, "evt-cli-approve")
    r = await app_client.post("/api/v1/cli/events/evt-cli-approve/approve", json={
        "action_type": "deploy", "decision": "approved", "approver_ref": "user:spoofed",
    })
    assert r.status_code == 200, r.text
    async with _session_factory(migrated_engine)() as s:
        rows = (await s.execute(
            select(EventActionLog.actor_ref).where(
                EventActionLog.event_id == "evt-cli-approve",
                EventActionLog.action == "approval_decide",
            )
        )).scalars().all()
    assert rows == ["svc:cli"]


@pytest.mark.asyncio
async def test_event_chat_ignores_spoofed_actor_ref(app_client, migrated_engine, monkeypatch):
    from app.schemas.agent_catalog import AgentChatOut
    from app.services import agent_chat_service

    captured: dict = {}

    async def fake_chat(session, body, *, actor_ref="", request_id="", allow_brief=True):
        captured["actor_ref"] = actor_ref
        return AgentChatOut(reply="ok")

    monkeypatch.setattr(agent_chat_service, "chat", fake_chat)
    await _seed_event(migrated_engine, "evt-chat-spoof", status="pending")
    r = await app_client.post("/api/v1/events/evt-chat-spoof/chat", json={
        "text": "hello", "actor_ref": "user:spoofed",
    }, headers={"x-actor-ref": "user:spoofed"})
    assert r.status_code == 200, r.text
    assert captured["actor_ref"] != "user:spoofed"


@pytest.mark.asyncio
async def test_event_inbox_approval_ignores_spoofed_approver(app_client, migrated_engine):
    await _seed_event(migrated_engine, "evt-inbox-spoof")
    r = await app_client.post("/api/v1/event-inbox/evt-inbox-spoof/approvals", json={
        "action_type": "deploy", "decision": "approved", "approver_ref": "user:spoofed",
    })
    assert r.status_code == 200, r.text
    async with _session_factory(migrated_engine)() as s:
        rows = (await s.execute(
            select(EventActionLog.actor_ref).where(
                EventActionLog.event_id == "evt-inbox-spoof",
                EventActionLog.action == "approval_decision",
            )
        )).scalars().all()
    assert rows and rows[0] != "user:spoofed"
