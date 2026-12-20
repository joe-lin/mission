"""意图规则层：从 agent_chat_service 下沉的确定性纯函数（行为保持不变）。

这些规则是高确定性场景的最后防线：代码交付、股票、公众号、绘本关键词，以及
「明确任务动词 + 产物名词」的通用产物任务。`intent_router` 的规则层复用它们，
`agent_chat_service` 继续 import 同名函数，回归测试不改。
"""
from __future__ import annotations

import re

# 服务端兜底：CLI agent 不输出 WORKFLOW_TASK 标记时，从用户消息保守识别任务型请求。
# 只在「明确任务动词 + 产物名词」同时出现时触发，避免误伤咨询/讨论类对话。
_TASK_VERB_RE = re.compile(
    r"(写|编写|生成|创建|实现|开发|重写|重构|修改|做一个|做个|搭建|发布|部署|修复|改造"
    r"|合并|合代码|上线|发版|交付)"
)
_TASK_NOUN_RE = re.compile(
    r"(脚本|代码|文件|页面|网页|网站|程序|功能|接口|报告|文档|工具|组件|应用|系统|\.py|\.html|\.js|\.ts|\.md)"
)
_CONSULT_RE = re.compile(r"(什么是|为什么|解释一下|讲讲|聊聊|区别是|原理是|介绍一下)")
# 探索式澄清：用户还没给出明确交付物，只是想先把需求聊清楚。
# 即使命中「任务动词 + 产物名词」，也不能直接派发后台工作流。
_CLARIFY_RE = re.compile(
    r"(不知道怎么开始|不知道如何开始|不知道从哪开始|怎么开始|如何开始|从哪开始"
    r"|还没想好|没有想好|先聊聊|先讨论|怎么规划|如何规划|给点建议)"
)

_DELIVERY_RE = re.compile(r"(合并|合代码|merge|上线|发版|部署|deploy|发\s*PR|发布到线上|灰度)")
_STOCK_RE = re.compile(
    r"(股票|股价|A股|港股|美股|买入|卖出|投资|行情|K线|基金|仓位|股吧|"
    r"洋河|茅台|宁德|比亚迪)"
)
_WECHAT_RE = re.compile(r"(公众号|微信文章|微信公号|wechat|草稿箱|头条)")
_PICTURE_RE = re.compile(r"(绘本|图画书|picture[\s-]?book)", re.IGNORECASE)
# 自动化/定时任务：由 timer_create 工具处理，不派发工作流。
# 命中「创建/设置 + 定时/周期词」或明确的时间频率表达时视为 timer 请求。
_TIMER_RE = re.compile(
    r"(自动化任务|定时任务|提醒我|每天\s*\d{1,2}\s*[:：点]?|每日\s*\d{1,2}"
    r"|每周[一二三四五六日天]|每隔?\s*\d+\s*(分钟|小时|天)|周期性?任务"
    r"|定时执行|按时执行|schedule\s+a?\s*timer|remind\s+me|every\s+day)",
    re.IGNORECASE,
)


def is_timer_request(text: str) -> bool:
    """确定性识别定时/自动化任务请求（交由 timer_create 工具而非工作流）。"""
    return bool(_TIMER_RE.search(str(text or "")))
# 规则层新增信号（不动历史 _is_task_request / _pick_workflow_id 的行为）：
# 1) 纯 6 位代码 + 交易语境；2) 任务动词 + 任意白名单扩展名文件。
_STOCK_CONTEXT_RE = re.compile(r"(买|卖|股|行情|投资|分析|涨|跌|基金)")
_FILE_TASK_RE = re.compile(
    r"[A-Za-z0-9_.-]+\.(?:html?|css|jsx?|tsx?|vue|py|md|json|ya?ml|txt|sh|sql|csv|xml|svg)"
    r"(?![A-Za-z0-9_-])", re.IGNORECASE,
)

_TASK_ACK = (
    "收到，这是一项需要产出交付物的任务，我已提交后台工作流处理；"
    "执行完成后会把结论和产物回推到群里。"
)


def _pick_workflow_id(request: str, declared: str = "") -> str:
    """选择工作流：agent 的判定优先，服务端正则只在 agent 没给时兜底。

    agent-first 原则：agent 看过用户原始内容后调用 start_workflow 时给出的
    workflow_id 是它的判定结果，只要属于合法工作流就直接使用；只有 agent 没给
    （declared 为空/非法）时，才用关键词正则兜底：
    - 代码仓库合并/上线/发版 → code-delivery（含人工 gate）
    - 股票分析 / 公众号头条内容 → 专用工作流
    - 其余 → default（AgentFlow 意图→执行→落盘→反馈，自动闭环）
    """
    text = str(request or "")
    chosen = str(declared or "").strip()
    # agent 明确给出合法工作流 → 尊重它的判定，不再用正则覆盖。
    if chosen:
        from agent.runtime.intent_catalog import INTENT_WORKFLOW_IDS
        if chosen in INTENT_WORKFLOW_IDS:
            return chosen
    # 兜底：agent 没给或给了非法值，才由服务端正则决定。
    if _DELIVERY_RE.search(text):
        return "code-delivery"
    if _STOCK_RE.search(text):
        return "stock-investment"
    if _WECHAT_RE.search(text):
        return "wechat-article"
    return "default"


def _is_task_request(message: str) -> bool:
    """保守判断用户消息是否为「需要产出可交付产物」的任务型请求。"""
    text = str(message or "")
    if not text:
        return False
    # 纯咨询优先排除（除非同时含明确任务动词）
    if _CONSULT_RE.search(text) and not _TASK_VERB_RE.search(text):
        return False
    # 探索式澄清优先于任务关键词：这类消息要先对话，不启动工作流。
    if _CLARIFY_RE.search(text):
        return False
    return bool(_TASK_VERB_RE.search(text) and _TASK_NOUN_RE.search(text))


def _task_fallback(message: str, starts: list[dict]) -> tuple[list[dict], str]:
    """无任何工作流启动意图时，为明确任务型请求补一个启动意图并给出确认回复。

    对 SDK 主对话与 CLI agent 一视同仁：两者都可能直接在聊天里吐出完整产物而
    不走闭环。返回 (starts, ack)，未命中时 ack 为空串且不改动 starts。
    """
    if starts or not _is_task_request(message):
        return starts, ""
    return ([{
        "workflow_id": _pick_workflow_id(message),
        "request": str(message)[:2000],
        "group_id": "",
    }], _TASK_ACK)


def _extract_symbol_fallback(text: str) -> str:
    """从 Agent 回复里提取 6 位 A 股代码，补工具漏填的 symbol。"""
    m = re.search(r"\b(\d{6})\b", str(text or ""))
    return m.group(1) if m else ""


def match_workflow(request: str, declared: str = "") -> tuple[str, float, str]:
    """规则层的统一工作流匹配。

    与 `_pick_workflow_id` 的区别：后者对任何消息都返回 "default"（历史兜底语义），
    本函数只在有明确信号时返回工作流 id，否则返回空串，避免把闲聊误派发。
    """
    text = str(request or "")
    chosen = str(declared or "").strip()
    if is_timer_request(text):
        return "", 0.0, "定时任务意图（由 timer_create 工具处理）"
    if _DELIVERY_RE.search(text):
        return "code-delivery", 0.95, "代码交付关键词"
    pure_code = re.search(r"\b\d{6}\b", text)
    if (_STOCK_RE.search(text) or chosen == "stock-investment"
            or (pure_code and _STOCK_CONTEXT_RE.search(text))):
        return "stock-investment", 0.9, "股票投资关键词/声明"
    if _WECHAT_RE.search(text) or chosen == "wechat-article":
        return "wechat-article", 0.9, "公众号/头条关键词"
    if _PICTURE_RE.search(text):
        return "picture-book", 0.9, "绘本关键词"
    if _is_task_request(text) or (_TASK_VERB_RE.search(text) and _FILE_TASK_RE.search(text)):
        return "default", 0.85, "明确任务动词+产物名词"
    return "", 0.0, "无确定性信号"


def intent_name_for_workflow(workflow_id: str) -> str:
    """工作流 id → 规则层意图名（目录未命中时回落到 chat）。"""
    return {
        "code-delivery": "code_delivery",
        "stock-investment": "stock_analysis",
        "wechat-article": "wechat_publish",
        "picture-book": "picture_book",
        "default": "artifact_task",
    }.get(str(workflow_id or "").strip(), "chat")
