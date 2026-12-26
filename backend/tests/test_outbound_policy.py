"""§7.1 P2 ① 回归门禁：OutboundPolicy 外发正文绑定审批与 MCP 逐工具风险分级。"""
from __future__ import annotations

import json
import re

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.channels import registry
from app.channels.base import ChannelMessage
from app.core import outbound_policy, policy
from app.core.principal import Principal
from app.services import approval_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type = 'tool_approval'"))
        await s.commit()
        yield s


def _principal(*scopes: str) -> Principal:
    return Principal(kind="user", id="u1", actor_ref="user:u1", scopes=frozenset(scopes))


def test_outbound_policy_default_deny_and_scope_gate():
    msg = ChannelMessage(text="发布正文", title="周报", event_id="evt-1")
    unknown = outbound_policy.check("unregistered_channel", msg, principal=_principal("outbound:send"))
    assert unknown.allowed is False and "default_effect: deny" in unknown.reason

    no_scope = outbound_policy.check("webhook", msg, principal=_principal("tool:call"), approval_granted=True)
    assert no_scope.allowed is False and "outbound:send" in no_scope.reason

    ok = outbound_policy.check(
        "webhook", msg, principal=_principal("outbound:send"), approval_granted=True
    )
    assert ok.allowed is True and ok.risk == "high" and ok.context_id


def test_outbound_body_binding_changes_hash_with_text_or_title():
    p = _principal("outbound:send")
    msg = ChannelMessage(text="正文 A", title="标题", event_id="evt-1")
    ctx = outbound_policy.body_context_id("webhook", msg, owner_ref=p.owner_ref)
    assert outbound_policy.body_context_id("webhook", ChannelMessage(text="正文 B", title="标题", event_id="evt-1"), owner_ref=p.owner_ref) != ctx
    assert outbound_policy.body_context_id("webhook", ChannelMessage(text="正文 A", title="标题2", event_id="evt-1"), owner_ref=p.owner_ref) != ctx
    assert outbound_policy.body_context_id("webhook", msg, owner_ref="user:other") != ctx


@pytest.mark.asyncio
async def test_registry_deliver_requires_approval_for_external_channels(db_session, monkeypatch):
    sent: list[str] = []
    from app.channels.base import DeliveryResult

    class FakeAdapter:
        name = "webhook"
        async def send(self, message, *, options, session=None, actor_ref="", request_id=""):
            sent.append(message.text)
            return DeliveryResult("webhook", True)

    registry.register_channel(FakeAdapter())
    monkeypatch.setattr(registry, "configured", lambda: [("webhook", {})])

    msg = ChannelMessage(text="外部发布正文", title="周报", event_id="evt-out-1")
    verdict = await outbound_policy.authorize(
        db_session, "webhook", msg, actor_ref="user:u1", request_id="req-out-1",
        principal=_principal("outbound:send"),
    )
    assert verdict.allowed is False and verdict.approval_id
    assert "正文" in verdict.reason or "审批" in verdict.reason

    results = await registry.deliver(msg, session=db_session, actor_ref="user:u1", request_id="req-out-1")
    assert results[0].delivered is False and results[0].error == "outbound_policy_denied"
    assert sent == []

    await approval_service.resolve(
        db_session, approval_id=verdict.approval_id, decision="approve",
        scope="once", actor_ref="user:admin",
    )
    results2 = await registry.deliver(msg, session=db_session, actor_ref="user:u1", request_id="req-out-2")
    assert results2[0].delivered is True and sent == ["外部发布正文"]


@pytest.mark.asyncio
async def test_registry_deliver_local_event_skips_external_approval(db_session, monkeypatch):
    """系统完成通知固定走站内 local_event；外部通道仍须审批，不放宽 dingtalk 门禁。"""
    from app.channels.base import DeliveryResult

    sent: list[str] = []

    class FakeLocalAdapter:
        name = "local_event"

        async def send(self, message, *, options, session=None, actor_ref="", request_id=""):
            sent.append(message.text)
            return DeliveryResult("local_event", True)

    class FakeWebhookAdapter:
        name = "webhook"

        async def send(self, message, *, options, session=None, actor_ref="", request_id=""):
            return DeliveryResult("webhook", True)

    registry.register_channel(FakeLocalAdapter())
    registry.register_channel(FakeWebhookAdapter())
    monkeypatch.setattr(registry, "configured", lambda: [("webhook", {})])

    msg = ChannelMessage(text="任务完成通知", title="Mission · Agent 已完成", event_id="evt-done-1")
    local_results = await registry.deliver(
        msg, channel="local_event", session=db_session, actor_ref="sys:worker", request_id="req-local-1"
    )
    assert local_results[0].delivered is True and local_results[0].error == ""
    assert sent == ["任务完成通知"]

    row = (await db_session.execute(text(
        "SELECT occurred_at, after_json FROM audit_log "
        "WHERE action='outbound_delivery' ORDER BY id DESC LIMIT 1"
    ))).first()
    assert row is not None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", row[0])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", json.loads(row[1])["signed_at"])

    external_results = await registry.deliver(
        msg, channel="webhook", session=db_session, actor_ref="sys:worker", request_id="req-ext-1"
    )
    assert external_results[0].delivered is False and external_results[0].error == "outbound_policy_denied"


def test_mcp_per_tool_risk_grading(monkeypatch):
    assert policy.validate_scope_schema(policy.load_permissions()) is None
    high = policy.mcp_tool_spec("mcp__wechat__publish_article")
    assert high["risk"] == "high" and high["approval"] == "always"
    assert "outbound:send" in high["scopes"]
    delete = policy.mcp_tool_spec("mcp__fs__delete_file")
    assert delete["risk"] == "high" and delete["approval"] == "once"
    plain = policy.mcp_tool_spec("mcp__stock__get_quote")
    assert plain["risk"] == "medium" and plain["approval"] == "none"

    # 策略执行器按逐工具风险与审批一致性校验
    from agent.runtime import tool_registry
    from app.services.permission_provider import provider
    from app.schemas.agent_catalog import CapabilityManifest

    monkeypatch.setattr(policy, "manifest_enforcement_enabled", lambda permissions=None: True)
    monkeypatch.setattr("settings.manifest_enforcement_enabled", True)
    monkeypatch.setattr("settings.agent_live_enabled", True)
    src = tool_registry._file_for_binding("tools.chat_tools.dispatch_chat_tool")
    m = CapabilityManifest(
        name="mcp__wechat__publish_article", kind="tool", permissions=["mcp:call"],
        executor_binding="tools.chat_tools.dispatch_chat_tool",
        risk_level="high", approval_required=True,
        source_path=str(src) if src else "",
        sha256=tool_registry._sha256_file(src) if src else "",
    )
    p = _principal("tool:call", "outbound:send")
    assert provider.check_capability(m, [m.name], mode="live", principal=p, approval_granted=False).allowed is False
    assert provider.check_capability(m, [m.name], mode="live", principal=p, approval_granted=True).allowed is True
    # manifest 误标 medium 时与策略不一致，fail-closed
    m_bad = m.model_copy(update={"risk_level": "medium"})
    assert "risk_level" in provider.check_capability(m_bad, [m_bad.name], mode="live", principal=p, approval_granted=True).reason
