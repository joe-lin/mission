"""两条聊天入口合并到共享 core 后的契约测试（service 层，绕过 HTTP 鉴权）。

覆盖：
- prompt 构造口径统一（普通/人设/访谈/CLI 工具许可）；
- 消息审计 action/target 契约（group_chat_turn + group_id 分桶）；
- 事件追问与主聊天历史分桶隔离；
- chat_service 委托主链路 + event_action("chat") 步骤记录 + brief 透传。
"""
import pytest


def test_event_group_id_isolated_from_main():
    from app.services.chat_service import EVENT_GROUP_PREFIX, event_group_id
    assert event_group_id("evt-42") == "event:evt-42"
    assert EVENT_GROUP_PREFIX == "event:"
    assert event_group_id("evt-42") != "ungrouped"
    assert event_group_id("evt-42") != "event:evt-43"


def test_build_chat_prompt_plain_has_no_structured_output():
    from app.services.chat_core import build_chat_prompt
    p = build_chat_prompt(
        mode="live", message="你好", model_name="gpt-x",
    )
    assert "普通聊天模式" in p
    assert "【用户消息】\n你好" in p
    assert "结构化 JSON" not in p or "禁止" in p


def test_build_chat_prompt_persona_injects_role():
    from app.services.chat_core import build_chat_prompt
    p = build_chat_prompt(
        mode="live", message="@engineer 怎么看", persona="你是资深工程师",
        agent_name="engineer",
    )
    assert "你是资深工程师" in p
    assert "engineer" in p


def test_build_chat_prompt_adapter_bound_adds_tool_permission():
    from app.services.chat_core import build_chat_prompt
    base = build_chat_prompt(mode="live", message="帮我联网查一下")
    with_tool = build_chat_prompt(
        mode="live", message="帮我联网查一下", adapter_bound=True,
    )
    assert "工具执行许可" not in base
    assert "工具执行许可" in with_tool


@pytest.mark.asyncio
async def test_record_turns_writes_group_chat_turn_with_event_id(app_client):
    from models import AsyncSessionFactory
    from app.repositories import audit_repo
    from app.services import chat_core

    group_id = "event:test-core-turns"
    async with AsyncSessionFactory() as session:
        await chat_core.record_turns(
            session,
            group_id=group_id, event_id="test-core-turns",
            actor_ref="tester", request_id="req-core",
            user_text="追问内容", reply_text="追问回复", agent_id="engineer",
        )
        await session.commit()
    async with AsyncSessionFactory() as session:
        rows = await audit_repo.list_group_chat_history(session, group_id)
    mine = [r for r in rows if r.request_id == "req-core"]
    assert len(mine) == 2
    assert {r.after_json and __import__("json").loads(r.after_json)["role"] for r in mine} == {
        "user", "assistant"
    }
    for r in mine:
        assert r.event_id == "test-core-turns"
        assert r.action == "group_chat_turn"
        assert r.target_id == group_id
    # 清理
    from sqlalchemy import text
    async with AsyncSessionFactory() as session:
        await session.execute(text("DELETE FROM audit_log WHERE request_id = :r"), {"r": "req-core"})
        await session.commit()


@pytest.mark.asyncio
async def test_user_turn_persisted_before_llm_finishes(monkeypatch):
    """LLM 中断/超时时用户提问已落账，切页重挂载读历史不会丢失该问题。"""
    import json
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from models import AsyncSessionFactory
    from app.schemas.agent_catalog import AgentChatIn
    from app.services import agent_chat_service

    async def _boom(*args, **kwargs):
        raise RuntimeError("LLM down")

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _boom)
    Session = async_sessionmaker(AsyncSessionFactory.kw["bind"], expire_on_commit=False)
    async with Session() as session:
        with pytest.raises(RuntimeError, match="LLM down"):
            await agent_chat_service.chat(
                session, AgentChatIn(message="NVDA 股票分析"),
                actor_ref="tester", request_id="req-early-user",
            )
    async with AsyncSessionFactory() as session:
        rows = (await session.execute(text(
            "SELECT after_json FROM audit_log WHERE request_id = 'req-early-user' "
            "AND action = 'group_chat_turn'"
        ))).scalars().all()
    payloads = [json.loads(r) for r in rows]
    assert any(p.get("role") == "user" and p.get("text") == "NVDA 股票分析" for p in payloads)
    assert not any(p.get("role") == "assistant" for p in payloads)
    async with AsyncSessionFactory() as session:
        await session.execute(text("DELETE FROM audit_log WHERE request_id = 'req-early-user'"))
        await session.commit()


@pytest.mark.asyncio
async def test_chat_service_delegates_and_records_event_action(monkeypatch):
    """chat_service.chat 必须：委托主链路（含 allow_brief=True）+ 写 event_action。"""
    from app.schemas.agent_catalog import AgentChatOut
    from app.schemas.chat import ChatTurnIn, TopicBrief
    from app.services import chat_service

    seen = {}

    async def fake_get_event(session, event_id):
        return type("Ev", (), {"status": "done"})()

    async def fake_agent_chat(session, body, **kwargs):
        seen["body"] = body
        seen["kwargs"] = kwargs
        return AgentChatOut(
            reply="已回答", agent_id=body.agent_id, agent_name="engineer",
            token_usage={"topic_brief": {
                "readiness": True, "topic": "需求", "goals": ["做一个页面"],
                "open_questions": [],
            }},
        )

    recorded = {}

    async def fake_record(session, **kwargs):
        recorded.update(kwargs)

    monkeypatch.setattr(chat_service.event_repo, "get_event", fake_get_event)
    monkeypatch.setattr(
        "app.services.agent_chat_service.chat", fake_agent_chat,
    )
    monkeypatch.setattr(chat_service.event_action_repo, "record", fake_record)

    class DummySession:
        async def commit(self):
            pass

    body = ChatTurnIn(
        text="追问一下", agent_id="engineer", session_id="dingtalk:cid-1",
        actor_ref="dingtalk-stream", request_id="req-evt",
    )
    out = await chat_service.chat(DummySession(), "evt-42", body)

    assert out.reply == "已回答"
    assert out.event_id == "evt-42"
    assert out.brief and isinstance(out.brief, TopicBrief)
    assert out.brief.topic == "需求"
    # 委托契约：group_id 走 event 分桶，allow_brief=True 保留 brief 解析
    assert seen["body"].group_id == "event:evt-42"
    assert seen["body"].message == "追问一下"
    assert seen["kwargs"]["allow_brief"] is True
    # 事件步骤记录
    assert recorded["event_id"] == "evt-42"
    assert recorded["action"] == "chat"
    assert recorded["detail"]["reply"] == "已回答"
