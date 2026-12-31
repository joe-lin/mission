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


async def _insert_turn(session, group_id, role, text, *, agent_name="Mission", at="2026-12-10 10:00:00", session_id=""):
    after = {
        "at": at, "group_id": group_id,
        "agent_id": "" if role == "user" else "analyst",
        "agent_name": agent_name, "role": role, "text": text,
        "session_id": session_id,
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
async def test_assistant_restate_never_rendered_as_user(app_client, db_session):
    """assistant 的 LLM 复述文本即便 role 缺失/为空，也绝不能被当成用户消息。

    这是「聊天窗口发出的内容被改写」的根因回归：历史行 role 为空时，
    旧逻辑 `role or "user"` 会把 assistant 文本渲染到用户气泡。
    """
    await _insert_turn(db_session, "g-role", "user", "把内容写入 resume.html")
    # 直接写一行 role 为空、文本为 LLM 复述的 assistant 审计（模拟字段缺失）。
    import json as _json
    after = {
        "at": "2026-12-10 10:00:01", "group_id": "g-role",
        "agent_id": "", "agent_name": "Mission", "role": "",
        "text": "我需要调用 frontend-design 技能把内容写入 resume.html，写完告诉我",
    }
    await audit_repo.insert_audit(db_session, {
        "event_id": None, "action": "group_chat_turn",
        "target_type": "group_chat", "target_id": "g-role",
        "occurred_at": "2026-12-10 10:00:01",
        "before_json": _json.dumps({}, ensure_ascii=False),
        "after_json": _json.dumps(after, ensure_ascii=False),
    })
    # 带 agent 名的正常 assistant 行也应归为 assistant。
    await _insert_turn(db_session, "g-role", "Mission", "已完成")
    await db_session.commit()

    r = await app_client.get("/api/v1/agents/chat/history", params={"group_id": "g-role"})
    assert r.status_code == 200, r.text
    msgs = r.json()["data"]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "assistant"]
    assert msgs[1]["text"].startswith("我需要调用")  # 文本保留
    assert msgs[1]["role"] == "assistant"  # 但绝不当成用户原文


@pytest.mark.asyncio
async def test_api_session_filter_applied_before_limit(app_client, db_session):
    """会话隔离必须先下推到 SQL 再 limit，否则共享 ungrouped 桶里的其它会话/卡片会挤掉本会话消息。"""
    await _insert_turn(db_session, "ungrouped", "user", "目标会话提问", session_id="chat-target")
    for i in range(6):
        await _insert_turn(db_session, "ungrouped", "user", f"其它会话{i}", session_id="chat-other")
    await _insert_turn(db_session, "ungrouped", "user", "无会话提问", session_id="")

    r = await app_client.get("/api/v1/agents/chat/history", params={
        "group_id": "ungrouped", "chat_session_id": "chat-target", "limit": 2,
    })
    assert r.status_code == 200, r.text
    out = r.json()["data"]
    assert [m["text"] for m in out["messages"]] == ["目标会话提问"]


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
