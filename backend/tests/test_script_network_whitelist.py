"""§7.1 P0 ⑤ 回归门禁：脚本默认禁网 + permissions.yaml 路径白名单。"""
from __future__ import annotations

import pytest

from agent.runtime import workflow_engine
from app.core import policy


def test_script_network_whitelist_matches_only_registered_paths():
    assert policy.script_network_whitelisted("scripts/stock_market.py") is True
    assert policy.script_network_whitelisted("scripts/stock_market_data.py") is True
    assert policy.script_network_whitelisted(
        "app/workflows/wechat_article/scripts/publish_article.py"
    ) is True
    assert policy.script_network_whitelisted(
        "agent/skills/wechat-publisher/scripts/render.py"
    ) is True
    assert policy.script_network_whitelisted("") is False
    assert policy.script_network_whitelisted("scripts/user_custom.py") is False
    assert policy.script_network_whitelisted("../scripts/stock_market.py") is False


@pytest.mark.asyncio
async def test_script_handler_applies_landlock_network_whitelist(monkeypatch, tmp_path):
    import settings
    from agent.runtime import landlock_guard

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(settings, "agent_script_sandbox_enabled", True)
    monkeypatch.setattr(landlock_guard, "available", lambda: True)
    monkeypatch.setattr(workflow_engine, "_script_scratch_dir", lambda: tmp_path)

    captured: list[dict] = []

    def fake_execute(**kwargs):
        captured.append(kwargs)
        return "ok", ""

    monkeypatch.setattr(workflow_engine, "_execute_script_sync", fake_execute)
    ctx = {"mode": "live", "emit": lambda evt: None}

    # 白名单预置脚本 → 放行网络
    await workflow_engine._script_handler({}, {
        "script_path": "scripts/stock_market.py", "_ctx": ctx,
    })
    assert captured[-1]["sandbox"]["allow_net"] is True

    # 用户 inline 脚本即使显式 script_allow_net=True 也不得放行
    await workflow_engine._script_handler({}, {
        "script": "print('hi')", "script_allow_net": True, "_ctx": ctx,
    })
    assert captured[-1]["sandbox"]["allow_net"] is False

    # 白名单脚本显式 script_allow_net=False 可进一步收紧
    await workflow_engine._script_handler({}, {
        "script_path": "scripts/stock_market.py", "script_allow_net": False, "_ctx": ctx,
    })
    assert captured[-1]["sandbox"]["allow_net"] is False


@pytest.mark.asyncio
async def test_script_handler_fail_closed_when_landlock_unavailable(monkeypatch):
    import settings
    from agent.runtime import landlock_guard

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(settings, "agent_script_sandbox_enabled", True)
    monkeypatch.setattr(landlock_guard, "available", lambda: False)
    with pytest.raises(RuntimeError, match="Landlock ABI < 4"):
        await workflow_engine._script_handler({}, {
            "script": "print('hi')", "_ctx": {"mode": "live"},
        })
