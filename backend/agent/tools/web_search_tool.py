"""Mission 联网搜索工具（P1 对话链路 tool-calling 用）。

对 praisonaiagents.tools.tavily_search 做一层收敛：
- 把结果压成给模型看的精简文本，避免原始 JSON 的噪声与超长上下文；
- 无 TAVILY_API_KEY / 调用失败时返回明确提示，不抛异常、不中断对话；
- 暴露 dispatcher 供 LLM.get_response(execute_tool_fn=...) 回调。

仅在显式挂载本工具时才会联网；默认 P1 之外的只读链路不 import 本模块。
"""
from __future__ import annotations

import os
from typing import Any

from app.core.logging import get_logger

logger = get_logger()

# 工具名（模型在 tool_calls 里引用的函数名）
TOOL_NAME = "web_search"


def _tavily_available() -> bool:
    return bool(os.environ.get("TAVILY_API_KEY"))


def search_web(query: str, max_results: int = 5) -> str:
    """联网检索公开网页，返回与查询相关的标题、链接与摘要。

    Args:
        query: 要检索的关键词或问题。
        max_results: 返回的结果条数（1-10）。

    Returns:
        精简的检索结果文本；检索不可用时返回说明文本。
    """
    query = str(query or "").strip()
    if not query:
        return "检索失败：查询词为空。"

    if not _tavily_available():
        return "联网检索不可用：服务端未配置 TAVILY_API_KEY。"

    try:
        # 延迟 import：无 rag 依赖组时不影响本模块导入。
        from praisonaiagents.tools import tavily_search

        raw = tavily_search(query, max_results=max(1, min(10, int(max_results))))
    except Exception as exc:  # noqa: BLE001 - 联网失败不应中断主对话
        logger.warning(f"web_search failed: {type(exc).__name__}: {exc}")
        return f"联网检索失败：{type(exc).__name__}。请基于已有信息回答，或稍后重试。"

    if isinstance(raw, dict) and raw.get("error"):
        return f"联网检索失败：{raw['error']}"

    results = raw.get("results", []) if isinstance(raw, dict) else []
    if not results:
        return f"联网检索未找到与「{query}」相关的结果。"

    lines: list[str] = []
    for i, item in enumerate(results[:max_results], 1):
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        content = str(item.get("content") or "").strip()
        # 控制单条摘要长度，避免把整页塞进上下文。
        if len(content) > 500:
            content = content[:500].rstrip() + "…"
        lines.append(f"[{i}] {title}\n链接：{url}\n摘要：{content}")
    return "\n\n".join(lines)


# 传给 LLM.get_response(tools=[...]) 的 callable；docstring 即工具描述。
WEB_SEARCH_TOOL = search_web


def dispatch_web_tool(function_name: str, arguments: dict | None = None, **_: Any) -> str:
    """execute_tool_fn 回调：把模型发起的工具调用路由到 search_web。"""
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "tavily_search", "search_web", "web_search_tool"):
        return search_web(
            query=str(args.get("query") or args.get("q") or ""),
            max_results=int(args.get("max_results", 5) or 5),
        )
    return f"未知工具：{name}"
