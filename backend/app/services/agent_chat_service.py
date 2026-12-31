"""群聊 @agent 单轮问答（零新增表：审计行 event_id=None + target_type='group_chat'）。

- 无 @（agent_id 空）→ Mission 普通聊天口径。
- 有 @（agent_id 非空）→ 注入该角色人设（内置 registry / 自定义快照）。
- 前端带 window（近期群消息），后端截断 12 条；回复与身份一起返回。
- 每轮写两条审计（user + agent），带 group_id/mention/agent_id 供前端按群隔离。
"""
from __future__ import annotations

import json
import re
import time

from agent.runtime import chat_agent
# 规则层纯函数已下沉到 intent_rules（意图路由与主链路共用同一份规则）。
# 此处保留 import 名，既有测试与调用方无需改动。
from agent.runtime.intent_rules import (
    _extract_symbol_fallback, _is_task_request, _pick_workflow_id, _task_fallback,
)
from app.schemas.agent_catalog import AgentChatIn, AgentChatOut
from app.contracts import get_memory_provider

# @all 时同一议题会被多位角色各请求一次；短 TTL 缓存让整轮只联网检索一次。
_STOCK_DATA_CACHE: dict[str, tuple[float, str]] = {}
_STOCK_DATA_TTL_S = 45


def _now() -> str:
    # 毫秒精度：同一秒内的多条消息（user/agent/工作流卡片）需要稳定排序。
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


_TASK_RE = re.compile(
    r"<<WORKFLOW_TASK>>\s*(\{.*?\})\s*<</WORKFLOW_TASK>>", re.DOTALL
)


def _extract_workflow_task(text: str) -> tuple[str, list[dict]]:
    """从 CLI agent 文本回复里提取任务提交标记，返回 (清理后文本, 启动意图列表)。

    CLI 适配器不走 Mission SDK 工具循环，agent 无法调用 start_workflow 工具；
    故用文本标记协议让 agent 提交任务型意图，服务端在此解析并转为工作流启动。
    """
    starts: list[dict] = []
    matches = list(_TASK_RE.finditer(str(text or "")))
    for m in matches:
        try:
            payload = json.loads(m.group(1))
        except Exception:  # noqa: BLE001 - 非法标记忽略，不影响回复
            continue
        if not isinstance(payload, dict):
            continue
        request = str(payload.get("request") or "").strip()
        if not request:
            continue
        starts.append({
            "workflow_id": str(payload.get("workflow_id") or "default").strip() or "default",
            "request": request[:2000],
            "group_id": str(payload.get("group_id") or "").strip(),
        })
    cleaned = _TASK_RE.sub("", str(text or "")).strip()
    return cleaned, starts


_SLOT_LABELS = {
    "symbol": "股票代码",
    "target_file": "目标文件名（含扩展名）",
    "theme": "绘本主题",
    "title": "文章标题",
}


def _missing_workflow_slots(intent, workflow_starts: list[dict]) -> list[str]:
    """工作流入参缺失检查：对每条 start 反查意图必填槽，缺失则拦下执行。

    agent-first：必填槽优先取 start 上的显式字段；没有时从 agent 给出的
    ``request``（即它转述的用户原始内容）做确定性兜底提取，只有两者都拿不到
    才判缺槽。不再依赖 shadow 模式下为空的 intent 槽位——否则 agent 已明确
    start 的工作流会被空 envelope 误拦。
    """
    from agent.runtime.intent_catalog import intent_for_workflow
    from app.workflows.default_task.materialize import pick_filename

    filled = dict(intent.filled_slots())
    for start in workflow_starts:
        for key, value in (start or {}).items():
            if isinstance(value, str) and value.strip():
                filled[key] = value.strip()

    missing: list[str] = []
    for start in workflow_starts:
        definition = intent_for_workflow(str(start.get("workflow_id") or ""))
        if not definition:
            continue
        request = str(start.get("request") or "")
        for slot in definition.required_slots:
            if str(filled.get(slot) or "").strip():
                continue
            inferred = ""
            if slot == "target_file":
                inferred = pick_filename(request)
            elif slot == "symbol":
                inferred = _extract_symbol_fallback(request)
            if inferred:
                filled[slot] = inferred
                continue
            if slot not in missing:
                missing.append(slot)
    return missing


def _advance_grill_state(grill: dict, user_message: str, reply: str) -> dict:
    """把本轮问答并入 grill 状态：记录已问过的问题、上轮回答、轮次+1。

    settled（已确定决策）由模型在状态包里看到 asked 后自行判断，这里不强行提取，
    避免把用户的「是/可以」误当成结构化决策。核心目的是让模型知道哪些已问过，
    不重复问同一个决策。
    """
    import re
    g = dict(grill or {})
    asked = list(g.get("asked") or [])
    # 从 assistant 回复里抓 ❓ **Qn** - **<title>** 的标题作为"已问过"标记。
    for title in re.findall(r"Q\d+\*\*\s*[-–—:]\s*\*\*(.+?)\*\*", reply or ""):
        t = str(title).strip()
        if t and t not in asked:
            asked.append(t)
    g["asked"] = asked
    g["last_answers"] = str(user_message or "")[:500]
    g["round_index"] = int(g.get("round_index") or 1) + 1
    return g


def _normalize_chat_role(raw) -> str:
    """把历史行的 role 归一到 user / assistant，杜绝空值被当成用户。

    audit_log 里 assistant 行的 role 存的是 agent 名（如 Mission / stock-analyst），
    历史读回时必须一律归为 assistant；只有显式等于 "user" 才是用户消息。
    空 / 缺失 / 异常 role 不可默认为 user，否则 assistant 的复述文本会被
    渲染到用户气泡，表现为「发出的内容被改写」。
    """
    value = str(raw or "").strip().lower()
    return "user" if value == "user" else "assistant"


def _window(body: AgentChatIn) -> list[dict]:
    out: list[dict] = []
    for m in (body.window or [])[-12:]:
        text = str(m.get("text") or "")
        if text:
            out.append({"role": _normalize_chat_role(m.get("role")), "text": text})
    return out


def _attachment_hint(
    body: AgentChatIn, *, image_path: str = "", file_path: str = "",
    attachment_text: str = "",
) -> str:
    """附件标记：有本地路径时明确要求读取真实内容，而不是只报文件名。"""
    tags: list[str] = []
    if body.image:
        tags.append("一张图片")
    if body.file:
        tags.append(f"文件「{body.file.name}」")
    if not tags:
        return ""
    paths = [p for p in (image_path, file_path) if p]
    if paths:
        hint = (
            f"\n（本条消息附带{'和'.join(tags)}；附件已保存到本地路径：{'、'.join(paths)}。"
        )
        if attachment_text:
            hint += (
                "\n【附件正文（服务端已从文件提取，请直接据此任务，禁止编造其它履历）】\n"
                + attachment_text[:20000]
                + "\n（正文结束）"
            )
        else:
            hint += "请直接使用可用工具读取并分析附件内容，据此完成任务；"
        hint += "不要以“无法查看附件/内容未出现在上下文”为由拒绝或编造内容。）"
        return hint
    return f"\n（本条消息附带{'和'.join(tags)}；你无法看到其具体内容，请结合文字自然回应，不要声称已查看内容。）"


def _stock_data_block(body: AgentChatIn) -> str:
    """股票投资角色的服务端预取数据块（根治「回答无数据佐证」）。

    背景：GLM-4-9B 等小模型不会自主发起 function calling（实测 tool_calls=[]），
    靠 prompt 末尾的「可用工具」软提示无效。改为服务端先检索、把真实数据直接
    注入 prompt，让模型必须基于数字作答。仅 live + 股票投资团角色触发；
    检索失败/无 key 时返回空串降级，不中断对话。dry_run 恒不联网。
    """
    if body.mode != "live":
        return ""
    from agent.roles.registry import STOCK_INVESTMENT_ROLES
    if body.agent_id not in STOCK_INVESTMENT_ROLES:
        return ""
    query = (body.message or "").strip()
    if not query:
        return ""
    now = time.monotonic()
    cached = _STOCK_DATA_CACHE.get(query)
    if cached and now - cached[0] < _STOCK_DATA_TTL_S:
        data = cached[1]
    else:
        from tools.stock_data_tool import search_stock_data
        try:
            data = search_stock_data(query, "all", max_results=4)
        except Exception:  # noqa: BLE001 - 检索失败不应中断群聊
            return ""
        _STOCK_DATA_CACHE[query] = (now, data)
    if not data or "失败" in data or "不可用" in data:
        return ""
    return (
        "\n【实时数据参考（系统联网检索的公开网页数据，非实时行情终端；务必据此作答）】\n"
        + data
        + "\n（请引用上面的具体数字/来源支撑你的判断，不要只凭记忆给定性结论；"
        "若数据与你已知信息冲突，以这里的数据为准并说明。）\n"
    )


async def chat(
    session,
    body: AgentChatIn,
    *,
    actor_ref: str = "",
    request_id: str = "",
    trace_actor_ref: str = "",
    allow_brief: bool | None = None,
) -> AgentChatOut:
    """主聊天编排。allow_brief=None 时按 grill 模式决定（默认行为）；
    事件追问入口显式传 True 以保留 TOPIC_BRIEF 解析契约。"""
    _chain_started = time.perf_counter()
    _custom_skill_names: list[str] = []
    memory_text = await get_memory_provider().recall_text(
        session, body.message, actor_ref=actor_ref,
    )

    persona, agent_name = "", ""
    if body.agent_id:
        persona, agent_name = await agent_catalog_prompt(session, body.agent_id)
    if not agent_name:
        agent_name = "Mission"

    # 用户提问在请求到达时立即落账：长 LLM 调用在途/中断时，切页重挂载读回
    # 历史也能看到这一句，不会被本地消息覆盖成「信息缺失」。
    from app.services import chat_core
    gid = body.group_id or "ungrouped"
    turn_at = chat_core.now()
    await chat_core.record_user_turn(
        session, group_id=gid, event_id=None, actor_ref=actor_ref,
        request_id=request_id, user_text=body.message,
        agent_id=body.agent_id, agent_name=agent_name,
        session_id=str(body.session_id or ""),
        user_extra={
            "image": body.image,
            "file": body.file.model_dump() if body.file else None,
            **({
                "source": body.source,
                "source_conversation_id": body.source_conversation_id,
                "source_user_name": body.source_user_name,
            } if body.source else {}),
        },
        at=turn_at,
    )

    try:
        model_name = str(chat_agent.llm_service.describe().get("model") or "")
    except Exception:  # noqa: BLE001
        model_name = ""

    # CLI 绑定要先解析：只有走 CLI 才把图片落盘并追加工具执行许可。
    from app.services import agent_adapter_service, attachment_service
    adapter_id, adapter_config = await agent_adapter_service.resolve(session, body.agent_id)

    image_path = ""
    file_path = ""
    attachment_text = ""
    if body.mode == "live":
        if body.image and adapter_id:
            image_path = attachment_service.save_image(body.image)
        if body.file and body.file.data_url:
            try:
                file_path = attachment_service.save_file(body.file.data_url, body.file.name)
                attachment_text = attachment_service.extract_text(file_path)
                if not attachment_text:
                    from app.core.logging import get_logger
                    get_logger().warning(
                        "attachment text extraction empty: name=%s path=%s",
                        body.file.name, file_path,
                    )
            except Exception as exc:  # noqa: BLE001 - 附件落盘失败不阻断聊天
                from app.core.logging import get_logger
                get_logger().warning("attachment save failed: %s", exc)

    # 阶段一：统一意图识别。agent-first 原则——派发权在 agent，意图识别只有
    # INTENT_ROUTER_ENABLED=True 时才真正运行并参与路由；默认 shadow 下不白跑
    # 规则分类/槽位抽取，用轻量空 envelope 占位（审计/返回字段仍完整）。
    # task_state 快照仍读取：grill 跨轮、known_slots 指代消解都依赖它。
    import settings as _settings
    _intent_active = bool(getattr(_settings, "intent_router_enabled", False))
    try:
        from app.schemas.intent import IntentEnvelope
        from app.services import task_state_service
        task_key = task_state_service.chat_key(
            str(body.group_id or ""), str(body.session_id or ""))
        try:
            task_state = await task_state_service.load(session, task_key)
        except Exception:  # noqa: BLE001 - 状态读取失败按无状态处理
            task_state = {}
        if _intent_active:
            from agent.runtime.intent_router import classify as classify_intent
            intent = await classify_intent(
                body.message, declared="", window=_window(body),
                attachments={
                    "image": bool(body.image),
                    "file": {"name": body.file.name} if body.file else None,
                },
                skill=str(body.skill or ""), mode=str(body.mode or ""),
                known_slots=task_state.get("known_slots") or None,
            )
        else:
            # shadow 默认：不跑分类，仅保留带已知槽位的空 envelope 供审计占位。
            intent = IntentEnvelope(
                intent_name="chat", reason="shadow 模式未运行意图分类（agent-first）",
                confidence=0.0,
            )
    except Exception as exc:  # noqa: BLE001
        from app.schemas.intent import IntentEnvelope
        from app.services.task_state_service import chat_key as _chat_key
        task_key = _chat_key(str(body.group_id or ""), str(body.session_id or ""))
        task_state = {}
        intent = IntentEnvelope(intent_name="unknown", reason=f"意图识别降级：{type(exc).__name__}")
    intent_payload = intent.model_dump(mode="json")

    # 当轮临时选用的技能（前端 slash / skill chip）：提前解析，决定 prompt 模式。
    inline_skill = str(getattr(body, "skill", "") or "").strip()
    # 访谈跨轮延续：只要会话 task_state 标记处于 grill 访谈中，后续回答（如「是的」）
    # 即使没再带 skill chip，也继续用访谈 prompt，否则模型会跳出协议、自由联想工作流机制。
    grill_active = str(task_state.get("active_task") or "") == "grill_interview"
    grill_mode = inline_skill == "grill-me" or (grill_active and not inline_skill)
    # 访谈状态（design tree 的已确定决策 / 已问问题 / 轮次），从上一轮快照读入。
    grill_state_in = dict(task_state.get("grill") or {}) if grill_mode else {}
    if grill_mode and not grill_state_in.get("topic"):
        # 首轮：以本轮消息为议题初始化状态包。
        grill_state_in = {
            "topic": str(body.message)[:200], "settled": [], "asked": [],
            "round_index": 1, "last_answers": "",
        }

    try:
        from app.services import chat_core
        user_message = (
            body.message + _attachment_hint(
                body, image_path=image_path, file_path=file_path,
                attachment_text=attachment_text,
            )
            + _stock_data_block(body)
        )
        # prompt 口径统一由 chat_core 构造（事件追问入口复用同一份逻辑）。
        prompt = chat_core.build_chat_prompt(
            mode=str(body.mode or ""),
            message=user_message,
            memory_text=memory_text,
            model_name=model_name,
            persona=persona,
            agent_name=agent_name,
            transcript=_window(body),
            grill=grill_mode,
            grill_state_packet=(
                chat_agent.grill_state_packet(grill_state_in) if grill_mode else ""
            ),
            adapter_bound=bool(adapter_id),
        )

        declared_tools = await agent_catalog_capabilities(session, body.agent_id)
        # 自动化任务属于所有 agent 的通用能力：即便 agent 配置未勾选，也必须把
        # timer_create 纳入声明，否则主聊里「每天9点提醒我」这类请求在工具门禁
        # 阶段被拦下，agent 只能给文字承诺。与工作流/记忆写入一样是平台级能力。
        if declared_tools is not None:
            if "timer_create" not in declared_tools:
                declared_tools = [*declared_tools, "timer_create"]
        declared_skills = await agent_catalog_skills(session, body.agent_id)
        # 用户当轮明确选中的技能：把 SKILL.md 正文直接注入 prompt。
        # 这一步必须在 prompt 拼好之后、run() 之前做，才能同时覆盖 SDK 与 CLI(adapter)
        # 两条分支——CLI 分支会绕过 chat_agent 的 capability_prompt 工具提示，
        # 只有把规则写进 prompt 才能保证「agent 自己处理」时也真正按技能执行。
        # grill-me 已切换为访谈专用 prompt（协议已在其中），跳过通用块避免重复/冲突。
        if inline_skill and not grill_mode:
            from agent.runtime.tool_registry import prompt_only_skill_prompt
            skill_block = prompt_only_skill_prompt([inline_skill])
            if skill_block:
                prompt += "\n\n" + skill_block
                # prompt_only 技能全文已注入 prompt，不再进 declared_skills，
                # 否则 agent_factory._skill_instructions 会二次注入同一份协议。
                # 有外部副作用的 skill（如 wechat-publisher）注入块为空，
                # 仍保留声明供 guard/工具提示使用。
            elif inline_skill not in declared_skills:
                declared_skills = [*declared_skills, inline_skill]

        # 当前用户自建 Skill（app_config 快照按 actor_ref 隔离）：只注入本人的启用项。
        try:
            from app.repositories import chat_repo
            custom_row = await chat_repo.latest_catalog_snapshot(session, "custom_skill")
            custom_items = (chat_repo.payload(custom_row).get("items") or []) if custom_row else []
        except Exception:  # noqa: BLE001 - 自定义 Skill 是增强项，失败不影响主对话
            custom_items = []
        for item in custom_items:
            skill_name = str(item.get("name") or "").strip()
            skill_body = str(item.get("body") or "").strip()
            if not skill_name or not skill_body or not item.get("enabled", True):
                continue
            if skill_name not in declared_skills:
                declared_skills = [*declared_skills, skill_name]
            _custom_skill_names.append(skill_name)
            prompt += f"\n\n【技能规则：{skill_name}（用户自定义，请严格遵循）】\n{skill_body}\n"

        # 内置角色用真实 PraisonAI 角色 Agent 驱动；自定义/CLI agent 沿用主 Agent 链路。
        from agent.roles import registry as role_registry
        role_id = str(body.agent_id or "") if body.agent_id in role_registry.ROLES else ""
        _effective_allow_brief = grill_mode if allow_brief is None else allow_brief
        reply, _brief, usage = await chat_agent.run(
            prompt, body.mode, allow_brief=_effective_allow_brief, use_tools=True,
            declared_tools=declared_tools, declared_skills=declared_skills,
            adapter_id=adapter_id, adapter_config=adapter_config,
            approval_context={
                "actor_ref": actor_ref, "request_id": request_id,
                "group_id": str(body.group_id or ""),
                "chat_session_id": str(body.session_id or ""),
            },
            role_id=role_id, persona=persona,
        )
    finally:
        if image_path:
            attachment_service.remove(image_path)
    usage = dict(usage or {})
    _trace_prompt = str(usage.pop("_trace_prompt", "") or "")
    _trace_model = str(usage.pop("_trace_model", "") or "")
    forced_clarification = False
    # 统一意图 trace：无论 shadow 还是 active 都随响应回传，供前端/评估对比。
    usage["intent_trace"] = intent_payload
    # brief 透传：事件追问入口按 TOPIC_BRIEF 契约回传，主聊天忽略该键即可。
    if _brief is not None:
        usage["topic_brief"] = _brief.model_dump()

    # Plan A · SDK 即时写入补丁（Plan B 第 2 层）：模型主动 memory_write 的意图
    # 由本层真正落库；CLI adapter 路径无 capture，靠下方 enqueue 的 Dreaming 补。
    pending_writes = usage.get("memory_writes") or []
    if pending_writes:
        from app.schemas.memory import MemoryEntry
        from app.services import memory_service
        for raw in pending_writes:
            try:
                entry = MemoryEntry.model_validate({
                    **raw, "at": (raw.get("at") or _now()),
                })
                # U03 门控：identity 层只接受 verified=true，推断不得常驻注入每轮 prompt。
                if not memory_service.is_writable_entry(entry):
                    from app.core.logging import get_logger
                    get_logger().warning(
                        "memory_write rejected by gate: layer=%s verified=%s id=%s",
                        entry.layer, entry.verified, entry.id,
                    )
                    continue
                await get_memory_provider().upsert_entry(
                    session, entry, actor_ref=actor_ref, request_id=request_id,
                )
            except Exception as exc:  # noqa: BLE001 - 单条失败不影响主对话
                from app.core.logging import get_logger
                get_logger().warning(
                    "memory_write persist failed: %s: %s", type(exc).__name__, exc
                )

    # 工作流启动意图：SDK 工具捕获 + CLI 文本标记解析（CLI 无工具循环）。
    # 实际创建 run 延后到 user/agent 审计写入之后，保证历史顺序「用户→回复→卡片」。
    # 工作流路由：agent 给出的合法 workflow_id 直接尊重（agent-first）；
    # 只有它没给或给了非法值时，才用关键词正则兜底（SDK/CLI 两条派发路径一致）。
    attachment_meta: dict = {}
    if image_path:
        attachment_meta["image"] = image_path
    if file_path and body.file:
        attachment_meta["file"] = {
            "name": body.file.name,
            "type": getattr(body.file, "type", "") or getattr(body.file, "mime", ""),
            "size": getattr(body.file, "size", 0),
            "path": file_path,
            "text": attachment_text,
        }
    workflow_starts = [
        {
            **s,
            "workflow_id": _pick_workflow_id(
                s.get("request") or body.message,
                str(s.get("workflow_id") or ""),
            ),
        }
        for s in (usage.get("workflow_starts") or [])
    ]
    if adapter_id:  # CLI 无工具循环，靠文本标记提交任务型意图
        cleaned_reply, marked_starts = _extract_workflow_task(reply)
        marked_starts = [
            {
                **s,
                "workflow_id": _pick_workflow_id(
                    s.get("request") or body.message,
                    str(s.get("workflow_id") or ""),
                ),
            }
            for s in marked_starts
        ]
        if marked_starts:
            reply = cleaned_reply
            workflow_starts.extend(marked_starts)

    intent_active = _intent_active  # 与阶段一复用同一开关判定，避免两处不一致
    explicit_starts = bool(workflow_starts)

    # agent-first：派发权完全归 PraisonAI Agent（function calling）与 CLI 文本标记。
    # agent 看过原始内容后没起工作流，就是它判定"不需要行动"，服务端不再用关键词
    # 正则（_task_fallback）替它抢判定。_task_fallback 函数保留供测试/CLI 直接调用，
    # 但主聊天链路不再调用它。
    ack = ""

    # 阶段一兼容桥接：IntentEnvelope → 既有 workflow_starts 契约。
    # 仅在「没有显式工具/CLI 派发」时让统一意图决定工作流。
    if intent_active and intent.target_workflow and not explicit_starts:
        filled = intent.filled_slots()
        primary = {
            "workflow_id": intent.target_workflow,
            "request": str(body.message)[:2000],
            "symbol": str(filled.get("symbol") or "") or _extract_symbol_fallback(reply),
            "group_id": "",
        }
        if intent.confirmation_required:
            primary["confirmation_required"] = True
        if ack and workflow_starts:          # 替换兜底生成的那一条，避免重复派发
            workflow_starts[0] = primary
        else:
            workflow_starts.append(primary)
        # 多意图：主子意图展开为多条 start；parent_id/depends_on 是可选扩展字段，
        # 下游执行层忽略即可，保持契约兼容。
        from agent.runtime.intent_catalog import get_intent as _get_intent
        for sub in intent.sub_intents:
            sub_def = _get_intent(sub.name)
            if not sub_def or not sub_def.target_workflow:
                continue
            workflow_starts.append({
                "workflow_id": sub_def.target_workflow,
                "request": str(body.message)[:2000],
                "group_id": "",
                "parent_id": intent.intent_name,
                "depends_on": list(sub.depends_on),
            })
    if intent_active and intent.need_clarification and intent.clarification:
        # 缺槽澄清：不启动工作流，直接返回一次问完的话术。
        workflow_starts = []
        reply = intent.clarification
    elif intent_active and intent.intent_name == "unknown" and not workflow_starts and not ack:
        # unknown 兜底：列出理解并请用户选择，不强行分类、不静默直答。
        reply = (
            "我没能准确识别这是一个具体任务。目前可处理：代码交付、股票分析、"
            "公众号文章、绘本创作、通用文件/页面生成；也可以继续当作普通问答。"
            "请直接说明你想做哪一项。"
        )

    # 工作流入参硬校验：无论由哪条派发路径产生，只要必填槽缺失，就先多轮澄清，不创建 run。
    if workflow_starts:
        missing = _missing_workflow_slots(intent, workflow_starts)
        if missing:
            labels = [_SLOT_LABELS.get(slot, slot) for slot in missing]
            reply = "为了准确启动工作流，请先补充：" + "、".join(labels) + "。"
            workflow_starts = []
            forced_clarification = True

    # 自动化任务意图优先于工作流派发：定时/周期请求必须由 timer_create（或服务端
    # 兜底）处理。若 agent 误把它派发成产物工作流，或意图层走了缺槽澄清，这里撤销
    # 派发，保证 timer 一定创建，且不会同时启动一个无关工作流。
    timer_starts = [
        s for s in (usage.get("timer_starts") or []) if isinstance(s, dict)
    ]
    timer_fallback_created = False
    if str(body.mode or "") == "live":
        try:
            from agent.runtime.intent_rules import is_timer_request
            from tools.timer_tool import parse_due_at

            if is_timer_request(body.message):
                if not timer_starts:
                    due, interval = parse_due_at(due_at_text=body.message)
                    if due:
                        timer_starts.append({
                            "kind": "schedule" if interval > 0 else "follow_up",
                            "due_at": due,
                            "prompt": str(body.message)[:2000],
                            "interval_s": interval,
                        })
                        timer_fallback_created = True
                if timer_starts:
                    workflow_starts = []
                    forced_clarification = False
        except Exception:  # noqa: BLE001 - 兜底解析失败不影响主链路
            pass

    # 关键：所有派发路径（SDK 工具 / CLI 文本标记）统一注入附件，保证执行节点
    # 拿得到用户上传的正文，而不是凭空编造占位内容。
    if attachment_meta and workflow_starts:
        workflow_starts = [
            {
                **s,
                "attachments": {
                    **(s.get("attachments") if isinstance(s.get("attachments"), dict) else {}),
                    **attachment_meta,
                },
            }
            for s in workflow_starts
        ]

    from app.services import chat_core
    from app.repositories import audit_repo
    import json

    at = turn_at
    base = {
        "at": at, "group_id": body.group_id, "agent_id": body.agent_id,
        "agent_name": agent_name, "session_id": str(body.session_id or ""),
    }
    # 统一意图 trace：独立 action（list_group_chat_history 只认 group_chat_turn，
    # 不会污染前端历史），零新增表，供一周 shadow 对比与后续评估集持续扩充。
    trace = {
        **base,
        "phase": "active" if intent_active else "shadow",
        "message": body.message,
        "intent_name": intent.intent_name,
        "confidence": intent.confidence,
        "target_workflow": intent.target_workflow,
        "domain": intent.domain, "action": intent.action,
        "slots": intent_payload.get("slots") or {},
        "missing_slots": intent.missing_slots,
        "risk_level": intent.risk_level,
        "confirmation_required": intent.confirmation_required,
        "need_clarification": intent.need_clarification,
        "allowed_tools": intent.allowed_tools,
        "sub_intents": intent_payload.get("sub_intents") or [],
        "reason": intent.reason,
        "final_route": [str(s.get("workflow_id") or "") for s in workflow_starts],
        "declared_skill": str(body.skill or ""),
    }
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "intent_trace",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": at,
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(trace, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })

    # 用户行已在请求到达时落账，这里只补 assistant 行，共用同一 at / event_id。
    await chat_core.record_assistant_turn(
        session,
        group_id=gid,
        event_id=None,  # 主聊天不挂议题，绝不与事件追问 mix
        actor_ref=actor_ref,
        request_id=request_id,
        reply_text=reply,
        agent_id=body.agent_id,
        agent_name=agent_name,
        session_id=str(body.session_id or ""),
        at=at,
    )

    # 对话已落账：此时再启动工作流并回推卡片，历史顺序才是 user → agent → card。
    if workflow_starts and str(body.mode or "") == "live":
        from app.services import workflow_chat_service
        from agent.runtime.tool_registry import detect_requested_skills
        # 意图识别的结构化产物：从用户当轮原话确定性提取明确要求的技能，
        # 并并入前端 slash 显式传入的 skill。下游执行节点据此把 SKILL.md 正文
        # 真正注入 prompt，不靠模型自行解读文本。
        detected_skills = detect_requested_skills(body.message)
        inline_skill = str(getattr(body, "skill", "") or "").strip()
        if inline_skill and inline_skill not in detected_skills:
            detected_skills.append(inline_skill)
        # 兜底：LLM 常在回复里写出股票代码却漏填工具的 symbol 参数；
        # 从 Agent 回复中提取 6 位 A 股代码补齐（仅当工具未填时）。
        symbol_fallback = _extract_symbol_fallback(reply)
        for raw in workflow_starts:
            try:
                await workflow_chat_service.launch(
                    session,
                    workflow_id=str(raw.get("workflow_id") or ""),
                    request=str(raw.get("request") or ""),
                    symbol=str(raw.get("symbol") or "") or symbol_fallback,
                    skills=detected_skills,
                    intent=intent_payload,
                    attachments=raw.get("attachments") if isinstance(raw.get("attachments"), dict) else None,
                    group_id=str(raw.get("group_id") or body.group_id or ""),
                    chat_session_id=str(body.session_id or ""),
                    actor_ref=actor_ref, request_id=request_id,
                )
            except Exception as exc:  # noqa: BLE001 - 启动失败不影响主对话
                from app.core.logging import get_logger
                get_logger().warning(
                    "start_workflow launch failed: %s: %s", type(exc).__name__, exc
                )

    # 自动化任务落账：timer_starts/timer_fallback_created 已在工作流派发判定前
    # 计算，这里统一用当前登录 actor_ref 落库，保证每个用户只能看到/管控自己的任务。
    if timer_starts and str(body.mode or "") == "live":
        import uuid
        from app.services import timer_service

        for raw in timer_starts:
            try:
                timer_id = str(raw.get("timer_id") or "").strip() or (
                    f"agent-timer-{uuid.uuid4().hex[:12]}"
                )
                await timer_service.set_timer(
                    session,
                    timer_id=timer_id,
                    kind=str(raw.get("kind") or "follow_up"),
                    due_at=str(raw.get("due_at") or ""),
                    prompt=str(raw.get("prompt") or ""),
                    interval_s=int(raw.get("interval_s") or 0),
                    actor_ref=actor_ref, request_id=request_id,
                )
            except Exception as exc:  # noqa: BLE001 - 创建失败不影响主对话
                from app.core.logging import get_logger
                get_logger().warning(
                    "timer_create failed: %s: %s", type(exc).__name__, exc
                )
        await session.commit()
        from app.services import event_worker
        event_worker.notify()
        if timer_fallback_created:
            from tools.timer_tool import format_due_at_local

            first = timer_starts[0]
            when = format_due_at_local(str(first.get("due_at") or ""))
            kind_label = "周期任务" if first.get("kind") == "schedule" else "一次性任务"
            reply = f"已为你创建{kind_label}，首次触发时间 {when}。任务内容：{str(first.get('prompt') or '')[:60]}"

    from agent.runtime import tool_registry
    from app.repositories import chat_repo
    for raw_call in usage.get("tool_calls") or []:
        call = raw_call if isinstance(raw_call, dict) else {
            "name": getattr(raw_call, "name", ""),
            "arguments": getattr(raw_call, "args", {}) or {},
            "duration_ms": getattr(raw_call, "duration_ms", 0),
            "error": getattr(raw_call, "error", ""),
        }
        name = str(call.get("name") or call.get("tool_name") or "")
        if not name:
            continue
        manifest = tool_registry.get_manifest(name, "tool")
        error = str(call.get("error") or "")
        arguments = call.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        await chat_repo.insert_tool_call_audit(
            session, event_id=None, run_id="", agent_id=body.agent_id or "main",
            tool_name=name, version=manifest.version if manifest else "",
            request_id=request_id, actor_ref=actor_ref,
            invocation_id=str(call.get("id") or ""),
            status="failed" if error or call.get("ok") is False else "succeeded",
            duration_ms=int(call.get("duration_ms") or 0),
            error=error,
            arguments=arguments,
        )

    from app.repositories import audit_repo
    for log in usage.get("process_logs") or []:
        detail = dict(log) if isinstance(log, dict) else {"value": str(log)}
        await audit_repo.insert_audit(session, {
            "event_id": None,
            "action": "agent_process",
            "target_type": "agent",
            "target_id": body.agent_id or "main",
            "occurred_at": _now(),
            "before_json": "{}",
            "after_json": json.dumps(detail, ensure_ascii=False),
            "actor_ref": actor_ref,
            "request_id": request_id,
        })

    # Plan A · 对话落库后自动触发 Dreaming（仅 live + worker enabled）。
    # 用 outbox 而非裸 create_task：失败可重试、有审计；测试环境 worker disabled 故零污染。
    # dry_run 不 enqueue，守住「不联网」约束。
    if str(body.mode or "") == "live":
        try:
            import settings as app_settings
            if getattr(app_settings, "event_worker_enabled", False):
                import uuid
                from app.services import outbox_service
                dream_id = f"dream:chat:{request_id or uuid.uuid4().hex}"
                await outbox_service.enqueue(
                    session, topic="memory_dreaming", task_id=dream_id,
                    payload_data={"mode": "live"},
                    idempotency_key=dream_id, actor_ref=actor_ref, request_id=request_id,
                )
        except Exception as exc:  # noqa: BLE001 - 触发失败不影响主对话
            from app.core.logging import get_logger
            get_logger().warning("dreaming enqueue failed: %s: %s", type(exc).__name__, exc)

    # 访谈结束信号：
    #   1) 模型输出了 ready 的 TOPIC_BRIEF（frontier 已空、访谈聊透）—— 正常闭环；
    #   2) 用户明确要求执行/启动工作流；
    #   3) 用户主动退出访谈（"退出/不聊了/exit" 等）—— 必须清除 active_task，
    #      否则下一轮普通问题仍被判为 grill_active、走进访谈 prompt 导致答非所问。
    #   4) 模型在回复里输出 <<GRILL_EXIT>> 标记（用户表达退出意图时的兜底信号）。
    # 注意：用户逐轮回答「是/可以/好的」是采纳推荐答案的常规动作，不能当退出，
    # 否则第一轮就退出；真正结束由 brief 完成信号或明确的退出意图决定。
    _grill_confirm_words = ("确认需求", "确认开始", "开始执行", "可以开始", "启动工作流", "就这样做", "就这样吧")
    # 用户主动退出词：宁可误退（用户可再说"grill 一下"从断点续问），不可漏退
    # （漏退会让后续所有问题持续答非所问）。访谈中用户不会把这些当"采纳推荐"的回答。
    _grill_abort_words = (
        "退出访谈", "结束访谈", "取消访谈", "停止访谈", "不聊了", "不谈了", "不弄了",
        "先不聊了", "算了不弄", "退出grill", "退出 grill", "结束grill", "结束 grill",
        "不访谈了", "不用访谈", "exit", "quit", "退出",
    )
    _user_msg_l = str(body.message or "").strip().lower()
    _grill_abort = any(w in _user_msg_l for w in _grill_abort_words)
    _grill_marked_exit = grill_mode and "<<GRILL_EXIT>>" in (reply or "")
    if _grill_marked_exit:
        # 从回复里剥掉内部标记，避免暴露给用户。
        reply = (reply or "").replace("<<GRILL_EXIT>>", "").strip()
    _grill_done = bool(_brief)  # parse_brief 仅返回 ready 的简报
    _grill_exit = (
        _grill_done or _grill_abort or _grill_marked_exit
        or any(w in str(body.message) for w in _grill_confirm_words)
        or bool(workflow_starts)
    )
    if _grill_done and grill_mode:
        # 访谈聊透：给用户一个明确的收尾，避免只显示追问后突然沉默。
        # 仅在模型没有自己请用户确认时补一句，避免重复。
        if not any(w in reply for w in ("请确认", "是否确认", "确认以上", "确认无误")):
            reply = (reply or "").rstrip() + "\n\n需求已聊透，请确认以上要点；确认后即可开始执行。"
    if grill_mode and not _grill_exit:
        # 访谈进行中：标记会话处于 grill 访谈，使下一轮回答沿用访谈 prompt（跨轮延续）。
        active_task = "grill_interview"
    elif intent_active or forced_clarification:
        active_task = intent.intent_name
    else:
        active_task = ""

    # 阶段二：生效模式 / 工作流入参澄清 / grill 访谈时，把对话级任务状态写成
    # audit_log 快照（与 chat 同事务），让下一轮补充的槽位或访谈进度在本议题内继续累积。
    # grill_active 且本轮退出访谈时也要写一次（active_task 置空）以清除旧的访谈标记。
    if intent_active or forced_clarification or grill_mode or grill_active:
        try:
            from app.services import task_state_service
            filled = intent.filled_slots()
            topic = str(
                filled.get("target_file") or filled.get("theme")
                or filled.get("title") or filled.get("symbol")
                or body.message[:80]
            )
            grill_state_out = None
            if grill_mode and not _grill_exit:
                grill_state_out = _advance_grill_state(
                    grill_state_in, body.message, reply
                )
            await task_state_service.save(
                session, task_key, active_task=active_task,
                current_topic=topic, known_slots=filled,
                pending_slots=intent.missing_slots,
                grill=grill_state_out,
                actor_ref=actor_ref, request_id=request_id,
            )
        except Exception as exc:  # noqa: BLE001 - 状态落账失败不影响主对话
            from app.core.logging import get_logger
            get_logger().warning("task_state save failed: %s: %s", type(exc).__name__, exc)

    # 复盘链路埋点：技能调用（细粒度）+ 请求级链路汇总，均 append-only，失败不影响主对话。
    try:
        from app.services import chain_trace_service as _trace
        _trace_actor = trace_actor_ref or actor_ref
        _trace_id = _trace.make_trace_id(request_id)
        _skills = _trace.collect_skills(
            message=body.message, inline_skill=inline_skill,
            declared_skills=declared_skills, custom_skill_names=_custom_skill_names,
            intent_payload=intent_payload,
        )
        await _trace.write_skill_invocations(
            session, _skills, group_id=str(body.group_id or ""),
            session_id=str(body.session_id or ""), agent_id=body.agent_id or "",
            actor_ref=_trace_actor, request_id=request_id, trace_id=_trace_id,
        )
        await _trace.write_chain_summary(
            session, message=body.message, intent=intent,
            intent_payload=intent_payload,
            intent_phase="active" if intent_active else "shadow",
            tool_names=_trace.collect_tool_names(usage),
            skills=_skills,
            workflow_ids=[str(s.get("workflow_id") or "") for s in workflow_starts],
            reply=reply,
            elapsed_ms=int((time.perf_counter() - _chain_started) * 1000),
            prompt_refs=_trace.collect_prompt_refs(usage),
            token_usage=usage.get("token_usage") or {},
            model=_trace_model, status="succeeded", error="",
            full_prompt=_trace_prompt,
            tool_results=_trace.collect_tool_results(usage),
            group_id=str(body.group_id or ""), session_id=str(body.session_id or ""),
            agent_id=body.agent_id or "", agent_name=agent_name,
            actor_ref=_trace_actor, request_id=request_id, trace_id=_trace_id,
        )
    except Exception as exc:  # noqa: BLE001 - 埋点失败不影响主对话
        from app.core.logging import get_logger
        get_logger().warning("chain trace write failed: %s: %s", type(exc).__name__, exc)

    # 绑定会话的出站同步：登录用户主动在聊天窗口发起的回复，视为同源授权，
    # 仅向该 session 绑定的钉钉会话精确投递，不进入全局 OutboundPolicy 审批流
    # （避免每次聊天回复触发审批死锁）；工作流/自动化外发仍走原策略。
    dingtalk_delivery = await _deliver_bound_dingtalk(
        session, body=body, reply=reply, actor_ref=actor_ref, request_id=request_id
    )

    await session.commit()
    return AgentChatOut(
        reply=reply, agent_id=body.agent_id, agent_name=agent_name, token_usage=usage,
        workflow_starts=workflow_starts,
        intent={
            "intent_name": intent.intent_name,
            "confidence": intent.confidence,
            "target_workflow": intent.target_workflow,
            "risk_level": intent.risk_level,
            "phase": "active" if intent_active else "shadow",
        },
        dingtalk_delivery=dingtalk_delivery,
    )


async def _deliver_bound_dingtalk(
    session, *, body, reply: str, actor_ref: str, request_id: str,
) -> dict:
    """把聊天窗口回复同步投递到已绑定的钉钉会话；未命中/失败均降级不阻断聊天。"""
    sid = str(body.session_id or "")
    if not sid or str(body.source or "") == "dingtalk" or not (reply or "").strip():
        return {}
    try:
        from app.channels.base import ChannelMessage
        from app.channels.dingtalk import channel as dingtalk_channel
        from app.repositories import audit_repo, chat_repo

        binding = await chat_repo.get_dingtalk_chat_binding(
            session, sid, actor_ref=actor_ref
        )
        if binding is None:
            return {}
        cid = str(binding["conversation_id"] or "")
        saved = await chat_repo.get_dingtalk_session_webhooks(session)
        webhook = saved.get(cid, "")
        if not webhook:
            result = None
            delivered, error = False, "no_session_webhook"
        else:
            result = await dingtalk_channel.send(
                ChannelMessage(text=reply, session_id=cid),
                options={"webhook": webhook},
                session=session, actor_ref=actor_ref, request_id=request_id,
            )
            delivered, error = bool(result.delivered), str(result.error or "")
        out = {
            "conversation_id": cid, "mode": binding["mode"],
            "delivered": delivered, "error": error,
        }
        await audit_repo.insert_audit(
            session,
            {
                "event_id": None,
                "action": "dingtalk_chat_delivery",
                "target_type": "app_config",
                "target_id": cid,
                "occurred_at": _now(),
                "before_json": json.dumps({}, ensure_ascii=False),
                "after_json": json.dumps(
                    {**out, "session_id": sid, "at": _now()}, ensure_ascii=False
                ),
                "actor_ref": actor_ref,
                "request_id": request_id,
            },
        )
        return out
    except Exception as exc:  # noqa: BLE001 - 钉钉同步失败绝不影响主聊天
        from app.core.logging import get_logger

        get_logger().warning("dingtalk bound delivery failed: %s: %s", type(exc).__name__, exc)
        return {"delivered": False, "error": f"{type(exc).__name__}: {exc}"}


async def get_history(
    session, group_id: str, *, chat_session_id: str = "", limit: int = 500,
    actor_ref: str = "",
):
    """从 audit_log 读回主聊天/群聊历史（零新增表，事实源=写入侧审计行）。

    chat_session_id 非空时只返回该单聊会话的消息（含其触发的工作流卡片），
    防止多个 ai_session 共用 ungrouped 桶时串台。
    """
    from app.repositories import audit_repo
    from app.schemas.agent_catalog import AgentChatHistoryOut, AgentChatMessageOut

    gid = str(group_id or "ungrouped")
    size = max(1, min(int(limit or 500), 1000))
    rows = await audit_repo.list_group_chat_history(
        session, gid, limit=size, actor_ref=actor_ref,
        chat_session_id=str(chat_session_id or ""),
    )
    messages: list[AgentChatMessageOut] = []
    # 同一 run 的卡片会随状态推进多次 append（待审批→进行中→完成）；
    # 读回时只保留每个 run 最新的一张，避免历史里残留过期的"待审批"。
    card_index_by_run: dict[str, int] = {}
    approval_index: dict[str, int] = {}
    for row in rows:
        raw = audit_repo.chat_message_payload(row)
        if chat_session_id and str(raw.get("session_id") or "") != chat_session_id:
            continue  # 单聊会话隔离：不展示其它 session 的消息/卡片
        role = _normalize_chat_role(raw.get("role"))
        is_user = role == "user"
        card = raw.get("workflow_card")
        card = card if isinstance(card, dict) else None
        approval = raw.get("approval_card")
        approval = approval if isinstance(approval, dict) else None
        msg = AgentChatMessageOut(
            role="user" if is_user else "assistant",
            text=str(raw.get("text") or ""),
            at=str(raw.get("at") or row.occurred_at or ""),
            agent_id="" if is_user else str(raw.get("agent_id") or ""),
            agent_name="" if is_user else str(raw.get("agent_name") or role),
            image=str(raw.get("image") or "") if is_user else None,
            file=raw.get("file") if is_user else None,
            workflow_card=card,
            approval_card=approval,
            source=str(raw.get("source") or ""),
            source_conversation_id=str(raw.get("source_conversation_id") or ""),
            source_user_name=str(raw.get("source_user_name") or ""),
        )
        run_id = str((card or {}).get("run_id") or "")
        approval_id = str((approval or {}).get("approval_id") or "")
        if run_id and run_id in card_index_by_run:
            messages[card_index_by_run[run_id]] = msg  # 原位替换为最新状态
            continue
        if approval_id and approval_id in approval_index:
            messages[approval_index[approval_id]] = msg
            continue
        if run_id:
            card_index_by_run[run_id] = len(messages)
        if approval_id:
            approval_index[approval_id] = len(messages)
        messages.append(msg)
    return AgentChatHistoryOut(group_id=gid, messages=messages, total=len(messages))


async def agent_catalog_prompt(session, agent_id: str) -> tuple[str, str]:
    """复用目录 service 的解析（延迟导入避免循环依赖）。"""
    from app.services.agent_catalog_service import resolve_agent_prompt
    return await resolve_agent_prompt(session, agent_id)


async def agent_catalog_capabilities(session, agent_id: str) -> list[str] | None:
    """返回 agent 声明的工具名；未指定 agent 时返回 None 表示使用默认全集。"""
    if not agent_id:
        return None
    from app.services import agent_catalog_service
    out = await agent_catalog_service.get_agent_config(session, agent_id)
    return out.tools if out else None


async def agent_catalog_skills(session, agent_id: str) -> list[str]:
    """返回 agent 显式声明的技能名（如 wechat-publisher）；未指定返回空。

    技能默认不挂载：只有 agent 配置里显式勾选的技能才会进入 tool-calling 门禁，
    避免公众号发布等高风险能力被默认开放。
    """
    if not agent_id:
        return []
    from app.services import agent_catalog_service
    out = await agent_catalog_service.get_agent_config(session, agent_id)
    return list(out.skills) if out else []
