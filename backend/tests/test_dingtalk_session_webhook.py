"""§7.1 P0 ⑥ 回归门禁：钉钉不得回落到其它会话的 sessionWebhook。"""
from __future__ import annotations

import pytest

from app.channels.base import ChannelMessage
from app.channels.dingtalk import DingtalkChannel, DeliveryResult


class _FakeRepo:
    def __init__(self, webhooks: dict[str, str]):
        self.webhooks = webhooks


@pytest.mark.asyncio
async def test_dingtalk_no_fallback_to_other_session(monkeypatch):
    posts: list[str] = []

    def fake_post(self, webhook, secret, text, *, msgtype, timeout):
        posts.append(webhook)
        return DeliveryResult(self.name, True)

    monkeypatch.setattr(DingtalkChannel, "_post", fake_post)
    async def fake_webhooks(session):
        return {"session-A": "https://oapi.dingtalk.com/robot/A"}

    monkeypatch.setattr(
        "app.repositories.chat_repo.get_dingtalk_session_webhooks",
        fake_webhooks,
    )
    ch = DingtalkChannel()
    msg = ChannelMessage(session_id="session-B", text="hello")
    out = await ch.send(msg, session=object(), options={"webhook": "https://static.example/hook"})
    assert out.delivered is False
    assert out.error == "no_session_webhook"
    assert posts == []


@pytest.mark.asyncio
async def test_dingtalk_uses_exact_session_webhook(monkeypatch):
    posts: list[str] = []

    def fake_post(self, webhook, secret, text, *, msgtype, timeout):
        posts.append(webhook)
        return DeliveryResult(self.name, True)

    monkeypatch.setattr(DingtalkChannel, "_post", fake_post)
    async def fake_webhooks(session):
        return {"session-A": "https://oapi.dingtalk.com/robot/A"}

    monkeypatch.setattr(
        "app.repositories.chat_repo.get_dingtalk_session_webhooks",
        fake_webhooks,
    )
    ch = DingtalkChannel()
    msg = ChannelMessage(session_id="session-A", text="hello")
    out = await ch.send(msg, session=object(), options={"webhook": "https://static.example/hook"})
    assert out.delivered is True
    assert posts == ["https://oapi.dingtalk.com/robot/A"]
