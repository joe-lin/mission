"""复盘链路埋点：用户需求 → 意图识别 → 工具调用 → 技能调用。

零新增表：全部写 audit_log（append-only），复用现有 request_id/actor_ref 分区。
两类事实：
- skill_invocation：每个本轮"被调用"的技能一行（细粒度）。
- chat_chain_summary：每次 chat 请求一行汇总（快速复盘）。

写入失败不得影响主对话：调用方包 try/except，本模块函数只负责构造与落库。
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import audit_repo


ACTION_SKILL = "skill_invocation"
ACTION_SUMMARY = "chat_chain_summary"
ACTION_CASE = "case_label"
TARGET_TYPE = "chain_trace"
CASE_LABELS = ("goodcase", "badcase")


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _skill_meta(name: str) -> tuple[str, str]:
    """返回 (version, executor_binding)；未登记技能给空串。"""
    try:
        from agent.runtime import tool_registry
        m = tool_registry.get_manifest(name, "skill")
        if m:
            return m.version, m.executor_binding
    except Exception:  # noqa: BLE001
        pass
    return "", ""


def collect_skills(
    *, message: str = "", inline_skill: str = "",
    declared_skills: list[str] | None = None,
    custom_skill_names: list[str] | None = None,
    intent_payload: dict | None = None,
) -> list[dict]:
    """汇总本轮命中的技能，带来源与 manifest 元信息；按名字去重。

    来源优先级（先记录者胜）：inline（用户当轮选中）> detected（消息内点名）
    > intent（意图槽位）> agent（agent 配置声明）> custom（用户自建快照）。
    """
    found: dict[str, dict] = {}

    def add(name: Any, source: str) -> None:
        clean = str(name or "").strip()
        if not clean or clean in found:
            return
        version, binding = _skill_meta(clean)
        found[clean] = {
            "name": clean, "source": source,
            "version": version, "executor_binding": binding,
        }

    add(inline_skill, "inline")

    try:
        from agent.runtime import tool_registry
        for name in tool_registry.detect_requested_skills(message or ""):
            add(name, "detected")
    except Exception:  # noqa: BLE001
        pass

    slots = (intent_payload or {}).get("slots") or {}
    skill_slot = slots.get("skill") if isinstance(slots, dict) else None
    if isinstance(skill_slot, dict):
        add(skill_slot.get("value"), "intent")
    elif skill_slot is not None:
        add(getattr(skill_slot, "value", skill_slot), "intent")

    for name in (declared_skills or []):
        add(name, "agent")
    for name in (custom_skill_names or []):
        add(name, "custom")

    return list(found.values())


def collect_tool_names(usage: dict | None) -> list[str]:
    """从 usage.tool_calls 提取工具名（去重、保序）。"""
    names: list[str] = []
    for raw in ((usage or {}).get("tool_calls") or []):
        if isinstance(raw, dict):
            name = str(raw.get("name") or raw.get("tool_name") or "")
        else:
            name = str(getattr(raw, "name", "") or getattr(raw, "tool_name", "") or "")
        if name and name not in names:
            names.append(name)
    return names


async def write_skill_invocations(
    session: AsyncSession, skills: list[dict], *,
    group_id: str = "", session_id: str = "", agent_id: str = "",
    actor_ref: str = "", request_id: str = "", trace_id: str = "",
) -> None:
    """每个技能写一行 invocation 审计。"""
    at = _now()
    for skill in skills or []:
        payload = {
            "skill_name": skill.get("name", ""),
            "source": skill.get("source", ""),
            "version": skill.get("version", ""),
            "executor_binding": skill.get("executor_binding", ""),
            "group_id": group_id, "session_id": session_id,
            "agent_id": agent_id, "trace_id": trace_id,
            "at": at,
        }
        await audit_repo.insert_audit(session, {
            "event_id": None,
            "action": ACTION_SKILL,
            "target_type": TARGET_TYPE,
            # target_id 统一存 trace_id，使所有链路行可用同一关联键查询；技能名在载荷里。
            "target_id": trace_id or str(skill.get("name") or "unknown"),
            "occurred_at": at,
            "before_json": "{}",
            "after_json": json.dumps(payload, ensure_ascii=False),
            "actor_ref": actor_ref,
            "request_id": request_id,
        })


# 成本估算（USD / 1K tokens）；未知模型返回 0.0，仅供成本归集口径统一
MODEL_COST_PER_1K: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4o": (0.0025, 0.01),
    "gpt-4.1-mini": (0.0004, 0.0016),
    "gpt-4.1": (0.002, 0.008),
    "claude-3-5-sonnet": (0.003, 0.015),
    "deepseek-chat": (0.00027, 0.0011),
}


def estimate_cost(token_usage: dict | None, model: str = "") -> float:
    """按模型归集单次调用估算成本；未知模型或缺失用量返回 0.0。"""
    usage = token_usage or {}
    rate = MODEL_COST_PER_1K.get(str(model or "").lower())
    if not rate:
        return 0.0
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    return round(prompt / 1000 * rate[0] + completion / 1000 * rate[1], 6)


def collect_tool_results(usage: dict | None, *, limit: int = 50) -> list[dict]:
    """从 usage.tool_calls 提取脱敏工具结果摘要（写库前还会经 redact_payload）。"""
    out: list[dict] = []
    for raw in ((usage or {}).get("tool_calls") or [])[:limit]:
        if isinstance(raw, dict):
            name = str(raw.get("name") or raw.get("tool_name") or "")
            result = raw.get("result") or raw.get("result_summary") or raw.get("output") or ""
            status = str(raw.get("status") or "")
        else:
            name = str(getattr(raw, "name", "") or getattr(raw, "tool_name", "") or "")
            result = getattr(raw, "result", "") or getattr(raw, "result_summary", "")
            status = str(getattr(raw, "status", "") or "")
        if not name:
            continue
        out.append({
            "name": name,
            "status": status,
            "result_summary": str(result)[:1000],
        })
    return out


def collect_prompt_refs(usage: dict | None) -> list[str]:
    """取本次回答实际加载的 prompt_ref@version；无 trace 透传时回退进程已加载清单。"""
    refs = (usage or {}).get("prompt_refs")
    if isinstance(refs, list) and refs:
        return [str(r) for r in refs if r]
    from agent.roles.prompt_bundle import loaded_prompt_refs
    return loaded_prompt_refs()


async def write_chain_summary(
    session: AsyncSession, *, message: str, intent, intent_payload: dict | None,
    intent_phase: str = "", tool_names: list[str] | None = None,
    skills: list[dict] | None = None, workflow_ids: list[str] | None = None,
    reply: str = "", elapsed_ms: int = 0, prompt_refs: list[str] | None = None,
    group_id: str = "", session_id: str = "", agent_id: str = "", agent_name: str = "",
    actor_ref: str = "", request_id: str = "", trace_id: str = "",
    token_usage: dict | None = None, model: str = "", status: str = "succeeded",
    error: str = "", cost: float | None = None, full_prompt: str = "",
    tool_results: list[dict] | None = None, outbound: list[dict] | None = None,
) -> None:
    """写一条请求级链路汇总审计（含 token/cost/status/error/完整 prompt/工具结果与外发正文）。"""
    at = _now()
    usage = token_usage or {}
    payload = {
        "trace_id": trace_id,
        "message": message,
        "intent_name": getattr(intent, "intent_name", ""),
        "intent_phase": intent_phase,
        "confidence": getattr(intent, "confidence", 0.0),
        "risk_level": getattr(intent, "risk_level", ""),
        "target_workflow": getattr(intent, "target_workflow", ""),
        "intent": intent_payload or {},
        "tool_names": tool_names or [],
        "skill_names": [s.get("name", "") for s in (skills or [])],
        "skills": skills or [],
        "workflow_ids": workflow_ids or [],
        "prompt_refs": list(prompt_refs or []),
        "reply_summary": str(reply or "")[:500],
        "elapsed_ms": int(elapsed_ms or 0),
        "group_id": group_id, "session_id": session_id,
        "agent_id": agent_id, "agent_name": agent_name,
        # §6.2 / P2 ③ 全链路可观测补全
        "token_usage": {
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        },
        "model": str(model or ""),
        "cost": float(cost) if cost is not None else estimate_cost(usage, model),
        "status": str(status or "succeeded"),
        "error": str(error or "")[:1000],
        "full_prompt": str(full_prompt or "")[:12000],
        "tool_results": tool_results or [],
        "outbound": outbound or [],
        "at": at,
    }
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": ACTION_SUMMARY,
        "target_type": TARGET_TYPE,
        "target_id": trace_id or "unknown",
        "occurred_at": at,
        "before_json": "{}",
        "after_json": json.dumps(payload, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


def make_trace_id(request_id: str = "") -> str:
    """链路关联 ID：优先 request_id，缺失时生成，保证汇总与技能行可关联。"""
    return str(request_id or "").strip() or uuid.uuid4().hex[:16]


async def write_case_label(
    session: AsyncSession, *, trace_id: str, label: str, note: str = "",
    message: str = "", intent_name: str = "", skill_names: list[str] | None = None,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """标记一条链路为 goodcase/badcase（append-only，保留每次改标历史）。

    快照自带 message/intent/skill_names，便于复盘列表无需 join 即可展示。
    """
    if label not in CASE_LABELS:
        raise ValueError(f"invalid case label: {label}")
    at = _now()
    payload = {
        "trace_id": trace_id, "label": label, "note": note,
        "message": message, "intent_name": intent_name,
        "skill_names": skill_names or [], "at": at,
    }
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": ACTION_CASE,
        "target_type": TARGET_TYPE,
        "target_id": trace_id,
        "occurred_at": at,
        "before_json": "{}",
        "after_json": json.dumps(payload, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    return payload
