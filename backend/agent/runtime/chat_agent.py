"""Mission 生产运行时（P1）。

与 `agent_factory.main_agent` 分离：这里只依赖 contracts / llm.service / grill_me 工具，
不 import 联网与发布工具。LLM 调用默认 live 真实出域，统一经 LLMService；dry_run 仅测试用。
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime

from agent.llm.service import llm_service
from agent.runtime.contracts import RunMode


def resolve_chat_tool_manifest(name: str):
    """工具 callable 函数名 / 别名 → manifest 登记名。

    LLM 按 callable 的 python 函数名发起调用（如 web_search 工具的函数名
    是 search_web），门禁若只认登记名会把合法调用 fail-closed 拒掉。
    """
    from agent.runtime import tool_registry

    manifest = tool_registry.resolve_approvable(str(name or ""))
    if manifest is not None:
        return manifest
    aliases = {
        "memory_write": ("remember", "write_memory", "memory_write_tool"),
        "start_workflow": ("launch_workflow", "run_workflow"),
        "timer_create": ("create_automation", "create_timer"),
        "web_search": ("search_web", "tavily_search", "web_search_tool"),
        "stock_data_search": ("search_stock_data", "get_stock_data"),
    }
    for canonical, names in aliases.items():
        if str(name or "") in names:
            return tool_registry.get_manifest(canonical, "tool")
    return None

from app.schemas.chat import TopicBrief
from tools.grill_me import load_grill_me_skill

_BRIEF_RE = re.compile(
    r"<<TOPIC_BRIEF>>(.*?)<<\/TOPIC_BRIEF>>", re.DOTALL
)


def _memory_block(global_memory: str) -> str:
    """跨议题全局记忆文本块；空记忆返回空串，保证旧 prompt 逐字不变。"""
    text = (global_memory or "").strip()
    if not text:
        return ""
    return "\n【全局记忆（跨议题，长期偏好/术语/历史决策）】\n" + text


def _stable_memory_user_id(approval_context: dict | None, session_id: str = "") -> str:
    """记忆按 user 粒度的稳定标识。

    - 登录用户：actor_ref 是稳定 Logto sub，直接用；
    - 未登录用户：actor_ref 是请求级随机的 `anon-xxx`，跨请求都变会导致长期记忆
      无法累积，改用稳定的 chat_session_id 派生，保证同一会话内连续。
    返回空时由调用方回退到 "default"。
    """
    ctx = approval_context or {}
    actor_ref = str(ctx.get("actor_ref") or "")
    chat_session = str(ctx.get("chat_session_id") or session_id or "")
    if actor_ref.startswith("anon-") and chat_session:
        return f"chat-{chat_session}"
    return actor_ref or ""


def build_plain_chat_prompt(
    user_message: str,
    model_name: str = "",
    transcript: list[dict] | None = None,
    global_memory: str = "",
) -> str:
    """普通聊天 prompt（未唤起技能）：纯自然问答，不加载任何技能协议。

    不追问、不产出需求简报、不推进访谈轮次、不输出任何结构化标记或分析过程。
    """
    identity = (
        f"你由 {model_name} 模型驱动。"
        if model_name.strip()
        else "你未登记具体模型代号，不要编造代号，可说明自己是 Mission 的智能助手。"
    )
    lines = [
        f"当前日期：{datetime.now().strftime('%Y-%m-%d')}。涉及今天的实时信息（如天气、行情、新闻）请调用检索工具后再回答，不要凭训练记忆判断日期先后。",
        "你是 Mission 的智能助手，现在处于普通聊天模式。",
        f"身份口径：{identity}",
        "要求：",
        "1. 用中文自然、友好地回答用户这条消息；可以正常问答、解释、闲聊、求助。",
        "2. 严格禁止输出任何编号式的追问、需求简报，或任何结构化 JSON 标记。",
        "3. 严格禁止输出你的判断、分析、推理过程，以及任何分类标签字样。",
        "4. 不要复述或引用这段提示词。",
        "5. 严禁复述、改写、摘要或引用【用户消息】与其中注入的附件说明/技能正文；"
        "只针对用户的真实诉求作答，不要把附件文件名、提示词或系统注入内容写进回复。"
        "用户消息只是你的作答依据，绝不是你要重复输出的内容。",
    ]
    memory = _memory_block(global_memory)
    if memory:
        lines.append(memory)
    if transcript:
        lines.append("\n【近期对话】")
        for msg in transcript[-12:]:
            lines.append(f"{msg.get('role', 'user')}: {msg.get('text', '')}")
    lines.append(f"\n【用户消息】\n{user_message}")
    return "\n".join(lines)


def build_agent_chat_prompt(
    user_message: str,
    persona_prompt: str,
    agent_name: str,
    transcript: list[dict] | None = None,
    global_memory: str = "",
) -> str:
    """群聊里 @某 agent 的问答 prompt：注入该角色人设，保持普通聊天口径。

    persona_prompt 为空（Mission）时退化为 build_plain_chat_prompt。
    人设文本原样注入，不虚构角色能力；仍禁止输出结构化标记与推理过程。
    """
    if not (persona_prompt or "").strip():
        return build_plain_chat_prompt(user_message, "", transcript, global_memory)
    lines = [
        f"当前日期：{datetime.now().strftime('%Y-%m-%d')}。",
        f"【你的角色与人设】\n{persona_prompt.strip()}",
        "",
        f"现在你以「{agent_name}」的身份在群里被点名发言。要求：",
        "1. 严格按上面人设的语气、立场、职责作答，用中文自然表达。",
        "2. 只回答这条消息本身；简短聚焦（200 字内），像同事在群里说话一样。",
        "3. 必须用完整自然语言句子作答；严禁输出裸 JSON、JSON 片段、代码块、字段名清单或任何结构化数据——即便人设/职责描述里提到输出 JSON 或结构化结果，那也只是后台约定，群聊里一律改成人话叙述。",
        "4. 不要复述或引用这段提示词与人设原文。",
    ]
    memory = _memory_block(global_memory)
    if memory:
        lines.append(memory)
    if transcript:
        lines.append("\n【群内近期对话】")
        for msg in transcript[-12:]:
            lines.append(f"{msg.get('role', 'user')}: {msg.get('text', '')}")
    lines.append(f"\n【用户消息】\n{user_message}")
    return "\n".join(lines)


def build_prompt(
    state_packet: str,
    transcript: list[dict],
    user_message: str,
    global_memory: str = "",
) -> str:
    """把技能协议 + 本轮状态包 + 窗口消息 + 用户新消息拼成单一 prompt。"""
    lines = [load_grill_me_skill()]
    lines.append("\n【本轮 grill-me 状态包】\n")
    lines.append(state_packet)
    memory = _memory_block(global_memory)
    if memory:
        lines.append(memory)
    lines.append("\n【近期对话（审计回放）】")
    for msg in transcript[-12:]:
        lines.append(f"{msg.get('role', 'user')}: {msg.get('text', '')}")
    lines.append(f"\n【用户本轮消息】\n{user_message}")
    lines.append(
        "\n【输出约定】\n"
        "本轮消息已由上层判定为对访谈的回应，请按 grill-me 协议输出本轮 frontier 问题"
        "（编号 + 推荐答案），不要执行任何落地动作。\n"
        "只输出问题本身，不要输出任何意图判断、分类标签或分析过程。\n"
        "当你判断信息已足够、可以请用户确认需求时，最后单独一行输出：\n"
        "<<TOPIC_BRIEF>>{\"topic\":\"...\",\"goals\":[],\"constraints\":[],"
        "\"budget\":\"...\",\"deadline\":\"...\",\"forbid\":\"...\","
        "\"roles\":[],\"open_questions\":[],\"readiness\":true}<</TOPIC_BRIEF>>\n"
        "仅当访谈真正聊透、满足以下全部条件时才允许输出该标记，否则本轮只输出问题：\n"
        "- frontier 已为空，open_questions 必须为空数组；\n"
        "- goals 至少有一条非空目标（不得为空数组）；\n"
        "- topic / budget / deadline 等关键项已明确。\n"
        "任何情况下都不得在仍有待追问问题时输出该标记，也不得用空 goals 冒充已聊透。\n"
        "如果用户本轮明确表示要退出/结束访谈（如「退出」「不聊了」「算了」「exit」），"
        "不要再追问，直接简短回应并在最后单独一行输出 <<GRILL_EXIT>> 标记，用于结束访谈模式。"
    )
    return "\n".join(lines)


def build_grill_chat_prompt(
    user_message: str,
    transcript: list[dict] | None = None,
    global_memory: str = "",
) -> str:
    """用户在聊天里显式选中 grill-me 时的专用 prompt。

    普通聊天 prompt（build_plain_chat_prompt）明确禁止编号式追问与结构化输出，
    与 grill-me 访谈协议（逐轮编号追问 + 推荐答案）直接冲突——只把协议全文追加到
    普通聊天 prompt 后会被那套禁令压制，技能静默失效。这里换成访谈模式口径，
    让协议成为主指令；不依赖 state_packet（首轮没有状态包），用近期对话提供上下文。
    """
    lines = [load_grill_me_skill()]
    memory = _memory_block(global_memory)
    if memory:
        lines.append(memory)
    lines.append("\n【近期对话】")
    for msg in (transcript or [])[-12:]:
        lines.append(f"{msg.get('role', 'user')}: {msg.get('text', '')}")
    lines.append(f"\n【用户本轮消息（访谈议题）】\n{user_message}")
    lines.append(
        "\n【模式与输出约定】\n"
        "你现在处于 grill-me 访谈模式，必须严格遵循上面的访谈协议，进入逐轮追问。\n"
        "按 design tree 的 frontier 一次性问完当前可问的决策：逐题编号，每题给推荐答案，"
        "措辞做到「yes 即采纳推荐答案」；然后等待用户回答，不要提前执行任何落地动作。\n"
        "只输出问题本身（Q1/Q2... + 推荐答案），不要输出意图判断、分类标签或推理过程。\n"
        "不要复述或引用协议原文与这段约定。\n"
        "仅当访谈真正聊透、frontier 为空且关键项（目标/预算/期限等）明确时，"
        "才在最后单独一行输出 <<TOPIC_BRIEF>>{...}<</TOPIC_BRIEF>> 供上层确认需求；"
        "否则本轮只输出问题。\n"
        "如果用户本轮明确表示要退出/结束访谈（如「退出」「不聊了」「算了」「exit」），"
        "不要再追问，直接简短回应并在最后单独一行输出 <<GRILL_EXIT>> 标记，用于结束访谈模式。"
    )
    return "\n".join(lines)


def grill_state_packet(grill: dict | None) -> str:
    """把持久化的 grill 访谈状态转成状态包文本（交给 build_prompt 的 state_packet）。

    grill 结构见 task_state_service.save 的 grill 字段：
    {topic, settled, asked, round_index, last_answers}
    """
    from tools.grill_me import grill_me_round

    g = grill or {}
    settled_lines = list(g.get("settled") or [])
    asked_lines = list(g.get("asked") or [])
    # 已问过的问题并入"已确定/已覆盖"提示，避免模型重复问同一个决策。
    covered = [*settled_lines]
    if asked_lines:
        covered.append("已问过并回答的决策（不要重复问，除非用户改口）：")
        covered.extend(f"  - {q}" for q in asked_lines)
    return grill_me_round(
        topic=str(g.get("topic") or "本次需求"),
        settled="\n".join(covered),
        last_answers=str(g.get("last_answers") or ""),
        round_index=int(g.get("round_index") or 1),
    )


def _strip_fence(text: str) -> str:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def brief_is_ready(brief: TopicBrief | None) -> bool:
    """简报是否达到可确认状态。

    模型可能过早输出 readiness=true 的标记（例如仍有 open_questions、goals 为空），
    这里做硬校验，确保只有真正聊透的简报才对外暴露、才允许进入确认。
    """
    if brief is None or not brief.readiness or not brief.topic.strip():
        return False
    if brief.open_questions:
        return False
    if not brief.goals or not any(str(g).strip() for g in brief.goals):
        return False
    return True


def parse_brief(text: str) -> tuple[str, TopicBrief | None]:
    """从模型回复里拆出人话正文与可选 TopicBrief；非法标记不中断对话。"""
    m = _BRIEF_RE.search(text or "")
    if not m:
        return (text or "").strip(), None
    reply = (text[:m.start()] + text[m.end():]).strip()
    try:
        data = json.loads(_strip_fence(m.group(1)))
        brief = TopicBrief.model_validate(data)
    except (ValueError, TypeError):
        return reply, None
    if not brief_is_ready(brief):
        return reply, None
    return reply, brief


def strip_brief_markers(text: str) -> str:
    """普通聊天模式：移除模型可能误吐的简报标记，只保留人话正文。"""
    cleaned = _BRIEF_RE.sub("", text or "")
    return cleaned.strip()


def _make_mcp_callable(server: str, spec: dict):
    """把一个 MCP 工具包装成带 docstring 的同步 callable（LLM 工具循环用）。"""
    from tools.chat_tools import dispatch_chat_tool

    fn_name = spec["name"]
    remote = spec["tool"]
    description = (spec.get("description") or f"MCP tool {remote}").replace("\n", " ")[:1024]

    def _invoke(**kwargs) -> str:
        return dispatch_chat_tool(fn_name, kwargs)

    _invoke.__name__ = fn_name
    _invoke.__doc__ = f"[MCP:{server}] {description}"
    return _invoke


def _mcp_allowed_specs(
    declared: list[str], server: str, specs: list[dict], *, enforce: bool
) -> list[dict]:
    """MCP 网关逐工具白名单裁剪；禁止「声明 mcp:<server> 即挂载全 server 工具」。

    enforce 模式下只认逐工具声明（mcp:<server>/<tool> 或生成工具名 mcp__<server>__<tool>）；
    过渡期才允许 server 级声明整包挂载。
    """
    declared_set = {str(n) for n in (declared or [])}
    server_wildcard = f"mcp:{server}" in declared_set
    out: list[dict] = []
    for spec in specs or []:
        remote = str(spec.get("tool") or "")
        generated = str(spec.get("name") or "")
        explicit = (
            f"mcp:{server}/{remote}" in declared_set
            or f"mcp:{server}:{remote}" in declared_set
            or (bool(generated) and generated in declared_set)
        )
        if explicit or (server_wildcard and not enforce):
            out.append(spec)
    return out


async def run(
    prompt: str, mode: str = "live", *, allow_brief: bool = True,
    use_tools: bool = False, declared_tools: list[str] | None = None,
    declared_skills: list[str] | None = None,
    adapter_id: str = "", adapter_config: dict | None = None,
    session_id: str = "", approval_context: dict | None = None,
    role_id: str = "", persona: str = "",
) -> tuple[str, TopicBrief | None, dict]:
    """统一出域入口；返回 (正文, TopicBrief|None, token_usage)。

    allow_brief=False 用于普通聊天：不解析、不返回简报，并清理误吐的标记。
    use_tools=True 时挂载联网搜索工具，由模型自主决定何时调用；
    工具调用记录写入 usage["tool_calls"] 供审计追溯。
    adapter_id 非空表示该 agent 绑定到 CLI 后端：CLI 作为 MissionAgent 的受控工具，
    仍走同一套 Task / AgentTeam / Hooks / 审计链路；未绑定时走 SDK 工具循环。
    role_id 非空时该轮由一个真实的角色 PraisonAI Agent（name/role/goal/backstory）
    驱动，否则用 Mission 主 Agent；两条路径共用 Task / AgentTeam / Hooks / 审计。
    """
    if adapter_id:
        # CLI 后端不再绕过主 Agent：它作为 MissionAgent 的一个受控工具被调用，
        # 由同一套 Task / AgentTeam / Hooks / 审计链路统一派发。
        from agent.agent_factory import (
            drain_process_log_capture,
            drain_tool_call_capture,
            factory as agent_factory,
            start_process_log_capture,
            start_tool_call_capture,
        )
        from app.services import agent_adapter_service

        cli_usage: dict = {}
        cli_outputs: list[str] = []

        def cli_dispatch(request: str, session: str = "") -> str:
            """调用绑定的 CLI Agent 处理当前用户请求，返回其原始输出。

            始终传完整 prompt（含人设 + 已配置/当轮选中的 SKILL.md 正文 + 附件），
            而不是模型 function-calling 生成的精简 request——后者会丢失技能规则，
            导致 CLI 侧按自己的 skill 扫描结果作答，与面板配置不一致。
            """
            text, raw_usage, _receipt = agent_adapter_service.invoke_sync(
                adapter_id, prompt, mode=RunMode(mode),
                session_id=session or session_id, config=adapter_config,
            )
            cli_usage.update(raw_usage or {})
            cli_outputs.append(text)
            return text

        cli_dispatch.__name__ = "cli_dispatch"
        cli_dispatch.__doc__ = "调用绑定的 CLI Agent 处理当前用户请求，返回其原始输出。"

        def _cli_guard(_tool_name: str, _arguments: dict) -> bool:
            import settings
            from app.core import policy as policy_mod
            from app.core.principal import principal_scope, require_scopes

            perms = policy_mod.load_permissions()
            p = principal_scope.current()
            if settings.AUTH_ENABLED and settings.mission_policy_startup_check:
                if p is None:
                    return False
                try:
                    require_scopes(p, "tool:call")
                except Exception:  # noqa: BLE001 - 缺 scope 即拒绝
                    return False
            if p is not None:
                spec = policy_mod.resource_spec("cli_dispatch", permissions=perms)
                missing = [s for s in (spec.get("scopes") or []) if not p.has_scope(s)]
                if missing:
                    return False
            return True

        def _cli_approver(_tool_name: str, arguments: dict) -> bool:
            from app.core import policy as policy_mod
            from app.services import approval_service

            if not policy_mod.manifest_enforcement_enabled():
                return True
            ctx = approval_context or {}
            return bool(approval_service.check_tool_approval_sync(
                tool_name="cli_dispatch",
                args={"adapter_id": adapter_id, "request": str(arguments.get("request") or "")},
                risk_level="high",
                actor_ref=str(ctx.get("actor_ref") or ""),
                request_id=str(ctx.get("request_id") or ""),
                group_id=str(ctx.get("group_id") or ""),
                chat_session_id=str(ctx.get("chat_session_id") or ""),
            ).get("approved"))

        tool_token = start_tool_call_capture()
        process_token = start_process_log_capture()
        try:
            question = prompt
            agent = agent_factory.build_mission_agent(
                instructions=(
                    prompt
                    + "\n\n【CLI 派发要求】请使用 cli_dispatch 工具处理当前用户请求，"
                    "并原样返回该工具输出；不要改写、摘要或补充工具未给出的结果。"
                ),
                tools=[cli_dispatch],
                guard=_cli_guard,
                approver=_cli_approver,
                user_id=_stable_memory_user_id(approval_context, session_id) or "default",
                enable_handoffs=False,
            )
            task = agent_factory.build_chat_task(agent, question)
            result = await agent_factory.run_chat_team_async(question, agent, task)
            text = result.answer
        except Exception:
            # 统一链路异常时仍走一次 CLI，保证既有 CLI 绑定不因框架波动而失效。
            cli_dispatch(prompt)
            text = cli_outputs[-1] if cli_outputs else ""
        finally:
            usage = dict(cli_usage)
            tool_calls = drain_tool_call_capture(tool_token)
            if tool_calls:
                usage["tool_calls"] = tool_calls
            process_logs = drain_process_log_capture(process_token)
            if process_logs:
                usage["process_logs"] = process_logs

        if cli_outputs:
            text = cli_outputs[-1]  # 保留 CLI 原始协议与标记，交由上层解析
        if not allow_brief:
            return strip_brief_markers(text), None, usage
        return (*parse_brief(text), usage)

    if use_tools:
        # 生产链路统一由 PraisonAI Agent 驱动（agent_factory）：
        # 工具 callable 直接交给 Agent 原生 function calling；门禁、capture、dry_run
        # 在工厂/工具层保留，避免换框架丢掉已跑通的闭环。
        from agent.agent_factory import (
            drain_process_log_capture,
            drain_tool_call_capture,
            factory as agent_factory,
            start_process_log_capture,
            start_tool_call_capture,
        )
        from agent.runtime import tool_registry
        from tools.memory_tool import MEMORY_WRITE_TOOL, drain_capture, start_capture
        from tools.stock_data_tool import STOCK_DATA_TOOL
        from tools.timer_tool import (
            TIMER_TOOL,
            drain_capture as drain_timer_capture,
            start_capture as start_timer_capture,
        )
        from tools.web_search_tool import WEB_SEARCH_TOOL
        from tools.wechat_publish_tool import WECHAT_PUBLISH_TOOL
        from tools.workflow_tool import (
            WORKFLOW_TOOL,
            drain_capture as drain_workflow_capture,
            start_capture as start_workflow_capture,
        )

        declared = list(declared_tools) if declared_tools is not None else [
            m.name for m in tool_registry.iter_manifests("tool") if m.enabled
        ]
        # 显式声明的技能并入 declared，供 guard 校验；不进默认集合（fail-closed）。
        for skill in (declared_skills or []):
            if skill not in declared:
                declared.append(skill)
        callable_by_name = {
            "web_search": WEB_SEARCH_TOOL,
            "stock_data_search": STOCK_DATA_TOOL,
            "memory_write": MEMORY_WRITE_TOOL,
            "start_workflow": WORKFLOW_TOOL,
            "timer_create": TIMER_TOOL,
        }
        # 公众号发布：高风险外部写，仅显式声明时挂载。
        if "wechat-publisher" in declared:
            callable_by_name["wechat-publisher"] = WECHAT_PUBLISH_TOOL

        # MCP 工具：网关按 declared_tools 逐工具裁剪，禁止声明 server 即挂载全部工具。
        try:
            from agent.tools.mcp_client import get_mcp_manager
            from app.core import policy as policy_mod
            from app.schemas.agent_catalog import CapabilityManifest

            mcp_enforce = policy_mod.manifest_enforcement_enabled()
            manager = get_mcp_manager()
            for declared_name in list(declared):
                if not declared_name.startswith("mcp:"):
                    continue
                server = declared_name.split(":", 1)[1]
                specs = _mcp_allowed_specs(declared, server, manager.list_tools_sync(server), enforce=mcp_enforce)
                for spec in specs:
                    callable_by_name[spec["name"]] = _make_mcp_callable(server, spec)
                    if spec["name"] not in declared:
                        declared.append(spec["name"])
                    if spec["name"] not in tool_registry.MANIFESTS:
                        mcp_spec = policy_mod.mcp_tool_spec(spec["name"], permissions=policy_mod.load_permissions())
                        tool_registry.MANIFESTS[spec["name"]] = CapabilityManifest(
                            name=spec["name"], kind="tool", version="1.0",
                            description=f"MCP:{server}/{spec.get('tool', '')}",
                            permissions=["mcp:call"], enabled=True,
                            executor_binding="tools.chat_tools.dispatch_chat_tool",
                            risk_level=str(mcp_spec.get("risk") or "medium"),
                            approval_required=str(mcp_spec.get("approval") or "none") != "none",
                        )
                        src = tool_registry._file_for_binding("tools.chat_tools.dispatch_chat_tool")
                        if src is not None:
                            tool_registry.MANIFESTS[spec["name"]].source_path = str(src)
                            tool_registry.MANIFESTS[spec["name"]].sha256 = tool_registry._sha256_file(src)
        except ImportError:
            pass

        # 工具门禁：沿用 check_capability；把 manifest 查找与别名归一封装成 guard(tool_name, args)。
        from app.contracts import get_permission_provider
        from app.core import policy as policy_mod
        from app.core.principal import principal_scope

        perms = policy_mod.load_permissions()

        def _guard(tool_name: str, _arguments: dict) -> bool:
            name = str(tool_name)
            # 统一可审批实体 resolver：登记名/别名统一收敛（别名以 permissions.yaml 为准）。
            manifest = resolve_chat_tool_manifest(name)
            approval_granted: bool | None = None
            if (
                manifest is not None and manifest.approval_required
                and policy_mod.manifest_enforcement_enabled(perms)
                and approval_context
            ):
                from app.services import approval_service
                approval_granted = approval_service.has_approval_sync(
                    tool_name=manifest.name, args=dict(_arguments or {}),
                    risk_level=manifest.risk_level,
                    actor_ref=str(approval_context.get("actor_ref") or ""),
                    request_id=str(approval_context.get("request_id") or ""),
                    group_id=str(approval_context.get("group_id") or ""),
                    chat_session_id=str(approval_context.get("chat_session_id") or ""),
                )
            verdict = get_permission_provider().check_capability(
                manifest, declared, mode=mode,
                principal=principal_scope.current(), policy=perms,
                approval_granted=approval_granted,
            )
            if not verdict.allowed:
                # 拒绝原因必须可观测：LLM 只会转述「未获得授权」，真实原因在此。
                from app.core.logging import get_logger
                get_logger().warning(
                    "tool denied: tool=%s actor=%s reason=%s",
                    name, str(getattr(principal_scope.current(), "actor_ref", "") or "anon"),
                    verdict.reason,
                )
            return bool(verdict.allowed)

        tool_callables = [callable_by_name[n] for n in declared if n in callable_by_name]

        approver = None
        if approval_context and tool_callables:
            from app.services import approval_service

            def _approver(tool_name: str, arguments: dict) -> bool:
                # 不能只查 kind=tool：wechat-publisher 等技能同样声明 approval_required=True。
                manifest = tool_registry.resolve_approvable(str(tool_name))
                if manifest is None or not manifest.approval_required:
                    return True
                result = approval_service.check_tool_approval_sync(
                    tool_name=manifest.name, args=dict(arguments),
                    risk_level=manifest.risk_level,
                    actor_ref=str(approval_context.get("actor_ref") or ""),
                    request_id=str(approval_context.get("request_id") or ""),
                    group_id=str(approval_context.get("group_id") or ""),
                    chat_session_id=str(approval_context.get("chat_session_id") or ""),
                )
                return bool(result.get("approved"))

            approver = _approver

        usage: dict = {}
        capture_token = start_capture()
        workflow_token = start_workflow_capture()
        timer_token = start_timer_capture()
        tool_call_token = start_tool_call_capture()
        process_log_token = start_process_log_capture()
        try:
            tool_hint = "\n\n" + tool_registry.capability_prompt(declared, [])
            tool_hint += (
                "\n调用工具后请回答并说明信息来源；纯常识、闲聊与纯逻辑问题无需联网。"
                "\n当用户纠正你的说法、透露稳定偏好或确认重要决策时，调用 memory_write 写回记忆；"
                "一次对话最多写 1-2 条，不要把临时闲聊写入记忆。"
                "\n当用户明确要求启动工作流或执行复杂任务（如「分析某股票是否买入」「跑一遍代码交付」）时，"
                "调用 start_workflow 填好 workflow_id 与 request；股票分析还要填 symbol；"
                "不要用纯文字承诺代替实际启动。"
                "\n当用户要求创建自动化/定时任务（如「每天9点生成日报」「一小时后提醒我」「每隔30分钟拉取数据」）时，"
                "调用 timer_create 填好 prompt 与 due_at（标准时间）或 due_at_text（用户原话时间，如「每天9点」）；"
                "周期任务可填 interval_min；不要用纯文字承诺代替实际创建。"
                "\n关于工作流的调度机制（后台执行、进度/结论以卡片回推、召集专家团等）是系统内部实现，"
                "不要向用户描述、转述或据此作出承诺；只有真正调用了 start_workflow 才可按结果说明。"
                "\n自动化任务同理：只有真正调用了 timer_create 才能说已创建；"
                "未调用时不得承诺「可以安排定时」「会配上调度」等，先补齐任务内容与触发时间再调用工具。"
                "\n若用户只是说「不知道怎么开始 / 还没想好 / 先聊聊 / 怎么规划」等探索式澄清，"
                "即使提到了产品/程序，也不要调用 start_workflow；先在对话里把需求、范围、交付物问清楚，"
                "等用户明确要求执行后再启动工作流。"
            )
            if "wechat-publisher" in callable_by_name:
                tool_hint += (
                    "\n当用户明确要求把文章发到微信公众号 / 存草稿箱 / 公众号群发时，"
                    "调用 wechat-publisher，填好 title 与 content（正文用 Markdown），默认 mode=draft。"
                )
            # dry_run：不挂真实工具，仅用普通 Agent 生成回答（与既有 dry_run 不联网语义一致）。
            effective_tools = tool_callables if RunMode(mode) == RunMode.LIVE else []
            question = prompt
            user_id = _stable_memory_user_id(approval_context, session_id) or "default"
            # 框架层 skills 收敛到配置白名单：勾选了才加载，未勾选的不注入，
            # 与面板显示 / validate_declared / prompt 正文注入保持一致。
            configured_skills = list(declared_skills or [])
            if role_id:
                # 角色智能体：每个内置 agent 用真实的 PraisonAI Agent 身份驱动。
                # instructions 用完整 prompt（含工具提示/技能正文/附件说明），
                # 身份字段由 role_id 提供，persona 仅供对方身份展示名兜底。
                agent = agent_factory.build_role_agent(
                    role_id,
                    persona=prompt, skills=configured_skills,
                    tools=effective_tools, guard=_guard, approver=approver,
                    user_id=user_id,
                )
            else:
                agent = agent_factory.build_mission_agent(
                    instructions=prompt + tool_hint, skills=configured_skills,
                    tools=effective_tools, guard=_guard, approver=approver,
                    user_id=user_id,
                )
            task = agent_factory.build_chat_task(agent, question)
            result = await agent_factory.run_chat_team_async(question, agent, task)
            text = result.answer
            usage = {"token_usage": getattr(result.trace, "token_usage", {}) or {}}
            if result.trace.tool_calls:
                usage["tool_calls"] = result.trace.tool_calls
            trace_refs = getattr(result.trace, "prompt_refs", None)
            if trace_refs:
                usage["prompt_refs"] = trace_refs
        finally:
            pending = drain_capture(capture_token)
            if pending:
                usage = dict(usage or {})
                usage["memory_writes"] = pending
            workflow_pending = drain_workflow_capture(workflow_token)
            if workflow_pending:
                usage = dict(usage or {})
                usage["workflow_starts"] = workflow_pending
            timer_pending = drain_timer_capture(timer_token)
            if timer_pending:
                usage = dict(usage or {})
                usage["timer_starts"] = timer_pending
            tool_calls = drain_tool_call_capture(tool_call_token)
            if tool_calls:
                usage = dict(usage or {})
                usage["tool_calls"] = tool_calls
            process_logs = drain_process_log_capture(process_log_token)
            if process_logs:
                usage = dict(usage or {})
                usage["process_logs"] = process_logs
    else:
        text, usage = llm_service.invoke_with_usage(prompt, RunMode(mode))
    if isinstance(usage, dict):
        import settings as _settings

        usage = dict(usage)
        usage.setdefault("_trace_prompt", str(prompt or "")[:12000])
        usage.setdefault("_trace_model", str(getattr(_settings, "chat_model", "") or ""))
    if not allow_brief:
        return strip_brief_markers(text), None, usage
    return (*parse_brief(text), usage)
