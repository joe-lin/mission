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
    return (
        str(request.headers.get("x-actor-ref") or "user"),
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
    body.actor_ref = body.actor_ref or actor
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
