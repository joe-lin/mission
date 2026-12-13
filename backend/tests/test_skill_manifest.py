"""技能 manifest 注册：微信公众号发布以 skill 身份进入能力目录。"""
import pytest

from agent.runtime import tool_registry


def test_wechat_publisher_registered_as_skill():
    m = tool_registry.get_manifest("wechat-publisher", "skill")
    assert m is not None
    assert m.kind == "skill"
    assert m.enabled is True
    assert m.executor_binding == "agent.tools.wechat_publisher.publish_wechat_oa"
    assert "network_write" in m.permissions


def test_wechat_publisher_not_in_tools():
    tool_names = [m["name"] for m in tool_registry.list_manifests("tool")]
    assert "wechat-publisher" not in tool_names


@pytest.mark.asyncio
async def test_capabilities_api_exposes_skill(app_client):
    r = await app_client.get("/api/v1/agents/capabilities")
    assert r.status_code == 200, r.text
    skills = r.json()["data"]["skills"]
    names = [s["name"] for s in skills]
    assert "wechat-publisher" in names
    assert "grill-me" in names
