"""B10 · D4 真实 Agent 执行 / LLM 服务端点。

- GET  /api/v1/agent/llm                         外部 API 调用登记 + 撤销路径 + 非目标
- POST /api/v1/missions/{id}/agent-runs          执行（默认 dry_run）
- POST /api/v1/missions/{id}/agent-runs/{run_id}/invalidate   结果作废 + 重跑

控制器只做校验与转发，业务规则全在 agent/runtime/（授权闸门 / 审计 / 撤销），
LLM 与 Agent 实现全在 agent/llm/ 与 agent/agent_factory.py，不在 app/ 下复制。
"""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

import settings as app_settings
from agent.runtime.contracts import AgentRunError, Authorization, RunSpec
from agent.runtime.runner import runner
from app.core.actor_ref import server_actor_ref
from app.core.errors import AppError, NotFoundError, ValidationError
from app.core.responses import success
from app.repositories import mission_repo
from app.schemas.agent_run import AgentRunIn, InvalidateIn
from dependencies import get_session

router = APIRouter(tags=["agent"])


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


def _require_agent_token(request: Request, *, protected: bool) -> None:
    """待拍板子决策 ① 的默认保守实现：配置了凭证才对受保护操作强制校验。

    dry_run 不联网、不产生真实副作用，本地单机保持零凭证可用；live 与作废
    在配置 token 后必须带 X-Agent-Token。是否要求凭证仍由 Joe 逐项拍板。
    """
    token = app_settings.agent_run_token
    if not token or not protected:
        return
    given = request.headers.get("X-Agent-Token", "")
    if not hmac.compare_digest(given, token):
        raise AppError(
            code=40100, message="缺少或无效的 Agent 调用凭证", http_status=401
        )


def _resolve_actor_ref(request: Request, claimed: str) -> str:
    """② A（Joe 2026-11-15 签字）：统一服务端签发，忽略请求体 / 请求头的自报值。

    B09 与 B10 共用 `app.core.actor_ref.server_actor_ref`，生命周期为请求级。
    """
    return server_actor_ref(request)


@router.get("/agent/llm")
async def describe_llm_service():
    return success(runner.describe())


@router.get("/agent/key-rotation")
async def key_rotation_ledger():
    """④ C：只读回看轮换台账 + key 存在性（布尔）。不返回任何密钥值，不需凭证。"""
    from agent.llm import key_ledger

    return success({
        "key_presence": key_ledger.check_key_presence(),
        "ledger": key_ledger.read_ledger(),
        "info": key_ledger.ledger_info(),
    })


@router.post("/missions/{mission_id}/agent-runs")
async def run_agent(
    mission_id: int,
    payload: AgentRunIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_agent_token(request, protected=payload.mode == "live")
    # 审计行带 mission_id 外键；dry_run 的闸门不查库，故在入口统一挡住不存在的议题。
    if await mission_repo.get(session, mission_id) is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    auth = None
    if payload.authorization is not None:
        auth = Authorization(
            actor_ref=_resolve_actor_ref(request, payload.authorization.actor_ref),
            approval_ref=payload.authorization.approval_ref,
            scopes=frozenset(payload.authorization.scopes),
        )
    try:
        spec = RunSpec(
            mission_id=mission_id,
            prompt=payload.prompt,
            agent_name=payload.agent_name,
            mode=payload.mode,
            authorization=auth,
            request_id=_request_id(request),
        )
    except (AgentRunError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc

    outcome = await runner.run(session, spec)
    return success(outcome.to_dict())


@router.post("/missions/{mission_id}/agent-runs/{run_id}/invalidate")
async def invalidate_agent_run(
    mission_id: int,
    run_id: str,
    payload: InvalidateIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_agent_token(request, protected=True)
    try:
        result = await runner.invalidate(
            session,
            mission_id,
            run_id,
            actor_ref=_resolve_actor_ref(request, payload.actor_ref),
            request_id=_request_id(request),
            reason=payload.reason,
            revoke_gate=payload.revoke_gate,
        )
    except AgentRunError as exc:
        raise NotFoundError(str(exc)) from exc
    return success(result)
