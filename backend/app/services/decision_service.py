"""C 端决策通知流（先问清单 → 定过了 → 问过了 → 一句话小卡 → 本人确认 → 决定记录 → 新事件）。

设计要点：
- 事实源全部落 audit_log（decision_request / decision_record / decision_revoke + group_chat_turn 卡片）；
- 确认 token 由服务端签名，绑定 decision_id / owner_ref / bound_hash / 过期时间，一次性消费；
- 「是本人?」不成立时直接忽略，不写决定、不发新事件；
- 用户级通知渠道由 notification_channel_service 解析，站内小卡始终兜底。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import policy
from app.core.errors import ValidationError
from app.repositories import audit_repo, chat_repo, event_repo

logger = logging.getLogger("mission.decision")

FMT = "%Y-%m-%d %H:%M:%S"
REQUEST_ACTION = "decision_request"
RECORD_ACTION = "decision_record"
REVOKE_ACTION = "decision_revoke"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(FMT)


def _expired(value: str) -> bool:
    if not value:
        return False
    try:
        return _now() > datetime.strptime(value, FMT).replace(tzinfo=timezone.utc)
    except ValueError:
        return False


def _decision_cfg() -> dict:
    try:
        return (policy.load_permissions().get("decision_flow") or {})
    except policy.PolicySchemaError:
        return {"ask_categories": [], "ttl_s": 1800, "standing_rule_ttl_s": 2592000}


def _secret() -> bytes:
    import settings

    return str(getattr(settings, "AUTH_SESSION_SECRET", "") or "").encode("utf-8")


def sign_confirm_token(
    *, decision_id: str, owner_ref: str, bound_hash: str, expires_at: str,
) -> str:
    """签发确认 token（HMAC，绑定决策与用户，防篡改与跨用户复用）。"""
    secret = _secret()
    if not secret:
        raise ValidationError("缺少 AUTH_SESSION_SECRET，无法签发确认 token")
    body = f"{decision_id}|{owner_ref}|{bound_hash}|{expires_at}"
    sig = hmac.new(secret, body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return f"{decision_id}.{sig}"


def verify_confirm_token(
    *, token: str, decision_id: str, owner_ref: str, bound_hash: str, expires_at: str,
) -> bool:
    expected = sign_confirm_token(
        decision_id=decision_id, owner_ref=owner_ref,
        bound_hash=bound_hash, expires_at=expires_at,
    )
    return bool(token) and hmac.compare_digest(str(token), expected) and not _expired(expires_at)


async def _append(session: AsyncSession, action: str, target_id: str, data: dict,
                  *, actor_ref: str, request_id: str, event_id: str = "") -> None:
    await audit_repo.insert_audit(session, {
        "event_id": event_id or None,
        "action": action,
        "target_type": "decision",
        "target_id": target_id,
        "occurred_at": _fmt(_now()),
        "before_json": "{}",
        "after_json": json.dumps(data, ensure_ascii=False, default=str),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def _post_card(session: AsyncSession, *, owner_ref: str, card: dict,
                     text: str, actor_ref: str, request_id: str,
                     group_id: str = "", chat_session_id: str = "") -> None:
    gid = str(group_id or chat_session_id or "ungrouped")
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": _fmt(_now()),
        "before_json": "{}",
        "after_json": json.dumps({
            "at": _fmt(_now()), "group_id": gid,
            "agent_id": "", "agent_name": "Mission", "session_id": str(chat_session_id or ""),
            "role": "assistant", "text": text, "decision_card": card,
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def _find_request(session: AsyncSession, decision_id: str) -> dict | None:
    from models.audit_log import AuditLog

    stmt = (
        select(AuditLog)
        .where(AuditLog.action == REQUEST_ACTION, AuditLog.target_type == "decision")
        .order_by(AuditLog.id.desc())
        .limit(500)
    )
    for row in (await session.execute(stmt)).scalars().all():
        data = chat_repo.payload(row)
        if str(data.get("decision_id") or "") == decision_id:
            return data
    return None


async def _standing_decision(session: AsyncSession, *, owner_ref: str, bound_hash: str) -> dict | None:
    """「定过了?」：本人对此 bound_hash 的有效长期决定（未被撤销）。"""
    from models.audit_log import AuditLog

    stmt = (
        select(AuditLog)
        .where(AuditLog.action == RECORD_ACTION, AuditLog.target_type == "decision")
        .order_by(AuditLog.id.desc())
        .limit(500)
    )
    records = [chat_repo.payload(r) for r in (await session.execute(stmt)).scalars().all()]
    revoked = {
        str(chat_repo.payload(r).get("bound_hash") or "")
        for r in (await session.execute(
            select(AuditLog).where(
                AuditLog.action == REVOKE_ACTION, AuditLog.target_type == "decision"
            ).order_by(AuditLog.id.desc()).limit(200)
        )).scalars().all()
    }
    for data in records:
        if (
            str(data.get("owner_ref") or "") != owner_ref
            or str(data.get("bound_hash") or "") != bound_hash
            or not data.get("standing")
            or bound_hash in revoked
            or _expired(str(data.get("standing_expires_at") or ""))
        ):
            continue
        return data
    return None


async def _pending_decision(session: AsyncSession, *, owner_ref: str, bound_hash: str) -> dict | None:
    """「问过了?」：同一 bound_hash 仍在等待中的小卡，直接不再发。"""
    from models.audit_log import AuditLog

    stmt = (
        select(AuditLog)
        .where(AuditLog.action == REQUEST_ACTION, AuditLog.target_type == "decision")
        .order_by(AuditLog.id.desc())
        .limit(500)
    )
    for row in (await session.execute(stmt)).scalars().all():
        data = chat_repo.payload(row)
        if (
            str(data.get("owner_ref") or "") == owner_ref
            and str(data.get("bound_hash") or "") == bound_hash
            and data.get("status") == "waiting"
            and not _expired(str(data.get("expires_at") or ""))
            and not await _find_record(session, str(data.get("decision_id") or ""))
        ):
            return data
    return None


async def _find_record(session: AsyncSession, decision_id: str) -> dict | None:
    from models.audit_log import AuditLog

    stmt = (
        select(AuditLog)
        .where(AuditLog.action == RECORD_ACTION, AuditLog.target_type == "decision")
        .order_by(AuditLog.id.desc())
        .limit(500)
    )
    for row in (await session.execute(stmt)).scalars().all():
        data = chat_repo.payload(row)
        if str(data.get("decision_id") or "") == decision_id:
            return data
    return None


async def request_decision(
    session: AsyncSession, *, owner_ref: str, category: str,
    question: str, context: str = "", suggestion: str = "",
    options: list[dict] | None = None, bound_hash: str = "",
    source: str = "agent", actor_ref: str = "", request_id: str = "",
    require_decision: bool = False, standing: bool = False,
    group_id: str = "", chat_session_id: str = "", extra: dict | None = None,
) -> dict:
    """按流程图判定是否需要向用户发决策小卡。"""
    owner = str(owner_ref or actor_ref or "").strip()
    if not owner:
        raise ValidationError("缺少决策归属用户")
    cfg = _decision_cfg()
    bh = str(
        bound_hash
        or hashlib.sha256(
            f"{category}|{question}|{context}|{owner}".encode("utf-8")
        ).hexdigest()[:20]
    )
    clean_options = [
        {"id": str(o.get("id") or f"opt-{i+1}"), "label": str(o.get("label") or "")[:200],
         "recommended": bool(o.get("recommended"))}
        for i, o in enumerate(options or [])
        if isinstance(o, dict) and str(o.get("label") or "").strip()
    ][:4]
    if not clean_options:
        clean_options = [
            {"id": "A", "label": "同意（推荐）", "recommended": True},
            {"id": "B", "label": "拒绝", "recommended": False},
        ]

    # 1) 定过了? → 照定的做
    standing_decision = await _standing_decision(session, owner_ref=owner, bound_hash=bh)
    if standing_decision is not None:
        return {"status": "decided", "path": "preconfigured", "decision": standing_decision,
                "bound_hash": bh}

    # 2) 问过了? → 不再发
    pending = await _pending_decision(session, owner_ref=owner, bound_hash=bh)
    if pending is not None:
        return {"status": "already_asked", "path": "pending", "decision_id": pending.get("decision_id", ""),
                "bound_hash": bh}

    # 3) 先问清单? → 否 → 自己定
    ask_categories = set(cfg.get("ask_categories") or [])
    if not require_decision and str(category or "") not in ask_categories:
        return {"status": "auto_decide", "path": "agent_self", "bound_hash": bh}

    # 4) 一句话：要我定什么 → 小卡私聊
    decision_id = uuid.uuid4().hex[:16]
    ttl_s = max(60, int(cfg.get("ttl_s") or 1800))
    expires_at = _fmt(_now() + timedelta(seconds=ttl_s))
    token = sign_confirm_token(
        decision_id=decision_id, owner_ref=owner, bound_hash=bh, expires_at=expires_at,
    )
    card = {
        "decision_id": decision_id,
        "category": str(category or ""),
        "question": str(question or "")[:300],
        "context": str(context or "")[:1000],
        "suggestion": str(suggestion or "")[:500],
        "options": clean_options,
        "bound_hash": bh,
        "expires_at": expires_at,
        "status": "waiting",
        "confirm_token": token,
        "source": str(source or "agent"),
        "group_id": str(group_id or chat_session_id or "ungrouped"),
        "chat_session_id": str(chat_session_id or ""),
        "extra": {k: v for k, v in (extra or {}).items() if isinstance(k, str)} or {},
    }
    await _append(session, REQUEST_ACTION, decision_id, {
        **card, "owner_ref": owner, "at": _fmt(_now()),
    }, actor_ref=actor_ref or owner, request_id=request_id)
    await _post_card(
        session, owner_ref=owner, card=card,
        text=card["question"] or f"需要你确认：{category}",
        actor_ref=actor_ref or owner, request_id=request_id,
        group_id=group_id, chat_session_id=chat_session_id,
    )

    # 按用户自建渠道投递（不套 OutboundPolicy always 正文审批，仍写 outbound_delivery 审计）
    from app.channels import registry as channel_registry
    from app.channels.base import ChannelMessage
    from app.services import notification_channel_service

    targets = await notification_channel_service.resolve_targets(session, owner, "decision_request")
    text = " / ".join([
        card["question"],
        f"怎么了：{card['context']}" if card["context"] else "",
        f"建议：{card['suggestion']}" if card["suggestion"] else "",
        "；".join(f"{o['id']}. {o['label']}" for o in clean_options),
    ]).strip(" /")
    msg = ChannelMessage(
        text=text[:4000], event_id=f"decision-notify:{decision_id}", title=card["question"],
        session_id=owner, extra={"decision_id": decision_id, "owner_ref": owner},
    )
    try:
        await channel_registry.deliver(
            msg, targets=targets, approval_exempt=True,
            session=session, actor_ref=actor_ref or owner, request_id=request_id,
        )
    except Exception:  # noqa: BLE001 - 通知失败不破坏审批卡事实源，站内小卡兜底
        logger.warning("decision notify failed: %s", decision_id, exc_info=True)
    await session.commit()
    return {"status": "waiting", "path": "ask_user", "decision_id": decision_id,
            "bound_hash": bh, "card": card}


async def respond(
    session: AsyncSession, *, decision_id: str, option: str = "",
    token: str = "", actor_ref: str = "", request_id: str = "",
    standing: bool = False,
) -> dict:
    """用户点一下 → 是本人? → 决定记录 → 新事件 → 中台 → Agent 卡片显示结果。"""
    req = await _find_request(session, decision_id)
    if req is None:
        return {"status": "ignored", "reason": "unknown_decision"}

    owner = str(req.get("owner_ref") or "")
    bh = str(req.get("bound_hash") or "")
    expires_at = str(req.get("expires_at") or "")
    # 「是本人?」：身份与签名 token 都要匹配；否则忽略，不写决定、不发新事件
    if not actor_ref or str(actor_ref) != owner:
        return {"status": "ignored", "reason": "not_owner"}
    if not verify_confirm_token(
        token=str(token or ""), decision_id=decision_id,
        owner_ref=owner, bound_hash=bh, expires_at=expires_at,
    ):
        return {"status": "ignored", "reason": "invalid_or_expired_token"}
    existing = await _find_record(session, decision_id)
    if existing is not None:
        return {"status": "ignored", "reason": "already_decided", "decision": existing}

    options = req.get("options") or []
    chosen = next((o for o in options if str(o.get("id")) == str(option)), None)
    if chosen is None:
        return {"status": "ignored", "reason": "unknown_option"}

    standing_ttl = max(3600, int(_decision_cfg().get("standing_rule_ttl_s") or 2592000))
    record = {
        "decision_id": decision_id,
        "owner_ref": owner,
        "bound_hash": bh,
        "category": str(req.get("category") or ""),
        "question": str(req.get("question") or ""),
        "option": chosen["id"],
        "option_label": chosen["label"],
        "approved": "拒绝" not in chosen["label"] and "否" != chosen["label"],
        "standing": bool(standing),
        "standing_expires_at": _fmt(_now() + timedelta(seconds=standing_ttl)) if standing else "",
        "decided_by": actor_ref,
        "at": _fmt(_now()),
        "request_id": request_id,
    }
    await _append(session, RECORD_ACTION, decision_id, record,
                  actor_ref=actor_ref, request_id=request_id)
    card = {
        "decision_id": decision_id, "status": "decided",
        "question": record["question"], "option": record["option"],
        "option_label": record["option_label"], "approved": record["approved"],
        "bound_hash": bh, "at": record["at"],
    }
    await _post_card(
        session, owner_ref=owner, card=card,
        text=f"已记录你的决定：{record['question']} → {record['option_label']}",
        actor_ref=actor_ref, request_id=request_id,
        group_id=str(req.get("group_id") or ""),
        chat_session_id=str(req.get("chat_session_id") or ""),
    )

    # 新事件 → 中台 → Agent（幂等 event_id + outbox 唤醒）
    event_id = f"decision:{decision_id}"
    await event_repo.append_event(
        session, event_id=event_id, source="decision", type="decision.resolved",
        subject=record["question"][:120], tx=record["question"],
        payload={**card, "owner_ref": owner},
        status="pending", actor_ref=actor_ref, request_id=request_id,
    )
    from app.services import outbox_service
    await outbox_service.enqueue(
        session, topic="event_dispatch", task_id=f"decision-dispatch-{decision_id}",
        payload_data={"decision_id": decision_id, "event_id": event_id},
        idempotency_key=event_id, event_id=event_id,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    try:
        await _apply_business_effect(
            session, req=req, record=record, actor_ref=actor_ref, request_id=request_id,
        )
    except Exception:  # noqa: BLE001 - 决定事实源与新事件已落库，业务副作用失败只告警
        logger.warning("decision business effect failed: %s", decision_id, exc_info=True)
    return {"status": "decided", "decision": record, "card": card, "event_id": event_id}


async def _append_approval(session: AsyncSession, data: dict, *, actor_ref: str,
                           request_id: str) -> None:
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "tool_approval_decision",
        "target_type": "tool_approval",
        "target_id": str(data.get("context_id") or ""),
        "occurred_at": _fmt(_now()),
        "before_json": "{}",
        "after_json": json.dumps(data, ensure_ascii=False, default=str),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def approve_tool_ticket(
    session: AsyncSession, *, context_id: str, approval_id: str = "",
    scope_key: str = "", tool_name: str = "", decision_id: str = "",
    option_label: str = "", actor_ref: str = "", request_id: str = "",
) -> bool:
    """按一句话决定写 once 审批票据，让高风险工具下一次调用可放行。

    C 端用户只可自批 once；always 仍禁自批（由 approval_service._check_approver 管控），
    因此这里固定落 once 票据，不因 standing 选项放宽为 always。
    """
    from models.audit_log import AuditLog

    if not context_id:
        return False
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == "tool_approval_decision",
            AuditLog.target_type == "tool_approval",
            AuditLog.target_id == context_id,
        ).order_by(AuditLog.id.desc()).limit(50)
    )).scalars().all()
    for row in rows:
        data = chat_repo.payload(row)
        if decision_id and str(data.get("decision_id") or "") == decision_id:
            return False
    req_rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == "tool_approval_request",
            AuditLog.target_type == "tool_approval",
            AuditLog.target_id == context_id,
        ).order_by(AuditLog.id.desc()).limit(50)
    )).scalars().all()
    source = next(
        (chat_repo.payload(r) for r in req_rows
         if not approval_id or str(chat_repo.payload(r).get("approval_id") or "") == approval_id),
        None,
    )
    if source is None and not tool_name:
        return False
    source = source or {}
    await _append_approval(session, {
        "approval_id": str(source.get("approval_id") or approval_id),
        "context_id": context_id,
        "tool_name": str(source.get("tool_name") or tool_name),
        "decision": "approve",
        "approved": True,
        "reason": f"决策小卡确认：{option_label}" if option_label else "决策小卡确认",
        "scope": "once",
        "scope_key": str(source.get("scope_key") or scope_key),
        "bff_sid": "",
        "expires_at": "",
        "decided_by": actor_ref,
        "at": _fmt(_now()),
        "request_id": request_id,
        "decision_id": decision_id,
    }, actor_ref=actor_ref, request_id=request_id)
    await session.commit()
    return True


async def _apply_tool_approval(session: AsyncSession, *, req: dict, record: dict,
                               actor_ref: str, request_id: str) -> None:
    extra = req.get("extra") or {}
    if extra.get("kind") != "tool_approval" or not record.get("approved"):
        return
    await approve_tool_ticket(
        session,
        context_id=str(extra.get("context_id") or req.get("bound_hash") or ""),
        approval_id=str(extra.get("approval_id") or ""),
        scope_key=str(extra.get("scope_key") or ""),
        tool_name=str(extra.get("tool_name") or ""),
        decision_id=record["decision_id"],
        option_label=str(record.get("option_label") or ""),
        actor_ref=actor_ref, request_id=request_id,
    )


async def _apply_human_gate(session: AsyncSession, *, req: dict, record: dict,
                            actor_ref: str, request_id: str) -> None:
    """一句话小卡确认 → 写入工作流闸门决策并推进后续节点。"""
    extra = req.get("extra") or {}
    if extra.get("kind") != "human_gate":
        return
    from app.services import workflow_chat_service

    await workflow_chat_service.apply_gate_decision(
        session,
        workflow_id=str(extra.get("workflow_id") or ""),
        run_id=str(extra.get("run_id") or ""),
        node_id=str(extra.get("node_id") or ""),
        decision="approve" if record.get("approved") else "reject",
        reason=str(record.get("option_label") or ""),
        actor_ref=actor_ref, request_id=request_id,
        decision_id=record["decision_id"],
    )


async def _apply_business_effect(session: AsyncSession, *, req: dict, record: dict,
                                 actor_ref: str, request_id: str) -> None:
    await _apply_tool_approval(
        session, req=req, record=record, actor_ref=actor_ref, request_id=request_id,
    )
    await _apply_human_gate(
        session, req=req, record=record, actor_ref=actor_ref, request_id=request_id,
    )


async def revoke_standing(session: AsyncSession, *, bound_hash: str,
                          owner_ref: str, actor_ref: str = "", request_id: str = "") -> dict:
    """撤销本人此前「定过了」的长期决定。"""
    if str(actor_ref or "") != str(owner_ref or ""):
        return {"status": "ignored", "reason": "not_owner"}
    record = {
        "owner_ref": owner_ref, "bound_hash": bound_hash,
        "at": _fmt(_now()), "request_id": request_id,
    }
    await _append(session, REVOKE_ACTION, bound_hash, record,
                  actor_ref=actor_ref, request_id=request_id)
    await session.commit()
    return {"status": "revoked", **record}


async def get_decision(session: AsyncSession, decision_id: str) -> dict:
    req = await _find_request(session, decision_id)
    if req is None:
        return {"status": "unknown", "decision_id": decision_id}
    record = await _find_record(session, decision_id)
    return {
        "status": "decided" if record else req.get("status", "waiting"),
        "decision_id": decision_id,
        "card": req,
        "decision": record,
    }
