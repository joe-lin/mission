"""聊天窗口会话目录持久化：app_config append-only 投影与 API（零新增表）。"""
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
            "DELETE FROM audit_log WHERE target_type='app_config' "
            "AND target_id LIKE 'chat_session:%'"
        ))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_save_list_rename_pin_and_delete(db_session):
    a = await chat_repo.save_chat_session(
        db_session, session_id="chat-a", name="新会话",
        agent_id="analyst", agent_name="股票分析师",
        created_at=1000, updated_at=1000, actor_ref="user-a",
    )
    b = await chat_repo.save_chat_session(
        db_session, session_id="chat-b", name="与 PM 对话",
        created_at=2000, updated_at=2000, actor_ref="user-a",
    )
    assert a["owner_ref"] == "user-a"
    assert [s["session_id"] for s in await chat_repo.list_chat_sessions(db_session, "user-a")] == [
        "chat-b", "chat-a"
    ]

    # 重命名 + 置顶：追加新快照，后行覆盖前行
    await chat_repo.save_chat_session(
        db_session, session_id="chat-a", name="NVDA 分析",
        agent_id="analyst", agent_name="股票分析师",
        pinned=True, created_at=1000, updated_at=3000, actor_ref="user-a",
    )
    listed = await chat_repo.list_chat_sessions(db_session, "user-a")
    assert [(s["session_id"], s["name"], s["pinned"]) for s in listed] == [
        ("chat-a", "NVDA 分析", True), ("chat-b", "与 PM 对话", False)
    ]
    assert (await chat_repo.get_chat_session(db_session, "chat-a", actor_ref="user-a"))["name"] == "NVDA 分析"

    assert await chat_repo.delete_chat_session(db_session, "chat-a", actor_ref="user-a") is True
    assert await chat_repo.get_chat_session(db_session, "chat-a", actor_ref="user-a") is None
    assert [s["session_id"] for s in await chat_repo.list_chat_sessions(db_session, "user-a")] == ["chat-b"]
    assert await chat_repo.delete_chat_session(db_session, "chat-a", actor_ref="user-a") is False


@pytest.mark.asyncio
async def test_catalog_owner_isolation(db_session):
    await chat_repo.save_chat_session(
        db_session, session_id="chat-a", name="A 的会话", actor_ref="user-a"
    )
    assert await chat_repo.get_chat_session(db_session, "chat-a", actor_ref="user-b") is None
    assert await chat_repo.list_chat_sessions(db_session, "user-b") == []
    assert await chat_repo.delete_chat_session(db_session, "chat-a", actor_ref="user-b") is False


@pytest.mark.asyncio
async def test_admin_principal_cannot_see_others_catalog(db_session):
    """回归：会话目录是个人对话元数据，config:global 不得走 _scoped_stmt 的 admin 全量旁路。"""
    from app.core.principal import Principal, principal_scope

    await chat_repo.save_chat_session(
        db_session, session_id="chat-a", name="A 的会话", actor_ref="user-a"
    )
    admin = Principal(
        kind="user", id="admin-sub", actor_ref="user:admin-sub",
        scopes=frozenset({"config:global"}),
    )
    token = principal_scope.bind(admin)
    try:
        assert await chat_repo.list_chat_sessions(db_session, "user:admin-sub") == []
    finally:
        principal_scope.reset(token)
    # 本人仍可见
    assert [s["session_id"] for s in await chat_repo.list_chat_sessions(db_session, "user-a")] == ["chat-a"]


@pytest.mark.asyncio
async def test_api_crud_and_owner_guard(app_client, db_session, monkeypatch):
    import app.api.v1.agents as agents_api

    monkeypatch.setattr(agents_api, "server_actor_ref", lambda _req: "user-a")
    r = await app_client.post("/api/v1/agents/chat/sessions", json={
        "session_id": "chat-a", "name": "新会话", "agent_id": "analyst",
        "agent_name": "股票分析师", "created_at": 1000, "updated_at": 1000,
    })
    assert r.status_code == 200, r.text
    assert r.json()["data"]["session"]["owner_ref"] == "user-a"

    r = await app_client.get("/api/v1/agents/chat/sessions")
    assert r.status_code == 200
    assert [s["session_id"] for s in r.json()["data"]["sessions"]] == ["chat-a"]

    r = await app_client.put("/api/v1/agents/chat/sessions/chat-a", json={
        "name": "NVDA 分析", "pinned": True, "updated_at": 2000,
    })
    assert r.status_code == 200, r.text
    updated = r.json()["data"]["session"]
    assert updated["name"] == "NVDA 分析"
    assert updated["pinned"] is True
    assert updated["agent_id"] == "analyst"  # 未提交字段保持原值

    monkeypatch.setattr(agents_api, "server_actor_ref", lambda _req: "user-b")
    assert (await app_client.get("/api/v1/agents/chat/sessions")).json()["data"]["sessions"] == []
    assert (await app_client.put("/api/v1/agents/chat/sessions/chat-a", json={"name": "篡改"})).status_code == 404
    assert (await app_client.delete("/api/v1/agents/chat/sessions/chat-a")).status_code == 404

    monkeypatch.setattr(agents_api, "server_actor_ref", lambda _req: "user-a")
    r = await app_client.delete("/api/v1/agents/chat/sessions/chat-a")
    assert r.status_code == 200
    assert r.json()["data"]["deleted"] is True
    assert (await app_client.get("/api/v1/agents/chat/sessions")).json()["data"]["sessions"] == []


@pytest.mark.asyncio
async def test_api_rejects_invalid_payload(app_client, db_session, monkeypatch):
    import app.api.v1.agents as agents_api

    monkeypatch.setattr(agents_api, "server_actor_ref", lambda _req: "user-a")
    r = await app_client.post("/api/v1/agents/chat/sessions", json={
        "session_id": "chat-a", "unknown_field": 1,
    })
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_deleted_session_cannot_be_resurrected_by_upsert(db_session):
    """回归：墓碑不可被普通 upsert 复活（在途回复的预览持久化曾把已删会话写回目录）。"""
    await chat_repo.save_chat_session(db_session, session_id="chat-a", name="A", actor_ref="user-a")
    assert await chat_repo.delete_chat_session(db_session, "chat-a", actor_ref="user-a") is True

    out = await chat_repo.save_chat_session(
        db_session, session_id="chat-a", name="A", preview="迟到的回复预览", actor_ref="user-a",
    )
    assert out["status"] == "deleted"                          # 返回墓碑视图，不写新 active 行
    assert await chat_repo.get_chat_session(db_session, "chat-a", actor_ref="user-a") is None
    assert await chat_repo.list_chat_sessions(db_session, "user-a") == []
