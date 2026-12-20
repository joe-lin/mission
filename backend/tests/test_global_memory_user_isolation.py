"""全局记忆按用户严格隔离：每个用户独立，不共享历史空 actor_ref 行。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import scope
from app.repositories import chat_repo
from app.services import memory_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='app_config' "
            "AND action='global_memory' AND actor_ref IN "
            "('','user:A','user:B','user:new','user:apiA','user:apiB')"
        ))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_strict_memory_ignores_legacy_global_row(db_session):
    # 隔离改造前的遗留全局行（空 actor_ref）。
    await chat_repo.insert_global_memory(
        db_session, "Joe 的旧全局记忆", version=50, actor_ref="",
    )
    # 用户 A、B 各自的记忆。
    await chat_repo.insert_global_memory(
        db_session, "A 的私有记忆", version=1, actor_ref="user:A",
    )
    await chat_repo.insert_global_memory(
        db_session, "B 的私有记忆", version=1, actor_ref="user:B",
    )
    await db_session.commit()

    token_a = scope.set_actor_ref("user:A")
    try:
        a = await memory_service.get_memory(db_session, "user:A")
        a_recall = await memory_service.recall_text(db_session, actor_ref="user:A")
    finally:
        scope.reset_actor_ref(token_a)
    assert a.text == "A 的私有记忆"
    assert "Joe" not in a_recall
    assert "A 的私有记忆" in a_recall

    token_b = scope.set_actor_ref("user:B")
    try:
        b = await memory_service.get_memory(db_session, "user:B")
    finally:
        scope.reset_actor_ref(token_b)
    assert b.text == "B 的私有记忆"

    # 全新用户看不到任何遗留全局记忆。
    blank = await memory_service.get_memory(db_session, "user:new")
    assert blank.text == ""
    assert blank.version == 0


@pytest.mark.asyncio
async def test_save_memory_is_per_user_and_version_independent(db_session):
    await memory_service.save_memory(
        db_session, "A v1", actor_ref="user:A",
    )
    await memory_service.save_memory(
        db_session, "A v2", actor_ref="user:A",
    )
    await memory_service.save_memory(
        db_session, "B v1", actor_ref="user:B",
    )

    a = await memory_service.get_memory(db_session, "user:A")
    b = await memory_service.get_memory(db_session, "user:B")
    assert a.text == "A v2" and a.version == 2
    assert b.text == "B v1" and b.version == 1


@pytest.mark.asyncio
async def test_api_memory_is_user_scoped(app_client, monkeypatch, db_session):
    from app.api.v1 import memory as memory_api

    # 模拟两个登录用户：server_actor_ref 按当前注入的用户返回稳定 actor_ref。
    current = {"actor": "user:apiA"}

    def fake_ctx(request):
        return current["actor"], "req-1"

    monkeypatch.setattr(memory_api, "_ctx", fake_ctx)

    r = await app_client.put("/api/v1/memory", json={"text": "A 通过 API 写入"})
    assert r.status_code == 200, r.text
    r = await app_client.get("/api/v1/memory")
    assert r.json()["data"]["text"] == "A 通过 API 写入"

    current["actor"] = "user:apiB"
    r = await app_client.get("/api/v1/memory")
    assert r.json()["data"].get("text", "") == ""

