"""公众号发布技能的 tool-calling 接入：路由 / 门禁 / fail-closed / 参数校验。

所有测试都不触发真实发布（mock publish_wechat_oa），保证无外部副作用。
"""
import pytest

from agent.runtime import chat_agent, tool_registry
from agent.tools import wechat_publish_tool as wt
from app.contracts import get_permission_provider
from tools.chat_tools import dispatch_chat_tool


def test_dispatch_routes_to_wechat_publisher(monkeypatch):
    called = {}

    def fake_publish(title, content, author="", digest="", mode="draft"):
        called.update(title=title, content=content, mode=mode)
        return "✅ stub 已发布"

    import tools.wechat_publisher as wp
    monkeypatch.setattr(wp, "publish_wechat_oa", fake_publish)

    out = dispatch_chat_tool("wechat-publisher", {
        "title": "标题", "content": "正文", "mode": "draft",
    })
    assert called == {"title": "标题", "content": "正文", "mode": "draft"}
    assert "stub 已发布" in out


@pytest.mark.parametrize("name", ["wechat-publisher", "publish_wechat_article", "publish_wechat_oa"])
def test_dispatch_accepts_aliases(monkeypatch, name):
    monkeypatch.setattr(
        "tools.wechat_publisher.publish_wechat_oa",
        lambda **kwargs: "ok",
    )
    assert dispatch_chat_tool(name, {"title": "t", "content": "c"}) == "ok"


def test_publish_wrapper_validates_params_without_subprocess():
    # 缺标题/空正文/非法 mode 都在调 publish_wechat_oa 之前拦截。
    assert "缺少标题" in wt.publish_wechat_article("", "正文")
    assert "正文为空" in wt.publish_wechat_article("标题", "  ")
    assert "mode 只能" in wt.publish_wechat_article("标题", "正文", mode="bogus")


def test_guard_rejects_wechat_publisher_when_not_declared():
    manifest = tool_registry.get_manifest("wechat-publisher", "skill")
    verdict = get_permission_provider().check_capability(manifest, [], mode="live")
    assert verdict.allowed is False
    assert "未声明" in verdict.reason or "声明" in verdict.reason


def test_guard_allows_wechat_publisher_when_declared():
    manifest = tool_registry.get_manifest("wechat-publisher", "skill")
    verdict = get_permission_provider().check_capability(
        manifest, ["wechat-publisher"], mode="live"
    )
    assert verdict.allowed is True


def test_wechat_publisher_not_in_default_tool_manifests():
    # 默认 declared（所有 enabled tool manifest）不含发布技能 → 不会默认挂载。
    defaults = [m.name for m in tool_registry.iter_manifests("tool") if m.enabled]
    assert "wechat-publisher" not in defaults


@pytest.mark.asyncio
async def test_dry_run_never_dispatches_wechat_publish(monkeypatch):
    # dry_run 在 invoke_with_tools 层直接返回，不调用 dispatcher；这里验证该层行为。
    from agent.llm.service import llm_service
    from agent.runtime.contracts import RunMode

    called = []
    monkeypatch.setattr(
        "tools.wechat_publisher.publish_wechat_oa",
        lambda **kwargs: called.append(kwargs) or "published",
    )
    text, usage, tool_calls = llm_service.invoke_with_tools(
        "把文章发到公众号", RunMode.DRY_RUN,
        [wt.WECHAT_PUBLISH_TOOL], dispatch_chat_tool,
    )
    assert "[dry_run]" in text
    assert tool_calls == []
    assert called == []
