"""日志监控服务端闭环：ingest → 规则分派 → worker 处理 → outbox 回推。

真实 Agent/LLM 由 monkeypatch 隔离，避免依赖外网与密钥；验证的是编排链路。
"""
import pytest

from app.services import event_worker


@pytest.mark.asyncio
async def test_log_error_ingest_to_worker_to_outbox(app_client, monkeypatch):
    from models import AsyncSessionFactory
    from app.repositories import event_repo

    event_id = "linuxlog-e2e-nginx-abc123"

    # 1. 配规则：webhook + linux.log.error → 诊断 agent
    r = await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": ["linux.log.error"], "priority": 20,
        "target_agent_id": "ops-diagnose", "target_mode": "live",
    })
    assert r.status_code == 200, r.text

    # 2. 模拟采集器推送（fingerprint/count 在 extra 中）
    r = await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": event_id,
        "type": "linux.log.error",
        "subject": "prod-01/nginx",
        "summary": "nginx 错误 x12",
        "detail": "ERROR 502 upstream timeout",
        "fingerprint": "abc123",
        "count": 12,
        "severity": "error",
    })
    assert r.status_code == 200, r.text
    ingested = r.json()["data"]["events"][0]
    assert ingested["event_id"] == event_id
    assert ingested["dispatched"] is True

    # 3. 幂等：重复推送不产生新事件
    r2 = await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": event_id, "type": "linux.log.error", "subject": "prod-01/nginx",
    })
    assert r2.json()["data"]["events"][0]["status"] == "duplicate"

    # 4. worker 认领并用 mock agent 处理（避免真实 LLM）
    async def fake_run(prompt, mode, **kwargs):
        assert "linux.log.error" in prompt
        return ("诊断结论：upstream 超时，建议检查后端健康检查配置。", None, {})

    from agent.runtime import chat_agent
    monkeypatch.setattr(chat_agent, "run", fake_run)

    async with AsyncSessionFactory() as session:
        processed = await event_worker.run_once(session, limit=20)
        await session.commit()
    assert processed >= 1

    # 5. 事件落终态，时间线含完整步骤
    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        assert row is not None
        assert row.status == "done"

    r = await app_client.get(f"/api/v1/event-inbox/{event_id}/timeline")
    actions = [e["action"] for e in r.json()["data"]["events"]]
    assert "ingest" in actions and "route" in actions
    assert "dispatch" in actions and "agent_run" in actions

    # 5b. 完成通知：终态后 outbox 入队 notify_delivery（供钉钉/站内推送消费）
    from app.services import outbox_service
    async with AsyncSessionFactory() as session:
        tasks = await outbox_service.list_tasks(session, status="pending")
    notices = [t for t in tasks if t.get("topic") == "notify_delivery"
               and t.get("payload", {}).get("event_id") == event_id]
    assert notices, "事件完成后应入队完成通知"
    assert notices[0]["payload"]["status"] == "done"
    assert notices[0]["payload"]["channel"] == "local_event"

    # 6. 清理终态：不占用其它测试的 claim 配额
    async with AsyncSessionFactory() as session:
        await event_repo.set_status(session, event_id, "dropped")
        await session.commit()
