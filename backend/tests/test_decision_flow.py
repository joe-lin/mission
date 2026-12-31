"""C 端决策通知流回归：先问清单 → 定过了 → 问过了 → 小卡 → 本人确认 → 决定记录 → 新事件。"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services import decision_service, notification_channel_service
from models.audit_log import AuditLog
from models.event import Event

OWNER = "user:u-decision"


@pytest.fixture
async def db_session(migrated_engine):
    from sqlalchemy import text

    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        # 共享 session 级测试库：清理前/后残留，避免决策事件污染其他模块的空收件箱断言
        for tbl in ("audit_log", "event_action_log", "event"):
            await s.execute(text(f"DELETE FROM {tbl}"))
        await s.commit()
        yield s
        for tbl in ("audit_log", "event_action_log", "event"):
            await s.execute(text(f"DELETE FROM {tbl}"))
        await s.commit()


@pytest.mark.asyncio
async def test_user_channel_config_isolation_and_secret_placeholder(db_session):
    """用户自建渠道按 owner_ref 隔离；凭证必须 ${ENV_VAR} 引用，不落明文。"""
    await notification_channel_service.save_channel(
        db_session, OWNER, channel_id="web", channel_type="webhook",
        events=["decision_request"], target="我的钉钉",
        options={"url": "https://hook.example/send", "token": "${DECISION_TOKEN}"},
        request_id="r-ch",
    )
    mine = await notification_channel_service.list_channels(db_session, OWNER)
    assert len(mine) == 1
    assert mine[0]["options"]["token"] == "<redacted>" or "DECISION_TOKEN" in str(mine[0]["options"])
    assert await notification_channel_service.list_channels(db_session, "user:other") == []

    targets = await notification_channel_service.resolve_targets(db_session, OWNER, "decision_request")
    assert targets[0][0] == "webhook"
    assert targets[0][1]["url"] == "https://hook.example/send"
    assert await notification_channel_service.resolve_targets(db_session, OWNER, "timer") == [
        ("local_event", {"channel_id": "in_app"})
    ]

    with pytest.raises(Exception):
        await notification_channel_service.save_channel(
            db_session, OWNER, channel_id="bad", channel_type="webhook",
            options={"token": "plaintext-secret"},
        )
    assert await notification_channel_service.delete_channel(db_session, OWNER, "web")
    assert await notification_channel_service.list_channels(db_session, OWNER) == []


@pytest.mark.asyncio
async def test_decision_flow_three_questions_and_self_confirm(db_session):
    """三问去重 + 本人确认闭环 + 新事件；他人/无效 token 一律忽略。"""
    args = dict(
        owner_ref=OWNER, category="data:delete", question="删除旧报表文件？",
        context="工作目录下有 3 个过期报表", suggestion="先备份再删除（推荐）",
        options=[{"id": "A", "label": "先备份再删除（推荐）", "recommended": True},
                 {"id": "B", "label": "直接删除"}],
        bound_hash="bh-delete-1", actor_ref=OWNER, request_id="r-ask",
    )
    # 先问清单? 否 → 自己定
    auto = await decision_service.request_decision(
        db_session, **{**args, "category": "informational"},
    )
    assert auto["status"] == "auto_decide"

    # 先问清单? 是 → 一句话小卡
    waiting = await decision_service.request_decision(db_session, **args)
    assert waiting["status"] == "waiting"
    did = waiting["decision_id"]
    token = waiting["card"]["confirm_token"]

    # 问过了? 是 → 不再发
    dup = await decision_service.request_decision(db_session, **args)
    assert dup["status"] == "already_asked"
    assert dup["decision_id"] == did

    # 是本人? 否 → 忽略
    ignored = await decision_service.respond(
        db_session, decision_id=did, option="A", token=token, actor_ref="user:someone-else",
    )
    assert ignored["status"] == "ignored"
    assert ignored["reason"] == "not_owner"
    bad_token = await decision_service.respond(
        db_session, decision_id=did, option="A", token="bad", actor_ref=OWNER,
    )
    assert bad_token["status"] == "ignored"

    # 是本人? 是 → 决定记录 + 新事件
    decided = await decision_service.respond(
        db_session, decision_id=did, option="A", token=token,
        actor_ref=OWNER, request_id="r-click",
    )
    assert decided["status"] == "decided"
    assert decided["decision"]["option"] == "A"
    ev = (await db_session.execute(
        select(Event).where(Event.event_id == f"decision:{did}")
    )).scalars().first()
    assert ev is not None and ev.type == "decision.resolved"
    assert ev.payload_json and did in ev.payload_json

    # 重放点击 → 忽略
    replay = await decision_service.respond(
        db_session, decision_id=did, option="B", token=token, actor_ref=OWNER,
    )
    assert replay["status"] == "ignored"
    assert replay["reason"] == "already_decided"

    # 定过了? 是（standing）→ 照定的做，不再发卡
    standing = await decision_service.request_decision(db_session, **args)
    assert standing["status"] == "waiting"
    st = await decision_service.respond(
        db_session, decision_id=standing["decision_id"], option="A",
        token=standing["card"]["confirm_token"], actor_ref=OWNER, standing=True,
    )
    assert st["status"] == "decided"
    preconfigured = await decision_service.request_decision(db_session, **args)
    assert preconfigured["status"] == "decided"
    assert preconfigured["path"] == "preconfigured"

    # 撤销长期决定后恢复询问
    revoked = await decision_service.revoke_standing(
        db_session, bound_hash="bh-delete-1", owner_ref=OWNER, actor_ref=OWNER,
    )
    assert revoked["status"] == "revoked"
    assert (await decision_service.request_decision(db_session, **args))["status"] == "waiting"


@pytest.mark.asyncio
async def test_decision_notification_bypasses_outbound_always_ticket(db_session, monkeypatch):
    """审批确认小卡走用户绑定渠道，不要求先有 OutboundPolicy 的 always 正文审批。"""
    monkeypatch.setenv("DECISION_WEBHOOK_TOKEN", "env-secret")
    sent: list[dict] = []

    class StubAdapter:
        name = "webhook"

        async def send(self, message, *, options=None, session=None, actor_ref="", request_id=""):
            from app.channels.base import DeliveryResult

            sent.append({"text": message.text, "options": options})
            return DeliveryResult("webhook", True)

    from app.channels import registry
    registry.register_channel(StubAdapter())

    await notification_channel_service.save_channel(
        db_session, OWNER, channel_id="w1", channel_type="webhook",
        events=["decision_request"], options={"url": "https://hook.example/send", "token": "${DECISION_WEBHOOK_TOKEN}"},
    )
    out = await decision_service.request_decision(
        db_session, owner_ref=OWNER, category="payment",
        question="支付 128 元订单？", context="购买 NVDA 研报",
        suggestion="确认后由支付工具执行", bound_hash="bh-pay-1",
        actor_ref=OWNER, request_id="r-pay",
    )
    assert out["status"] == "waiting"
    assert len(sent) == 1
    assert "支付 128 元订单" in sent[0]["text"]
    assert sent[0]["options"]["token"] == "env-secret"
    rows = (await db_session.execute(
        select(AuditLog).where(AuditLog.action == "outbound_delivery")
    )).scalars().all()
    assert any(str(r.event_id or "").startswith("decision-notify:") for r in rows)


@pytest.mark.asyncio
async def test_decisions_api_end_to_end(app_client, monkeypatch, db_session):
    """用户级渠道 API + 一句话小卡 + 本人确认 API 闭环。"""
    import settings
    from app.api.v1 import decisions as decisions_api

    old = settings.AUTH_ENABLED
    settings.AUTH_ENABLED = False
    monkeypatch.setattr(decisions_api, "server_actor_ref", lambda _request: "user:api")
    try:
        saved = await app_client.put("/api/v1/decisions/notification-channels/in-app", json={
            "type": "local_event", "enabled": True, "target": "站内小卡",
        })
        assert saved.status_code == 200, saved.text
        listed = await app_client.get("/api/v1/decisions/notification-channels")
        assert listed.status_code == 200, listed.text
        assert listed.json()["data"][0]["channel_id"] == "in-app"

        asked = await app_client.post("/api/v1/decisions", json={
            "category": "payment", "question": "支付 128 元订单？",
            "context": "购买研报", "suggestion": "确认支付",
            "options": [{"id": "A", "label": "确认支付", "recommended": True},
                        {"id": "B", "label": "取消"}],
            "bound_hash": "bh-api-pay", "owner_ref": "user:api", "group_id": "ungrouped",
        })
        assert asked.status_code == 200, asked.text
        data = asked.json()["data"]
        assert data["status"] == "waiting"
        did = data["decision_id"]
        token = data["card"]["confirm_token"]

        got = await app_client.get(f"/api/v1/decisions/{did}")
        assert got.status_code == 200 and got.json()["data"]["status"] == "waiting"

        resp = await app_client.post(f"/api/v1/decisions/{did}/respond", json={
            "option": "A", "token": token,
        })
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["status"] == "decided"
        assert resp.json()["data"]["decision"]["option"] == "A"
    finally:
        settings.AUTH_ENABLED = old
