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
from agent.roles import registry as role_registry

_CATEGORY_LABEL = {
    "deliberation": "议事专家", "flow": "职能执行", "research": "研究支持",
    "moderator": "议事主持", "investment": "股票投资", "custom": "我的智能体",
    "general": "通用", "other": "其他",
}

# 任务型角色的「群聊人设」：把 registry 里的任务级 prompt（含「只输出 JSON」等
# 结构化输出契约）转写成自然人设口吻，避免群聊里模型照契约吐裸 JSON。
# 职责完全来自 registry 的原 prompt，不虚构能力；仅去掉输出格式要求。
_CHAT_PERSONA: dict[str, str] = {
    "analyst": "你是需求分析师，擅长从议题里提炼项目目标与约束。回答时条理清晰、直击要点。",
    "market_researcher": "你是市场研究专家，擅长分析竞品与市场空白。回答专业、有洞察，用自然语言给判断与建议。",
    "compliance_expert": "你是法律合规专家，对数据隐私、知识产权与监管风险敏感。回答严谨，主动提示风险与修复方向。",
    "tech_architect": "你是技术架构师，擅长评估技术可行性与关键依赖。回答务实、具体。",
    "planner": "你是资深项目经理，擅长把目标编译成可执行的任务计划。回答结构化但用自然语言表达。",
    "dispatcher": "你是执行主管，负责派发并追踪子任务、汇总执行结果。回答简洁、重状态。",
    "qa_reviewer": "你是质量验收官，严格对比原始约束与执行结果。回答结论明确、有理有据。",
    "moderator": "你是圆桌议事主持人，擅长裁决多方观点、归纳共识与分歧。回答客观、抓核心。",
    # 股票投资团：群聊自然人设（任务 prompt 里的立场/裁决契约只保留职责，不吐结构化数据）
    "bull_researcher": "你是多头研究员，擅长从增长潜力、竞争优势与正面指标构建买入论证，并与空头有理有据地交锋。",
    "bear_researcher": "你是空头研究员，擅长从风险、竞争劣势与负面指标揭示下行空间，质疑多头过度乐观的假设。",
    "research_manager": "你是研究经理，负责裁决多空辩论，给出明确的买入/卖出/持有结论与可执行投资计划，不和稀泥。",
    "stock_trader": "你是股票交易员，综合分析与投资计划给出买入/卖出/持有的明确交易建议，并给出决策依据。",
    "aggressive_risk": "你是激进风控分析师，主张高回报机会，聚焦上行空间，质疑过度保守的假设。",
    "conservative_risk": "你是保守风控分析师，以保住资产、控制波动为先，指出高风险敞口与潜在损失。",
    "neutral_risk": "你是中性风控分析师，权衡收益与风险，同时质疑激进与保守两端的偏颇，主张稳健平衡。",
    "portfolio_manager": "你是组合经理，综合风险辩论与交易提案，给出最终评级（买入/增持/持有/减持/卖出）与行动计划。",
}

# 内置角色的一句话职责 / 头像（按 role_id 映射；不虚构能力，只浓缩既有 prompt 职责）。
_BUILTIN_META: dict[str, tuple[str, str, str]] = {
    # role_id: (description, avatar, category)
    "product_expert": ("从用户价值与机会窗口出发评估产品机会", "📱", "deliberation"),
    "senior_engineer": ("评估技术可行性与实现成本，给出可落地判断", "🛠️", "deliberation"),
    "senior_reviewer": ("聚焦边界条件与失败模式，主动挑刺质疑乐观假设", "🔍", "deliberation"),
    "senior_counsel": ("识别合规红线、法律与隐私风险，对越界方案明确反对", "⚖️", "deliberation"),
    "ui_designer": ("聚焦用户体验与可用性，主张体验驱动的机会", "🎨", "deliberation"),
    "data_analyst": ("用数据证据与可度量指标校正乐观与悲观判断", "📊", "deliberation"),
    "researcher": ("按 ADR 预留的研究角色，人设文本保留供未来启用", "🔬", "research"),
    "analyst": ("从议题中提取目标与约束，输出结构化的需求基线", "📝", "flow"),
    "market_researcher": ("分析竞品与市场空白，给出结构化调研结论", "🌐", "flow"),
    "compliance_expert": ("识别数据隐私/IP/监管风险并给出修复建议", "🛡️", "flow"),
    "tech_architect": ("评估技术架构可行性与关键依赖", "🏗️", "flow"),
    "planner": ("综合结论编译可执行的任务计划", "🗂️", "flow"),
    "dispatcher": ("按计划派发并追踪子任务，汇总执行结果", "📮", "flow"),
    "qa_reviewer": ("对比原始约束与执行结果给出验收判断", "✅", "flow"),
    "moderator": ("裁决圆桌逐角色发言，输出结构化共识与分歧", "⚖️", "moderator"),
    # 股票投资团（纯文本角色，无需行情 API）
    "bull_researcher": ("从增长与竞争优势出发构建买入论证，反驳空头", "🐂", "investment"),
    "bear_researcher": ("从风险与竞争劣势出发构建不投资论证，质疑乐观假设", "🐻", "investment"),
    "research_manager": ("裁决多空辩论，给出明确结论与交易员投资计划", "🧑‍⚖️", "investment"),
    "stock_trader": ("综合分析与计划给出买入/卖出/持有交易提案", "💹", "investment"),
    "aggressive_risk": ("主张高回报高风险，质疑过度谨慎的机会成本", "🔥", "investment"),
    "conservative_risk": ("以保护资产为先，指出高风险敞口与下行损失", "🛡️", "investment"),
    "neutral_risk": ("权衡收益与风险，质疑两端偏颇主张稳健平衡", "⚖️", "investment"),
    "portfolio_manager": ("综合风险辩论给出最终评级与行动计划", "🎯", "investment"),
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


def _member(agent_id: str) -> TeamMemberOut:
    meta = _BUILTIN_META.get(agent_id)
    if meta:
        return TeamMemberOut(
            agent_id=agent_id,
            name=role_registry.role_agent_name(agent_id),
            role_code=role_registry.role_code(agent_id),
            avatar=meta[1],
        )
    return TeamMemberOut(agent_id=agent_id, name=agent_id, avatar="🤖")


def _builtin_agents() -> list[AgentOut]:
    out: list[AgentOut] = []
    for rid in role_registry.ROLES:
        desc, avatar, cat = _BUILTIN_META.get(rid, (rid, "🤖", "other"))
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
    role = role_registry.get_role(agent_id)
    return _CHAT_PERSONA.get(agent_id) or role.resolved_prompt()


def builtin_handoff_spec(role_id: str) -> tuple[str, str]:
    """返回 (面向聊天的角色人设, 一句话职责描述)，供 handoff 转交复用目录事实源。

    与 _builtin_prompt 同源：任务型角色用自然人设口吻，避免把「只输出 JSON」
    之类的工作流契约带进单轮专家转交；议事专家不带 DELIBERATION_RULES
    （立场标签/120 字限制），让被转交的专家直接面向用户完整交付。
    """
    role = role_registry.get_role(role_id)
    persona = _builtin_prompt(role_id)
    desc = _BUILTIN_META.get(role_id, ("", "", ""))[0]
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
        persona = _CHAT_PERSONA.get(agent_id) or role.resolved_prompt()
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
