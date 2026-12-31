"""C 端决策通知流 API：用户自建通知渠道 + 一句话小卡确认 + 决定记录。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError
from app.core.responses import success
from app.services import decision_service, notification_channel_service
from dependencies import get_session

router = APIRouter(prefix="/decisions", tags=["decisions"])


def _ctx(request: Request) -> tuple[str, str]:
    # 身份只由服务端会话派生，绝不采信客户端自报 actor_ref。
    actor = server_actor_ref(request)
    req_id = str(request.headers.get("X-Request-ID") or "").strip() or uuid.uuid4().hex[:16]
    return actor, req_id


class ChannelIn(BaseModel):
    channel_type: str = Field(default="local_event", alias="type")
    enabled: bool = True
    events: list[str] = Field(default_factory=list)
    target: str = ""
    options: dict = Field(default_factory=dict)

    model_config = {"populate_by_name": True}


@router.get("/notification-channels")
async def list_notification_channels(
    request: Request, session: AsyncSession = Depends(get_session),
):
    actor, _ = _ctx(request)
    return success(await notification_channel_service.list_channels(session, actor))


@router.put("/notification-channels/{channel_id}")
async def save_notification_channel(
    channel_id: str, body: ChannelIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    out = await notification_channel_service.save_channel(
        session, actor, channel_id=channel_id, channel_type=body.channel_type,
        enabled=body.enabled, events=body.events, target=body.target,
        options=body.options, request_id=req_id,
    )
    return success(out)


@router.delete("/notification-channels/{channel_id}")
async def delete_notification_channel(
    channel_id: str, request: Request, session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    removed = await notification_channel_service.delete_channel(
        session, actor, channel_id, request_id=req_id,
    )
    if not removed:
        raise NotFoundError("通知渠道不存在")
    return success({"deleted": True, "channel_id": channel_id})


class DecisionRequestIn(BaseModel):
    category: str = "human_gate"
    question: str = Field(min_length=1, max_length=300)
    context: str = ""
    suggestion: str = ""
    options: list[dict] = Field(default_factory=list)
    bound_hash: str = ""
    owner_ref: str = ""
    source: str = "agent"
    require_decision: bool = False
    standing: bool = False
    group_id: str = ""
    chat_session_id: str = ""


@router.post("")
async def request_decision(
    body: DecisionRequestIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    # 登录用户只能为自己发起决策；内部 svc/agent 可代指定归属用户。
    owner = actor if str(actor).startswith("user:") else (body.owner_ref or actor)
    return success(await decision_service.request_decision(
        session, owner_ref=owner, category=body.category,
        question=body.question, context=body.context, suggestion=body.suggestion,
        options=body.options, bound_hash=body.bound_hash, source=body.source,
        actor_ref=actor, request_id=req_id,
        require_decision=body.require_decision, standing=body.standing,
        group_id=body.group_id, chat_session_id=body.chat_session_id,
    ))


class DecisionRespondIn(BaseModel):
    option: str = Field(min_length=1, max_length=40)
    token: str = ""
    standing: bool = False


@router.post("/{decision_id}/respond")
async def respond_decision(
    decision_id: str, body: DecisionRespondIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    return success(await decision_service.respond(
        session, decision_id=decision_id, option=body.option,
        token=body.token, actor_ref=actor, request_id=req_id,
        standing=body.standing,
    ))


@router.get("/{decision_id}")
async def get_decision(
    decision_id: str, session: AsyncSession = Depends(get_session),
):
    return success(await decision_service.get_decision(session, decision_id))


class RevokeStandingIn(BaseModel):
    bound_hash: str = Field(min_length=1, max_length=200)


@router.post("/revoke")
async def revoke_standing(
    body: RevokeStandingIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor, req_id = _ctx(request)
    return success(await decision_service.revoke_standing(
        session, bound_hash=body.bound_hash, owner_ref=actor,
        actor_ref=actor, request_id=req_id,
    ))
