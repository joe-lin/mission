"""工作流启动工具：让 Agent 从自然语言识别意图并异步启动工作流。

与 memory_tool 同构：工具本身**同步**，只把「启动意图」追加到 contextvars
缓冲区；由 async 调用方（agent_chat_service）drain 后真正创建 run 并回推
聊天卡片。这样不破坏同步工具链，也不需要工具内部开 DB 事务。
dry_run 下 invoke_with_tools 统一拦截，不会触发。
"""
from __future__ import annotations

import contextvars
import json

from app.core.logging import get_logger
from tools.akshare_loader import MAX_SYMBOLS, normalize_symbols

logger = get_logger()

TOOL_NAME = "start_workflow"

_pending: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "workflow_start_pending", default=None
)


def start_capture() -> contextvars.Token:
    return _pending.set([])


def drain_capture(token: contextvars.Token | None = None) -> list[dict]:
    items = list(_pending.get() or [])
    _pending.set([])
    if token is not None:
        try:
            _pending.reset(token)
        except (ValueError, RuntimeError):
            pass
    return items


def start_workflow(
    workflow_id: str, request: str, symbol: str = "", group_id: str = "",
) -> str:
    """启动一个工作流来处理用户的复杂任务（如股票投资分析、代码交付）。

    Args:
        workflow_id: 工作流标识。只有明确合并/上线/发版才用 code-delivery；
            股票投资分析用 stock-investment；公众号/头条文章用 wechat-article；
            写文件/生成页面/报告等通用任务一律用 default。
        request: 用户的原始需求，务必保留具体对象与目标（如「分析洋河股份今天是否适合买入」）。
        symbol: 可选，股票分析强烈建议填写：规范股票代码，可逗号分隔传多个（最多 3 个），
            如 002304 / 600519,00700.HK,AAPL.US；不要传「名称+代码」混合串，
            若用户只给了无法识别的公司名/简称，请先追问标准代码再调用本工具。
        group_id: 可选，当前群聊标识；不传时回推到主聊天。

    Returns:
        启动确认文本（实际 run_id 由系统在聊天卡片中给出）；symbol 非法时返回原因且不启动。
    """
    workflow_id = str(workflow_id or "").strip()
    request = str(request or "").strip()
    if not workflow_id:
        return "工作流启动失败：缺少 workflow_id。"
    if not request:
        return "工作流启动失败：需求内容为空。"
    if len(request) > 2000:
        request = request[:2000]
    raw_symbol = str(symbol or "").strip()
    symbols: list[str] = []
    if raw_symbol:
        symbols, issues = normalize_symbols(raw_symbol)
        if issues:
            return (
                f"工作流启动失败：{'；'.join(issues)}。"
                f"请让用户确认后提供最多 {MAX_SYMBOLS} 个规范股票代码（如 600519 / 00700.HK / AAPL.US）。"
            )
    intent = {
        "workflow_id": workflow_id,
        "request": request,
        "symbol": ", ".join(symbols),
        "group_id": str(group_id or "").strip(),
    }
    if symbols:
        intent["symbols"] = symbols
    buf = _pending.get()
    if buf is None:
        return "工作流启动未开启捕获：本次运行未启用工作流工具。"
    buf.append(intent)
    logger.info("start_workflow captured: %s", json.dumps(intent, ensure_ascii=False))
    return f"已提交工作流「{workflow_id}」启动请求：{request[:60]}"


WORKFLOW_TOOL = start_workflow


def dispatch_workflow_tool(function_name: str, arguments: dict | None = None, **_: object) -> str:
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "launch_workflow", "run_workflow"):
        symbol = str(args.get("symbol") or "")
        if not symbol and isinstance(args.get("symbols"), (list, tuple)):
            symbol = ", ".join(str(x or "") for x in args["symbols"])
        return start_workflow(
            workflow_id=str(args.get("workflow_id") or ""),
            request=str(args.get("request") or args.get("task") or ""),
            symbol=symbol,
            group_id=str(args.get("group_id") or ""),
        )
    return f"未知工具：{name}"
