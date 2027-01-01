"""聊天窗口 session 绑定钉钉会话后的入站监听与出站同步（端到端链路，零新增表）。"""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.channels.dingtalk import DeliveryResult, DingtalkChannel
from app.repositories import chat_repo
from app.schemas.agent_catalog import AgentChatIn
from app.services import agent_chat_service, dingtalk_stream


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action IN "
            "('group_chat_turn','dingtalk_chat_delivery','dingtalk_state','allowlist_config') "
            "OR (target_type='app_config' AND target_id LIKE 'dingtalk_%binding:%')"
        ))
        await s.commit()
        yield s


def _event(text: str, chat_id: str = "cidA", *, webhook: str = "") -> dingtalk_stream.InboundEvent:
    return dingtalk_stream.InboundEvent(
        text=text, chat_id=chat_id, user_id="u1", user_name="监控机器人",
        message_id="msg-1", session_webhook=webhook,
    )


async def _fake_run(prompt, mode, **kwargs):
    return ("已收到并处理", None, {})


@pytest.mark.asyncio
async def test_relay_inbound_writes_to_bound_chat_session(db_session, monkeypatch):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA",
        mode="relay", actor_ref="user-a",
    )
    # relay 绝不调用 LLM
    def _boom(*args, **kwargs):
        raise AssertionError("relay 模式不得触发 Agent 回复")

    monkeypatch.setattr(agent_chat_service, "chat", _boom)
    reply = await dingtalk_stream.client._route(_event("告警：CPU 95%"), "msg-1")
    assert reply == ""

    out = await agent_chat_service.get_history(
        db_session, "ungrouped", chat_session_id="chat-a", actor_ref="user-a"
    )
    assert len(out.messages) == 1
    msg = out.messages[0]
    assert msg.role == "user"
    assert msg.text == "告警：CPU 95%"
    assert msg.source == "dingtalk"
    assert msg.source_user_name == "监控机器人"
    assert msg.source_conversation_id == "cidA"


@pytest.mark.asyncio
async def test_assist_inbound_uses_binding_owner_and_session(db_session, monkeypatch):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA",
        mode="assist", actor_ref="user-a",
    )
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    seen: dict = {}
    original = agent_chat_service.chat

    async def spy(session, body, **kwargs):
        seen["session_id"] = body.session_id
        seen["actor_ref"] = kwargs.get("actor_ref")
        seen["source"] = body.source
        return await original(session, body, **kwargs)

    monkeypatch.setattr(agent_chat_service, "chat", spy)
    reply = await dingtalk_stream.client._route(_event("帮我看下日志"), "msg-1")
    assert reply == "已收到并处理"
    assert seen == {"session_id": "chat-a", "actor_ref": "user-a", "source": "dingtalk"}

    out = await agent_chat_service.get_history(
        db_session, "ungrouped", chat_session_id="chat-a", actor_ref="user-a"
    )
    assert [m.role for m in out.messages] == ["user", "assistant"]
    assert [m.source for m in out.messages] == ["dingtalk", ""]


@pytest.mark.asyncio
async def test_outbound_sync_hits_only_bound_webhook(db_session, monkeypatch):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA",
        mode="relay", actor_ref="user-a",
    )
    await chat_repo.save_dingtalk_session_webhook(
        db_session, "cidA", "https://oapi.dingtalk.com/robot/send?access_token=TOKEN_A",
        actor_ref="dingtalk-stream",
    )
    await chat_repo.save_dingtalk_session_webhook(
        db_session, "cidOther", "https://oapi.dingtalk.com/robot/send?access_token=TOKEN_OTHER",
        actor_ref="dingtalk-stream",
    )
    posts: list[str] = []

    def fake_post(self, webhook, secret, text, *, msgtype, timeout):
        posts.append(webhook)
        return DeliveryResult(self.name, True)

    monkeypatch.setattr(DingtalkChannel, "_post", fake_post)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)

    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="你好", mode="dry_run", session_id="chat-a"),
        actor_ref="user-a", request_id="req-1",
    )
    assert out.dingtalk_delivery["delivered"] is True
    assert out.dingtalk_delivery["conversation_id"] == "cidA"
    assert len(posts) == 1
    assert "TOKEN_A" in posts[0]
    assert "TOKEN_OTHER" not in posts[0]


@pytest.mark.asyncio
async def test_outbound_sync_no_session_webhook_never_falls_back(db_session, monkeypatch):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    await chat_repo.save_dingtalk_session_webhook(
        db_session, "cidOther", "https://oapi.dingtalk.com/robot/send?access_token=TOKEN_OTHER",
        actor_ref="dingtalk-stream",
    )
    posts: list[str] = []

    def fake_post(self, webhook, secret, text, *, msgtype, timeout):
        posts.append(webhook)
        return DeliveryResult(self.name, True)

    monkeypatch.setattr(DingtalkChannel, "_post", fake_post)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)

    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="你好", mode="dry_run", session_id="chat-a"),
        actor_ref="user-a", request_id="req-2",
    )
    assert out.dingtalk_delivery == {
        "conversation_id": "cidA", "mode": "relay",
        "delivered": False, "error": "no_session_webhook",
    }
    assert posts == []


@pytest.mark.asyncio
async def test_allowlist_empty_denies_even_bound_conversation(db_session, monkeypatch):
    import settings

    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    monkeypatch.setattr(settings, "dingtalk_allow_all_users", False)
    await chat_repo.save_dingtalk_allowlist(
        db_session, user_ids=[], chat_ids=[], allow_all=False, actor_ref="test"
    )
    await dingtalk_stream.client._handle(_event("告警：CPU 95%"))
    out = await agent_chat_service.get_history(
        db_session, "ungrouped", chat_session_id="chat-a", actor_ref="user-a"
    )
    assert out.messages == []


def test_dingtalk_worker_principal_grants_tool_call():
    """回归：dingtalk 入站链路绑定 worker Principal 后，对话工具门禁不再 fail-closed。"""
    from agent.runtime import tool_registry
    from app.contracts import get_permission_provider
    from app.core.principal import principal_scope
    from app.services.dingtalk_stream import DingtalkStreamClient

    assert principal_scope.current() is None
    token = DingtalkStreamClient._bind_worker_principal()
    try:
        p = principal_scope.current()
        assert p is not None
        assert p.has_scope("tool:call") and p.has_scope("workflow:dry_run")
        manifest = tool_registry.get_manifest("web_search", "tool")
        verdict = get_permission_provider().check_capability(
            manifest, ["web_search"], mode="live", principal=p,
        )
        assert verdict.allowed, verdict.reason
    finally:
        principal_scope.reset(token)
