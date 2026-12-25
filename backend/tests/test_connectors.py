"""连接器目录：内置聚合、自定义 MCP 增删、密钥脱敏与明文拒绝。"""
import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.errors import ValidationError
from app.repositories import audit_repo
from app.services import connector_service


@pytest.fixture
async def db_session(migrated_engine):
    TestSession = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with TestSession() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='app_config' "
            "AND target_id IN ('custom_mcp', 'dingtalk_stream_status')"
        ))
        await s.execute(text("DELETE FROM service_heartbeat"))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_list_connectors_aggregates_builtins_and_mcp(db_session):
    out = await connector_service.list_connectors(db_session)
    names = [b["name"] for b in out["builtins"]]
    assert "dingtalk" in names
    assert "github" in names
    assert all(b["kind"] == "builtin" for b in out["builtins"])
    assert out["total"] == len(out["builtins"]) + len(out["custom_mcp"])
    assert out["connected"] >= 0


@pytest.mark.asyncio
async def test_save_list_and_delete_mcp(db_session):
    cfg = {"transport": "stdio", "description": "filesystem", "enabled": True,
           "config": {"command": "npx", "env": {"API_TOKEN": "${API_TOKEN}"}}}
    saved = await connector_service.save_custom_mcp(db_session, "fs", cfg)
    assert saved["status"] == "ready"
    assert saved["config"]["env"]["API_TOKEN"] == "${API_TOKEN}"

    rows = await connector_service.list_custom_mcp(db_session)
    assert [m["name"] for m in rows] == ["fs"]

    # 同名覆盖不产生重复项（最新配置行覆盖旧行）
    await connector_service.save_custom_mcp(db_session, "fs", {**cfg, "description": "v2"})
    rows = await connector_service.list_custom_mcp(db_session)
    assert len(rows) == 1
    assert rows[0]["description"] == "v2"

    assert await connector_service.delete_custom_mcp(db_session, "fs") is True
    assert await connector_service.list_custom_mcp(db_session) == []
    assert await connector_service.delete_custom_mcp(db_session, "fs") is False


@pytest.mark.asyncio
async def test_plaintext_secret_is_rejected_before_persist(db_session):
    with pytest.raises(ValidationError):
        await connector_service.save_custom_mcp(db_session, "bad", {
            "config": {"env": {"API_TOKEN": "sk-live-123"}},
        })
    assert await connector_service.list_custom_mcp(db_session) == []


@pytest.mark.asyncio
async def test_api_lists_and_saves_connectors(app_client):
    r = await app_client.get("/api/v1/connectors")
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["data"]["builtins"], list)

    r = await app_client.put("/api/v1/connectors/mcp/api-test", json={
        "transport": "http", "description": "api test",
        "config": {"url": "https://example.test/mcp", "headers": {"Authorization": "${MCP_AUTH}"}},
    })
    assert r.status_code == 200, r.text
    assert r.json()["data"]["config"]["headers"]["Authorization"] == "${MCP_AUTH}"

    r = await app_client.delete("/api/v1/connectors/mcp/api-test")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["deleted"] is True


@pytest.mark.asyncio
async def test_worker_publishes_dingtalk_status_to_shared_store(db_session, monkeypatch):
    """worker 把状态快照写入 service_heartbeat，不再污染 audit_log。"""
    import settings
    from app.repositories import heartbeat_repo
    from app.services import dingtalk_stream

    monkeypatch.setattr(settings, "dingtalk_client_id", "cid-shared-test")
    client = dingtalk_stream.DingtalkStreamClient()
    client._state = "connected"
    client._task = asyncio.create_task(asyncio.sleep(60))  # running=True
    try:
        await client.publish_status()
        data = await heartbeat_repo.latest_heartbeat(db_session, dingtalk_stream.STATUS_TARGET_ID)
        assert data is not None
        assert data["state"] == "connected"
        assert data["running"] is True
        assert data["published_at"] > 0
        status_rows = await audit_repo.list_by_action(db_session, "status")
        assert not [r for r in status_rows if r.target_id == dingtalk_stream.STATUS_TARGET_ID]
    finally:
        client._task.cancel()
        try:
            await client._task
        except asyncio.CancelledError:
            pass


@pytest.mark.asyncio
async def test_dingtalk_live_reads_shared_status_and_expires(db_session, monkeypatch):
    """共享心跳新鲜 → online；心跳过期 → 回落 ready（不再误报在线）。"""
    import time

    import settings
    from app.repositories import heartbeat_repo

    monkeypatch.setattr(settings, "dingtalk_stream_enabled", True)
    monkeypatch.setattr(settings, "dingtalk_client_id", "cid-live-test")
    monkeypatch.setattr(settings, "dingtalk_client_secret", "secret-live-test")

    await heartbeat_repo.upsert_heartbeat(db_session, "dingtalk_stream_status", {
        "action": "status", "state": "connected", "running": True,
        "published_at": time.time(), "last_error": None,
    })
    await db_session.commit()

    out = await connector_service.list_connectors(db_session)
    dt = next(b for b in out["builtins"] if b["name"] == "dingtalk")
    assert dt["configured"] is True
    assert dt["live"] is True
    assert dt["status"] == "online"

    await heartbeat_repo.upsert_heartbeat(db_session, "dingtalk_stream_status", {
        "action": "status", "state": "connected", "running": True,
        "published_at": time.time() - 200,  # 超过 STATUS_STALE_S
    })
    await db_session.commit()

    out = await connector_service.list_connectors(db_session)
    dt = next(b for b in out["builtins"] if b["name"] == "dingtalk")
    assert dt["live"] is False
    assert dt["status"] == "ready"
    assert "过期" in dt["detail"]
