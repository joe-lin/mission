"""通用 Agent 执行器（event 驱动，不依赖议题/议事授权票据）。

调用链：AgentRunner → LLMService.invoke / CLI adapter → event_action_log 打点。
授权通过 `app.contracts` 的 permission_provider 校验（可插拔，默认只读放行）。
"""
from __future__ import annotations

import asyncio
from typing import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from agent.llm.service import LLMService, llm_service
# 只读边界单一事实源：与 agentflow_executor 共用，避免两份不同口径叠加注入。
from agent.runtime.agentflow_executor import _READONLY_BOUNDARY as _READONLY_INSTRUCTIONS
from agent.runtime.contracts import (
    AgentRunError,
    RunMode,
    RunOutcome,
    RunSpec,
    RunStatus,
    SideEffect,
)

AgentInvoker = Callable[[RunSpec], str]


class AgentRunner:
    """`agent_invoker` 仅供测试 / 评测注入假 Agent。"""

    def __init__(self, *, llm: LLMService | None = None, agent_invoker: AgentInvoker | None = None) -> None:
        self.llm = llm or llm_service
        self._agent_invoker = agent_invoker

    def describe(self) -> dict:
        reg = self.llm.describe()
        return {
            "llm": reg,
            "execution": {
                "call_chain": f"AgentRunner → {reg['call_chain']}",
                "timeout_s": self.llm.timeout,
                "max_calls_per_run": reg["max_calls_per_run"],
            },
            "non_goals": ["不接线发布 / 通知类真实副作用", "不建用户体系"],
        }

    def _run_agent_sync(self, spec: RunSpec) -> tuple[str, dict]:
        if self._agent_invoker is not None:
            return self._agent_invoker(spec), {}
        if spec.adapter_id:
            return self.llm.invoke_adapter_sync(
                f"{_READONLY_INSTRUCTIONS}\n\n{spec.prompt}",
                adapter_id=spec.adapter_id, config=spec.adapter_config,
                session_id=spec.session_id, mode=RunMode.LIVE,
            )
        # 工作流 agent 节点统一由 PraisonAI Agent 驱动（agent_factory）。
        # 只读边界由 _READONLY_INSTRUCTIONS 注入 instructions；无工具、无副作用。
        from agent.agent_factory import factory as agent_factory
        from agent.roles.registry import resolve_role_id

        instructions = f"{_READONLY_INSTRUCTIONS}\n\n{spec.prompt}"
        role_id = resolve_role_id(spec.agent_name)
        if role_id:
            # 内置角色节点用真实角色 Agent 身份（name/role/goal/backstory）。
            agent = agent_factory.build_role_agent(role_id, persona=instructions, tools=[])
        else:
            agent = agent_factory.build_agent(
                name=spec.agent_name or "WorkflowAgent",
                instructions=instructions,
                tools=[],
            )
        result = agent_factory.run(spec.prompt, agent)
        return result.answer, {}

    async def run(self, session: AsyncSession, spec: RunSpec) -> RunOutcome:
        from app.contracts import get_permission_provider
        verdict = await get_permission_provider().check(session, spec)
        await session.commit()

        status = RunStatus.COMPLETED.value
        reason = ""
        answer = ""
        token_usage: dict = {}
        side_effects: list[str] = []
        model = (
            f"adapter:{spec.adapter_id}" if spec.adapter_id
            else ("(dry_run)" if not spec.is_live else self.llm.describe()["model"])
        )

        if not verdict.allowed:
            status = RunStatus.BLOCKED.value
            reason = verdict.reason
        else:
            try:
                if spec.is_live:
                    loop = asyncio.get_running_loop()
                    answer, token_usage = await asyncio.wait_for(
                        loop.run_in_executor(None, self._run_agent_sync, spec),
                        timeout=self.llm.timeout,
                    )
                    side_effects = [SideEffect.LLM.value]
                else:
                    answer, token_usage = self.llm.invoke_with_usage(
                        spec.prompt, RunMode.DRY_RUN
                    )
            except asyncio.TimeoutError:
                status = RunStatus.FAILED.value
                reason = f"Agent 执行超时（{self.llm.timeout}s）"
                answer = ""
                side_effects = [SideEffect.LLM.value]
            except AgentRunError as exc:
                status = RunStatus.FAILED.value
                reason = str(exc)
            except Exception as exc:  # noqa: BLE001
                status = RunStatus.FAILED.value
                reason = f"Agent 执行异常: {type(exc).__name__}"

        outcome = RunOutcome(
            run_id=spec.run_id,
            event_id=spec.event_id,
            mode=spec.mode.value,
            status=status,
            agent_name=spec.agent_name,
            model=model,
            answer=answer,
            token_usage=token_usage,
            side_effects=side_effects,
            reason=reason,
            request_id=spec.request_id,
            actor_ref=spec.authorization.actor_ref if spec.authorization else "",
            created_at=spec.created_at,
        )
        await self._record(session, spec, outcome)
        await session.commit()
        return outcome

    async def _record(self, session: AsyncSession, spec: RunSpec, outcome: RunOutcome) -> None:
        from app.repositories import event_action_repo
        await event_action_repo.record(
            session, event_id=spec.event_id, action="agent_run",
            actor_type="agent", actor_ref=spec.agent_name,
            status="succeeded" if outcome.status == RunStatus.COMPLETED.value else "failed",
            detail={
                "run_id": outcome.run_id, "agent_name": outcome.agent_name,
                "model": outcome.model, "status": outcome.status,
                "answer_chars": len(outcome.answer or ""),
                "token_usage": outcome.token_usage, "reason": outcome.reason,
            },
            request_id=spec.request_id,
        )


runner = AgentRunner()
