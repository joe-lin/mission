"""工具调用人工审批（零新增表：全部投影到 audit_log）。

设计边界：
- 与 workflow human_gate 不同，这里拦的是「高风险工具调用」；
- 审批请求 / 决策 / 消费记录都是 append-only 审计行，决策会回推聊天卡片；
- 同步入口 check_tool_approval_sync() 供 PraisonAI 工具 guard 在线程池里调用，
  内部用独立 DB session，避免复用请求级 AsyncSession 造成跨线程竞争。

语义对齐 PraisonAI Approval：
- scope=once：一次批准只放行一次调用（消费后失效）；
- scope=session：同一 chat_session_id 内重复调用自动放行；
- scope=always：跨会话放行，等价于团队级规则；
- 未决时 fail-closed：拒绝本次调用并提示用户审批后重试。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import audit_repo
from app.repositories.chat_repo import payload
from models.audit_log import AuditLog

REQUEST_ACTION = "tool_approval_request"
DECISION_ACTION = "tool_approval_decision"
USE_ACTION = "tool_approval_use"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def context_id_for(tool_name: str, args: dict | None, actor_ref: str) -> str:
    raw = json.dumps(
        {"tool": str(tool_name or ""), "args": args or {}, "actor": str(actor_ref or "")},
        sort_keys=True, ensure_ascii=False, default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _compact_args(args: dict | None) -> dict:
    out: dict = {}
    for key, value in dict(args or {}).items():
        text = str(value)
        out[str(key)] = text if len(text) <= 300 else text[:300] + "…"
    return out


async def _approval_allowed(
    session: AsyncSession, context_id: str, scope_key: str,
) -> dict | None:
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "tool_approval",
            AuditLog.target_id == context_id,
            AuditLog.action.in_((DECISION_ACTION, USE_ACTION)),
        ).order_by(AuditLog.id)
    )).scalars().all()
    remaining_once = 0
    session_ok = False
    always_ok = False
    for row in rows:
        data = payload(row)
        if row.action == USE_ACTION:
            remaining_once -= 1
            continue
        if not data.get("approved"):
            continue
        scope = str(data.get("scope") or "once")
        if scope == "always":
            always_ok = True
        elif scope == "session" and str(data.get("scope_key") or "") == scope_key:
            session_ok = True
        elif scope == "once":
            remaining_once += 1
    if always_ok or session_ok or remaining_once > 0:
        return {
            "approved": True,
            "scope": "always" if always_ok else ("session" if session_ok else "once"),
            "context_id": context_id,
        }
    return None


async def _append(session: AsyncSession, action: str, target_id: str, data: dict,
                  *, actor_ref: str, request_id: str, event_id: str = "") -> None:
    await audit_repo.insert_audit(session, {
        "event_id": event_id or None,
        "action": action,
        "target_type": "tool_approval",
        "target_id": target_id,
        "occurred_at": _now(),
        "before_json": "{}",
        "after_json": json.dumps(data, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def _post_chat_card(session: AsyncSession, *, group_id: str, chat_session_id: str,
                          card: dict, text: str, actor_ref: str, request_id: str) -> None:
    gid = str(group_id or chat_session_id or "ungrouped")
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": _now(),
        "before_json": "{}",
        "after_json": json.dumps({
            "at": _now(), "group_id": gid, "agent_id": "", "agent_name": "Mission",
            "session_id": str(chat_session_id or ""), "role": "assistant",
            "text": text, "approval_card": card,
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def check_or_request(
    session: AsyncSession, *, tool_name: str, args: dict | None,
    risk_level: str = "high", actor_ref: str = "", request_id: str = "",
    group_id: str = "", chat_session_id: str = "",
) -> dict:
    """检查是否已有批准；没有则写审批请求卡并返回 approved=False。"""
    context_id = context_id_for(tool_name, args, actor_ref)
    scope_key = str(chat_session_id or group_id or actor_ref or "")
    allowed = await _approval_allowed(session, context_id, scope_key)
    if allowed is not None:
        if allowed["scope"] == "once":
            await _append(session, USE_ACTION, context_id, {
                "tool_name": tool_name, "context_id": context_id,
                "at": _now(), "request_id": request_id,
            }, actor_ref=actor_ref, request_id=request_id)
        await session.commit()
        return allowed

    approval_id = uuid.uuid4().hex[:16]
    card = {
        "approval_id": approval_id,
        "tool_name": tool_name,
        "risk_level": risk_level,
        "arguments": _compact_args(args),
        "status": "waiting",
    }
    await _append(session, REQUEST_ACTION, context_id, {
        **card, "context_id": context_id, "actor_ref": actor_ref,
        "scope_key": scope_key, "at": _now(),
    }, actor_ref=actor_ref, request_id=request_id)
    await _post_chat_card(
        session, group_id=group_id, chat_session_id=chat_session_id, card=card,
        text=f"工具「{tool_name}」需要人工审批（风险：{risk_level}）",
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return {"approved": False, "approval_id": approval_id, "context_id": context_id}


async def resolve(
    session: AsyncSession, *, approval_id: str, decision: str, reason: str = "",
    scope: str = "once", actor_ref: str = "", request_id: str = "",
) -> dict:
    """记录人工决策，并把结果回推聊天。"""
    decision = str(decision or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValueError("decision 必须是 approve 或 reject")
    scope = str(scope or "once").strip().lower()
    if scope not in ("once", "session", "always"):
        raise ValueError("scope 必须是 once / session / always")
    candidates = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == REQUEST_ACTION,
            AuditLog.target_type == "tool_approval",
        ).order_by(AuditLog.id.desc()).limit(200)
    )).scalars().all()
    row = next((r for r in candidates if payload(r).get("approval_id") == approval_id), None)
    if row is None:
        raise LookupError(f"未知审批请求: {approval_id}")
    req = payload(row)
    context_id = str(req.get("context_id") or rows.target_id)
    approved = decision == "approve"
    result = {
        "approval_id": approval_id, "context_id": context_id,
        "tool_name": str(req.get("tool_name") or ""),
        "decision": decision, "approved": approved,
        "reason": str(reason or "")[:1000], "scope": scope,
        "scope_key": str(req.get("scope_key") or ""),
        "actor_ref": actor_ref, "at": _now(),
    }
    await _append(session, DECISION_ACTION, context_id, result,
                  actor_ref=actor_ref, request_id=request_id)
    await _post_chat_card(
        session, group_id="", chat_session_id=str(req.get("scope_key") or ""),
        card={**result, "status": "approved" if approved else "rejected"},
        text=f"已记录工具审批：{result['tool_name']} → {decision}"
             + (f"\n原因：{result['reason']}" if result["reason"] else ""),
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return result


def check_tool_approval_sync(**kwargs) -> dict:
    """同步桥接：供线程池中的工具 guard 调用；独立 session + 独立事件循环。"""
    from models import AsyncSessionFactory

    async def _run() -> dict:
        async with AsyncSessionFactory() as session:
            return await check_or_request(session, **kwargs)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_run())
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(_run())).result(timeout=30)
