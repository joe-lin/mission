"""群聊 @agent 单轮问答（零新增表：审计行 event_id=None + target_type='group_chat'）。

- 无 @（agent_id 空）→ Mission 普通聊天口径。
- 有 @（agent_id 非空）→ 注入该角色人设（内置 registry / 自定义快照）。
- 前端带 window（近期群消息），后端截断 12 条；回复与身份一起返回。
- 每轮写两条审计（user + agent），带 group_id/mention/agent_id 供前端按群隔离。
"""
from __future__ import annotations

import re
import time

from agent.runtime import chat_agent
from app.schemas.agent_catalog import AgentChatIn, AgentChatOut
from app.contracts import get_memory_provider

# @all 时同一议题会被多位角色各请求一次；短 TTL 缓存让整轮只联网检索一次。
_STOCK_DATA_CACHE: dict[str, tuple[float, str]] = {}
_STOCK_DATA_TTL_S = 45


def _now() -> str:
    # 毫秒精度：同一秒内的多条消息（user/agent/工作流卡片）需要稳定排序。
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _extract_symbol_fallback(text: str) -> str:
    """从 Agent 回复里提取 6 位 A 股代码，补工具漏填的 symbol。"""
    m = re.search(r"\b(\d{6})\b", str(text or ""))
    return m.group(1) if m else ""


def _window(body: AgentChatIn) -> list[dict]:
    out: list[dict] = []
    for m in (body.window or [])[-12:]:
        role = str(m.get("role") or "user")
        text = str(m.get("text") or "")
        if text:
            out.append({"role": role, "text": text})
    return out


def _attachment_hint(body: AgentChatIn, *, image_path: str = "") -> str:
    """附件标记：SDK 链路只给文字提示；CLI 链路额外给出已落盘的本地路径。"""
    tags: list[str] = []
    if body.image:
        tags.append("一张图片")
    if body.file:
        tags.append(f"文件「{body.file.name}」")
    if not tags:
        return ""
    if image_path:
        return (
            f"\n（本条消息附带{'和'.join(tags)}；图片已保存到本地路径 {image_path}，"
            "请直接使用可用工具读取并分析它，不要以无法查看为由拒绝；"
            "工具确实不可用时请说明具体原因。）"
        )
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
    from roles.registry import STOCK_INVESTMENT_ROLES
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
) -> AgentChatOut:
    memory_text = await get_memory_provider().recall_text(session, body.message)

    persona, agent_name = "", ""
    if body.agent_id:
        persona, agent_name = await agent_catalog_prompt(session, body.agent_id)
    if not agent_name:
        agent_name = "Mission"

    try:
        model_name = str(chat_agent.llm_service.describe().get("model") or "")
    except Exception:  # noqa: BLE001
        model_name = ""

    # CLI 绑定要先解析：只有走 CLI 才把图片落盘并追加工具执行许可。
    from app.services import agent_adapter_service, attachment_service
    adapter_id, adapter_config = await agent_adapter_service.resolve(session, body.agent_id)

    image_path = ""
    if adapter_id and body.image and body.mode == "live":
        image_path = attachment_service.save_image(body.image)
    try:
        user_message = (
            body.message + _attachment_hint(body, image_path=image_path)
            + _stock_data_block(body)
        )
        if persona and body.roundtable:
            # 多人同题评判：注入该角色的专属视角锚点，并要求针对群内他人发言做差异化回应。
            from app.services.agent_catalog_service import resolve_agent_lens
            lens = resolve_agent_lens(body.agent_id)
            prompt = chat_agent.build_roundtable_prompt(
                user_message, persona, agent_name, lens, _window(body), memory_text
            )
        elif persona:
            prompt = chat_agent.build_agent_chat_prompt(
                user_message, persona, agent_name, _window(body), memory_text
            )
        else:
            prompt = chat_agent.build_plain_chat_prompt(
                user_message, model_name, _window(body), memory_text
            )
        if adapter_id:
            # 人设要求严格守职责边界；用户明确点名工具任务时放开，但不允许编造结果。
            prompt += (
                "\n\n【工具执行许可】用户明确要求读取图片、执行命令或联网检索时，"
                "请直接使用你可用的工具完成；不要以角色职责或缺乏上下文为由拒绝，"
                "也不要编造未经验证的结果；工具确实不可用时说明具体原因。"
            )

        declared_tools = await agent_catalog_capabilities(session, body.agent_id)
        declared_skills = await agent_catalog_skills(session, body.agent_id)
        # 聊天时临时选用的技能（如前端 slash 指令 /wechat-publisher）也纳入声明。
        inline_skill = str(getattr(body, "skill", "") or "").strip()
        if inline_skill and inline_skill not in declared_skills:
            declared_skills = [*declared_skills, inline_skill]
        reply, _brief, usage = await chat_agent.run(
            prompt, body.mode, allow_brief=False, use_tools=True,
            declared_tools=declared_tools, declared_skills=declared_skills,
            adapter_id=adapter_id, adapter_config=adapter_config,
        )
    finally:
        if image_path:
            attachment_service.remove(image_path)
    usage = dict(usage or {})

    # Plan A · SDK 即时写入补丁（Plan B 第 2 层）：模型主动 memory_write 的意图
    # 由本层真正落库；CLI adapter 路径无 capture，靠下方 enqueue 的 Dreaming 补。
    pending_writes = usage.get("memory_writes") or []
    if pending_writes:
        from app.schemas.memory import MemoryEntry
        for raw in pending_writes:
            try:
                entry = MemoryEntry.model_validate({
                    **raw, "at": (raw.get("at") or _now()),
                })
                await get_memory_provider().upsert_entry(
                    session, entry, actor_ref=actor_ref, request_id=request_id,
                )
            except Exception as exc:  # noqa: BLE001 - 单条失败不影响主对话
                from app.core.logging import get_logger
                get_logger().warning(
                    "memory_write persist failed: %s: %s", type(exc).__name__, exc
                )

    # 工作流启动意图：工具只捕获；实际创建 run 延后到 user/agent 审计写入之后，
    # 保证聊天历史顺序为「用户 → 回复 → 工作流卡片」。
    workflow_starts = usage.get("workflow_starts") or []

    at = _now()
    base = {
        "at": at, "group_id": body.group_id, "agent_id": body.agent_id,
        "agent_name": agent_name, "session_id": str(body.session_id or ""),
    }
    attachments = {
        "image": body.image,
        "file": body.file.model_dump() if body.file else None,
    }
    # 群聊审计：event_id=None（不挂议题，绝不与单聊 mix），target_type=group_chat，
    # after 带 group_id/mention/agent_id 供前端按群过滤。零新增表。
    from app.repositories import audit_repo
    import json

    gid = body.group_id or "ungrouped"
    for role, text in (("user", body.message), (agent_name, reply)):
        after = {**base, "role": role, "text": text}
        if role == "user":
            after.update(attachments)
        await audit_repo.insert_audit(session, {
            "event_id": None,
            "action": "group_chat_turn",
            "target_type": "group_chat",
            "target_id": gid,
            "occurred_at": at,
            "before_json": json.dumps({}, ensure_ascii=False),
            "after_json": json.dumps(after, ensure_ascii=False),
            "actor_ref": actor_ref,
            "request_id": request_id,
        })

    # 对话已落账：此时再启动工作流并回推卡片，历史顺序才是 user → agent → card。
    if workflow_starts and str(body.mode or "") == "live":
        from app.services import workflow_chat_service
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
                    group_id=str(raw.get("group_id") or body.group_id or ""),
                    chat_session_id=str(body.session_id or ""),
                    actor_ref=actor_ref, request_id=request_id,
                )
            except Exception as exc:  # noqa: BLE001 - 启动失败不影响主对话
                from app.core.logging import get_logger
                get_logger().warning(
                    "start_workflow launch failed: %s: %s", type(exc).__name__, exc
                )

    from agent.runtime import tool_registry
    from app.repositories import chat_repo
    for call in usage.get("tool_calls") or []:
        name = str(call.get("name") or call.get("tool_name") or "")
        if not name:
            continue
        manifest = tool_registry.get_manifest(name, "tool")
        await chat_repo.insert_tool_call_audit(
            session, event_id=None, run_id="", agent_id=body.agent_id or "main",
            tool_name=name, version=manifest.version if manifest else "",
            request_id=request_id, actor_ref=actor_ref,
            invocation_id=str(call.get("id") or ""),
            status="failed" if call.get("error") else "succeeded",
            error=str(call.get("error") or ""),
        )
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

    await session.commit()
    return AgentChatOut(
        reply=reply, agent_id=body.agent_id, agent_name=agent_name, token_usage=usage,
        workflow_starts=workflow_starts,
    )


async def get_history(
    session, group_id: str, *, chat_session_id: str = "", limit: int = 500,
):
    """从 audit_log 读回主聊天/群聊历史（零新增表，事实源=写入侧审计行）。

    chat_session_id 非空时只返回该单聊会话的消息（含其触发的工作流卡片），
    防止多个 ai_session 共用 ungrouped 桶时串台。
    """
    from app.repositories import audit_repo
    from app.schemas.agent_catalog import AgentChatHistoryOut, AgentChatMessageOut

    gid = str(group_id or "ungrouped")
    size = max(1, min(int(limit or 500), 1000))
    rows = await audit_repo.list_group_chat_history(session, gid, limit=size)
    messages: list[AgentChatMessageOut] = []
    # 同一 run 的卡片会随状态推进多次 append（待审批→进行中→完成）；
    # 读回时只保留每个 run 最新的一张，避免历史里残留过期的"待审批"。
    card_index_by_run: dict[str, int] = {}
    for row in rows:
        raw = audit_repo.chat_message_payload(row)
        if chat_session_id and str(raw.get("session_id") or "") != chat_session_id:
            continue  # 单聊会话隔离：不展示其它 session 的消息/卡片
        role = str(raw.get("role") or "user")
        is_user = role == "user"
        card = raw.get("workflow_card")
        card = card if isinstance(card, dict) else None
        msg = AgentChatMessageOut(
            role="user" if is_user else "assistant",
            text=str(raw.get("text") or ""),
            at=str(raw.get("at") or row.occurred_at or ""),
            agent_id="" if is_user else str(raw.get("agent_id") or ""),
            agent_name="" if is_user else str(raw.get("agent_name") or role),
            image=str(raw.get("image") or "") if is_user else None,
            file=raw.get("file") if is_user else None,
            workflow_card=card,
        )
        run_id = str((card or {}).get("run_id") or "")
        if run_id and run_id in card_index_by_run:
            messages[card_index_by_run[run_id]] = msg  # 原位替换为最新状态
            continue
        if run_id:
            card_index_by_run[run_id] = len(messages)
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
