"""chat_agent 工具门禁别名解析回归：LLM 按函数名调用不得被 fail-closed 拒绝。

回归背景（2027-01-01 生产日志）：
`tool denied: tool=search_web actor=sys:dingtalk-worker reason=工具未登记（manifest 不存在）`
——web_search 工具的 callable 函数名是 search_web，LLM 照函数名调用，
门禁按登记名查找失败导致全部联网/检索调用被拒。
"""
from agent.runtime.chat_agent import resolve_chat_tool_manifest


def test_search_web_callable_name_resolves_to_web_search_manifest():
    m = resolve_chat_tool_manifest("search_web")
    assert m is not None and m.name == "web_search"
    assert m.permissions == ["network_read"]


def test_registered_name_and_other_aliases_resolve():
    assert resolve_chat_tool_manifest("web_search").name == "web_search"
    assert resolve_chat_tool_manifest("tavily_search").name == "web_search"
    assert resolve_chat_tool_manifest("get_stock_data").name == "stock_data_search"
    assert resolve_chat_tool_manifest("remember").name == "memory_write"
    assert resolve_chat_tool_manifest("create_timer").name == "timer_create"


def test_unknown_tool_returns_none():
    assert resolve_chat_tool_manifest("no_such_tool") is None
    assert resolve_chat_tool_manifest("") is None
