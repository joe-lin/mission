"""Mission CLI 专用轻量 API：仅用 X-Agent-Token 鉴权，不依赖浏览器 BFF 会话。

路由在 main.py 以 dependencies=[Depends(require_agent_token)] 挂载；
未配置 AGENT_RUN_TOKEN 时放行（兼容本地无鉴权开发）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import success
from app.schemas.event_inbox import ApprovalIn
from app.services import event_inbox_service, workflow_chat_service
from dependencies import get_session

router = APIRouter(prefix="/cli", tags=["cli"])


class CliWorkflowStartIn(BaseModel):
    request: str = Field(default="", max_length=2000)
    symbol: str = Field(default="", max_length=120)
    group_id: str = Field(default="", max_length=120)
    mode: str = Field(default="live", pattern="^(live|dry_run)$")


@router.get("/events")
async def cli_events(
    status: str = "all", source: str = "", search: str = "",
    page: int = 1, page_size: int = 20,
    session: AsyncSession = Depends(get_session),
):
    out = await event_inbox_service.list_inbox(
        session, status=status, source=source, search=search,
        page=page, page_size=page_size,
    )
    return success(out)


@router.post("/events/{event_key}/approve")
async def cli_approve(
    event_key: str, body: ApprovalIn, session: AsyncSession = Depends(get_session),
):
    from app.repositories import event_action_repo, event_repo
    from app.services import event_worker

    decision = str(body.decision or "").lower()
    if decision not in ("approved", "rejected"):
        return success({"ok": False, "error": "decision 必须是 approved/rejected"})
    async with session.begin():
        row = await event_repo.get_event(session, event_key)
        if row is None:
            return success({"ok": False, "error": "event not found"})
        if decision == "approved" and row.status == "waiting":
            await event_repo.set_status(session, event_key, "pending", blocked_reason="")
            event_worker.notify()
        await event_action_repo.record(
            session, event_id=event_key, action="approval_decide",
            actor_type="human", actor_ref=body.approver_ref or "cli",
            status="succeeded", detail={
                "action_type": body.action_type or "deploy",
                "decision": decision, "reason": body.reason,
            },
        )
    return success({"ok": True, "event_id": event_key, "decision": decision})


@router.post("/workflows/{workflow_id}/start")
async def cli_workflow_start(
    workflow_id: str, body: CliWorkflowStartIn,
    session: AsyncSession = Depends(get_session),
):
    try:
        out = await workflow_chat_service.launch(
            session, workflow_id=workflow_id, request=body.request,
            symbol=body.symbol, group_id=body.group_id, mode=body.mode,
            actor_ref="cli",
        )
    except ValueError as exc:
        return success({"ok": False, "error": str(exc)})
    return success(out)
