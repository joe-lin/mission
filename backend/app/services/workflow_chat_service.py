"""聊天 ↔ 工作流桥接：工具启动 / worker 推进 / 终态回推聊天卡片。

零新增表：卡片是 audit_log 的 group_chat_turn 行，after_json.workflow_card
携带 workflow_id/run_id/status/node_id，前端据此渲染可审批卡片；历史读回
API 原样透传该字段。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime.workflow_engine import StaleWorkflowStateError, engine
from app.repositories import audit_repo
from app.schemas.workflow import WorkflowRunState
from models.audit_log import AuditLog
from tools.akshare_loader import normalize_symbols

TERMINAL_STATUSES = ("succeeded", "failed", "cancelled", "rejected")

# 只有「聊天窗口触发」的 run 才回推聊天卡片。管理页/API 直接启动的 run 不带此标记。
CHAT_SOURCE_KEY = "workflow_chat_source"
CHAT_SOURCE_VALUE = "chat"


def is_chat_source(inputs: dict | None) -> bool:
    """判断 run 是否来自聊天窗口（含 CLI 走 launch 的显式 chat 投递）。"""
    return str((inputs or {}).get(CHAT_SOURCE_KEY) or "") == CHAT_SOURCE_VALUE
_STATUS_TEXT = {
    "running": "工作流执行中",
    "waiting": "等待人工审批",
    "succeeded": "工作流已完成",
    "failed": "工作流执行失败",
    "cancelled": "工作流已取消",
    "rejected": "工作流已驳回",
}


def _now() -> str:
    # 毫秒精度：同一秒内的多条聊天消息 / 工作流卡片需要稳定排序（见 test_chat_time_millisecond_precision）。
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _dicts(items) -> list[dict]:
    return [
        x.model_dump() if hasattr(x, "model_dump") else dict(x)
        for x in (items or [])
    ]


async def get_run_state_with_id(
    session: AsyncSession, run_id: str,
) -> tuple[WorkflowRunState, int] | None:
    """读取 run 的最新状态快照及其投影行 id（乐观并发校验用）。"""
    row = (await session.execute(
        select(AuditLog)
        .where(AuditLog.action == "workflow_run_state")
        .where(AuditLog.target_type == "workflow_run")
        .where(AuditLog.target_id == run_id)
        .order_by(AuditLog.id.desc())
        .limit(1)
    )).scalars().first()
    if row is None:
        return None
    data = audit_repo.chat_message_payload(row)
    try:
        return WorkflowRunState.model_validate(data.get("state") or {}), int(row.id)
    except (ValueError, TypeError):
        return None


async def get_run_state(session: AsyncSession, run_id: str) -> WorkflowRunState | None:
    """读取 run 的最新状态快照（audit_log append-only，取最后一条）。"""
    found = await get_run_state_with_id(session, run_id)
    return found[0] if found else None


def build_card(state: WorkflowRunState, *, title: str = "") -> dict:
    """从 run 状态构造聊天卡片载荷。"""
    nodes = _dicts(state.node_states)
    waiting = next((n for n in nodes if n.get("status") == "waiting"), None)
    node_id = str(waiting.get("node_id") or "") if waiting else ""
    events = _dicts(state.events)
    last_event = ""
    for ev in reversed(events):
        name = str(ev.get("event") or "")
        if name and name != "run_started":
            last_event = name
            break
    summary = _STATUS_TEXT.get(state.status, f"状态：{state.status}")
    if node_id:
        summary += f"（节点 {node_id}）"
    review = {}
    for ev in reversed(events):
        if ev.get("event") == "gate_waiting" and (not node_id or ev.get("node_id") == node_id):
            data = ev.get("review")
            if isinstance(data, dict):
                review = data
            break
    feedback = str((state.approval_feedback or {}).get(node_id) or "") if node_id else ""
    return {
        "workflow_id": state.workflow_id,
        "run_id": state.run_id,
        "status": state.status,
        "title": title or state.workflow_id,
        "node_id": node_id,
        "summary": summary,
        "last_event": last_event,
        "approved": list(state.approved or []),
        "rejected": list(state.rejected or []),
        "review": review,
        "feedback": feedback,
    }


async def post_card(
    session: AsyncSession, state: WorkflowRunState, *, group_id: str = "",
    chat_session_id: str = "", actor_ref: str = "", request_id: str = "",
    title: str = "", text: str = "",
) -> dict:
    """把一条工作流卡片写进聊天（复用 group_chat_turn 写入约定）。"""
    gid = str(group_id or state.session_id or "ungrouped")
    card = build_card(state, title=title)
    at = _now()
    after = {
        "at": at, "group_id": gid, "agent_id": "", "agent_name": "Mission",
        "session_id": str(chat_session_id or ""),
        "role": "assistant", "text": text or card["summary"],
        "workflow_card": card,
    }
    await audit_repo.insert_audit(session, {
        "event_id": state.event_id or None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": at,
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })
    await session.commit()
    return card


async def _result_already_posted(session: AsyncSession, run_id: str) -> bool:
    """判断该 run 的最终结论是否已经回推到聊天（幂等去重）。

    注意 after_json 是 JSONText 类型，其 bind 守卫会校验查询参数是否为合法 JSON，
    因此不能用 LIKE/contains 传局部字符串；改为取出聊天行在 Python 侧解析判断。
    """
    rows = (await session.execute(
        select(AuditLog.after_json)
        .where(AuditLog.action == "group_chat_turn")
        .where(AuditLog.target_type == "group_chat")
    )).scalars().all()
    for raw in rows:
        try:
            data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except (ValueError, TypeError):
            continue
        if str((data or {}).get("workflow_result_for") or "") == run_id:
            return True
    return False


def _final_result_text(state: WorkflowRunState) -> str:
    """取终态可回推文本：优先 feedback 节点，其次最后一个成功 agent 节点。"""
    nodes = _dicts(state.node_states)
    feedback = next(
        (n for n in nodes if n.get("node_id") == "feedback" and n.get("status") == "succeeded"),
        None,
    )
    target = feedback
    if target is None:
        succeeded = [n for n in nodes if n.get("status") == "succeeded" and n.get("output")]
        target = succeeded[-1] if succeeded else None
    return str((target or {}).get("output") or "").strip()


async def post_final_result(
    session: AsyncSession, state: WorkflowRunState, *, group_id: str = "",
    chat_session_id: str = "", actor_ref: str = "", request_id: str = "",
    title: str = "",
) -> bool:
    """工作流终态时把结论正文回推到聊天（带卡片），幂等；返回是否实际写入。"""
    if state.status not in TERMINAL_STATUSES:
        return False
    if await _result_already_posted(session, state.run_id):
        return False
    result_text = _final_result_text(state)
    card = build_card(state, title=title)
    at = _now()
    summary = _STATUS_TEXT.get(state.status, f"状态：{state.status}")
    # 成功时正文即结论；无结论正文仍写终态卡并带 workflow_result_for，
    # 保证 _result_already_posted 幂等去重，不会被后续状态卡覆盖成矛盾文案。
    # 失败时正文前仍带状态说明，便于用户一眼识别。
    text = (
        (result_text or summary) if state.status == "succeeded"
        else f"{summary}\n\n{result_text}".strip()
    )
    after = {
        "at": at, "group_id": str(group_id or state.session_id or "ungrouped"),
        "agent_id": "", "agent_name": "Mission",
        "session_id": str(chat_session_id or ""),
        "role": "assistant", "text": text,
        "workflow_card": card, "workflow_result_for": state.run_id,
    }
    await audit_repo.insert_audit(session, {
        "event_id": state.event_id or None,
        "action": "group_chat_turn", "target_type": "group_chat",
        "target_id": str(group_id or state.session_id or "ungrouped"),
        "occurred_at": at,
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id,
    })
    await session.commit()
    return True


async def _post_status_if_needed(
    session: AsyncSession, state: WorkflowRunState, *, group_id: str = "",
    chat_session_id: str = "", actor_ref: str = "", request_id: str = "",
) -> bool:
    """终态但结论正文未回推时，补一张状态卡，保证聊天里终态可见（幂等）。"""
    if await _result_already_posted(session, state.run_id):
        return False
    await post_card(session, state, group_id=group_id, chat_session_id=chat_session_id,
                    actor_ref=actor_ref, request_id=request_id)
    return True


async def launch(
    session: AsyncSession, *,     workflow_id: str, request: str, symbol: str = "",
    skills: list[str] | None = None, intent: dict | None = None,
    attachments: dict | None = None,

    group_id: str = "", chat_session_id: str = "", actor_ref: str = "",
    request_id: str = "", mode: str = "live",
) -> dict:
    """从聊天启动工作流：登记 run + outbox，写启动卡片，唤醒 worker。"""
    from app.api.v1.workflow import _resolve_definition
    from app.services import event_worker, outbox_service

    definition = await _resolve_definition(session, workflow_id, prefer_builtin=True)
    run_id = uuid.uuid4().hex[:16]
    clean_skills = [str(s).strip() for s in (skills or []) if str(s or "").strip()]
    payload_data = {
        "request": str(request or ""),
        "chat_session_id": str(chat_session_id or ""),
        CHAT_SOURCE_KEY: CHAT_SOURCE_VALUE,
    }
    if clean_skills:
        # 结构化技能意图随 run 持久化：worker 按波次推进时复用 state.inputs，
        # 执行节点据此把技能正文注入 prompt（见 _real_agent_handler）。
        payload_data["skills"] = clean_skills
    if isinstance(intent, dict) and intent:
        # 统一意图信封随 run 持久化，default 工作流 intent 节点据此补全执行细节。
        payload_data["intent"] = intent
    # 入口校验：拒绝混合/无法识别/超额标的，统一归一化为规范代码列表，
    # 防止「闪迪 SNDK, NVDA」这类原串进入脚本并触发全市场查表或误调 A 股接口。
    raw_symbol = str(symbol or "").strip()
    if not raw_symbol and isinstance(intent, dict):
        raw_symbol = str(intent.get("symbol") or "").strip()
        if not raw_symbol and isinstance(intent.get("symbols"), (list, tuple)):
            raw_symbol = ", ".join(str(x or "") for x in intent["symbols"])
    symbols: list[str] = []
    if raw_symbol:
        symbols, issues = normalize_symbols(raw_symbol)
        if issues:
            raise ValueError("工作流启动失败：" + "；".join(issues))
        payload_data["symbol"] = ", ".join(symbols)
        payload_data["symbols"] = symbols
    if isinstance(attachments, dict) and attachments:
        payload_data["attachments"] = attachments
    state = await engine.start(
        session, definition, workflow_id, inputs=payload_data,
        actor_ref=actor_ref, request_id=request_id, run_id=run_id,
        session_id=group_id, mode=mode,
    )
    await outbox_service.enqueue(
        session, topic="workflow_advance", task_id=f"run-{run_id}", run_id=run_id,
        payload_data={
            "workflow_id": workflow_id, "run_id": run_id, "mode": mode,
            "input": payload_data, "group_id": group_id,
            "chat_session_id": str(chat_session_id or ""),
        },
        idempotency_key=f"run:{run_id}",
        actor_ref=actor_ref, request_id=request_id,
    )
    await post_card(
        session, state, group_id=group_id, chat_session_id=chat_session_id,
        actor_ref=actor_ref, request_id=request_id, title=definition.name,
        text=f"已启动工作流「{definition.name}」，正在执行…",
    )
    event_worker.notify()
    return {
        "run_id": run_id, "workflow_id": workflow_id,
        "status": state.status, "title": definition.name,
    }


async def advance(
    session: AsyncSession, task: dict, *, actor_ref: str = "", request_id: str = "",
) -> dict:
    """消费 workflow_advance：推进一步并把最新状态回推聊天。"""
    from app.api.v1.workflow import _definition_for_state

    payload = task.get("payload") if isinstance(task.get("payload"), dict) else {}
    run_id = str(payload.get("run_id") or "")
    workflow_id = str(payload.get("workflow_id") or "")
    group_id = str(payload.get("group_id") or "")
    chat_session_id = str(payload.get("chat_session_id") or "")
    # 后台 Worker 调用 dispatch 时不会带登录态 actor_ref；沿用 outbox 任务入队时
    # 保存的发起者，保证运行状态投影与聊天卡片归属同一用户，避免长连接推进后
    # 在按 actor_ref 隔离的列表/历史中出现「聊天有卡片、实例页看不到」的分叉。
    effective_actor = str(actor_ref or task.get("actor_ref") or "")
    if not run_id or not workflow_id:
        return {"skipped": "missing run_id/workflow_id"}
    found = await get_run_state_with_id(session, run_id)
    if found is None:
        return {"skipped": "run not found"}
    state, base_state_id = found
    # 只给聊天窗口触发的 run 回推卡片；管理页/API 启动的 run 不写聊天消息。
    run_inputs = payload.get("input") if isinstance(payload.get("input"), dict) else {}
    chat_source = is_chat_source(run_inputs) or is_chat_source(state.inputs)
    if state.status in TERMINAL_STATUSES or state.status == "waiting":
        if chat_source:
            if state.status in TERMINAL_STATUSES:
                posted = await post_final_result(
                    session, state, group_id=group_id, chat_session_id=chat_session_id,
                    actor_ref=effective_actor, request_id=request_id,
                )
                card_posted = posted or await _post_status_if_needed(
                    session, state, group_id=group_id, chat_session_id=chat_session_id,
                    actor_ref=effective_actor, request_id=request_id,
                )
            else:
                await post_card(session, state, group_id=group_id,
                                chat_session_id=chat_session_id,
                                actor_ref=effective_actor, request_id=request_id)
                card_posted = True
        return {"status": state.status, "advanced": False, "card_posted": bool(chat_source)}
    definition = await _definition_for_state(session, state)
    # live 启动已放开绑定票据门禁：聊天触发与画布/API 启动的无票据 live 运行
    # 按显式策略派生一次性 live 授权，避免到 agent/agent_flow 节点才报
    # 「缺少绑定审批票据」；显式携带 execution_approval_ref 的运行仍走绑定校验。
    unbound_live = bool(payload.get("rerun_unbound")) or not bool(state.execution_approval_ref)
    try:
        state = await engine.run(
            session, definition, state, workflow_id=workflow_id,
            inputs=run_inputs or {}, actor_ref=effective_actor, request_id=request_id,
            expected_state_id=base_state_id,
            rerun_unbound=unbound_live,
        )
    except StaleWorkflowStateError:
        # 另一个 Worker 已推进同一 run：丢弃本次过期推进，也不回推卡片，
        # 防止聊天卡片与实例页状态再次分叉。
        return {"status": "stale", "advanced": False, "card_posted": False}
    if chat_source:
        if state.status in TERMINAL_STATUSES:
            posted = await post_final_result(
                session, state, group_id=group_id, chat_session_id=chat_session_id,
                actor_ref=effective_actor, request_id=request_id, title=definition.name,
            )
            if not posted:
                await _post_status_if_needed(
                    session, state, group_id=group_id, chat_session_id=chat_session_id,
                    actor_ref=effective_actor, request_id=request_id,
                )
        else:
            await post_card(
                session, state, group_id=group_id, chat_session_id=chat_session_id,
                actor_ref=effective_actor, request_id=request_id, title=definition.name,
            )
    return {"status": state.status, "advanced": True, "card_posted": bool(chat_source)}


async def apply_gate_decision(
    session: AsyncSession, *, workflow_id: str, run_id: str, node_id: str,
    decision: str, reason: str = "", actor_ref: str = "", request_id: str = "",
    decision_id: str = "",
) -> dict | None:
    """一句话决策小卡驱动 human_gate：写闸门决策并入队推进后续节点。

    与 /decision 端点共用 WorkflowEngine.approve() 与 definition_snapshot 解析，
    只处理确实停在该闸门 waiting 的运行，重复点击由幂等键与状态检查挡住。
    """
    if not (workflow_id and run_id and node_id):
        return None
    from app.api.v1.workflow import _definition_for_state
    from app.repositories import chat_repo
    from app.services import outbox_service

    row = await chat_repo.latest_workflow_run(session, run_id)
    if row is None:
        return None
    data = chat_repo.payload(row)
    try:
        state = WorkflowRunState.model_validate(data.get("state") or {})
    except (ValueError, TypeError):
        return None
    if state.workflow_id != workflow_id or state.status != "waiting":
        return None
    waiting_at = next(
        (e.get("at", "") for e in reversed(state.events)
         if e.get("event") == "gate_waiting" and e.get("node_id") == node_id),
        "",
    )
    if not waiting_at:
        return None
    definition = await _definition_for_state(session, state)
    receipt = {
        "run_id": run_id, "workflow_id": workflow_id, "node_id": node_id,
        "decision": decision, "reason": reason, "scope": "once",
        "modified_args": {},
        "context_id": f"{run_id}:{node_id}:{waiting_at}",
        "actor_ref": actor_ref, "request_id": request_id,
        "decision_id": decision_id,
    }
    state = await engine.approve(
        session, state, node_id, decision, workflow_id=workflow_id,
        definition=definition, reason=reason, scope="once",
        actor_ref=actor_ref, request_id=request_id, expected_state_id=int(row.id),
    )
    await chat_repo.insert_workflow_decision_receipt(
        session, run_id, workflow_id, receipt,
        event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
    )
    token = uuid.uuid4().hex[:8]
    await outbox_service.enqueue(
        session, topic="workflow_advance",
        task_id=f"decision-gate-{run_id}-{node_id}-{token}",
        run_id=run_id,
        payload_data={
            "workflow_id": workflow_id, "run_id": run_id,
            "mode": state.mode, "input": {},
            "rerun_unbound": not bool(state.execution_approval_ref),
            "approval_ref": state.approval_ref,
            "execution_approval_ref": state.execution_approval_ref,
        },
        idempotency_key=f"decision-gate:{run_id}:{node_id}:{decision_id or token}",
        event_id=state.event_id, actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return {"status": state.status, "state": state.model_dump(), "receipt": receipt}
