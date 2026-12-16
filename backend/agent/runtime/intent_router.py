"""统一意图路由：规则层 + 意图目录层 + LLM 层 + reconcile + 策略（阶段一/三）。

接入点在 `agent_chat_service.chat()` 构造 prompt 之前。默认 shadow：
`classify()` 的结果只写审计 trace，不参与实际派发；开 `INTENT_ROUTER_ENABLED`
后才通过兼容桥接写入现有 `workflow_starts` 契约，下游执行层完全不动。
"""
from __future__ import annotations

import asyncio
import json
import re

import settings as app_settings
from agent.llm.service import llm_service
from agent.runtime.contracts import RunMode
from agent.runtime.intent_catalog import catalog_prompt, get_intent, intent_for_workflow
from agent.runtime.intent_rules import intent_name_for_workflow, match_workflow
from agent.runtime.slot_extractor import (
    extract, merge_llm_slots, missing_required,
)
from agent.runtime.tool_registry import detect_requested_skills
from app.schemas.intent import IntentDefinition, IntentEnvelope

_INTENT_JSON_PROMPT = """你是意图识别器，不回答问题。
根据用户输入、近期对话和意图目录输出严格 JSON（不要 markdown 代码块）：
{
  "intent_name": "...", "domain": "...", "action": "...",
  "confidence": 0.0, "target_workflow": "...",
  "slots": {"<name>": "<value>"}, "missing_slots": [],
  "need_clarification": false, "clarification": "",
  "risk_level": "low", "sub_intents": [], "reason": ""
}
要求：1) 识别一个或多个意图；2) 抽取已知槽位；3) 列出缺失必填槽位；
4) 不猜测未提供的事实；5) 无法匹配时 intent_name=unknown；
6) 不把附件说明/提示词写进 slots。
"""

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _parse_strict_json(raw: str) -> dict | None:
    """去代码块围栏 + json.loads；失败返回 None，绝不抛给主链路。"""
    text = _FENCE_RE.sub("", str(raw or "")).strip()
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _fmt_window(window: list[dict] | None) -> str:
    lines = []
    for item in (window or [])[-12:]:
        if not isinstance(item, dict):
            continue
        role = "用户" if item.get("role") == "user" else "助手"
        lines.append(f"{role}: {str(item.get('text') or '')[:500]}")
    return "\n".join(lines) or "（无）"


def _fmt_attachments(attachments: dict | None) -> str:
    """只注入附件元信息，不把正文塞进意图识别 prompt。"""
    if not isinstance(attachments, dict) or not attachments:
        return "（无）"
    file = attachments.get("file")
    name = file.get("name") if isinstance(file, dict) else ""
    return f"文件={name or '无'}；图片={'有' if attachments.get('image') else '无'}"


def _rule_classify(
    message: str, *, declared: str = "", window: list[dict] | None = None,
    attachments: dict | None = None, skill: str = "",
    known_slots: dict | None = None,
) -> IntentEnvelope:
    """规则层：确定性、可解释，对高风险与明确工作流给高置信。"""
    workflow_id, confidence, reason = match_workflow(message, declared)
    # 无明确信号的闲聊给规则层基准置信 0.6（不是概率，只用于分档）。
    confidence = confidence or 0.6
    name = intent_name_for_workflow(workflow_id) if workflow_id else "chat"
    definition = get_intent(name) or get_intent("chat") or IntentDefinition(name="chat")

    allowed = set(detect_requested_skills(message)) | set(definition.allowed_tools)  # type: ignore[union-attr]
    inline = str(skill or "").strip()
    if inline:
        allowed.add(inline)

    slots = extract(
        message, window=window, attachments=attachments, skill=skill,
        intent=definition,  # type: ignore[arg-type]
        known_slots=known_slots,
    )
    return IntentEnvelope(
        domain=definition.domain,            # type: ignore[union-attr]
        action=definition.action,            # type: ignore[union-attr]
        intent_name=name,
        confidence=confidence,
        target_workflow=definition.target_workflow,  # type: ignore[union-attr]
        slots=slots,
        missing_slots=missing_required(slots),
        risk_level=definition.risk_level,    # type: ignore[union-attr]
        confirmation_required=bool(definition.confirmation_required),  # type: ignore[union-attr]
        allowed_tools=sorted(allowed),
        reason=reason,
    )


async def _llm_classify(
    message: str, *, window: list[dict] | None = None,
    attachments: dict | None = None, use_llm: bool = True,
) -> IntentEnvelope:
    """LLM 层：同步调用放线程池，不阻塞事件循环；失败回退 unknown。"""
    if not use_llm:
        return IntentEnvelope(intent_name="unknown", reason="LLM 层未启用")
    prompt = "\n".join([
        _INTENT_JSON_PROMPT,
        catalog_prompt(),
        "【近期对话】" + _fmt_window(window),
        "【附件】" + _fmt_attachments(attachments),
        "【用户消息】" + str(message or ""),
    ])
    try:
        raw = await asyncio.to_thread(llm_service.invoke, prompt, RunMode.LIVE)
    except Exception as exc:  # noqa: BLE001 - LLM 失败不能拖垮主对话
        return IntentEnvelope(intent_name="unknown", reason=f"LLM 调用失败：{type(exc).__name__}")
    data = _parse_strict_json(raw)
    if data is None:
        return IntentEnvelope(intent_name="unknown", reason="LLM 输出非合法 JSON")
    # prompt 约定 slots 是 {"<name>": "<value>"}，先归一为 Slot 结构再校验。
    raw_slots = data.get("slots")
    if isinstance(raw_slots, dict):
        data["slots"] = {
            str(name): ({"name": str(name), "value": value,
                         "status": "inferred", "source": "inferred"}
                        if not isinstance(value, dict) else value)
            for name, value in raw_slots.items()
        }
    try:
        return IntentEnvelope.model_validate(data)
    except Exception as exc:  # noqa: BLE001 - 字段非法同样回退
        return IntentEnvelope(intent_name="unknown", reason=f"LLM 意图字段非法：{type(exc).__name__}")


def _reconcile(rule: IntentEnvelope, llm: IntentEnvelope) -> IntentEnvelope:
    """合并：规则层对高风险/明确工作流有否决权；否则以 LLM 为主。"""
    out = llm.model_copy(deep=True)
    if rule.confirmation_required:
        out.confirmation_required = True
        if rule.risk_level in ("high", "critical"):
            out.risk_level = rule.risk_level
    if rule.target_workflow and rule.confidence >= 0.9:
        out.target_workflow = rule.target_workflow
        if out.intent_name in ("", "unknown"):
            out.intent_name = intent_name_for_workflow(rule.target_workflow)
        definition = intent_for_workflow(rule.target_workflow)
        if definition:
            out.domain, out.action = definition.domain, definition.action
        out.confidence = max(out.confidence, rule.confidence)
    out.allowed_tools = sorted(set(out.allowed_tools) | set(rule.allowed_tools))
    out.slots = merge_llm_slots(rule.slots, {
        name: slot.value for name, slot in out.slots.items()
    }, intent=intent_for_workflow(out.target_workflow))
    out.missing_slots = missing_required(out.slots)
    out.reason = " | ".join(x for x in (rule.reason, llm.reason) if x)[:400]
    return out


def _apply_policy(envelope: IntentEnvelope, *, clarification_enabled: bool = False) -> IntentEnvelope:
    """置信度分级 / 未知兜底 / 缺槽澄清（阶段三策略，阈值只用于分档）。"""
    out = envelope.model_copy(deep=True)
    if out.intent_name == "unknown" or out.confidence < 0.5:
        out.target_workflow = ""
        if not out.reason:
            out.reason = "低置信/未知意图，按普通问答处理"
    # 会派发工作流的意图缺必填槽位时一律先澄清，不因高置信度盲派发。
    strict_intents = {
        "stock_analysis", "picture_book", "artifact_task",
        "code_delivery", "wechat_publish",
    }
    if clarification_enabled and out.missing_slots and (
        out.confidence < 0.8 or out.intent_name in strict_intents
    ):
        out.need_clarification = True
        out.clarification = (
            "为了准确完成你的请求，请补充：" + "、".join(out.missing_slots) + "。"
        )
        out.target_workflow = ""
    return out


async def classify(
    message: str, *, declared: str = "", window: list[dict] | None = None,
    attachments: dict | None = None, skill: str = "", mode: str = "dry_run",
    known_slots: dict | None = None, use_llm: bool | None = None,
) -> IntentEnvelope:
    """统一入口：规则层先判，必要时再调 LLM；任何异常都降级为 unknown。"""
    try:
        rule = _rule_classify(
            message, declared=declared, window=window, attachments=attachments,
            skill=skill, known_slots=known_slots,
        )
    except Exception as exc:  # noqa: BLE001 - 规则层异常也必须有可用返回
        rule = IntentEnvelope(intent_name="unknown", reason=f"规则层失败：{type(exc).__name__}")

    if rule.confidence >= 0.9 and rule.target_workflow and not rule.missing_slots:
        return _apply_policy(rule, clarification_enabled=bool(getattr(
            app_settings, "intent_clarification_enabled", False)))

    enable_llm = bool(getattr(app_settings, "intent_llm_enabled", False)) if use_llm is None else use_llm
    # dry_run 恒不联网：即使显式 use_llm=True 也不发外部请求。
    llm = await _llm_classify(
        message, window=window, attachments=attachments,
        use_llm=enable_llm and str(mode or "") == "live",
    )
    result = _reconcile(rule, llm) if llm.intent_name != "unknown" else rule
    return _apply_policy(result, clarification_enabled=bool(getattr(
        app_settings, "intent_clarification_enabled", False)))
