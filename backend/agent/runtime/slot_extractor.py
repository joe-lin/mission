"""槽位层：用户显式 / 上下文 / 附件 / 推断四来源统一抽取（阶段二基础设施）。

只产出结构化 `Slot`，不决定路由：路由由 intent_router 的策略层负责。
确定性抽取器（pick_filename / _extract_symbol_fallback / detect_requested_skills）
继续复用，避免重写已经跑通的规则。
"""
from __future__ import annotations

import re

from agent.runtime.intent_rules import _extract_symbol_fallback
from agent.runtime.tool_registry import detect_requested_skills
from app.schemas.intent import IntentDefinition, Slot
from app.workflows.default_task.materialize import pick_filename

_THEME_RE = re.compile(
    r"(?:关于|主题[是为]?|画一个|做一个)(.{1,24}?)(?:的)?(?:绘本|图画书|picture[\s-]?book)",
    re.IGNORECASE,
)
_THEME_PREFIX_RE = re.compile(r"^(?:关于|主题[：:]?[是为]?)\s*")
_TITLE_RE = re.compile(r"(?:标题|题目)[：:是为]\s*(.{1,60})")


def _put(
    slots: dict[str, Slot], name: str, value, *, status: str = "filled",
    source: str = "user", required: bool = False,
) -> None:
    value = str(value or "").strip() if isinstance(value, str) else value
    if value in (None, ""):
        return
    current = slots.get(name)
    # 用户显式值优先于上下文/推断；先到先得，除非当前是 missing。
    if current and current.status == "filled" and current.source == "user":
        return
    slots[name] = Slot(
        name=name, value=value, required=required or (current.required if current else False),
        status=status, source=source,  # type: ignore[arg-type]
    )


def extract(
    message: str, *, window: list[dict] | None = None,
    attachments: dict | None = None, skill: str = "",
    intent: IntentDefinition | None = None,
    known_slots: dict | None = None,
) -> dict[str, Slot]:
    """按意图定义抽取槽位；未提供的必填槽位标 missing，不编造事实。"""
    text = str(message or "")
    slots: dict[str, Slot] = {}
    required = set((intent.required_slots if intent else []) or [])

    # 1) 用户显式：文件名 / 股票码 / 技能名 / 主题 / 标题
    fname = pick_filename(text)
    if fname:
        _put(slots, "target_file", fname, required="target_file" in required)
    sym = _extract_symbol_fallback(text)
    if sym:
        _put(slots, "symbol", sym, required="symbol" in required)
    for name in detect_requested_skills(text):
        _put(slots, "skill", name, required="skill" in required)
    inline_skill = str(skill or "").strip()
    if inline_skill:
        _put(slots, "skill", inline_skill, required="skill" in required)
    theme = _THEME_RE.search(text)
    if theme:
        value = _THEME_PREFIX_RE.sub("", theme.group(1)).strip()
        _put(slots, "theme", value, required="theme" in required)
    title = _TITLE_RE.search(text)
    if title:
        _put(slots, "title", title.group(1).strip(), required="title" in required)

    # 2) 上下文补全：先读对话窗口（最近 12 条），再由持久化 known_slots 覆盖。
    for item in (window or [])[-12:]:
        ctx = str(item.get("text") or "") if isinstance(item, dict) else ""
        if not ctx:
            continue
        ctx_file = pick_filename(ctx)
        if ctx_file and "target_file" not in slots:
            _put(slots, "target_file", ctx_file, status="inferred", source="context",
                 required="target_file" in required)
        ctx_sym = _extract_symbol_fallback(ctx)
        if ctx_sym and "symbol" not in slots:
            _put(slots, "symbol", ctx_sym, status="inferred", source="context",
                 required="symbol" in required)
    for raw_name, raw_value in (known_slots or {}).items():
        name = str(raw_name or "").strip()
        if name and name not in slots and raw_value not in (None, ""):
            _put(slots, name, raw_value, status="inferred", source="context",
                 required=name in required)

    # 3) 附件事实：文件名进 source 槽位，正文不塞进 slots（避免大对象和提示词注入）。
    raw_file = (attachments or {}).get("file") if isinstance(attachments, dict) else None
    if isinstance(raw_file, dict):
        _put(slots, "source", raw_file.get("name") or "", status="filled",
             source="attachment", required="source" in required)
        if raw_file.get("text") and "attachment_text" not in slots:
            slots["attachment_text"] = Slot(
                name="attachment_text", value="[已提供附件正文]", status="filled",
                source="attachment",
            )
    if isinstance(attachments, dict) and attachments.get("image"):
        slots["image"] = Slot(name="image", value="[已提供图片]", status="filled", source="attachment")

    # 4) 按意图 required_slots 补齐 missing。
    for name in sorted(required):
        if name not in slots:
            slots[name] = Slot(name=name, required=True, status="missing")
    return slots


def merge_llm_slots(
    slots: dict[str, Slot], raw_slots: dict | None,
    intent: IntentDefinition | None = None,
) -> dict[str, Slot]:
    """把 LLM 抽取的槽位并入确定性结果；已有用户显式值不被覆盖。"""
    out = dict(slots)
    required = set((intent.required_slots if intent else []) or [])
    for raw_name, raw in (raw_slots or {}).items():
        name = str(raw_name or "").strip()
        if not name:
            continue
        current = out.get(name)
        if current and current.status == "filled" and current.source == "user":
            continue
        value = raw.get("value") if isinstance(raw, dict) else raw
        if value in (None, ""):
            continue
        out[name] = Slot(
            name=name, value=value, required=name in required or bool(current and current.required),
            status="inferred", source="inferred",
        )
    for name in sorted(required):
        if name not in out:
            out[name] = Slot(name=name, required=True, status="missing")
    return out


def missing_required(slots: dict[str, Slot]) -> list[str]:
    """按槽位状态列出仍缺失的必填项。"""
    return [
        name for name, slot in slots.items()
        if slot.required and slot.status == "missing"
    ]
