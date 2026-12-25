"""事件收件箱 / 时间线 / 审批 / 分流规则（event-centric）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import success
from app.schemas.event_inbox import ApprovalIn, CaseMarkIn, DiffReviewIn, RuleIn, StatusChangeIn
from dependencies import get_session
from app.repositories import event_approval_repo, event_route_rule_repo
from app.services import event_inbox_service

router = APIRouter(prefix="/event-inbox", tags=["event-inbox"])


@router.get("")
async def list_events(
    status: str = "all", source: str = "", search: str = "",
    page: int = 1, page_size: int = 20,
    session: AsyncSession = Depends(get_session),
):
    out = await event_inbox_service.list_inbox(
        session, status=status, source=source, search=search,
        page=page, page_size=page_size,
    )
    return success(out)


@router.get("/rules")
async def list_rules(
    enabled_only: bool = False, session: AsyncSession = Depends(get_session),
):
    rows = await event_route_rule_repo.list_rules(session, enabled_only=enabled_only)
    return success([{
        "id": r.id, "source": r.source, "types": r.types_json,
        "priority": r.priority, "target_agent_id": r.target_agent_id,
        "target_mode": r.target_mode, "target_group_id": r.target_group_id,
        "enabled": r.enabled,
    } for r in rows])


@router.put("/rules")
async def upsert_rule(body: RuleIn, session: AsyncSession = Depends(get_session)):
    row = await event_route_rule_repo.upsert_rule(
        session, source=body.source, types=body.types, priority=body.priority,
        target_agent_id=body.target_agent_id, target_mode=body.target_mode,
        target_group_id=body.target_group_id, enabled=body.enabled,
        rule_id=body.rule_id,
    )
    await session.commit()
    return success({"id": row.id})


@router.get("/{event_key}/case")
async def get_case(
    event_key: str,
    session: AsyncSession = Depends(get_session),
):
    """查询某个事件的案例标记（用于按钮点亮状态）。"""
    out = await event_inbox_service.get_case(session, key=event_key)
    return success({"case": out})


@router.get("/cases")
async def list_cases(
    label: str = "", search: str = "",
    session: AsyncSession = Depends(get_session),
):
    """案例库：列出已标记 goodcase/badcase 的事件。"""
    return success(await event_inbox_service.cases(session, label=label, search=search))


@router.post("/{event_key}/case")
async def mark_case(
    event_key: str, body: CaseMarkIn,
    session: AsyncSession = Depends(get_session),
):
    """对事件处理过程标记 goodcase/badcase。"""
    out = await event_inbox_service.mark_case(
        session, key=event_key, label=body.label, note=body.note, operator=body.operator,
    )
    await session.commit()
    return success(out)


@router.get("/why")
async def event_why(
    event_key: str = "", limit: int = 20,
    session: AsyncSession = Depends(get_session),
):
    """事件溯源：还原某轮为什么开始、用的规则版本、谁接的活、每步结果。"""
    out = await event_inbox_service.why(session, event_key=event_key, limit=limit)
    return success(out)


@router.get("/{event_key}/timeline")
async def event_timeline(
    event_key: str, limit: int = 500,
    session: AsyncSession = Depends(get_session),
):
    out = await event_inbox_service.timeline(session, key=event_key, limit=limit)
    return success(out)


@router.get("/{event_key}/approvals")
async def list_approvals(
    event_key: str, session: AsyncSession = Depends(get_session),
):
    rows = await event_approval_repo.list_for_event(session, event_key)
    return success([{
        "id": r.id, "action_type": r.action_type, "decision": r.decision,
        "approver_ref": r.approver_ref or "", "reason": r.reason or "",
        "decided_at": r.decided_at,
    } for r in rows])


def _server_actor(request: Request) -> str:
    """审批人身份只由服务端会话派生；绝不采信 body.approver_ref 自报值。"""
    from app.core.actor_ref import server_actor_ref
    from app.core.principal import principal_scope
    principal = getattr(request.state, "principal", None) or principal_scope.current()
    return principal.actor_ref if principal else server_actor_ref(request)


@router.post("/{event_key}/approvals")
async def decide_approval(
    event_key: str, body: ApprovalIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    from app.core.principal_invalidation import enforce_principal_freshness
    await enforce_principal_freshness(request)
    approver = _server_actor(request)
    row = await event_approval_repo.decide(
        session, event_id=event_key, action_type=body.action_type,
        decision=body.decision, approver_ref=approver,
        reason=body.reason,
    )
    from app.repositories import event_action_repo, event_repo

    # 批准/重新打开：把 waiting 事件恢复 pending，并按挂起时记录的 access 提权重跑；
    # 拒绝/取消则保持终态，不重跑。
    if body.decision in ("approved", "reopened"):
        current = await event_repo.get_event(session, event_key)
        if current is not None and current.status == "waiting":
            pending_action = {}
            if current.payload_json:
                import json
                try:
                    parsed = json.loads(current.payload_json)
                    if isinstance(parsed, dict) and isinstance(parsed.get("pending_action"), dict):
                        pending_action = parsed["pending_action"]
                except (ValueError, TypeError):
                    pass
            await event_repo.set_payload_field(
                session, event_key, "approved_access",
                pending_action.get("requested_access") or "edit",
            )
            await event_repo.set_status(session, event_key, "pending", blocked_reason="")
            from app.services import event_worker
            event_worker.notify()  # 立即唤醒 worker，不必等 2s 轮询

    await event_action_repo.record(
        session, event_id=event_key,
        action="approval_decision", actor_type="human",
        actor_ref=approver, status="succeeded",
        detail={
            "action_type": body.action_type, "decision": body.decision,
            "reason": body.reason,
        },
    )
    await session.commit()
    return success({"id": row.id, "decision": body.decision})


@router.post("/{event_key}/diff-review")
async def review_diff(
    event_key: str, body: DiffReviewIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """审查 worktree diff：采纳应用到源仓库，或丢弃；结果写入时间线。"""
    from app.core.principal_invalidation import enforce_principal_freshness
    from app.repositories import event_action_repo
    from app.services import diff_review_service

    await enforce_principal_freshness(request)
    approver = _server_actor(request)

    patch, source_cwd = body.patch, ""
    steps = await event_action_repo.timeline(session, event_key, limit=500)
    diffs = [s for s in steps if s.get("action") == "agent_diff"]
    if body.seq is not None:
        diffs = [s for s in diffs if s.get("seq") == body.seq]
    if diffs and not patch:
        detail = diffs[-1].get("detail") or {}
        patch = str(detail.get("diff") or "")
        source_cwd = str(detail.get("source_cwd") or "")
    out = await diff_review_service.review(
        session, event_id=event_key, decision=body.decision, patch=patch,
        source_cwd=source_cwd, actor_ref=approver,
        reason=body.reason,
    )
    return success(out)


@router.post("/{event_key}/status")
async def change_status(
    event_key: str, body: StatusChangeIn,
    session: AsyncSession = Depends(get_session),
):
    out = await event_inbox_service.change_status(
        session, key=event_key, status=body.status, reason=body.reason,
    )
    await session.commit()
    return success(out)
