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
from tools.web_search_tool import WEB_SEARCH_TOOL, dispatch_web_tool
from tools.workflow_tool import WORKFLOW_TOOL, dispatch_workflow_tool

CHAT_TOOLS = [WEB_SEARCH_TOOL, STOCK_DATA_TOOL, MEMORY_WRITE_TOOL, WORKFLOW_TOOL]


def dispatch_chat_tool(function_name: str, arguments: dict | None = None, **kwargs: Any) -> str:
    """按工具名路由；股票工具名交给 stock dispatcher，记忆交给 memory dispatcher，其余 web。"""
    name = str(function_name or "")
    if name in ("stock_data_search", "search_stock_data", "get_stock_data"):
        return dispatch_stock_data(name, arguments, **kwargs)
    if name in ("memory_write", "remember", "write_memory", "memory_write_tool"):
        return dispatch_memory_tool(name, arguments, **kwargs)
    if name in ("start_workflow", "launch_workflow", "run_workflow"):
        return dispatch_workflow_tool(name, arguments, **kwargs)
    return dispatch_web_tool(name, arguments, **kwargs)
