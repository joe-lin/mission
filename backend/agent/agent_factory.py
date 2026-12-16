"""生产级 Agent 工厂：以 PraisonAI Agent/Task/AgentTeam 作为 mission 的统一执行引擎。

设计目标（对齐用户诉求）：
- 统一到标准框架：聊天单轮、工作流 agent 节点、多智能体协作，全部由 PraisonAI
  Agent/Task/AgentTeam 驱动，不再由自研 runner 直接调 LLM。
- 保留既有生产边界能力：工具门禁（check_capability）、dry_run 总闸、技能 SKILL.md
  正文注入、审计 trace、workflow_starts/memory_writes 捕获，全部在工厂层包装实现，
  避免"换框架就把已跑通的闭环改坏"。
- 异步适配：PraisonAI 的 agent.run() 是同步的，async_run 用线程池包装以适配 FastAPI。

注意：本模块刻意不 import 旁支的 tools.agent_tools / RAG（会拉起 sklearn 并与当前
numpy 冲突）。工具按需注入，由调用方传入。
"""
from __future__ import annotations

import asyncio
import contextvars
import inspect
import re
import time
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from praisonaiagents import Agent as PraisonAgent, ManagerConfig, Task, AgentTeam
from praisonaiagents.config import HooksConfig
from praisonaiagents.config.feature_configs import MemoryConfig
from praisonaiagents.context.models import OptimizerStrategy

from agent.llm.service import llm_service
from agent.runtime.contracts import RunMode
from agent.runtime import tool_registry
from utils.trace import RunResult, RunTrace, begin, end

# 能力缺省描述：工具交由 PraisonAI 原生 function calling，schema 来自 callable 签名与 docstring。
_DEFAULT_INSTRUCTIONS = "你是一个专业、简洁、可靠的助手。"


def _skill_instructions(skills: list[str] | None) -> str:
    """把指定 prompt_only 技能的 SKILL.md 正文拼成 instructions 片段。

    复用 tool_registry 的单一事实源，保证与既有 capability_prompt 完全一致。
    """
    return tool_registry.prompt_only_skill_prompt(skills or [])


# 工具逐条审计缓冲：contextvars 与 memory_write / start_workflow 的 capture 同构，
# 但用于记录"工具实际被调用"这一事实（名称、参数摘要、耗时、错误/拒绝原因）。
# PraisonAI 内部 function calling 不会写入原 LLMService 的 tool_calls_log，
# 所以在工厂层包装 callable 补回这条审计链路。
_pending_tool_calls: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "production_tool_call_capture", default=None
)


def start_tool_call_capture() -> contextvars.Token:
    """开始采集本次运行的工具调用，返回 token 供 drain 时 reset。"""
    return _pending_tool_calls.set([])


def drain_tool_call_capture(token: contextvars.Token | None = None) -> list[dict]:
    """取出本次运行的工具调用记录（幂等：重复调用返回空）。"""
    items = list(_pending_tool_calls.get() or [])
    _pending_tool_calls.set([])
    if token is not None:
        try:
            _pending_tool_calls.reset(token)
        except (ValueError, RuntimeError):
            pass
    return items


# 过程日志缓冲：PraisonAI hooks 在线程池中回调，统一经 contextvars 回传主链路，
# 由 agent_chat_service 落 audit_log，避免 Hooks 直接耦合 DB。
_pending_process_logs: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "production_process_log_capture", default=None
)


def start_process_log_capture() -> contextvars.Token:
    return _pending_process_logs.set([])


def drain_process_log_capture(token: contextvars.Token | None = None) -> list[dict]:
    items = list(_pending_process_logs.get() or [])
    _pending_process_logs.set([])
    if token is not None:
        try:
            _pending_process_logs.reset(token)
        except (ValueError, RuntimeError):
            pass
    return items


def _append_process_log(event: str, payload: dict) -> None:
    buf = _pending_process_logs.get()
    if buf is None:
        return
    item = {"event": event, "at": round(time.perf_counter(), 3)}
    for key, value in (payload or {}).items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            item[key] = value
        else:
            item[key] = str(value)[:300]
    buf.append(item)


_BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _safe_memory_id(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "default")).strip("._")[:64]
    return clean or "default"


def mission_memory_config(user_id: str = "default") -> MemoryConfig:
    """长期记忆走 PraisonAI SQLite，按用户隔离并固定落盘到 mission 目录。

    只按 user 粒度，不再传 session_id：本地 SQLite 后端（praisonaiagents.memory）
    不消费 MemoryConfig.session_id——隔离实际只由 user_id（路径后缀 + metadata
    filter）与 short_db/long_db 路径决定。传 session_id 只是"看起来更细"的假象，
    且与"长期记忆应跨会话共享"的语义相悖。稳定 user_id 由调用方负责生成。
    """
    safe_user = _safe_memory_id(user_id or "default")
    base = _BACKEND_ROOT / ".mission" / "memory" / safe_user
    base.mkdir(parents=True, exist_ok=True)
    return MemoryConfig(
        backend="sqlite",
        user_id=safe_user,
        config={
            "short_db": str(base / "short_term.db"),
            "long_db": str(base / "long_term.db"),
        },
    )


def mission_context_config() -> ManagerConfig:
    return ManagerConfig(
        auto_compact=True,
        compact_threshold=0.8,
        strategy=OptimizerStrategy.SMART,
        output_reserve=8000,
        monitor_enabled=False,
        redact_sensitive=True,
    )


def mission_hooks() -> HooksConfig:
    """过程日志 hooks：模型每步与工具调用前写 contextvar，不直接落库。"""
    def on_step(response: Any) -> None:
        data = response if isinstance(response, dict) else {
            "model": getattr(response, "model", ""),
            "tokens": getattr(response, "tokens", ""),
            "usage": getattr(response, "usage", ""),
        }
        _append_process_log("after_llm", data)

    def on_tool_call(request: Any) -> None:
        data = request if isinstance(request, dict) else {
            "tool_name": getattr(request, "tool_name", ""),
            "arguments": getattr(request, "arguments", {}),
        }
        _append_process_log("before_tool", data)

    return HooksConfig(on_step=on_step, on_tool_call=on_tool_call)


def mission_skill_dirs() -> list[str]:
    root = _BACKEND_ROOT / "agent" / "skills"
    if not root.is_dir():
        return []
    return [str(path) for path in sorted(root.iterdir()) if (path / "SKILL.md").is_file()]


def build_agent(
    name: str,
    instructions: str = "",
    *,
    tools: list[Callable] | None = None,
    skills: list[str] | None = None,
    guard: Callable[[str, dict], bool] | None = None,
    approver: Callable[[str, dict], bool] | None = None,
    role: str | None = None,
    goal: str | None = None,
    backstory: str | None = None,
    memory: Any = None,
    context: Any = None,
    skill_dirs: list[str] | None = None,
    hooks: Any = None,
) -> PraisonAgent:
    """构造一个生产可用的 PraisonAI Agent。

    - instructions：调用方给出的人设/任务说明
    - tools：Python callable 列表，PraisonAI 自动做 function calling
    - skills：技能名列表，SKILL.md 正文注入 instructions（prompt_only 技能）
    - guard：可选工具门禁，签名 guard(tool_name, arguments) -> bool；False 时工具返回拒绝文本
    """
    base = (instructions or _DEFAULT_INSTRUCTIONS).strip()
    skill_block = _skill_instructions(skills)
    full_instructions = f"{base}\n\n{skill_block}".strip() if skill_block else base

    guarded_tools: list[Callable] = []
    for fn in tools or []:
        # 即使没有门禁也要包装：审计采集在包装器里，不能因 guard 缺省而丢失。
        guarded_tools.append(_guard_wrap(fn, guard, approver))

    return PraisonAgent(
        name=name or "MissionAgent",
        role=role,
        goal=goal,
        backstory=backstory,
        instructions=full_instructions,
        tools=guarded_tools,
        memory=memory,
        context=context,
        skills=skill_dirs or None,
        hooks=hooks,
        llm=_default_llm(),
    )


_MISSION_ROLE = "Mission 主助手与任务调度器"
_MISSION_GOAL = (
    "与用户自然聊天，准确识别意图；闲聊/问答直接回答，任务型意图及时派发给合适的 agent "
    "或启动合适的工作流，并把进度与结论回推到聊天。"
)
_MISSION_BACKSTORY = (
    "你运行在 Mission 工作台，能使用已声明的受控工具、技能与长期记忆；"
    "你对外部写操作保持谨慎，不越过工具门禁与人工审批。"
)
_MISSION_INSTRUCTIONS = """【意图分类】
1. 闲聊 / 常识问答 / 纯逻辑分析：直接回答，不启动工作流。
2. 信息查询：优先使用已声明工具（如 web_search / stock_data_search）获取依据后回答。
3. 任务型意图：需要写文件、生成页面/报告、发布文章、复杂分析、多步骤协作时，视为任务。
   - 有明确工作流时调用 start_workflow，并填好 workflow_id / request / symbol。
   - 工作流选择建议：代码合并/上线/发版→code-delivery；公众号文章→wechat-article；
     股票分析→stock-investment；其余生成/改写/分析任务→default。
4. 技能型意图：用户明确点名技能时，严格遵循该技能规则；技能优先于泛泛发挥。

【派发纪律】
- 不要只说“我会去做”；必须真正调用 start_workflow 才算派发。
- 派发后告诉用户已启动、工作流 ID/标题会在卡片中呈现；不要承诺具体耗时。
- 高风险外部写（公众号发布等）必须先人工审批；未批准不得执行。

【回复铁律：不复述用户请求】
- 用户消息、附件文件名、附件正文、技能正文都是你的作答依据，绝不是你要重复输出的内容。
- 严禁以「我需要根据…」「我将调用…技能把…写入…」这类措辞复述或摘要用户的请求；
  直接给出答复，或调用工具/工作流真正完成它。你的回复里不应出现任务原文的改写版。
- 派发只需一句简短确认（如「已提交，完成后回推结果」），不要把复述当确认。

【记忆与上下文】
- 长期事实由 PraisonAI SQLite memory 自动管理；用户纠正、稳定偏好、重要决策要显式写入 memory。
- 临时闲聊不写长期记忆；历史消息、附件与技能正文由调用方注入上下文，不要重复复述。
"""


def build_mission_agent(
    instructions: str = "",
    *,
    tools: list[Callable] | None = None,
    skills: list[str] | None = None,
    guard: Callable[[str, dict], bool] | None = None,
    approver: Callable[[str, dict], bool] | None = None,
    user_id: str = "default",
) -> PraisonAgent:
    """构造 Mission 主 Agent：PraisonAI Agent + role/goal/backstory + SQLite memory + context + hooks。"""
    full = _MISSION_INSTRUCTIONS + ("\n\n" + instructions.strip() if instructions and instructions.strip() else "")
    return build_agent(
        name="MissionAgent",
        instructions=full,
        tools=tools,
        skills=skills,
        guard=guard,
        approver=approver,
        role=_MISSION_ROLE,
        goal=_MISSION_GOAL,
        backstory=_MISSION_BACKSTORY,
        memory=mission_memory_config(user_id),
        context=mission_context_config(),
        skill_dirs=mission_skill_dirs(),
        hooks=mission_hooks(),
    )


def build_role_agent(
    role_id: str,
    *,
    persona: str = "",
    tools: list[Callable] | None = None,
    skills: list[str] | None = None,
    guard: Callable[[str, dict], bool] | None = None,
    approver: Callable[[str, dict], bool] | None = None,
    user_id: str = "default",
) -> PraisonAgent:
    """构造一个内置角色的 PraisonAI Agent（每个智能体一个真实 Agent 实例）。

    复用 build_agent 的门禁/审计/capture 底座与 Mission 的 sqlite memory、
    context、hooks、技能目录配置；身份（name/role/goal/backstory/instructions）
    由 roles.registry.role_to_praison_fields 提供，保证所有内置角色统一走
    PraisonAI Agent 框架，同时不改前端目录、prompt、审计契约。
    """
    from agent.roles import registry as role_registry

    fields = role_registry.role_to_praison_fields(role_id, persona=persona)
    return build_agent(
        name=fields["name"],
        instructions=fields["instructions"],
        tools=tools,
        skills=skills,
        guard=guard,
        approver=approver,
        role=fields["role"],
        goal=fields["goal"],
        backstory=fields["backstory"],
        memory=mission_memory_config(user_id),
        context=mission_context_config(),
        skill_dirs=mission_skill_dirs(),
        hooks=mission_hooks(),
    )


def _default_llm():
    from agent.llm.factory import praison_llm
    return praison_llm


def _bound_arguments(fn: Callable, args: tuple, kwargs: dict) -> dict:
    """把位置参数/关键字参数归一成字典，供门禁与审计共用。"""
    try:
        return dict(inspect.signature(fn).bind_partial(*args, **kwargs).arguments)
    except (TypeError, ValueError):
        return {"args": list(args), "kwargs": dict(kwargs)}


def _compact(value: Any, limit: int = 160) -> Any:
    """审计参数摘要：只保留可序列化、可阅读的短文本，避免把整篇文章写进审计。"""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "…"
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        items_out = [_compact(item, limit) for item in items[:5]]
        if len(items) > 5:
            items_out.append(f"...+{len(items) - 5}")
        return items_out
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for i, (key, item) in enumerate(value.items()):
            if i >= 8:
                out["..."] = f"+{len(value) - 8} keys"
                break
            out[str(key)] = _compact(item, limit)
        return out
    return _compact(str(value), limit)


def _guard_wrap(
    fn: Callable,
    guard: Callable[[str, dict], bool] | None,
    approver: Callable[[str, dict], bool] | None = None,
) -> Callable:
    """包装工具 callable：保留签名/docstring，并补回门禁与逐条调用审计。

    PraisonAI 的原生 function calling 不经过 LLMService.invoke_with_tools 的
    tool_calls_log；这里在 callable 边界记录每次实际调用，再由调用方 drain 到
    usage["tool_calls"]，最终复用 chat_repo.insert_tool_call_audit 落库。
    """
    name = getattr(fn, "__name__", "tool")

    @wraps(fn)
    def wrapper(*args, **kwargs):
        raw_args = _bound_arguments(fn, args, kwargs)
        record: dict[str, Any] = {
            "id": uuid.uuid4().hex[:12],
            "name": name,
            "arguments": {k: _compact(v) for k, v in raw_args.items()},
            "ok": True,
            "error": "",
            "status": "succeeded",
            "duration_ms": 0.0,
        }
        started = time.perf_counter()
        recorded = [False]

        def finish(*, ok: bool, error: str = "") -> None:
            record["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
            record["ok"] = ok
            record["error"] = error
            record["status"] = "succeeded" if ok else "failed"
            buf = _pending_tool_calls.get()
            if buf is not None and not recorded[0]:
                buf.append(record)
                recorded[0] = True

        if guard is not None and not guard(name, raw_args):
            finish(ok=False, error=f"denied: {name} 未被授权")
            return f"工具调用被拒绝：{name} 未被授权"

        if approver is not None:
            try:
                allowed = bool(approver(name, raw_args))
            except Exception as exc:  # noqa: BLE001 - 审批服务异常按未批准处理
                allowed = False
                finish(ok=False, error=f"approval_error: {type(exc).__name__}: {exc}")
                return f"工具「{name}」审批服务异常，已拒绝执行：{exc}"
            if not allowed:
                finish(ok=False, error=f"pending_approval: {name}")
                return f"工具「{name}」需要人工审批，已发起审批请求；请在聊天卡片中批准后重试。"

        try:
            result = fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 审计后原样抛出，保持工具语义
            finish(ok=False, error=f"{type(exc).__name__}: {exc}")
            raise
        finish(ok=True)
        return result

    wrapper.__name__ = name
    wrapper.__doc__ = getattr(fn, "__doc__", "") or ""
    return wrapper


def _collect_answer(raw: Any) -> str:
    """把 PraisonAI 的 str / Generator / Outcome 统一收敛为纯文本。"""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, (list, tuple, dict)):
        return str(raw)
    if hasattr(raw, "__iter__") and not isinstance(raw, (bytes, bytearray)):
        try:
            return "".join(str(chunk) for chunk in raw)
        except TypeError:
            pass
    return str(getattr(raw, "raw", None) or getattr(raw, "content", None) or raw)


def run(question: str, agent: PraisonAgent) -> RunResult:
    """同步执行：一问一 trace（对齐 agent_factory.run 的返回类型）。"""
    trace: RunTrace = begin(question)
    try:
        raw = agent.run(question) if hasattr(agent, "run") else agent.start(question, stream=False)
        trace.answer = _collect_answer(raw)
    except Exception as exc:  # noqa: BLE001
        trace.error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        captured = [dict(call) for call in (_pending_tool_calls.get() or [])]
        if captured:
            trace.tool_calls.extend(captured)
        end(trace)
    return RunResult(answer=trace.answer, trace=trace)


async def async_run(question: str, agent: PraisonAgent, *, timeout: float | None = None) -> RunResult:
    """异步执行：线程池包装同步 agent.run()，适配 FastAPI async 链路。

    contextvars（memory_write / workflow_starts 的 capture 缓冲）不会自动传播到
    executor 线程；这里显式 copy_context 并在线程内运行，确保工具执行时写入的
    意图能被调用方 drain 到——这是替换框架后保住闭环的关键。
    """
    loop = asyncio.get_running_loop()
    actual_timeout = timeout or getattr(llm_service, "timeout", 600)
    ctx: contextvars.Context = contextvars.copy_context()
    return await asyncio.wait_for(
        loop.run_in_executor(None, ctx.run, run, question, agent),
        timeout=actual_timeout,
    )


def _team_answer(raw: Any) -> str:
    if isinstance(raw, dict):
        for key in ("output", "response", "answer", "result"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return _collect_answer(raw)


def run_chat_team_sync(question: str, agent: PraisonAgent, task: Task) -> RunResult:
    """同步执行单 Agent + Task 团队运行，保留 per-run trace 与工具审计。"""
    trace: RunTrace = begin(question)
    try:
        team = AgentTeam(agents=[agent], tasks=[task], process="sequential", memory=False, context=False)
        trace.answer = _team_answer(team.start(content=question))
    except Exception as exc:  # noqa: BLE001
        trace.error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        captured = [dict(call) for call in (_pending_tool_calls.get() or [])]
        if captured:
            trace.tool_calls.extend(captured)
        end(trace)
    return RunResult(answer=trace.answer, trace=trace)


async def run_chat_team_async(
    question: str, agent: PraisonAgent, task: Task, *, timeout: float | None = None
) -> RunResult:
    """线程池包装 AgentTeam；显式 copy_context 保证 hooks / capture 不丢。"""
    loop = asyncio.get_running_loop()
    actual_timeout = timeout or getattr(llm_service, "timeout", 600)
    ctx: contextvars.Context = contextvars.copy_context()
    return await asyncio.wait_for(
        loop.run_in_executor(None, ctx.run, run_chat_team_sync, question, agent, task),
        timeout=actual_timeout,
    )


def build_team(
    agents: list[PraisonAgent],
    tasks: list[Task],
    *,
    process: str = "hierarchical",
    manager_llm: str | None = None,
) -> AgentTeam:
    """构造多智能体团队（AgentTeam），用于圆桌/多角色协作场景。"""
    from settings import praison_chat_model
    return AgentTeam(
        agents=agents,
        tasks=tasks,
        process=process,
        manager_llm=manager_llm or praison_chat_model,
    )


def build_task(description: str, expected_output: str, agent: PraisonAgent, *, name: str | None = None) -> Task:
    """便捷构造一个 Task，使用新版 action 字段，兼容原有调用方。"""
    return Task(action=description, expected_output=expected_output, agent=agent, name=name)


def build_chat_task(agent: PraisonAgent, question: str) -> Task:
    """主聊天 Task：识别意图、必要派发、产出面向用户的回答。"""
    return build_task(
        question,
        "简洁、可执行的回答；若已派发任务，明确说明已启动工作流及后续卡片入口。",
        agent,
        name="mission_chat",
    )


class AgentFactory:
    """面向对象门面：生产链路以单例 factory 方式使用，统一驱动本模块的工厂函数。"""

    def build_agent(self, name: str, instructions: str, tools: list | None = None,
                    *, skills: list[str] | None = None,
                    guard: Callable[[str, dict], bool] | None = None,
                    approver: Callable[[str, dict], bool] | None = None,
                    **kwargs) -> PraisonAgent:
        return build_agent(name, instructions, tools=tools, skills=skills,
                           guard=guard, approver=approver, **kwargs)

    def build_mission_agent(self, instructions: str = "", **kwargs) -> PraisonAgent:
        return build_mission_agent(instructions, **kwargs)

    def build_role_agent(self, role_id: str, **kwargs) -> PraisonAgent:
        return build_role_agent(role_id, **kwargs)

    def run(self, question: str, agent: PraisonAgent) -> RunResult:
        return run(question, agent)

    async def async_run(self, question: str, agent: PraisonAgent,
                        *, timeout: float | None = None) -> RunResult:
        return await async_run(question, agent, timeout=timeout)

    def build_team(self, agents: list[PraisonAgent], tasks: list[Task], **kwargs) -> AgentTeam:
        return build_team(agents, tasks, **kwargs)

    def build_task(self, description: str, expected_output: str, agent: PraisonAgent,
                   *, name: str | None = None) -> Task:
        return build_task(description, expected_output, agent, name=name)

    def build_chat_task(self, agent: PraisonAgent, question: str) -> Task:
        return build_chat_task(agent, question)

    async def run_chat_team_async(self, question: str, agent: PraisonAgent, task: Task,
                                  *, timeout: float | None = None) -> RunResult:
        return await run_chat_team_async(question, agent, task, timeout=timeout)


factory = AgentFactory()
