"""股票数据检索工具（阶段一·轻量版，复用 web_search / Tavily，零新增依赖）。

背景：结构化数据工具（行情/技术指标/财报/新闻/内部人交易）强依赖
yfinance / Alpha Vantage 外网。阶段一先把「股票数据可获取」这条链路打通：
用 web_search 的网页检索能力做定向查询，返回精简文本，明确标注「网页检索」而非
实时行情终端数据。阶段二再视效果引入结构化 yfinance/Alpha Vantage 数据源。

- 复用 web_search_tool.search_web：无 TAVILY_API_KEY 时自动降级、不抛异常；
- 按 aspect（行情/财报/新闻/综合）拼定向检索词，避免把通用网页噪声塞进上下文；
- 暴露 dispatcher 供 LLM.get_response(execute_tool_fn=...) 回调。
"""
from __future__ import annotations

from typing import Any

from tools.web_search_tool import search_web

# 工具名（模型在 tool_calls 里引用的函数名）
TOOL_NAME = "stock_data_search"

# 检索维度 → 查询模板。模板里 {symbol} 由调用方填入股票代码/公司名。
_ASPECT_TEMPLATES: dict[str, str] = {
    "quote": "{symbol} 股价 最新行情 涨跌幅 成交量 市值",
    "financials": "{symbol} 财报 营收 净利润 毛利率 市盈率 基本面",
    "news": "{symbol} 最新新闻 公告 研报 机构观点",
    "all": "{symbol} 股票 行情 财报 最新新闻",
}
DEFAULT_ASPECT = "all"


def build_query(symbol: str, aspect: str = DEFAULT_ASPECT) -> str:
    """按维度拼检索词；未知维度回落综合，避免模型自由拼出无意义查询。"""
    key = (aspect or "").strip().lower() or DEFAULT_ASPECT
    template = _ASPECT_TEMPLATES.get(key, _ASPECT_TEMPLATES[DEFAULT_ASPECT])
    return template.format(symbol=str(symbol or "").strip())


def search_stock_data(symbol: str, aspect: str = DEFAULT_ASPECT, max_results: int = 5) -> str:
    """检索某只股票的公开行情、财报或新闻信息（网页检索，非实时行情终端）。

    Args:
        symbol: 股票代码或公司名称，例如 "600519"、"贵州茅台"、"NVDA"。
        aspect: 检索维度，可选 quote（行情）/ financials（财报）/ news（新闻）/ all（综合）。
        max_results: 返回的结果条数（1-10）。

    Returns:
        带来源标注的精简检索文本；检索不可用时返回明确提示。
    """
    symbol = str(symbol or "").strip()
    if not symbol:
        return "股票数据检索失败：缺少股票代码或公司名称。"

    query = build_query(symbol, aspect)
    max_results = max(1, min(10, int(max_results or 5)))
    body = search_web(query, max_results=max_results)
    header = f"【股票数据检索 · {symbol} · {aspect or DEFAULT_ASPECT}｜来源：公开网页检索，非实时行情终端】\n"
    return header + body


# 传给 LLM.get_response(tools=[...]) 的 callable；docstring 即工具描述。
STOCK_DATA_TOOL = search_stock_data


def dispatch_stock_data(function_name: str, arguments: dict | None = None, **_: Any) -> str:
    """execute_tool_fn 回调：把模型发起的股票检索调用路由到 search_stock_data。"""
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "search_stock_data", "get_stock_data"):
        return search_stock_data(
            symbol=str(args.get("symbol") or args.get("ticker") or args.get("query") or ""),
            aspect=str(args.get("aspect") or DEFAULT_ASPECT),
            max_results=int(args.get("max_results", 5) or 5),
        )
    return f"未知工具：{name}"
