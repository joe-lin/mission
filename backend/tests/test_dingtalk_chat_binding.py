"""聊天窗口 session ↔ 钉钉会话绑定：双向投影、独占、解绑墓碑与 API（零新增表）。"""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import chat_repo


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='app_config' AND target_id LIKE :pat"
        ), {"pat": "dingtalk_%binding:%"})
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_bind_creates_forward_and_reverse_projections(db_session):
    binding = await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="dingtalk:cidA",
        bot_id="monitor-bot", mode="assist", actor_ref="user-a",
    )
    assert binding["conversation_id"] == "cidA"
    assert binding["channel"] == "dingtalk:cidA"
    assert binding["mode"] == "assist"
    assert binding["owner_ref"] == "user-a"

    fwd = await chat_repo.get_dingtalk_chat_binding(db_session, "chat-a", actor_ref="user-a")
    rev = await chat_repo.get_dingtalk_chat_binding_by_conversation(db_session, "cidA")
    assert fwd == binding
    assert rev == binding

    # 幂等重复绑定不产生新绑定对象
    again = await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA",
        bot_id="monitor-bot", mode="assist", actor_ref="user-a",
    )
    assert again == binding

    listed = await chat_repo.list_dingtalk_chat_bindings(db_session, actor_ref="user-a")
    assert [b["session_id"] for b in listed] == ["chat-a"]


@pytest.mark.asyncio
async def test_conversation_is_exclusive_across_sessions(db_session):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    with pytest.raises(ValueError, match="conversation_already_bound"):
        await chat_repo.bind_dingtalk_chat_session(
            db_session, session_id="chat-b", conversation_id="cidA", actor_ref="user-b"
        )
    assert await chat_repo.get_dingtalk_chat_binding(db_session, "chat-b") is None


@pytest.mark.asyncio
async def test_unbind_writes_tombstone_on_both_sides(db_session):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    assert await chat_repo.unbind_dingtalk_chat_session(
        db_session, "chat-a", actor_ref="user-a"
    ) is True
    assert await chat_repo.get_dingtalk_chat_binding(db_session, "chat-a", actor_ref="user-a") is None
    assert await chat_repo.get_dingtalk_chat_binding_by_conversation(db_session, "cidA") is None
    assert await chat_repo.unbind_dingtalk_chat_session(
        db_session, "chat-a", actor_ref="user-a"
    ) is False

    # 解绑后另一会话可重新占用该钉钉会话
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-b", conversation_id="cidA", actor_ref="user-b"
    )
    rev = await chat_repo.get_dingtalk_chat_binding_by_conversation(db_session, "cidA")
    assert rev["session_id"] == "chat-b"


@pytest.mark.asyncio
async def test_binding_owner_isolation(db_session):
    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    assert await chat_repo.get_dingtalk_chat_binding(db_session, "chat-a", actor_ref="user-b") is None
    assert await chat_repo.list_dingtalk_chat_bindings(db_session, actor_ref="user-b") == []
    assert await chat_repo.list_dingtalk_chat_bindings(db_session, actor_ref="user-a") != []


@pytest.mark.asyncio
async def test_api_bind_list_unbind_and_recent_channels(app_client, db_session, monkeypatch):
    import app.api.v1.runtime_ops as runtime_ops

    monkeypatch.setattr(runtime_ops, "server_actor_ref", lambda _req: "user-a")
    await chat_repo.save_dingtalk_session_webhook(
        db_session, "cidA", "https://oapi.dingtalk.com/robot/send?access_token=SECRET",
        meta={"title": "产品讨论群", "chat_type": "2", "last_sender": "乔", "last_text": "帮我总结一下"},
        actor_ref="dingtalk-stream",
    )

    r = await app_client.post("/api/v1/runtime/dingtalk/chat-bindings", json={
        "session_id": "chat-a", "conversation_id": "cidA", "mode": "relay",
    })
    assert r.status_code == 200, r.text
    assert r.json()["data"]["binding"]["owner_ref"] == "user-a"

    r = await app_client.get("/api/v1/runtime/dingtalk/chat-bindings")
    assert r.status_code == 200
    assert [b["session_id"] for b in r.json()["data"]["bindings"]] == ["chat-a"]

    r = await app_client.get("/api/v1/runtime/dingtalk/chat-bindings/chat-a")
    assert r.status_code == 200
    assert r.json()["data"]["binding"]["conversation_id"] == "cidA"

    r = await app_client.get("/api/v1/runtime/dingtalk/recent-channels")
    assert r.status_code == 200
    channels = r.json()["data"]["channels"]
    assert channels[0]["conversation_id"] == "cidA"
    assert channels[0]["bound"] is True
    # 入站元信息透出，供前端「群名联想」（openworker ChannelPicker 式体验）
    assert channels[0]["title"] == "产品讨论群"
    assert channels[0]["chat_type"] == "2"
    assert channels[0]["last_text"] == "帮我总结一下"
    assert "SECRET" not in r.text

    r = await app_client.get("/api/v1/runtime/dingtalk/status")
    assert r.status_code == 200
    assert r.json()["data"]["active_bindings"] >= 1

    r = await app_client.delete("/api/v1/runtime/dingtalk/chat-bindings/chat-a")
    assert r.status_code == 200
    assert r.json()["data"]["unbound"] is True
    r = await app_client.get("/api/v1/runtime/dingtalk/chat-bindings/chat-a")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_api_conflict_when_conversation_bound_by_other_user(app_client, db_session, monkeypatch):
    import app.api.v1.runtime_ops as runtime_ops

    await chat_repo.bind_dingtalk_chat_session(
        db_session, session_id="chat-a", conversation_id="cidA", actor_ref="user-a"
    )
    monkeypatch.setattr(runtime_ops, "server_actor_ref", lambda _req: "user-b")
    r = await app_client.post("/api/v1/runtime/dingtalk/chat-bindings", json={
        "session_id": "chat-b", "conversation_id": "cidA",
    })
    assert r.status_code == 409, r.text


@pytest.mark.asyncio
async def test_api_rejects_invalid_mode(app_client, db_session, monkeypatch):
    import app.api.v1.runtime_ops as runtime_ops

    monkeypatch.setattr(runtime_ops, "server_actor_ref", lambda _req: "user-a")
    r = await app_client.post("/api/v1/runtime/dingtalk/chat-bindings", json={
        "session_id": "chat-a", "conversation_id": "cidA", "mode": "broadcast",
    })
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_group_conversations_list_dingtalk_unbound(app_client, db_session):
    """未绑定 chat session 的钉钉对话也要在「群聊」列表可见（含群名与预览）。"""
    from app.services import chat_core

    await chat_repo.save_dingtalk_session_webhook(
        db_session, "cidGroup", "https://oapi.dingtalk.com/robot/send?access_token=SECRET2",
        meta={"title": "产品讨论群", "chat_type": "2", "last_sender": "乔", "last_text": "新消息"},
        actor_ref="dingtalk-stream",
    )
    await chat_core.record_turns(
        db_session, group_id="dingtalk:cidGroup", event_id=None,
        actor_ref="dingtalk-stream", request_id="req-g1",
        user_text="帮我总结一下", reply_text="好的，总结如下…",
    )
    await chat_core.record_turns(
        db_session, group_id="dingtalk:cidGroup", event_id=None,
        actor_ref="dingtalk-stream", request_id="req-g2",
        user_text="再看看股票", reply_text="收到",
    )
    await db_session.commit()

    r = await app_client.get("/api/v1/agents/chat/groups")
    assert r.status_code == 200, r.text
    groups = r.json()["data"]["groups"]
    g = next((x for x in groups if x["id"] == "dingtalk:cidGroup"), None)
    assert g is not None
    assert g["teamName"] == "产品讨论群"           # 群名来自入站元信息
    assert g["preview"] == "再看看股票"             # 预览取最近一条用户消息
    assert g["messages"] == 4                       # 两轮 user+assistant 共 4 行
    assert "SECRET" not in r.text                   # webhook 仍不外泄
