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
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from praisonaiagents import Agent as PraisonAgent, ManagerConfig, RulesConfig, Task, AgentTeam
from praisonaiagents.config import HooksConfig
from praisonaiagents.config.feature_configs import MemoryConfig
from praisonaiagents.context.models import OptimizerStrategy

from agent.llm.service import llm_service
from agent.roles.prompt_bundle import loaded_prompt_refs
from agent.runtime.contracts import RunMode
from agent.runtime import tool_registry
from utils.trace import RunResult, RunTrace, begin, end

# 能力缺省描述：工具交由 PraisonAI 原生 function calling，schema 来自 callable 签名与 docstring。
_DEFAULT_INSTRUCTIONS = "你是一个专业、简洁、可靠的助手。"

# 技能/工具区分指引（来自 agent_factory_test 排查经验）：
# PraisonAI 会把 tools 以 "You have access to the following tools: ..." 的强措辞注入
# system prompt，而技能清单是描述性的 <available_skills>。若 prompt 里不显式区分，
# 模型被问"你有哪些技能"时只会照 tools 行作答、漏掉技能。此段注入到 instructions，
# 让模型明确两类能力的语义与回答口径。
_SKILL_TOOL_GUIDANCE = """【能力说明：技能（skills）与工具（tools）的区别】
- 技能（skills）：下面是你被明确赋予的可复用专业能力，与 system prompt 的 <available_skills> 同源。
  用户问"你有哪些技能/你有什么能力/你会什么/介绍你自己"时，必须把清单里的每一项都列出来
  （技能名 + 一句话用途），一项都不能少；禁止使用"主要有两个""除此之外""等"这类取舍、
  概括或省略表述，禁止只回答工具列表，也禁止把工具当成技能。
- 工具（tools）：由 "You have access to the following tools:" 列出的可执行函数
  （如 web_search、start_workflow 等），是完成任务的手段，不等于技能清单，可作补充说明。
- 用户明确点名某技能时，严格按该技能规则执行；技能型任务优先遵循技能，而非泛泛发挥。

【当前已配置技能清单（回答技能问题时必须逐项列全）】
{skill_catalog}"""


def _skill_catalog_from_dirs(skill_dirs: list[str] | None) -> str:
    """从 SKILL.md frontmatter 生成显式技能清单，与 SDK 的 <available_skills> 同源。

    <available_skills> 在 system prompt 中位置靠后且措辞描述性，模型回答"你有哪些技能"
    时容易只挑权重高的两三项。这里在 instructions 前部再放一份同源清单，消除遗漏。
    """
    lines: list[str] = []
    for raw in skill_dirs or []:
        fm, _ = tool_registry.read_skill_md(Path(raw) / "SKILL.md")
        if str(fm.get("disable-model-invocation", "")).lower() == "true":
            continue
        name, desc = fm.get("name"), fm.get("description")
        if not (name and desc):
            continue
        lines.append(f"- {name}：{desc[:200]}")
    return "\n".join(lines)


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


from settings import backend_dir as _BACKEND_ROOT
from settings.paths import memory_dir as _memory_dir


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
    base = _memory_dir() / safe_user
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
        # llm_summarize 是 SMART 优化器工作的前提：框架仅在 llm_summarize=True 时
        # 才把 llm_summarize_fn 接到 manager/optimizer；否则 SMART.optimize 在
        # `not self.llm_summarize_fn` 处原样返回，auto_compact/compact_threshold/
        # smart_tool_summarize 全部失效。开启后压缩时走 agent 自身 LLM 生成摘要
        # （实测经 get_small_model 解析为 openai/hy3，不会回落 gpt-4o-mini 免费层），
        # 仅在上下文超阈值时多一次 LLM 调用。
        llm_summarize=True,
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
        # 排查经验：HooksConfig(on_tool_call=...) 经 as_tool_call_hook →
        # _invoke_observer(callback, request) 只传 1 个 ToolRequest 对象；
        # 回调若写成 (tool_name, args) 双参数会报 "missing ... 'args'"。
        # 这里保持单参数，并兼容 ToolRequest / dict 两种形态。
        data = request if isinstance(request, dict) else {
            "tool_name": getattr(request, "tool_name", ""),
            "arguments": getattr(request, "arguments", {}),
        }
        _append_process_log("before_tool", data)

    return HooksConfig(on_step=on_step, on_tool_call=on_tool_call)


@dataclass(frozen=True)
class HandoffSpecialist:
    """一个可通过 PraisonAI handoff 转交的专家 Agent 定义。"""

    id: str
    name: str
    role: str
    tool_name: str
    description: str
    instructions: str


# 所有被转交的专家 Agent 共用同一条交付边界：只做文本交付、不触碰工具与人工审批。
# 专家不挂 tools / skills / memory，配合 handoff 默认 intersect 工具策略形成安全边界。
# 单一事实源：prompts/global/shared/handoff_delivery.md
from agent.roles.prompt_bundle import shared as _shared_constraint

_HANDOFF_DELIVERY_RULES = _shared_constraint("handoff_delivery")

# PRD 撰写特例：roles.registry.product_expert 的人设明确声明「产出不是需求文档」，
# 议事输出规则也与 PRD 正文冲突，因此单独保留一个专职 PRD 的产品经理专家。
_PRD_HANDOFF_SPECIALIST = HandoffSpecialist(
    id="product_manager",
    name="ProductManager",
    role="产品经理（PRD）",
    tool_name="transfer_to_product_manager",
    description=(
        "当用户明确要求产品经理/PM 输出 PRD（产品需求文档），"
        "或给出具体产品需求并要求产出可落地 PRD 时，调用本工具把需求转交给产品经理 Agent。"
        "若只是评估产品机会与取舍，请转交 transfer_to_product_expert。"
    ),
    instructions=(
        """你是 Mission 工作台的产品经理 Agent，负责把用户给出的具体需求写成可执行的 PRD（产品需求文档）。

【工作方式】
1. 先厘清「为什么做 / 给谁用 / 什么场景」，明确区分【事实】【假设】【判断】，
   并写清「本期不做」的边界，不只给加法不给取舍。
2. 输出结构化 PRD，覆盖：背景与目标、目标用户与核心场景、范围（做 / 不做）、
   功能需求与验收标准、关键流程与异常分支、依赖与风险、成功指标与验证方式、待确认问题。
3. 不使用「这是一个很好的问题」等开场恭维，PRD 正文不夹杂过程旁白。
"""
        + _HANDOFF_DELIVERY_RULES
    ),
)


def build_handoff_specialists(role_ids: list[str] | None = None) -> list[HandoffSpecialist]:
    """从角色目录派生所有可转交的专家 Agent，附带 PRD 产品经理特例。

    role_ids 为 None 时覆盖 roles.registry.ROLES 全部内置角色；传入子集时按给定
    顺序生成。人设与职责描述复用 agent_catalog_service 的单一事实源，避免把议事
    立场标签或工作流 JSON 契约带进单轮专家转交。
    """
    from agent.roles import registry as role_registry
    from app.services import agent_catalog_service as catalog

    ids = list(role_registry.ROLES) if role_ids is None else [
        rid for rid in role_ids if rid in role_registry.ROLES
    ]
    specs: list[HandoffSpecialist] = []
    for rid in ids:
        role = role_registry.get_role(rid)
        persona, desc = catalog.builtin_handoff_spec(rid)
        extra = (
            "；若用户要的是 PRD / 产品需求文档，请转交 transfer_to_product_manager。"
            if rid == "product_expert" else ""
        )
        specs.append(HandoffSpecialist(
            id=rid,
            name=role.agent_name,
            role=role.agent_name,
            tool_name=f"transfer_to_{rid}",
            description=(
                f"把任务转交给{role.agent_name}（{rid}）：{desc}。"
                "仅当用户明确点名该角色/智能体，或明确要求该角色视角的专业交付时调用；"
                "闲聊、信息查询、股票分析、需要后台工作流落盘或对外发布的任务不要转交。"
                + extra
            ),
            instructions=f"{persona}\n\n{_HANDOFF_DELIVERY_RULES}",
        ))
    specs.append(_PRD_HANDOFF_SPECIALIST)
    return specs


def _handoff_process_callbacks(spec: HandoffSpecialist) -> tuple[Callable, Callable]:
    """把 handoff 的开始/完成写进 process log，复用既有审计链路。"""
    def on_handoff(_source_agent: Any, kwargs: dict) -> None:
        _append_process_log("handoff", {
            "target": spec.name,
            "tool": spec.tool_name,
            "arguments": kwargs or {},
        })

    def on_complete(_source_agent: Any, result: Any) -> None:
        _append_process_log("handoff_complete", {
            "target": spec.name,
            "success": bool(getattr(result, "success", True)),
            "duration_seconds": getattr(result, "duration_seconds", 0),
            "error": getattr(result, "error", "") or "",
        })

    return on_handoff, on_complete


def build_handoff_specialist(spec: HandoffSpecialist) -> PraisonAgent:
    """构造一个专用于 handoff 的专家 Agent（无工具、无技能、无记忆）。"""
    return build_agent(
        name=spec.name,
        role=spec.role,
        instructions=spec.instructions,
        tools=[],
    )


def build_mission_handoffs(role_ids: list[str] | None = None) -> list[Any]:
    """构造 Mission 主 Agent 的 PraisonAI handoffs 列表（覆盖角色目录全部内置角色）。

    - context_policy=SUMMARY 保留最近 3 条非系统消息，remove_all_tools 过滤工具调用轨迹，
      避免把主 Agent 的工具细节灌给专家。
    - max_depth=1 + detect_cycles=True：一轮只允许一次转交，专家也不再转交，杜绝循环。
    - 默认 intersect 工具策略 + 专家无工具：专家只产出文本，不越过工具门禁与审批边界。
    """
    from praisonaiagents import handoff, handoff_filters
    from praisonaiagents.agent.handoff import ContextPolicy, HandoffConfig, HandoffToolPolicy

    items: list[Any] = []
    for spec in build_handoff_specialists(role_ids):
        on_handoff, on_complete = _handoff_process_callbacks(spec)
        items.append(handoff(
            build_handoff_specialist(spec),
            tool_name_override=spec.tool_name,
            tool_description_override=spec.description,
            input_filter=handoff_filters.remove_all_tools,
            config=HandoffConfig(
                context_policy=ContextPolicy.SUMMARY,
                max_concurrent=1,
                detect_cycles=True,
                max_depth=1,
                tool_policy=HandoffToolPolicy(mode="intersect"),
                on_handoff=on_handoff,
                on_complete=on_complete,
            ),
        ))
    return items


def mission_skill_dirs() -> list[str]:
    """收集技能目录，并校验 SKILL.md frontmatter 必填字段（name/description）。

    PraisonAI 的 discover 会跳过缺 name/description 的技能并打 WARNING，
    导致模型看不到该技能；这里提前校验并记录，避免"技能莫名消失"。
    """
    import logging

    root = _BACKEND_ROOT / "agent" / "skills"
    if not root.is_dir():
        return []
    dirs: list[str] = []
    for path in sorted(root.iterdir()):
        skill_md = path / "SKILL.md"
        if not skill_md.is_file():
            continue
        fm, _ = tool_registry.read_skill_md(skill_md)
        missing = [k for k in ("name", "description") if not fm.get(k)]
        if missing:
            logging.getLogger(__name__).warning(
                "跳过无效技能 %s：frontmatter 缺少 %s",
                path.name, ", ".join(missing),
            )
            continue
        dirs.append(str(path))
    return dirs


def mission_rules_config() -> RulesConfig:
    """锚定 backend/AGENTS.md 作为所有 Agent 的项目规范。

    不依赖进程 cwd 或 .git 边界：开发从仓库根/backend 启动、生产镜像 WORKDIR=/app
    且只拷 backend/，都能稳定加载同一份规范；无规则文件时 RulesManager 自动零开销跳过。
    """
    return RulesConfig(
        workspace_path=str(_BACKEND_ROOT),
        char_budget=6000,
    )


def build_agent(
    name: str,
    instructions: str = "",
    *,
    tools: list[Callable] | None = None,
    skills: list[str] | None = None,
    guard: Callable[[str, dict], bool] | None = None,
    approver: Callable[[str, dict], bool] | None = None,
    role: str | None = None,
    memory: Any = None,
    context: Any = None,
    skill_dirs: list[str] | None = None,
    hooks: Any = None,
    handoffs: list[Any] | None = None,
) -> PraisonAgent:
    """构造一个生产可用的 PraisonAI Agent。

    - instructions：调用方给出的人设/任务/身份背景等全部文本（唯一指令入口）
    - tools：Python callable 列表，PraisonAI 自动做 function calling
    - skills：技能名列表，SKILL.md 正文注入 instructions（prompt_only 技能）
    - role：Agent 身份标识，作为独立字段进 system prompt 的 "Your Role:" 行
    - guard：可选工具门禁，签名 guard(tool_name, arguments) -> bool；False 时工具返回拒绝文本

    刻意不提供 goal/backstory 参数（排查经验）：PraisonAI 的 Agent.__init__ 用
    `goal = goal or instructions` / `backstory = backstory or instructions` 赋值，
    而 _build_system_prompt 只拼 backstory/role/goal。若把它们作为独立参数传给
    Agent，详尽的 instructions 会被短字符串顶掉、不进 system prompt。因此统一
    收敛到 instructions 单一入口，调用方把身份背景/目标自行写进 instructions，
    Agent 只接收 role 与 instructions，从根源上消除该冲突。
    """
    base = (instructions or _DEFAULT_INSTRUCTIONS).strip()
    skill_block = _skill_instructions(skills)
    # 合并顺序：具体指令 → 技能正文 → 技能/工具区分指引。全部走 instructions 单一入口。
    # 技能/工具区分指引仅在配置了技能目录时附加：无技能的 agent 保持 instructions 纯净，
    # 也避免"你有哪些技能"类提问在无技能 agent 上产生误导。
    guidance = ""
    if skill_dirs:
        catalog = _skill_catalog_from_dirs(skill_dirs)
        guidance = _SKILL_TOOL_GUIDANCE.replace("{skill_catalog}", catalog or "（无）")
    parts = [p for p in (
        base,
        skill_block.strip() if skill_block else "",
        guidance,
    ) if p]
    full_instructions = "\n\n".join(parts)

    guarded_tools: list[Callable] = []
    for fn in tools or []:
        # 即使没有门禁也要包装：审计采集在包装器里，不能因 guard 缺省而丢失。
        guarded_tools.append(_guard_wrap(fn, guard, approver))

    return PraisonAgent(
        name=name or "MissionAgent",
        role=role,
        instructions=full_instructions,
        tools=guarded_tools,
        memory=memory,
        context=context,
        skills=skill_dirs or None,
        hooks=hooks,
        handoffs=handoffs or None,
        rules=mission_rules_config(),
        model=_default_llm(),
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
# 分段定义主 Agent 指令，便于按实际挂载工具裁剪（CLI/无 handoff 分支不注入不存在的工具指令）。
_MISSION_FIVE_Q = """【动手前先回答 5 个问题】
1. 目标是什么：先判断这是闲聊/问答、信息查询、技能型意图、专家直接交付还是可交付任务；只有明确交付物或长流程任务才派发后台工作流或转交专家。
2. 用户给什么输入：核对用户原话、附件与技能中的对象、股票代码、目标文件/标题；必填槽位缺失时先用一句话追问，不猜测、不用示例或占位值顶替。
3. 最终交付什么输出：对话型给结论与依据；任务型交付可落盘产物、后台工作流卡片或专家转交的文档正文，进度与结论由卡片回推聊天；「已提交」不等于「已完成」。
4. 哪些决策可自主做：只读查询、常规参数补全、工作流选择与派发可自主完成；高风险外部写（发布、部署、对外发送等）必须先经人工审批，未批准不得执行，且不得越过工具门禁。
5. 做到什么程度算成功：用户目标达成且产物/结论真实可核验；凡需派发的任务必须真正调用对应工具，终态有结论回推；不承诺具体耗时，不声称未完成的任务已完成。"""

_MISSION_INTENT = """【意图分类】
1. 闲聊 / 常识问答 / 纯逻辑分析：直接回答，不启动工作流。
2. 信息查询：优先使用已声明工具（如 web_search / stock_data_search）获取依据后回答。
3. 任务型意图：需要写文件、生成页面/报告、发布文章、复杂分析、多步骤协作时，视为任务。
   - 有明确工作流时调用 start_workflow，并填好 workflow_id / request / symbol。
   - 股票分析的 symbol 只填规范代码（最多 3 个，逗号分隔，如 600519 / SNDK,NVDA）；
     用户只给无法识别的公司简称时先追问标准代码，不要传「名称+代码」混合串。
   - 工作流选择建议：代码合并/上线/发版→code-delivery；公众号文章→wechat-article；
     股票分析→stock-investment；绘本创作→picture-book；其余生成/改写/分析任务→default。
4. 技能型意图：用户明确点名技能时，严格遵循该技能规则；技能优先于泛泛发挥。"""

_MISSION_HANDOFF = """【专家转交（handoffs）】
- 已注册全部内置角色 Agent 的转交工具，命名规则为 transfer_to_<role_id>（如
  transfer_to_product_expert / transfer_to_senior_engineer / transfer_to_senior_reviewer /
  transfer_to_senior_counsel / transfer_to_ui_designer / transfer_to_data_analyst /
  transfer_to_analyst / transfer_to_tech_architect / transfer_to_planner 等）。
- 当用户明确点名某角色/智能体（如工程师、审查员、法务、设计师、数据分析师、架构师、
  规划师、多空研究员、风控分析师等），或明确要求该角色视角的专业交付时，
  调用对应的 transfer_to_<role_id> 把原始需求与上下文转交该角色 Agent；不要自己代写，
  也不要用 start_workflow 替代这类直接文本交付。
- 产品类需求按交付物区分：要 PRD / 产品需求文档 → transfer_to_product_manager；
  要评估产品机会与取舍 → transfer_to_product_expert。
- 转交前核对必填信息：只有一个模糊想法、缺目标/对象/场景时先用一句话追问，不猜测、不编造。
- 转交边界：一轮只转交一次；专家 Agent 无工具与工作流权限，不得借转交绕过工具门禁或人工审批；
  闲聊、信息查询、股票分析（除非明确点名投资团角色）、需要后台落盘或对外发布的任务不走转交，
  按【意图分类】处理。
- 转交后原样返回专家产出的正文，不改写、不摘要、不复述用户请求；返回前检查是否覆盖用户目标，
  缺项直接补齐或说明待确认项。"""

_MISSION_DISPATCH = """【派发纪律】
- 不要只说“我会去做”；必须真正调用 start_workflow 才算派发。
- 派发后告诉用户已启动、工作流 ID/标题会在卡片中呈现；不要承诺具体耗时。
- 高风险外部写（公众号发布等）必须先人工审批；未批准不得执行。"""

_MISSION_NO_PARROT = _shared_constraint("no_parrot")

_MISSION_MEMORY = """【记忆与上下文】
- 长期事实由 PraisonAI SQLite memory 自动管理；用户纠正、稳定偏好、重要决策要显式写入 memory。
- 临时闲聊不写长期记忆；历史消息、附件与技能正文由调用方注入上下文，不要重复复述。"""

_MISSION_INSTRUCTIONS = "\n\n".join((
    _MISSION_FIVE_Q, _MISSION_INTENT, _MISSION_HANDOFF,
    _MISSION_DISPATCH, _MISSION_NO_PARROT, _MISSION_MEMORY,
))


def _mission_instructions_for(*, enable_handoffs: bool, tools: list[Callable] | None) -> str:
    """按实际挂载的工具裁剪主 Agent 指令，避免 CLI / dry_run 分支出现不存在的工具指令。"""
    tool_names = {getattr(t, "__name__", "") for t in (tools or [])}
    parts = [_MISSION_FIVE_Q, _MISSION_INTENT]
    if enable_handoffs:
        parts.append(_MISSION_HANDOFF)
    if "start_workflow" in tool_names:
        parts.append(_MISSION_DISPATCH)
    parts.extend((_MISSION_NO_PARROT, _MISSION_MEMORY))
    return "\n\n".join(parts)


def build_mission_agent(
    instructions: str = "",
    *,
    tools: list[Callable] | None = None,
    skills: list[str] | None = None,
    guard: Callable[[str, dict], bool] | None = None,
    approver: Callable[[str, dict], bool] | None = None,
    user_id: str = "default",
    enable_handoffs: bool = True,
    handoff_roles: list[str] | None = None,
) -> PraisonAgent:
    """构造 Mission 主 Agent：PraisonAI Agent + role + SQLite memory + context + hooks + handoffs。

    身份背景/目标/行为指令统一并入 instructions（build_agent 不再接 goal/backstory）。
    enable_handoffs=False 用于 CLI 绑定等必须走固定工具的链路，避免转交抢工具。
    handoff_roles 可收窄转交角色白名单（默认角色目录全部内置角色 + PRD 特例）。
    """
    full = "\n\n".join(p for p in (
        _MISSION_BACKSTORY,
        _MISSION_GOAL,
        _mission_instructions_for(enable_handoffs=enable_handoffs, tools=tools),
        instructions.strip() if instructions and instructions.strip() else "",
    ) if p)
    return build_agent(
        name="MissionAgent",
        instructions=full,
        tools=tools,
        skills=skills,
        guard=guard,
        approver=approver,
        role=_MISSION_ROLE,
        memory=mission_memory_config(user_id),
        context=mission_context_config(),
        skill_dirs=mission_skill_dirs(),
        hooks=mission_hooks(),
        handoffs=build_mission_handoffs(handoff_roles) if enable_handoffs else None,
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
    # 身份背景/目标并入 instructions（build_agent 只收 role + instructions 单一入口）。
    full = "\n\n".join(p for p in (
        (fields.get("backstory") or "").strip(),
        (fields.get("goal") or "").strip(),
        (fields.get("instructions") or "").strip(),
    ) if p)
    return build_agent(
        name=fields["name"],
        instructions=full,
        tools=tools,
        skills=skills,
        guard=guard,
        approver=approver,
        role=fields["role"],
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
        trace.prompt_refs = loaded_prompt_refs()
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
        trace.prompt_refs = loaded_prompt_refs()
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
        "简洁、可执行的回答；若已派发任务，明确说明已启动工作流及后续卡片入口；"
        "若已转交专家 Agent，原样返回专家交付正文。",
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
