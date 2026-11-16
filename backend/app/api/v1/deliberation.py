"""D4 · 动态议事 HTTP 薄层端点（Joe 2026-11-15 签字后实施，ADR §4 / §7.1）。

端点：
- POST /missions/{id}/deliberation/authorize   显式授权一次，签发一次性票据
- POST /missions/{id}/deliberation             逐角色 RunSpec → 真实 LLM → 写库
- GET  /missions/{id}/deliberation             读取动态结果（无则明确回落 fixture）
- POST /missions/{id}/deliberation/revoke      授权作废（只追加审计行）

凭证口径：**不使用 B10 的 `X-Agent-Token`**。① A 的「议事专用授权」就是本机 / 可信
网络下 D4 端点的凭证：票据由 `secrets.token_urlsafe` 生成、不可枚举、绑定议题、
600s TTL、一轮后 consumed，并在**唯一闸门** `guard.check()` 内校验；`X-Agent-Token`
继续适用于 B10 通用 `agent-runs` / `invalidate` 端点，两条路径互不连带。
本端点仍受 `AGENT_LIVE_ENABLED` 总闸、`scope=llm` 显式授权、publish/notify 拒绝、
审计只 INSERT 约束；鉴权 ④–⑤ 拍板前不得部署到非可信网络。

控制器只做校验与转发，业务规则全在 `agent/runtime/deliberation.py`。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import deliberation
from agent.runtime.contracts import AgentRunError
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.repositories import mission_repo
from app.schemas.deliberation import (
    DeliberationAuthorizeIn,
    DeliberationRevokeIn,
    DeliberationRunIn,
)
from dependencies import get_session

router = APIRouter(prefix="/missions", tags=["deliberation"])


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


async def _ensure_mission(session: AsyncSession, mission_id: int) -> None:
    if await mission_repo.get(session, mission_id) is None:
        raise NotFoundError(f"mission {mission_id} 不存在")


def _roles(raw: list[str]) -> list[str]:
    known = [r for r in dict.fromkeys(raw) if r in deliberation.ROLE_PROMPTS]
    if not known:
        raise ValidationError("未提供可映射的专家角色（白名单见 ROLE_PROMPTS）")
    return known


@router.post("/{mission_id}/deliberation/authorize")
async def authorize_deliberation(
    mission_id: int,
    body: DeliberationAuthorizeIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _ensure_mission(session, mission_id)
    out = await deliberation.authorize(
        session,
        mission_id,
        roles=_roles(body.roles),
        actor_ref=server_actor_ref(request),
        request_id=_request_id(request),
    )
    return success(out)


@router.post("/{mission_id}/deliberation")
async def run_deliberation(
    mission_id: int,
    body: DeliberationRunIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _ensure_mission(session, mission_id)
    try:
        out = await deliberation.run(
            session,
            mission_id,
            roles=_roles(body.roles),
            approval_ref=body.approval_ref,
            mode=body.mode,
            actor_ref=server_actor_ref(request),
            request_id=_request_id(request),
        )
    except (AgentRunError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc
    return success(out)


@router.get("/{mission_id}/deliberation")
async def get_deliberation(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    await _ensure_mission(session, mission_id)
    return success(await deliberation.read(session, mission_id))


@router.post("/{mission_id}/deliberation/revoke")
async def revoke_deliberation(
    mission_id: int,
    body: DeliberationRevokeIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _ensure_mission(session, mission_id)
    out = await deliberation.revoke(
        session,
        mission_id,
        body.approval_ref,
        actor_ref=server_actor_ref(request),
        request_id=_request_id(request),
        reason=body.reason,
    )
    return success(out)
