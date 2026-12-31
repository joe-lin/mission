"""主聊里自动化任务请求的确定性创建链路（回归：定时请求被工作流派发吞掉）。

场景：用户在单聊里对某 agent 说「创建一个每天9点执行的自动化任务」，agent
误把它派发成产物工作流（workflow_starts 非空），旧兜底因 `not workflow_starts`
不成立被跳过，结果只有文字承诺、没有真正落库。现在把 timer 判定提到派发前，
命中定时意图即撤销工作流派发并确定性创建 timer（归属当前用户）。
"""
import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import settings
from app.schemas.agent_catalog import AgentChatIn
from app.services import agent_chat_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='timer' "
            "AND target_id LIKE 'agent-flow-%'"
        ))
        await s.commit()
        yield s


async def _fake_run_misdispatch(prompt, mode, **kwargs):
    """模拟 agent 把定时请求误派发成工作流，且只给文字承诺、未调用 timer_create。"""
    return ("好的，我来帮你安排一个每天9点执行的自动化任务。", None, {
        "workflow_starts": [{
            "workflow_id": "default",
            "request": "创建一个每天9点执行的自动化任务",
        }],
    })


@pytest.mark.asyncio
async def test_timer_request_preempts_misdispatched_workflow(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run_misdispatch)

    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(
            message="创建一个每天9点执行的自动化任务", mode="live",
            agent_id="any-agent", group_id="g-timer-flow",
        ),
        actor_ref="user:timer-owner", request_id="req-timer-flow",
    )

    # 定时请求撤销误派发的工作流，不启动产物工作流。
    assert out.workflow_starts == []
    # 回复被替换为确定性创建确认，而不是 agent 的文字承诺。
    assert "周期任务" in out.reply and "09:00:00" in out.reply

    rows = (await db_session.execute(text(
        "SELECT target_id, actor_ref, after_json FROM audit_log "
        "WHERE target_type='timer' AND action='timer_set' AND target_id LIKE 'agent-flow-%'"
        " OR (target_type='timer' AND action='timer_set' AND actor_ref='user:timer-owner' "
        "     AND after_json LIKE '%每天9点%')"
    ))).all()
    assert len(rows) >= 1
    timer_row = rows[0]
    assert timer_row[1] == "user:timer-owner"  # 归属当前登录用户
    data = json.loads(timer_row[2])
    assert data["kind"] == "schedule"
    assert data["interval_s"] == 86400
    # 存储约定：due_at 落 UTC（561c5fe 起）；本地时区转回后应命中「9点」。
    from tools.timer_tool import format_due_at_local
    assert "09:00:00" in format_due_at_local(data["due_at"])


async def _fake_run_plain(prompt, mode, **kwargs):
    return ("我可以帮你安排，请告诉我具体任务内容。", None, {})


@pytest.mark.asyncio
async def test_timer_request_without_workflow_creates_timer(db_session, monkeypatch):
    """agent 只给文字承诺、未派发任何工具时，服务端兜底也要落库。"""
    monkeypatch.setattr(settings, "intent_router_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run_plain)

    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="每天9点提醒我喝水", mode="live", group_id="g-timer-plain"),
        actor_ref="user:timer-plain", request_id="req-timer-plain",
    )

    assert "周期任务" in out.reply
    rows = (await db_session.execute(text(
        "SELECT actor_ref, after_json FROM audit_log "
        "WHERE target_type='timer' AND action='timer_set' AND actor_ref='user:timer-plain'"
    ))).all()
    assert len(rows) >= 1
    data = json.loads(rows[0][1])
    assert data["kind"] == "schedule"
    assert data["interval_s"] == 86400
