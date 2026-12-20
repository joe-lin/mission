"""对话链路（主聊 + 群聊）统一挂载的工具集与 dispatcher。

- CHAT_TOOLS：传给 LLM.get_response(tools=...) 的 callable 列表；
- dispatch_chat_tool：execute_tool_fn 回调，按工具名路由到具体实现。

新增工具只需在此登记，不改 chat_agent.run。所有工具遵循「失败降级不抛异常」，
联网类工具在 dry_run 下由 invoke_with_tools 统一拦截，不会真正出域。
"""
from __future__ import annotations

from typing import Any

from tools.memory_tool import MEMORY_WRITE_TOOL, dispatch_memory_tool
from tools.stock_data_tool import STOCK_DATA_TOOL, dispatch_stock_data
from tools.timer_tool import TIMER_TOOL, dispatch_timer_tool
from tools.web_search_tool import WEB_SEARCH_TOOL, dispatch_web_tool
from tools.wechat_publish_tool import dispatch_wechat_publish
from tools.workflow_tool import WORKFLOW_TOOL, dispatch_workflow_tool

# 公众号发布不进默认 CHAT_TOOLS：它只在 agent 显式声明 wechat-publisher 时由 chat_agent 挂载。
CHAT_TOOLS = [WEB_SEARCH_TOOL, STOCK_DATA_TOOL, MEMORY_WRITE_TOOL, WORKFLOW_TOOL, TIMER_TOOL]


def dispatch_chat_tool(function_name: str, arguments: dict | None = None, **kwargs: Any) -> str:
    """按工具名路由；股票工具名交给 stock dispatcher，记忆交给 memory dispatcher，其余 web。"""
    name = str(function_name or "")
    if name in ("stock_data_search", "search_stock_data", "get_stock_data"):
        return dispatch_stock_data(name, arguments, **kwargs)
    if name in ("memory_write", "remember", "write_memory", "memory_write_tool"):
        return dispatch_memory_tool(name, arguments, **kwargs)
    if name in ("start_workflow", "launch_workflow", "run_workflow"):
        return dispatch_workflow_tool(name, arguments, **kwargs)
    if name in ("timer_create", "create_automation", "create_timer"):
        return dispatch_timer_tool(name, arguments, **kwargs)
    if name in ("wechat-publisher", "publish_wechat_article", "publish_wechat_oa"):
        return dispatch_wechat_publish(name, arguments, **kwargs)
    if name.startswith("mcp__"):
        # 工具名格式 mcp__<server>__<tool>；server 可能含下划线，用已知配置匹配。
        try:
            from agent.tools.mcp_client import get_mcp_manager
            manager = get_mcp_manager()
            for server in manager.server_configs():
                prefix = f"mcp__{server}__"
                if name.startswith(prefix):
                    remote = name[len(prefix):]
                    # 名字截断时以实际工具列表匹配为准
                    for spec in manager.list_tools_sync(server):
                        if spec["name"] == name:
                            remote = spec["tool"]
                            break
                    return manager.call_tool_sync(server, remote, arguments or {})
        except ImportError:
            return "MCP SDK 未安装，无法调用 MCP 工具"
        return f"MCP server 未声明或工具不可达: {name}"
    return dispatch_web_tool(name, arguments, **kwargs)
