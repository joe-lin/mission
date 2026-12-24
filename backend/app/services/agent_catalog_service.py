"""智能体目录 / AI 团队目录（零新增表：内置来自 roles registry，自定义走 audit_log 快照）。

内置 23 个角色真实可对话（15 个通用 + 8 个股票投资，agent_id 即 role_id）；自定义智能体人设由用户提供，
群聊 @ 时注入；自定义团队为成员 agent_id 列表，可从内置+自定义中挑选。
"""
from __future__ import annotations

from agent.runtime import tool_registry
from app.core.errors import ValidationError
from app.repositories import chat_repo
from app.schemas.agent_catalog import (
    AgentConfigIn, AgentListOut, AgentOut, CustomAgentIn, CustomTeamIn,
    TeamConfigIn, TeamListOut, TeamMemberOut, TeamOut,
)
from agent.roles import prompt_bundle, registry as role_registry

_CATEGORY_LABEL = {
    "deliberation": "议事专家", "flow": "职能执行", "research": "研究支持",
    "moderator": "议事主持", "investment": "股票投资", "custom": "我的智能体",
    "general": "通用", "other": "其他",
}


_PRESET_TEAMS: list[dict] = [
    {
        "id": "preset_deliberation", "name": "圆桌议事团",
        "description": "6 位议事专家对立交锋 + 主持人裁决，输出可执行共识",
        "category": "deliberation", "builtin": True,
        "members": list(role_registry.DELIBERATION_ROLES) + ["moderator"],
        "tags": ["议事", "博弈", "裁决"],
    },
    {
        "id": "preset_execution", "name": "5 步执行团",
        "description": "从需求分析到质量验收的 5 步职能链，逐步派发追踪",
        "category": "flow", "builtin": True,
        "members": ["analyst", "market_researcher", "compliance_expert",
                    "tech_architect", "planner", "dispatcher", "qa_reviewer"],
        "tags": ["执行", "编排", "交付"],
    },
    {
        "id": "preset_stock_investment", "name": "股票投资团",
        "description": "多空交锋→研究经理裁决→交易提案→风控三角→组合经理终裁（纯文本运行）",
        "category": "investment", "builtin": True,
        "members": list(role_registry.STOCK_INVESTMENT_ROLES),
        "tags": ["股票", "投资", "多空辩论", "风控"],
    },
]


def _label(cat: str) -> str:
    return _CATEGORY_LABEL.get(cat, cat)


def _builtin_meta(agent_id: str) -> tuple[str, str, str]:
    """内置角色的一句职责 / 头像 / 分类，单一事实源为 bundle manifest.yaml。"""
    bundle = prompt_bundle.load_bundle(agent_id)
    if bundle is None:
        return agent_id, "🤖", "other"
    m = bundle.manifest
    return m.get("description") or agent_id, m.get("avatar") or "🤖", m.get("category") or "other"


def _member(agent_id: str) -> TeamMemberOut:
    if agent_id in role_registry.ROLES:
        _, avatar, _ = _builtin_meta(agent_id)
        return TeamMemberOut(
            agent_id=agent_id,
            name=role_registry.role_agent_name(agent_id),
            role_code=role_registry.role_code(agent_id),
            avatar=avatar,
        )
    return TeamMemberOut(agent_id=agent_id, name=agent_id, avatar="🤖")


def _builtin_agents() -> list[AgentOut]:
    out: list[AgentOut] = []
    for rid in role_registry.ROLES:
        desc, avatar, cat = _builtin_meta(rid)
        out.append(AgentOut(
            id=rid, name=role_registry.role_agent_name(rid), description=desc,
            category=cat, category_label=_label(cat), avatar=avatar,
            builtin=True, role_code=role_registry.role_code(rid),
        ))
    return out


async def _custom_items(session, kind: str) -> list[dict]:
    row = await chat_repo.latest_catalog_snapshot(session, kind)
    if row is None:
        return []
    data = chat_repo.payload(row)
    items = data.get("items") or []
    return items if isinstance(items, list) else []


async def _config_map(session) -> dict[str, dict]:
    return {
        str(item.get("id") or ""): item
        for item in await _custom_items(session, "agent_config")
    }


def _builtin_prompt(agent_id: str) -> str:
    """群聊/转交用自然人设（chat.md）；无 chat.md 的角色回退完整 bundle 渲染。

    任务型角色用自然人设口吻，避免把「只输出 JSON」等工作流契约带进单轮对话；
    议事专家不带 DELIBERATION_RULES（立场标签/120 字限制）。
    """
    return prompt_bundle.chat_persona(agent_id) or role_registry.get_role(agent_id).resolved_prompt()


def builtin_handoff_spec(role_id: str) -> tuple[str, str]:
    """返回 (面向聊天的角色人设, 一句话职责描述)，供 handoff 转交复用目录事实源。"""
    role = role_registry.get_role(role_id)
    persona = _builtin_prompt(role_id)
    desc = _builtin_meta(role_id)[0]
    return persona, desc or role.agent_name


def _with_capabilities(prompt: str, tools: list[str], skills: list[str]) -> str:
    parts = [str(prompt or "").strip()]
    capability_text = tool_registry.capability_prompt(tools, skills)
    if capability_text:
        parts.append(capability_text)
    return "\n\n".join(p for p in parts if p)


def _apply_config(agent: AgentOut, cfg: dict | None, default_prompt: str = "") -> AgentOut:
    agent.prompt = default_prompt
    if not cfg:
        return agent
    agent.prompt = str(cfg.get("prompt") or default_prompt)
    agent.tools = [str(x) for x in (cfg.get("tools") or []) if x]
    agent.skills = [str(x) for x in (cfg.get("skills") or []) if x]
    agent.configured = True
    return agent


async def list_agents(session) -> AgentListOut:
    agents = _builtin_agents()
    configs = await _config_map(session)
    for agent in agents:
        _apply_config(agent, configs.get(agent.id), _builtin_prompt(agent.id))
    for item in await _custom_items(session, "custom_agent"):
        agent = AgentOut(
            id=str(item.get("id") or ""), name=str(item.get("name") or "自定义智能体"),
            description=str(item.get("description") or ""),
            category=str(item.get("category") or "custom"),
            category_label=_label(str(item.get("category") or "custom")),
            avatar=str(item.get("avatar") or "🤖"), builtin=False,
        )
        _apply_config(agent, configs.get(agent.id), str(item.get("prompt") or ""))
        agents.append(agent)
    counts: dict[str, int] = {}
    for a in agents:
        counts[a.category] = counts.get(a.category, 0) + 1
    categories = [{"key": k, "label": _label(k), "count": v} for k, v in counts.items()]
    return AgentListOut(agents=agents, categories=categories, total=len(agents))


async def resolve_agent_prompt(session, agent_id: str) -> tuple[str, str]:
    """返回 (人设 prompt, 显示名)。内置走 registry，自定义走快照；配置覆盖优先。"""
    if not agent_id:
        return "", ""
    configs = await _config_map(session)
    cfg = configs.get(agent_id) or {}
    if agent_id in role_registry.ROLES:
        role = role_registry.get_role(agent_id)
        persona = _builtin_prompt(agent_id)
        name = role.agent_name
    else:
        persona, name = "", ""
        for item in await _custom_items(session, "custom_agent"):
            if str(item.get("id") or "") == agent_id:
                persona = str(item.get("prompt") or "")
                name = str(item.get("name") or agent_id)
                break
        if not name:
            return "", ""
    prompt = str(cfg.get("prompt") or persona)
    return _with_capabilities(prompt, list(cfg.get("tools") or []), list(cfg.get("skills") or [])), name


def _preset_team_ids() -> set[str]:
    return {str(t["id"]) for t in _PRESET_TEAMS}


async def _team_config_map(session) -> dict[str, dict]:
    return {
        str(item.get("id") or ""): item
        for item in await _custom_items(session, "team_config")
    }


async def list_teams(session) -> TeamListOut:
    teams: list[TeamOut] = []
    overrides = await _team_config_map(session)
    for t in _PRESET_TEAMS:
        cfg = overrides.get(str(t["id"])) or {}
        name = str(cfg.get("name") or t["name"])
        description = str(cfg.get("description") or t["description"])
        category = str(cfg.get("category") or t["category"])
        members = [str(m) for m in cfg.get("member_ids")] if cfg.get("member_ids") else list(t["members"])
        tags = list(cfg.get("tags")) if cfg.get("tags") else list(t["tags"])
        teams.append(TeamOut(
            id=t["id"], name=name, description=description,
            category=category, category_label=_label(category),
            members=[_member(m) for m in members],
            builtin=True, tags=tags,
        ))
    for item in await _custom_items(session, "custom_team"):
        teams.append(TeamOut(
            id=str(item.get("id") or ""), name=str(item.get("name") or "自定义团队"),
            description=str(item.get("description") or ""),
            category=str(item.get("category") or "custom"),
            category_label=_label(str(item.get("category") or "custom")),
            members=[_member(m) for m in (item.get("member_ids") or [])],
            builtin=False, tags=list(item.get("tags") or []),
            created_at=str(item.get("created_at") or ""),
            leader_agent_id=str(item.get("leader_agent_id") or ""),
        ))
    counts: dict[str, int] = {}
    for t in teams:
        counts[t.category] = counts.get(t.category, 0) + 1
    categories = [{"key": k, "label": _label(k), "count": v} for k, v in counts.items()]
    return TeamListOut(teams=teams, categories=categories, total=len(teams))


def _validate_capabilities(tools: list[str], skills: list[str]) -> None:
    errors = tool_registry.validate_declared(tools, skills)
    if errors:
        raise ValidationError("；".join(errors))


async def create_agent(session, body: CustomAgentIn) -> AgentOut:
    import uuid

    _validate_capabilities(body.tools, body.skills)
    agent_id = f"custom_agent_{uuid.uuid4().hex[:8]}"
    items = await _custom_items(session, "custom_agent")
    items.append({
        "id": agent_id, "name": body.name, "description": body.description,
        "prompt": body.prompt, "category": body.category, "avatar": body.avatar,
        "tools": body.tools, "skills": body.skills,
    })
    await chat_repo.insert_catalog_snapshot(
        session, "custom_agent", items,
        actor_ref=body.actor_ref, request_id=body.request_id,
    )
    await session.commit()
    return AgentOut(
        id=agent_id, name=body.name, description=body.description,
        category=body.category, category_label=_label(body.category),
        avatar=body.avatar, builtin=False,
        prompt=body.prompt, tools=body.tools, skills=body.skills,
    )


async def create_team(session, body: CustomTeamIn) -> TeamOut:
    import uuid
    from datetime import datetime, timezone

    team_id = f"custom_team_{uuid.uuid4().hex[:8]}"
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    items = await _custom_items(session, "custom_team")
    leader = body.leader_agent_id if body.leader_agent_id in body.member_ids else ""
    items.append({
        "id": team_id, "name": body.name, "description": body.description,
        "category": body.category, "member_ids": body.member_ids,
        "tags": body.tags, "created_at": created_at,
        "leader_agent_id": leader,
    })
    await chat_repo.insert_catalog_snapshot(
        session, "custom_team", items,
        actor_ref=body.actor_ref, request_id=body.request_id,
    )
    await session.commit()
    return TeamOut(
        id=team_id, name=body.name, description=body.description,
        category=body.category, category_label=_label(body.category),
        members=[_member(m) for m in body.member_ids],
        builtin=False, tags=body.tags, created_at=created_at,
        leader_agent_id=leader,
    )


async def get_team_config(session, team_id: str) -> TeamOut | None:
    return next((t for t in (await list_teams(session)).teams if t.id == team_id), None)


async def save_team_config(session, team_id: str, body: TeamConfigIn) -> TeamOut | None:
    """编辑专家团：内置团写 team_config 覆盖快照，自定义团原地更新 custom_team。"""
    existing = await get_team_config(session, team_id)
    if existing is None:
        return None
    leader = body.leader_agent_id if body.leader_agent_id in body.member_ids else ""
    payload = {
        "id": team_id, "name": body.name, "description": body.description,
        "category": body.category, "member_ids": body.member_ids,
        "tags": body.tags, "leader_agent_id": leader,
    }
    if existing.builtin:
        overrides = await _custom_items(session, "team_config")
        kept = [i for i in overrides if str(i.get("id") or "") != team_id]
        kept.append(payload)
        await chat_repo.insert_catalog_snapshot(
            session, "team_config", kept,
            actor_ref=body.actor_ref, request_id=body.request_id,
        )
    else:
        items = await _custom_items(session, "custom_team")
        updated = False
        for i in items:
            if str(i.get("id") or "") == team_id:
                i.update(payload)
                updated = True
                break
        if not updated:
            return None
        await chat_repo.insert_catalog_snapshot(
            session, "custom_team", items,
            actor_ref=body.actor_ref, request_id=body.request_id,
        )
    await session.commit()
    return TeamOut(
        id=team_id, name=body.name, description=body.description,
        category=body.category, category_label=_label(body.category),
        members=[_member(m) for m in body.member_ids],
        builtin=existing.builtin, tags=body.tags,
        created_at=existing.created_at, leader_agent_id=leader,
    )


async def get_agent_config(session, agent_id: str) -> AgentOut | None:
    return next((a for a in (await list_agents(session)).agents if a.id == agent_id), None)


async def save_agent_config(session, agent_id: str, body: AgentConfigIn) -> AgentOut | None:
    """保存指定智能体的人设/工具/技能覆盖（内置与自定义共用一份 audit_log 快照）。"""
    agent = await get_agent_config(session, agent_id)
    if agent is None:
        return None
    _validate_capabilities(body.tools, body.skills)
    items = await _custom_items(session, "agent_config")
    kept = [i for i in items if str(i.get("id") or "") != agent_id]
    kept.append({
        "id": agent_id, "prompt": body.prompt,
        "tools": list(body.tools), "skills": list(body.skills),
    })
    await chat_repo.insert_catalog_snapshot(
        session, "agent_config", kept,
        actor_ref=body.actor_ref, request_id=body.request_id,
    )
    await session.commit()
    agent.prompt = body.prompt
    agent.tools = list(body.tools)
    agent.skills = list(body.skills)
    agent.configured = True
    return agent


async def delete_custom(session, kind: str, item_id: str) -> bool:
    """删除自定义项（按 id 过滤后写新快照）；内置项不可删。"""
    if item_id.startswith("preset_") or item_id in role_registry.ROLES:
        return False
    items = await _custom_items(session, kind)
    kept = [i for i in items if str(i.get("id") or "") != item_id]
    if len(kept) == len(items):
        return False
    await chat_repo.insert_catalog_snapshot(session, kind, kept)
    if kind == "custom_agent":
        configs = await _custom_items(session, "agent_config")
        kept_configs = [i for i in configs if str(i.get("id") or "") != item_id]
        if len(kept_configs) != len(configs):
            await chat_repo.insert_catalog_snapshot(session, "agent_config", kept_configs)
    await session.commit()
    return True
