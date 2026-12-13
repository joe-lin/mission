"""P0 能力建设测试：共享会话 / MCP 工具桥接 / outbox 闭环。

全部用本地临时库与 mock，不触发真实外部发布或 MCP server。
"""
import pytest

from agent.tools import mcp_client
from app.core import auth_session


def test_mcp_tool_name_sanitized_and_bounded():
    name = mcp_client.tool_name("my/server.v1", "read-file")
    assert name.startswith("mcp__my_server_v1__read-file")
    assert len(name) <= 64
    assert all(c.isalnum() or c in "_-" for c in name)


def test_mcp_resolve_env(monkeypatch):
    monkeypatch.setenv("P0_TEST_TOKEN", "abc123")
    cfg = {
        "env": {"TOKEN": "${P0_TEST_TOKEN}", "MISSING": "${P0_NO_SUCH}"},
        "args": ["${P0_TEST_TOKEN}", "plain"],
    }
    out = mcp_client.resolve_env(cfg)
    assert out["env"]["TOKEN"] == "abc123"
    assert out["env"]["MISSING"] == "${P0_NO_SUCH}"
    assert out["args"] == ["abc123", "plain"]


@pytest.mark.asyncio
async def test_shared_session_roundtrip(migrated_engine, monkeypatch):
    """会话写入后从新的加载路径可读，验证不依赖进程内字典。"""
    # 让 auth_session 的同步 engine 指向测试库（SYNC_DB_URI 由 settings 决定，
    # 这里直接替换模块级 engine/sessionmaker）。
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    sync_url = str(migrated_engine.url).replace("+aiosqlite", "")
    eng = create_engine(sync_url, connect_args={"check_same_thread": False})
    monkeypatch.setattr(auth_session, "_engine", eng)
    monkeypatch.setattr(auth_session, "_SyncSession", sessionmaker(bind=eng, expire_on_commit=False))

    sid = auth_session.issue_sid()
    assert auth_session._load(sid) is not None

    root = auth_session.get_or_create(sid)
    root["user"] = {"sub": "u1", "actor_ref": "user:u1"}
    root.setdefault("logto", {})["access_token"] = "tok"
    auth_session.save(sid, root)

    # 重新加载（模拟另一个 worker 的全新进程内状态）
    loaded = auth_session._load(sid)
    assert loaded["user"]["sub"] == "u1"
    assert loaded["logto"]["access_token"] == "tok"

    auth_session.clear_session_by_sid(sid)
    assert auth_session._load(sid)["exp"] == 0


@pytest.mark.asyncio
async def test_outbox_topics_no_longer_dead_letter(migrated_engine):
    from app.services import event_worker

    async with __import__("models").AsyncSessionFactory() as s:
        # event_inbox：写一条事件（幂等）
        r1 = await event_worker.dispatch(s, {
            "topic": "event_inbox",
            "payload": {"event_id": "p0:evt:1", "source": "test", "type": "p0.test", "tx": "hi"},
        })
        assert r1["topic"] == "event_inbox" and r1["event_id"] == "p0:evt:1"

        # event_dispatch：唤醒，不再 ValueError
        r2 = await event_worker.dispatch(s, {"topic": "event_dispatch", "payload": {}})
        assert r2["notified"] is True

        # timer_fired：无 timer 也能返回结构，不抛
        r3 = await event_worker.dispatch(s, {
            "topic": "timer_fired", "payload": {"timer_id": "none", "due_at": ""},
        })
        assert r3["topic"] == "timer_fired"

        # memory_dreaming：确定性整理，不抛
        r4 = await event_worker.dispatch(s, {"topic": "memory_dreaming", "payload": {}})
        assert r4["mode"] == "deterministic"
