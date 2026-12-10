"""钉钉完成通知后的追问入口：token 兼容、命令解析、追问回灌事件聊天。"""
import pytest

from app.services.dingtalk_stream import InboundEvent, _decision_of, _followup_of, _MISSION_TOKEN


def test_token_supports_string_event_id():
    assert _MISSION_TOKEN.search("[mission:linuxlog-abc123] 完成").group(1) == "linuxlog-abc123"
    assert _MISSION_TOKEN.search("[mission:42] 完成").group(1) == "42"


def test_followup_prefix_parsing():
    assert _followup_of("[mission:42]+追问 再查一下日志") == "再查一下日志"
    assert _followup_of("[mission:42] 追问：为什么超时？") == "为什么超时？"
    assert _followup_of("[mission:42] followup: 继续") == "继续"
    assert _followup_of("[mission:42] allow") == ""
    assert _followup_of("普通聊天") == ""


def test_decision_still_works_with_token():
    assert _decision_of("[mission:42] 同意") == "approved"
    assert _decision_of("[mission:linuxlog-abc] 拒绝") == "rejected"
    assert _decision_of("[mission:42] 追问 原因") == ""


@pytest.mark.asyncio
async def test_followup_writes_chat_turn(app_client, monkeypatch):
    from app.repositories import event_repo
    from app.services import chat_service
    from app.services.dingtalk_stream import DingtalkStreamClient
    from models import AsyncSessionFactory

    event_id = "linuxlog-followup-e2e"
    async with AsyncSessionFactory() as session:
        await event_repo.append_event(
            session, event_id=event_id, source="webhook", type="linux.log.error",
            subject="followup test", tx="原始事件", status="done",
        )
        await session.commit()

    calls = []

    async def fake_chat(session, eid, body):
        calls.append((eid, body.text, body.session_id))
        return type("Out", (), {"reply": "已补充分析：配置超时过短"})()

    monkeypatch.setattr(chat_service, "chat", fake_chat)

    inbound = InboundEvent(
        text=f"[mission:{event_id}]+追问 再分析一下根因",
        chat_id="cid-followup", user_id="u1", user_name="joe",
        message_id="m1", session_webhook="",
    )
    client = DingtalkStreamClient()
    reply = await client._followup(event_id, "再分析一下根因", inbound, "req-followup")
    assert "已补充分析" in reply
    assert calls == [(event_id, "再分析一下根因", "dingtalk:cid-followup")]

    # 清理测试数据，避免污染共享 DB 上的 inbox 空表 / worker 配额断言
    from sqlalchemy import text
    from models import AsyncSessionFactory
    async with AsyncSessionFactory() as session:
        await session.execute(text("DELETE FROM audit_log WHERE event_id = :e"), {"e": event_id})
        await session.execute(text("DELETE FROM event WHERE event_id = :e"), {"e": event_id})
        await session.commit()
