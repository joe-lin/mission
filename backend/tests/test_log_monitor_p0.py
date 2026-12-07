"""P0 回归：审批 waiting 状态、outbox dispatch 回推、未知 topic 明确失败。"""
import pytest

from app.services import event_worker
from models import AsyncSessionFactory


@pytest.mark.asyncio
async def test_waiting_status_is_valid(app_client):
    """waiting 曾因 CheckConstraint 缺值落库失败；审批挂起必须能写入。"""
    from app.repositories import event_repo

    async with AsyncSessionFactory() as session:
        await event_repo.append_event(
            session, event_id="p0-waiting-status", source="webhook",
            type="linux.log.error", subject="host/svc",
            tx="waiting 状态回归", payload={}, actor_ref="test",
            request_id="p0-waiting-status",
        )
        row = await event_repo.set_status(
            session, "p0-waiting-status", "waiting",
            blocked_reason="waiting_approval",
        )
        await session.commit()
        assert row is not None
        assert row.status == "waiting"

    r = await app_client.get("/api/v1/event-inbox?status=waiting")
    assert r.status_code == 200
    assert any(i["event_id"] == "p0-waiting-status" for i in r.json()["data"]["items"])


@pytest.mark.asyncio
async def test_dispatch_notify_delivery(app_client, monkeypatch):
    """日志事件处理完后通过 outbox 回推外部通道。"""
    from app.channels.base import DeliveryResult

    sent = {}

    async def fake_deliver(message, *, channel="", session=None, actor_ref="", request_id=""):
        sent["text"] = message.text
        sent["event_id"] = message.event_id
        sent["channel"] = channel
        return [DeliveryResult(channel or "local_event", True)]

    from app.channels import registry
    monkeypatch.setattr(registry, "deliver", fake_deliver)

    async with AsyncSessionFactory() as session:
        result = await event_worker.dispatch(session, {
            "topic": "notify_delivery",
            "payload": {"text": "日志错误已诊断", "event_id": "linuxlog-1", "channel": "webhook"},
        }, actor_ref="test", request_id="p0-dispatch")
        await session.commit()

    assert result["topic"] == "notify_delivery"
    assert result["deliveries"][0]["delivered"] is True
    assert sent["text"] == "日志错误已诊断"
    assert sent["event_id"] == "linuxlog-1"
    assert sent["channel"] == "webhook"


@pytest.mark.asyncio
async def test_dispatch_unknown_topic_raises_value_error(app_client):
    """未知 topic 抛 ValueError，调用方按永久错误 dead-letter。"""
    async with AsyncSessionFactory() as session:
        with pytest.raises(ValueError, match="unsupported outbox topic"):
            await event_worker.dispatch(session, {"topic": "not_a_topic", "payload": {}})


@pytest.mark.asyncio
async def test_approval_waiting_then_status_change_back_to_pending(app_client):
    """审批通过后人工把 waiting 改回 pending；再置 done 终态，不占用 worker 配额。"""
    from app.repositories import event_repo

    event_id = "p0-waiting-resume"
    async with AsyncSessionFactory() as session:
        await event_repo.append_event(
            session, event_id=event_id, source="webhook",
            type="linux.log.error", subject="host/svc2", tx="挂起恢复",
            payload={}, actor_ref="test", request_id="p0-resume",
        )
        await event_repo.set_status(session, event_id, "waiting",
                                    blocked_reason="waiting_approval")
        await session.commit()

    r = await app_client.post(
        f"/api/v1/event-inbox/{event_id}/status",
        json={"status": "pending", "reason": "approved"},
    )
    assert r.status_code == 200, r.text

    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        assert row is not None
        assert row.status == "pending"
        # 清理为终态：避免残留 pending 抢占其它测试的 claim 配额。
        await event_repo.set_status(session, event_id, "done")
        await session.commit()
