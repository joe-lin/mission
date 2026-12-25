"""智能体目录 / AI 团队目录 / 群聊 @agent 问答（零新增表）。

- 内置角色来自 roles/registry.py，自定义智能体/团队走 audit_log 快照。
- 群聊问答为无状态单轮：前端带 window，后端注入被 @ 角色人设，回复带 agent 身份。
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import tool_registry
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.schemas.agent_catalog import (
    AgentChatIn, AgentChatOut, AgentConfigIn, CustomAgentIn, CustomTeamIn,
    TeamConfigIn,
)
from app.schemas.skill import CustomSkillIn
from app.services import agent_catalog_service, agent_chat_service, skill_service
from dependencies import get_session

router = APIRouter(prefix="/agents", tags=["agents"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


# ── 智能体目录 ──────────────────────────────────────────────────────────────

@router.get("")
async def list_agents(session: AsyncSession = Depends(get_session)):
    out = await agent_catalog_service.list_agents(session)
    return success(out.model_dump())


@router.get("/capabilities")
async def list_capabilities():
    """阶段 2：返回工具/技能 manifest，前端配置按 manifest 引用。"""
    return success({
        "tools": tool_registry.list_manifests("tool"),
        "skills": tool_registry.list_manifests("skill"),
    })


@router.post("/custom")
async def create_agent(
    body: CustomAgentIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    body.actor_ref, body.request_id = actor_ref, request_id
    out = await agent_catalog_service.create_agent(session, body)
    return success(out.model_dump())


@router.delete("/custom/{agent_id}")
async def delete_agent(
    agent_id: str,
    session: AsyncSession = Depends(get_session),
):
    ok = await agent_catalog_service.delete_custom(session, "custom_agent", agent_id)
    return success({"deleted": ok})


@router.get("/{agent_id}/config")
async def get_agent_config(
    agent_id: str,
    session: AsyncSession = Depends(get_session),
):
    out = await agent_catalog_service.get_agent_config(session, agent_id)
    if out is None:
        raise NotFoundError()
    return success(out.model_dump())


@router.put("/{agent_id}/config")
async def save_agent_config(
    agent_id: str,
    body: AgentConfigIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    from app.core.errors import AppError
    from app.core.roles import require_config_scope
    try:
        require_config_scope(request)
    except AppError as exc:
        raise ValidationError("智能体配置仅管理员可操作（需重新登录刷新角色）") from exc
    actor_ref, request_id = _ctx(request)
    body.actor_ref, body.request_id = actor_ref, request_id
    out = await agent_catalog_service.save_agent_config(session, agent_id, body)
    if out is None:
        raise NotFoundError()
    return success(out.model_dump())


# ── AI 团队目录 ─────────────────────────────────────────────────────────────

@router.get("/teams")
async def list_teams(session: AsyncSession = Depends(get_session)):
    out = await agent_catalog_service.list_teams(session)
    return success(out.model_dump())


@router.post("/teams/custom")
async def create_team(
    body: CustomTeamIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    body.actor_ref, body.request_id = actor_ref, request_id
    out = await agent_catalog_service.create_team(session, body)
    return success(out.model_dump())


@router.delete("/teams/custom/{team_id}")
async def delete_team(
    team_id: str,
    session: AsyncSession = Depends(get_session),
):
    ok = await agent_catalog_service.delete_custom(session, "custom_team", team_id)
    return success({"deleted": ok})


@router.get("/teams/{team_id}/config")
async def get_team_config(
    team_id: str,
    session: AsyncSession = Depends(get_session),
):
    out = await agent_catalog_service.get_team_config(session, team_id)
    if out is None:
        raise NotFoundError()
    return success(out.model_dump())


@router.put("/teams/{team_id}/config")
async def save_team_config(
    team_id: str,
    body: TeamConfigIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """编辑专家团：内置团仅管理员可改（覆盖快照），自定义团任何登录用户可改。"""
    from app.core.errors import AppError
    from app.core.roles import require_config_scope
    existing = await agent_catalog_service.get_team_config(session, team_id)
    if existing is None:
        raise NotFoundError()
    if existing.builtin:
        try:
            require_config_scope(request)
        except AppError as exc:
            raise ValidationError("内置专家团仅管理员可编辑（需管理员角色并重新登录刷新）") from exc
    actor_ref, request_id = _ctx(request)
    body.actor_ref, body.request_id = actor_ref, request_id
    out = await agent_catalog_service.save_team_config(session, team_id, body)
    return success(out.model_dump())


# ── 用户自定义 Skill ────────────────────────────────────────────────────────

@router.get("/skills/custom")
async def list_custom_skills(session: AsyncSession = Depends(get_session)):
    """列出当前用户自建 Skill（内置 Skill 仍由 capabilities 全局返回）。"""
    return success({"skills": await skill_service.list_custom(session)})


@router.put("/skills/custom")
async def save_custom_skill(
    body: CustomSkillIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    item = await skill_service.save_custom(
        session, body.model_dump(), actor_ref=actor_ref, request_id=request_id,
    )
    return success(item)


@router.delete("/skills/custom/{name}")
async def delete_custom_skill(
    name: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    deleted = await skill_service.delete_custom(
        session, name, actor_ref=actor_ref, request_id=request_id,
    )
    return success({"deleted": deleted})


# ── 群聊 @agent 问答 ────────────────────────────────────────────────────────

@router.get("/chat/history")
async def agent_chat_history(
    request: Request,
    group_id: str = "ungrouped",
    chat_session_id: str = "",
    limit: int = Query(500, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """读回主聊天/群聊历史（事实源=audit_log 的 group_chat_turn）。

    传 chat_session_id 时只返回该单聊会话的消息（含其触发的工作流卡片），
    避免不同 ai_session 串台。主聊天按登录用户隔离，群聊仍共享。
    """
    # 未登录/免鉴权时 actor_ref 为空，保持既有共享行为；仅登录用户按 actor_ref 隔离。
    actor_ref = server_actor_ref(request) if getattr(request.state, "user", None) else ""
    out = await agent_chat_service.get_history(
        session, group_id, chat_session_id=chat_session_id, limit=limit,
        actor_ref=actor_ref,
    )
    return success(out.model_dump())


@router.post("/chat")
async def agent_chat(
    body: AgentChatIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    # 链路埋点专用 actor_ref：登录用户用会话标识；未登录用 client_id 派生稳定标识，
    # 与 trace._scope_actor 同算法，保证案例分析列表能回读链路。主对话隔离仍用 actor_ref。
    trace_actor_ref = actor_ref
    if actor_ref.startswith("anon-") and body.client_id:
        trace_actor_ref = "anon-" + hashlib.sha256(body.client_id.encode()).hexdigest()[:12]
    out = await agent_chat_service.chat(
        session, body, actor_ref=actor_ref, request_id=request_id,
        trace_actor_ref=trace_actor_ref,
    )
    return success(out.model_dump())


# ── 多智能体协作（PraisonAI AgentTeam） ──────────────────────────────────────

class TeamMemberBody(BaseModel):
    agent_id: str
    role: str = ""
    goal: str = ""


class TeamTaskBody(BaseModel):
    description: str
    expected_output: str = ""


class AgentTeamRunIn(BaseModel):
    members: list[TeamMemberBody] = Field(default_factory=list, min_length=1)
    tasks: list[TeamTaskBody] = Field(default_factory=list, min_length=1)
    process: str = "hierarchical"  # sequential | hierarchical


@router.post("/team/run")
async def run_agent_team(body: AgentTeamRunIn, session: AsyncSession = Depends(get_session)):
    """用 PraisonAI AgentTeam 驱动多角色协作（圆桌/方案评审等）。"""
    from app.services import agent_team_service
    from dataclasses import asdict

    members = [agent_team_service.TeamMemberIn(**m.model_dump()) for m in body.members]
    tasks = [agent_team_service.TeamTaskIn(**t.model_dump()) for t in body.tasks]
    out = await agent_team_service.run_team(session, members, tasks, process=body.process)
    return success(asdict(out))
