"""对话级任务状态快照 + 意图 trace 的 end-to-end（零新增表）。"""
import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import settings
from app.repositories import audit_repo
from app.schemas.agent_catalog import AgentChatIn
from app.services import agent_chat_service, task_state_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action IN ('task_state','intent_trace','group_chat_turn')"
        ))
        await s.commit()
        yield s


async def _fake_run(prompt, mode, **kwargs):
    return ("reply", None, {})


async def _fake_run_with_workflow(prompt, mode, **kwargs):
    return ("reply", None, {
        "workflow_starts": [{"workflow_id": "default", "request": "写一个登录页面"}],
    })


def test_chat_key_prefers_group_then_session():
    assert task_state_service.chat_key("g1", "s1") == "g1"
    assert task_state_service.chat_key("", "s1") == "s1"
    assert task_state_service.chat_key("", "") == "ungrouped"


@pytest.mark.asyncio
async def test_save_load_latest_snapshot_and_isolation(db_session):
    key = task_state_service.chat_key("g-state", "")
    await task_state_service.save(
        db_session, key, active_task="artifact_task", current_topic="resume.html",
        known_slots={"target_file": "resume.html"}, pending_slots=["source"],
    )
    await db_session.commit()
    state = await task_state_service.load(db_session, key)
    assert state["active_task"] == "artifact_task"
    assert state["known_slots"]["target_file"] == "resume.html"
    assert state["pending_slots"] == ["source"]
    assert state["updated_at"]

    await task_state_service.save(
        db_session, key, active_task="chat", current_topic="now",
        known_slots={"symbol": "600519"}, pending_slots=[],
    )
    await db_session.commit()
    latest = await task_state_service.load(db_session, key)
    assert latest["active_task"] == "chat"
    assert latest["known_slots"] == {"symbol": "600519"}
    assert await task_state_service.load(db_session, "g-other") == {}


@pytest.mark.asyncio
async def test_shadow_mode_only_writes_trace(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="把内容写入 resume.html", mode="dry_run", group_id="g-shadow"),
    )
    assert out.intent["phase"] == "shadow"
    # agent-first：shadow 下不跑规则分类，空 envelope 占位；派发权完全归 agent。
    assert out.intent["intent_name"] == "chat"
    rows = (await db_session.execute(text(
        "SELECT action, after_json FROM audit_log WHERE target_id='g-shadow' ORDER BY id"
    ))).all()
    actions = [r[0] for r in rows]
    assert "intent_trace" in actions
    assert "task_state" not in actions
    trace = json.loads(next(r[1] for r in rows if r[0] == "intent_trace"))
    assert trace["phase"] == "shadow"
    assert trace["intent_name"] == "chat"
    assert "shadow 模式未运行意图分类" in trace["reason"]
    assert trace["final_route"] == []  # agent 没起工作流就不派发


@pytest.mark.asyncio
async def test_workflow_missing_slots_is_clarified_even_in_shadow(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run_with_workflow)

    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="写一个登录页面", mode="dry_run", group_id="g-slot"),
    )

    assert out.workflow_starts == []
    assert "目标文件名" in out.reply


@pytest.mark.asyncio
async def test_main_chat_history_isolated_by_actor(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)

    await agent_chat_service.chat(
        db_session, AgentChatIn(message="Joe 的消息", mode="dry_run"),
        actor_ref="user:Joe",
    )
    await agent_chat_service.chat(
        db_session, AgentChatIn(message="Joe123 的消息", mode="dry_run"),
        actor_ref="user:Joe123",
    )
    await db_session.commit()

    joe = await agent_chat_service.get_history(db_session, "ungrouped", actor_ref="user:Joe")
    joe123 = await agent_chat_service.get_history(db_session, "ungrouped", actor_ref="user:Joe123")
    shared = await agent_chat_service.get_history(db_session, "ungrouped")

    assert any("Joe 的消息" in m.text for m in joe.messages)
    assert not any("Joe123 的消息" in m.text for m in joe.messages)
    assert any("Joe123 的消息" in m.text for m in joe123.messages)
    assert not any("Joe 的消息" in m.text for m in joe123.messages)
    assert len(shared.messages) >= 4


@pytest.mark.asyncio
async def test_active_mode_writes_task_state_and_route(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(settings, "intent_clarification_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="把内容写入 resume.html", mode="dry_run", group_id="g-active"),
    )
    assert out.intent["phase"] == "active"
    state = await task_state_service.load(db_session, "g-active")
    assert state["active_task"] == "artifact_task"
    assert state["known_slots"]["target_file"] == "resume.html"
    rows = (await db_session.execute(text(
        "SELECT after_json FROM audit_log WHERE action='intent_trace' AND target_id='g-active'"
    ))).scalars().all()
    assert rows
    trace = json.loads(rows[-1])
    assert trace["phase"] == "active"
    assert "default" in trace["final_route"]


@pytest.mark.asyncio
async def test_task_state_supplies_coreference_slot(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    await task_state_service.save(
        db_session, "g-coref", active_task="stock_analysis",
        known_slots={"symbol": "600519"}, pending_slots=[],
    )
    await db_session.commit()
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="这支股票现在能买吗", mode="dry_run", group_id="g-coref"),
    )
    assert out.intent["intent_name"] == "stock_analysis"
    trace = (await db_session.execute(text(
        "SELECT after_json FROM audit_log WHERE action='intent_trace' AND target_id='g-coref'"
    ))).scalars().first()
    slots = json.loads(trace)["slots"]
    assert slots["symbol"]["value"] == "600519"
    assert slots["symbol"]["source"] == "context"


@pytest.mark.asyncio
async def test_clarification_skips_workflow(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(settings, "intent_clarification_enabled", True)
    called = []

    async def fake_launch(session, **kwargs):
        called.append(kwargs)
        return {"run_id": "should-not-happen"}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    from app.services import workflow_chat_service
    monkeypatch.setattr(workflow_chat_service, "launch", fake_launch)
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="分析洋河股份今天是否适合买入", mode="live", group_id="g-clarify"),
    )
    assert out.workflow_starts == []
    assert "symbol" in out.reply
    assert called == []
