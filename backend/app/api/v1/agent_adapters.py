"""Agent 后端适配器管理：注册表视图 / 配置 CRUD / 绑定 / 检测 / 试运行。

零新增表：配置与绑定写 audit_log 的 append-only 快照；SDK 后端不在此列，
未绑定时聊天与工作流仍走原 LLMService 调用链。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from agent.adapters import registry
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.schemas.agent_adapters import (
    AgentAdapterIn, BindingIn, PreviewIn,
)
from app.services import agent_adapter_service
from dependencies import get_session

router = APIRouter(prefix="/agent-adapters", tags=["agent_adapters"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


def _require_admin(request: Request) -> None:
    """智能体配置（含运行后端绑定）仅管理员可操作。"""
    from app.core.errors import AppError
    from app.core.roles import require_config_scope
    try:
        require_config_scope(request)
    except AppError as exc:
        raise ValidationError("智能体运行后端配置仅管理员可操作（需重新登录刷新角色）") from exc


@router.get("")
async def list_adapters(session: AsyncSession = Depends(get_session)):
    return success(await agent_adapter_service.list_view(session))


@router.post("")
async def save_adapter(
    body: AgentAdapterIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_admin(request)
    actor_ref, request_id = _ctx(request)
    body.actor_ref, body.request_id = actor_ref, request_id
    return success(await agent_adapter_service.save_adapter(
        session, body, actor_ref=actor_ref, request_id=request_id,
    ))


@router.put("/{name}")
async def update_adapter(
    name: str,
    body: AgentAdapterIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_admin(request)
    actor_ref, request_id = _ctx(request)
    body.name = name
    body.actor_ref, body.request_id = actor_ref, request_id
    return success(await agent_adapter_service.save_adapter(
        session, body, actor_ref=actor_ref, request_id=request_id,
    ))


@router.delete("/{name}")
async def delete_adapter(
    name: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_admin(request)
    actor_ref, request_id = _ctx(request)
    deleted = await agent_adapter_service.delete_adapter(
        session, name, actor_ref=actor_ref, request_id=request_id,
    )
    if not deleted:
        raise NotFoundError()
    return success({"deleted": True, "name": name})


@router.get("/bindings")
async def get_bindings(session: AsyncSession = Depends(get_session)):
    view = await agent_adapter_service.list_view(session)
    return success({"bindings": view["bindings"]})


@router.put("/bindings/{agent_id}")
async def bind_agent(
    agent_id: str,
    body: BindingIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    _require_admin(request)
    actor_ref, request_id = _ctx(request)
    bindings = await agent_adapter_service.bind(
        session, agent_id, body.adapter_id,
        actor_ref=actor_ref, request_id=request_id,
    )
    return success({"bindings": bindings})


@router.post("/check/{name}")
async def check_adapter(
    name: str, session: AsyncSession = Depends(get_session)
):
    overrides, _ = await agent_adapter_service._state(session)
    cfg = agent_adapter_service._config(name, overrides)
    return success({
        "name": name,
        "ok": registry.check(name, cfg) is None,
        "detail": registry.check(name, cfg) or "",
    })


@router.post("/preview")
async def preview_adapter(
    body: PreviewIn, session: AsyncSession = Depends(get_session)
):
    out = await agent_adapter_service.preview(
        session, body.name, body.prompt, mode=body.mode, session_id=body.session_id,
    )
    return success(out)
