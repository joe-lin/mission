"""用户数据导出与删除（§5.3 留存与删除 / §7.1 P3 ①）。

- 导出：严格按服务端 Principal.owner_ref 归集本人数据，不采信客户端参数；
- 删除：append-only 写 `privacy_delete` 逻辑删除标记，并覆写可变表中的敏感字段；
- append-only 审计表（audit_log / event_action_log，WORM 禁改）不直接改写，
  由 `scripts/privacy_replay.py` 定期重放标记并产出脱敏重建副本；
- 已标记删除的 owner 再次写入数据时 fail-closed 拒绝。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import LEGACY_UNOWNED
from app.core.redaction import redact_payload
from models.audit_log import AuditLog
from models.event import Event
from models.event_action_log import EventActionLog
from models.event_approval import EventApproval
from models.event_case import EventCase
from models.event_route_rule import EventRouteRule
from models.service_heartbeat import ServiceHeartbeat

PRIVACY_DELETE_ACTION = "privacy_delete"
PRIVACY_TARGET_TYPE = "privacy"
SCRUBBED_JSON = '{"deleted": true}'


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _loads(raw: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}


def validate_owner(owner_ref: str) -> str:
    clean = str(owner_ref or "").strip()
    if not clean or clean == LEGACY_UNOWNED or clean.startswith("anon-"):
        raise ValueError("无法确定已验证的资源归属，隐私操作拒绝执行（fail-closed）")
    return clean


async def deletion_markers(session: AsyncSession, *, owner_ref: str = "") -> list[AuditLog]:
    stmt = select(AuditLog).where(
        AuditLog.action == PRIVACY_DELETE_ACTION,
        AuditLog.target_type == PRIVACY_TARGET_TYPE,
    )
    if owner_ref:
        stmt = stmt.where(AuditLog.target_id == owner_ref)
    return list((await session.execute(stmt.order_by(AuditLog.id))).scalars().all())


async def is_deleted(session: AsyncSession, owner_ref: str) -> bool:
    try:
        clean = validate_owner(owner_ref)
    except ValueError:
        return False
    return bool(await deletion_markers(session, owner_ref=clean))


async def assert_not_deleted(session: AsyncSession, owner_ref: str) -> None:
    if await is_deleted(session, owner_ref):
        raise PermissionError("该账号已提交数据删除请求，拒绝继续写入个人数据")


async def export_user_data(
    session: AsyncSession, *, owner_ref: str, limit: int = 5000,
) -> dict[str, Any]:
    """按 owner_ref 导出本人数据（载荷经统一脱敏，避免导出密钥明文）。"""
    owner = validate_owner(owner_ref)
    cap = max(1, min(int(limit or 5000), 20000))

    audit_rows = (await session.execute(
        select(AuditLog).where(or_(
            AuditLog.owner_ref == owner,
            AuditLog.owner_ref.is_(None) & (AuditLog.actor_ref == owner),
        )).order_by(AuditLog.id).limit(cap)
    )).scalars().all()
    action_rows = (await session.execute(
        select(EventActionLog).where(or_(
            EventActionLog.owner_ref == owner,
            EventActionLog.owner_ref.is_(None) & (EventActionLog.actor_ref == owner),
        )).order_by(EventActionLog.id).limit(cap)
    )).scalars().all()
    event_rows = (await session.execute(
        select(Event).where(Event.actor_ref == owner).order_by(Event.id).limit(cap)
    )).scalars().all()
    case_rows = (await session.execute(
        select(EventCase).where(EventCase.actor_ref == owner).order_by(EventCase.id).limit(cap)
    )).scalars().all()
    approval_rows = (await session.execute(
        select(EventApproval).where(EventApproval.actor_ref == owner).order_by(EventApproval.id).limit(cap)
    )).scalars().all()
    rule_rows = (await session.execute(
        select(EventRouteRule).where(EventRouteRule.actor_ref == owner).order_by(EventRouteRule.id).limit(cap)
    )).scalars().all()
    heartbeat_rows = (await session.execute(
        select(ServiceHeartbeat).where(ServiceHeartbeat.actor_ref == owner).order_by(ServiceHeartbeat.id).limit(cap)
    )).scalars().all()

    def _rec(row, **fields):
        return {"id": row.id, **fields}

    records = {
        "audit_log": [
            _rec(r, action=r.action, target_type=r.target_type, target_id=r.target_id,
                 occurred_at=r.occurred_at, before=redact_payload(_loads(r.before_json)),
                 after=redact_payload(_loads(r.after_json)), actor_ref=r.actor_ref,
                 owner_ref=r.owner_ref, visibility=r.visibility)
            for r in audit_rows
        ],
        "event_action_log": [
            _rec(r, event_id=r.event_id, seq=r.seq, action=r.action, status=r.status,
                 occurred_at=r.occurred_at, detail=redact_payload(_loads(r.detail_json)),
                 actor_ref=r.actor_ref, owner_ref=r.owner_ref)
            for r in action_rows
        ],
        "event": [
            _rec(r, event_id=r.event_id, source=r.source, type=r.type, status=r.status,
                 subject=r.subject, created_at=r.created_at,
                 payload=redact_payload(_loads(r.payload_json)))
            for r in event_rows
        ],
        "event_case": [
            _rec(r, event_id=r.event_id, label=r.label, note=r.note, operator=r.operator)
            for r in case_rows
        ],
        "event_approval": [
            _rec(r, event_id=r.event_id, action_type=r.action_type,
                 decision=r.decision, reason=r.reason)
            for r in approval_rows
        ],
        "event_route_rule": [
            _rec(r, source=r.source, target_agent_id=r.target_agent_id, enabled=r.enabled)
            for r in rule_rows
        ],
        "service_heartbeat": [
            _rec(r, target_id=r.target_id, payload=redact_payload(_loads(r.payload_json)))
            for r in heartbeat_rows
        ],
    }
    return {
        "owner_ref": owner,
        "exported_at": _now(),
        "deletion_requested": bool(await deletion_markers(session, owner_ref=owner)),
        "counts": {k: len(v) for k, v in records.items()},
        "records": records,
    }


async def overwrite_mutable_sensitive_fields(session: AsyncSession, *, owner_ref: str) -> dict[str, int]:
    """覆写可变表中的敏感字段（幂等，可周期重放）。"""
    owner = validate_owner(owner_ref)
    overwritten: dict[str, int] = {}

    res = await session.execute(
        select(Event).where(Event.actor_ref == owner).where(Event.status != "dropped")
    )
    events = list(res.scalars().all())
    for row in events:
        row.status = "dropped"
        row.payload_json = SCRUBBED_JSON
        row.subject = ""
        row.link = ""
        row.tx = ""
        row.updated_at = _now()
    overwritten["event"] = len(events)

    res = await session.execute(select(EventCase).where(EventCase.actor_ref == owner))
    cases = list(res.scalars().all())
    for row in cases:
        row.note = ""
        row.operator = ""
        row.cwd = ""
        row.rule_versions = ""
    overwritten["event_case"] = len(cases)

    res = await session.execute(select(EventApproval).where(EventApproval.actor_ref == owner))
    approvals = list(res.scalars().all())
    for row in approvals:
        row.reason = "<redacted>"
    overwritten["event_approval"] = len(approvals)

    res = await session.execute(select(EventRouteRule).where(EventRouteRule.actor_ref == owner))
    rules = list(res.scalars().all())
    for row in rules:
        row.enabled = 0
        row.types_json = "[]"
    overwritten["event_route_rule"] = len(rules)

    res = await session.execute(select(ServiceHeartbeat).where(ServiceHeartbeat.actor_ref == owner))
    heartbeats = list(res.scalars().all())
    for row in heartbeats:
        row.payload_json = SCRUBBED_JSON
    overwritten["service_heartbeat"] = len(heartbeats)

    await session.flush()
    return overwritten


async def request_deletion(
    session: AsyncSession, *, owner_ref: str, actor_ref: str = "",
    request_id: str = "", reason: str = "",
) -> dict[str, Any]:
    """写逻辑删除标记并立即覆写可变表敏感字段；append-only 表留给定期重放。"""
    from app.repositories import audit_repo

    owner = validate_owner(owner_ref)
    existing = await deletion_markers(session, owner_ref=owner)
    if existing:
        return {
            "owner_ref": owner, "status": "already_scheduled",
            "marker_id": int(existing[0].id), "overwritten": {},
        }
    marker = await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": PRIVACY_DELETE_ACTION,
        "target_type": PRIVACY_TARGET_TYPE,
        "target_id": owner,
        "occurred_at": _now(),
        "before_json": "{}",
        "after_json": json.dumps({
            "owner_ref": owner, "reason": str(reason or "")[:500],
            "status": "scheduled", "at": _now(),
        }, ensure_ascii=False),
        "actor_ref": actor_ref or owner,
        "request_id": request_id or "",
        "owner_ref": owner,
        "visibility": "private",
    })
    overwritten = await overwrite_mutable_sensitive_fields(session, owner_ref=owner)
    await session.flush()
    return {
        "owner_ref": owner, "status": "scheduled",
        "marker_id": int(marker.id), "overwritten": overwritten,
        "note": "append-only 审计将在定期重放时产出脱敏重建副本",
    }


async def scrubbed_worm_rows(session: AsyncSession, *, owner_ref: str) -> dict[str, list[dict]]:
    """为 WORM 审计表生成脱敏重建副本行（不修改原表，保持哈希链完整）。"""
    owner = validate_owner(owner_ref)
    audit_rows = (await session.execute(
        select(AuditLog).where(or_(
            AuditLog.owner_ref == owner,
            AuditLog.owner_ref.is_(None) & (AuditLog.actor_ref == owner),
        )).order_by(AuditLog.id)
    )).scalars().all()
    action_rows = (await session.execute(
        select(EventActionLog).where(or_(
            EventActionLog.owner_ref == owner,
            EventActionLog.owner_ref.is_(None) & (EventActionLog.actor_ref == owner),
        )).order_by(EventActionLog.id)
    )).scalars().all()
    return {
        "audit_log": [
            {"id": int(r.id), "action": r.action, "occurred_at": r.occurred_at,
             "owner_ref": owner, "before_json": SCRUBBED_JSON, "after_json": SCRUBBED_JSON}
            for r in audit_rows
        ],
        "event_action_log": [
            {"id": int(r.id), "event_id": r.event_id, "seq": int(r.seq),
             "action": r.action, "occurred_at": r.occurred_at,
             "owner_ref": owner, "detail_json": SCRUBBED_JSON}
            for r in action_rows
        ],
    }
