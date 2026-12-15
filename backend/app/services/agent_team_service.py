"""多智能体协作服务：以 PraisonAI AgentTeam/AgentFlow 驱动多角色圆桌。

与单轮群聊（每个 agent 各自回答）不同，这里让多个角色在同一 AgentTeam 内
按 process（sequential/hierarchical）协作，真正互相看到彼此产出后推进同一议题。
底层统一走 agent.production_factory，不引入旁支 RAG/发布依赖。
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from agent.production_factory import factory as agent_factory
from app.services import agent_catalog_service


@dataclass
class TeamMemberIn:
    agent_id: str
    role: str = ""
    goal: str = ""


@dataclass
class TeamTaskIn:
    description: str
    expected_output: str = ""


@dataclass
class TeamRunOut:
    answer: str
    process: str
    members: list[str] = field(default_factory=list)
    error: str = ""


async def resolve_member_instructions(session, members: list[TeamMemberIn]) -> list[str]:
    """异步解析各成员人设（目录 service 是 async）。"""
    from app.services import agent_catalog_service as catalog
    out: list[str] = []
    for m in members:
        persona = ""
        try:
            resolved = await catalog.resolve_agent_prompt(session, m.agent_id)
            if isinstance(resolved, tuple) and resolved:
                persona = str(resolved[0] or "")
            elif isinstance(resolved, str):
                persona = resolved
        except Exception:  # noqa: BLE001
            persona = ""
        goal = f"\n目标：{m.goal}" if m.goal else ""
        role = f"\n角色：{m.role}" if m.role else ""
        out.append((persona or f"你是 {m.agent_id}。").strip() + role + goal)
    return out


async def run_team(
    session,
    members: list[TeamMemberIn],
    tasks: list[TeamTaskIn],
    *,
    process: str = "hierarchical",
    timeout: float | None = None,
) -> TeamRunOut:
    """用 PraisonAI AgentTeam 运行多角色协作任务。"""
    instructions = await resolve_member_instructions(session, members)
    from agent.roles.registry import resolve_role_id

    agents = []
    for m, inst in zip(members, instructions):
        role_id = resolve_role_id(m.agent_id)
        if role_id:
            # 内置角色成员用真实 PraisonAI 角色 Agent 身份驱动。
            agents.append(agent_factory.build_role_agent(role_id, persona=inst, tools=[]))
        else:
            agents.append(agent_factory.build_agent(
                name=(m.role or m.agent_id),
                instructions=inst,
                tools=[],
            ))
    praison_tasks = [
        agent_factory.build_task(t.description, t.expected_output, agents[i % len(agents)])
        for i, t in enumerate(tasks)
    ]
    team = agent_factory.build_team(agents, praison_tasks, process=process)

    loop = asyncio.get_running_loop()
    actual_timeout = timeout or 600
    try:
        raw = await asyncio.wait_for(
            loop.run_in_executor(None, team.start), timeout=actual_timeout
        )
    except asyncio.TimeoutError:
        return TeamRunOut(answer="", process=process,
                          members=[m.agent_id for m in members],
                          error=f"多智能体协作超时（{actual_timeout}s）")
    except Exception as exc:  # noqa: BLE001
        return TeamRunOut(answer="", process=process,
                          members=[m.agent_id for m in members],
                          error=f"多智能体协作失败：{type(exc).__name__}: {exc}")

    from agent.production_factory import _collect_answer
    return TeamRunOut(
        answer=_collect_answer(raw), process=process,
        members=[m.agent_id for m in members],
    )
