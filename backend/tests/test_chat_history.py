"""聊天历史读回：audit_log → repo → service → API（零新增表）。"""
import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import audit_repo


@pytest.fixture
async def db_session(migrated_engine):
    from sqlalchemy import text
    TestSession = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with TestSession() as s:
        # 同 suite 共用临时库，只清本文件关心的聊天审计行以隔离用例。
        await s.execute(text(
            "DELETE FROM audit_log WHERE action='group_chat_turn' "
            "AND target_type='group_chat'"
        ))
        await s.commit()
        yield s


async def _insert_turn(session, group_id, role, text, *, agent_name="Mission", at="2026-12-10 10:00:00"):
    after = {
        "at": at, "group_id": group_id,
        "agent_id": "" if role == "user" else "analyst",
        "agent_name": agent_name, "role": role, "text": text,
    }
    row = await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": group_id,
        "occurred_at": at,
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
    })
    await session.commit()
    return row


@pytest.mark.asyncio
async def test_repo_filters_by_group_and_returns_chronological(db_session):
    await _insert_turn(db_session, "g1", "user", "问题1")
    await _insert_turn(db_session, "g1", "Mission", "回答1")
    await _insert_turn(db_session, "g2", "user", "别群")

    rows = await audit_repo.list_group_chat_history(db_session, "g1")
    texts = [audit_repo.chat_message_payload(r)["text"] for r in rows]
    assert texts == ["问题1", "回答1"]
    other = await audit_repo.list_group_chat_history(db_session, "g2")
    assert len(other) == 1


@pytest.mark.asyncio
async def test_api_reads_back_history(app_client, db_session):
    await _insert_turn(db_session, "group-stock", "user", "洋河能买吗")
    await _insert_turn(
        db_session, "group-stock", "stock-analyst", "建议观望",
        agent_name="股票分析师",
    )

    r = await app_client.get("/api/v1/agents/chat/history", params={"group_id": "group-stock"})
    assert r.status_code == 200, r.text
    out = r.json()["data"]
    assert out["group_id"] == "group-stock"
    assert out["total"] == 2
    assert [m["role"] for m in out["messages"]] == ["user", "assistant"]
    assert out["messages"][1]["agent_name"] == "股票分析师"
    assert out["messages"][1]["text"] == "建议观望"


@pytest.mark.asyncio
async def test_api_defaults_to_ungrouped_and_honors_limit(app_client, db_session):
    for i in range(3):
        await _insert_turn(db_session, "ungrouped", "user", f"msg{i}")

    r = await app_client.get("/api/v1/agents/chat/history", params={"limit": 2})
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["group_id"] == "ungrouped"
    assert out["total"] == 2
    assert out["messages"][0]["text"] == "msg1"


@pytest.mark.asyncio
async def test_history_ignores_non_chat_audit(app_client, db_session):
    await audit_repo.insert_audit(db_session, {
        "event_id": "evt-1", "action": "chat_turn", "target_type": "event",
        "target_id": "ungrouped", "occurred_at": "2026-12-10 10:00:00",
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps({"role": "user", "text": "事件聊天"}),
    })
    await _insert_turn(db_session, "ungrouped", "user", "主聊天")
    await db_session.commit()

    r = await app_client.get("/api/v1/agents/chat/history", params={"group_id": "ungrouped"})
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["total"] == 1
    assert out["messages"][0]["text"] == "主聊天"
