"""事件聊天端点（event-centric）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import success
from dependencies import get_session
from app.schemas.chat import ChatTurnIn, IntakeConfirmIn
from app.services import chat_service

router = APIRouter(prefix="/events", tags=["event-chat"])


def _ctx(request: Request) -> tuple[str, str]:
    # 身份只由服务端会话派生，绝不采信 x-actor-ref / body.actor_ref 自报值
    from app.core.actor_ref import server_actor_ref
    from app.core.principal import principal_scope
    principal = getattr(request.state, "principal", None) or principal_scope.current()
    actor = principal.actor_ref if principal else server_actor_ref(request)
    return (
        actor or "user",
        str(request.headers.get("x-request-id") or ""),
    )


@router.get("/{event_id}/chat")
async def get_chat(
    event_id: str, session: AsyncSession = Depends(get_session),
):
    return success(await chat_service.get_chat(session, event_id))


@router.post("/{event_id}/chat")
async def post_chat(
    event_id: str, body: ChatTurnIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    body.actor_ref = actor
    body.request_id = body.request_id or req_id
    body.event_id = event_id
    out = await chat_service.chat(session, event_id, body)
    return success(out.model_dump())


@router.post("/{event_id}/chat/confirm-intake")
async def confirm_intake(
    event_id: str, body: IntakeConfirmIn,
    session: AsyncSession = Depends(get_session),
):
    return success(await chat_service.confirm_intake(session, event_id, body.reason))
