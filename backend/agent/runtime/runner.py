"""B10 · 真实 Agent 执行器：由 `agent/agent_factory.py` 衍生。

调用链：`AgentRunner` → `LLMService.invoke(LIVE)` → `agent.llm.factory`。
刻意**不 import `agent.agent_factory`**：该模块在 import 期就会加载
`publish_wechat_oa` / `rag_summarize` 并构造挂了工具的全局 Agent，即便本次
`tools=[]` 也已产生未授权副作用，还会让 describe() 登记与实际调用链分叉。
B10 只补四件事：

- **只读指令**：执行前拼只读 Agent 指令前缀，不挂任何工具。
- **异步桥接**：同步阻塞调用丢线程池 + `wait_for` 超时，不卡事件循环；
  超时后底层线程不可强制终止，结果一律不采信、不写业务状态。
- **事务边界**：授权校验的读事务在外部调用前提交，SQLite 事务不跨 LLM 调用。
- **编排**：闸门 → 执行 → 审计（只 INSERT）→ 失败 escalated 兜底 → 作废/重跑。

与 B08 的关系：B08 的 8 步脚本推进与 FR-13 拦截语义不变，B10 是独立入口，
不替换 advance，也不改任何既有表结构。
"""
from __future__ import annotations

import asyncio
from typing import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from agent.llm.service import LLMService, llm_service
from agent.runtime import guard
from agent.runtime.contracts import (
    AgentRunError,
    RunMode,
    RunOutcome,
    RunSpec,
    RunStatus,
    SideEffect,
)

AgentInvoker = Callable[[RunSpec], str]

_READONLY_INSTRUCTIONS = (
    "你是只读分析 Agent。只依据用户给出的信息作答，不联网、不发布、不写外部系统；"
    "不输出任何密钥或个人信息；结论保持精炼。"
)


class AgentRunner:
    """`agent_invoker` 仅供测试 / 评测注入假 Agent，生产恒走 agent_factory。"""

    def __init__(
        self,
        *,
        llm: LLMService | None = None,
        agent_invoker: AgentInvoker | None = None,
    ) -> None:
        self.llm = llm or llm_service
        self._agent_invoker = agent_invoker

    def describe(self) -> dict:
        """外部 API 调用登记 + 撤销路径 + 非目标，供授权前逐项核对。"""
        reg = self.llm.describe()
        return {
            "llm": reg,
            "execution": {
                "call_chain": f"AgentRunner → {reg['call_chain']}",
                "timeout_s": self.llm.timeout,
                "max_calls_per_run": reg["max_calls_per_run"],
                "cancellation": (
                    "超时由 asyncio.wait_for 收敛；底层线程不可强制终止，"
                    "结果不采信、不写业务状态；失败/超时新增 escalated 审计行"
                ),
                "transaction": "授权读事务在外部调用前提交，事务不跨 LLM 调用",
            },
            "deliberation": {
                "call_chain": (
                    "逐角色 RunSpec(agent_name=...) → guard.check（议事专用授权分支）"
                    " → AgentRunner → LLMService.invoke(LIVE)"
                ),
                "prompt_source": (
                    "backend/prompts/*.txt 纯文本（utils/prompt_loader.py），"
                    "不 import agent.agent_factory"
                ),
                "scope": "deliberation + llm 双显式；逐角色独立 run_id / 独立审计",
                "persistence": "写已有 discussion_item / mission_consensus，不新增表",
                "fallback": "断网 / 调用失败 / dry_run 回落 fixtures 离线基线",
            },
            "revocation": guard.REVOCATION,
            "non_goals": [
                "不接线发布 / 通知类真实副作用",
                "不新增数据库表（11 张表固定，alembic check 零漂移）",
                "不建用户体系，actor_ref 为会话级匿名标识",
                "不改动 B08 的 8 步推进与 FR-13 拦截",
                "D4 不 import agent.agent_factory（其模块级加载联网 / 发布工具）",
                "D4 不改 fixtures.js / seed.py 的逐字事实基线",
            ],
        }

    def _run_agent_sync(self, spec: RunSpec) -> tuple[str, dict]:
        """单次只读 Agent 调用，返回 (正文, token 用量)；重试由 LLMService 负责。

        注入的 `_agent_invoker` 只需返回 str（历史契约不变），用量记为空 dict。
        """
        if self._agent_invoker is not None:
            return self._agent_invoker(spec), {}
        # 只读 Agent = 指令前缀 + 登记的模型直调。不 import agent.agent_factory：
        # 其模块级会加载发布 / 联网工具并构造全局 Agent，与「只读、零未授权副作用」
        # 不符，也会让 describe() 登记的 backend / 重试策略与实际调用链分叉。
        return self.llm.invoke_with_usage(
            f"{_READONLY_INSTRUCTIONS}\n\n{spec.prompt}", RunMode.LIVE
        )

    async def run(self, session: AsyncSession, spec: RunSpec) -> RunOutcome:
        verdict = await guard.check(session, spec)
        # 授权校验的读事务到此为止：SQLite(WAL) 事务不能跨越最长 600s 的外部调用，
        # 否则长期占写锁，且超时后的回滚边界不清。执行期间不持有事务。
        await session.commit()
        status = RunStatus.COMPLETED.value
        reason = ""
        answer = ""
        token_usage: dict = {}
        side_effects: list[str] = []
        model = "(dry_run)" if not spec.is_live else self.llm.describe()["model"]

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
                    side_effects = [SideEffect.LLM.value, SideEffect.WRITE_DB.value]
                else:
                    answer, token_usage = self.llm.invoke_with_usage(
                        spec.prompt, RunMode.DRY_RUN
                    )
                    side_effects = [SideEffect.WRITE_DB.value]
            except asyncio.TimeoutError:
                # 底层线程不可强制终止（Python 线程无安全终止点）：结果一律丢弃，
                # 不写业务状态；外部推理可能已出域，保守记 llm + escalated 兜底。
                status = RunStatus.FAILED.value
                reason = f"Agent 执行超时（{self.llm.timeout}s）；后台结果不采信"
                answer = ""
                side_effects = [SideEffect.LLM.value, SideEffect.WRITE_DB.value]
            except AgentRunError as exc:
                status = RunStatus.FAILED.value
                reason = str(exc)
                side_effects = [SideEffect.LLM.value, SideEffect.WRITE_DB.value]
            except Exception as exc:  # noqa: BLE001 - 兜底收敛，不泄露堆栈
                status = RunStatus.FAILED.value
                reason = f"Agent 执行异常: {type(exc).__name__}"
                side_effects = [SideEffect.LLM.value, SideEffect.WRITE_DB.value]

        outcome = RunOutcome(
            run_id=spec.run_id,
            mission_id=spec.mission_id,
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
        outcome.audit_id = await guard.record(session, spec, outcome, verdict)
        await guard.record_escalation(session, spec, outcome)
        await session.commit()
        return outcome

    @staticmethod
    async def invalidate(
        session: AsyncSession,
        mission_id: int,
        run_id: str,
        *,
        actor_ref: str = "",
        request_id: str = "",
        reason: str = "",
        revoke_gate: bool = False,
    ) -> dict:
        return await guard.invalidate(
            session,
            mission_id,
            run_id,
            actor_ref=actor_ref,
            request_id=request_id,
            reason=reason,
            revoke_gate=revoke_gate,
        )


runner = AgentRunner()
