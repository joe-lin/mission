"""副作用审计仓库（append-only，event_id 逻辑分区）。"""
from __future__ import annotations

import json
from sqlalchemy import String, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog


def _payload(row: AuditLog) -> dict:
    raw = row.after_json
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


async def insert_audit(
    session: AsyncSession, data: dict, *, max_depth: int = 8, max_str: int = 4000,
) -> AuditLog:
    from app.core.ownership import LEGACY_UNOWNED, owner_ref_for
    from app.core.principal import principal_scope
    from app.core.redaction import redact_json

    from app.core.audit_hash import compute_row_hash, latest_row_hash, latest_version

    actor_ref = str(data.get("actor_ref") or "").strip()
    principal = principal_scope.current()
    owner_ref = str(data.get("owner_ref") or "").strip() or owner_ref_for(principal, actor_ref)
    visibility = str(data.get("visibility") or "private").strip().lower()
    org_id = str(data.get("org_id") or (principal.org_id if principal else "") or "").strip()
    team_id = str(data.get("team_id") or (principal.team_id if principal else "") or "").strip()
    prev_hash = await latest_row_hash(session)
    fields = {
        "version": await latest_version(session) + 1,
        "event_id": data.get("event_id"),
        "action": data["action"],
        "target_type": data["target_type"],
        "occurred_at": data["occurred_at"],
        "target_id": data.get("target_id"),
        "before_json": redact_json(data.get("before_json"), max_depth=max_depth, max_str=max_str),
        "after_json": redact_json(data.get("after_json"), max_depth=max_depth, max_str=max_str),
        "actor_ref": data.get("actor_ref"),
        "request_id": data.get("request_id"),
        "owner_ref": owner_ref or LEGACY_UNOWNED,
        "org_id": org_id or None,
        "team_id": team_id or None,
        "visibility": visibility or "private",
    }
    row = AuditLog(**fields, prev_hash=prev_hash, row_hash=compute_row_hash(fields, prev_hash))
    session.add(row)
    await session.flush()
    return row


async def list_for_event(
    session: AsyncSession, event_id: str, *, actions: tuple[str, ...] = (),
    limit: int = 500,
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.event_id == event_id)
    if actions:
        stmt = stmt.where(AuditLog.action.in_(actions))
    stmt = stmt.order_by(AuditLog.id).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def list_by_action(
    session: AsyncSession, action: str, *, limit: int = 500,
) -> list[AuditLog]:
    rows = (await session.execute(
        select(AuditLog).where(AuditLog.action == action)
        .order_by(AuditLog.id).limit(limit)
    )).scalars().all()
    return list(rows)


async def list_group_chat_history(
    session: AsyncSession, group_id: str, *, limit: int = 500,
    actor_ref: str = "", chat_session_id: str = "",
) -> list[AuditLog]:
    """按群读回主聊天历史（最近 limit 条，按时间正序）。

    写入侧约定见 agent_chat_service.chat：action=group_chat_turn、
    target_type=group_chat、target_id=group_id or 'ungrouped'。
    主聊天（ungrouped）传 actor_ref 时只返回该用户的消息；群聊保持共享。
    chat_session_id 非空时在 SQL 侧先按 after_json.session_id 过滤再 limit，
    避免共享 ungrouped 桶里其它会话/卡片先占满 limit 导致本会话消息被截断。
    """
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == "group_chat_turn")
        .where(AuditLog.target_type == "group_chat")
        .where(AuditLog.target_id == group_id)
    )
    if group_id == "ungrouped" and actor_ref:
        # 与 chat_repo._scoped_stmt 口径一致：本人记录 + 历史全局记录（actor_ref 为空）。
        # Worker/系统回推的卡片若未带 actor_ref，也应可见，避免出现「卡片丢失」。
        stmt = stmt.where(or_(
            AuditLog.actor_ref == actor_ref,
            AuditLog.actor_ref == "",
            AuditLog.actor_ref.is_(None),
        ))
    if chat_session_id:
        # after_json 是 TEXT，写入侧一律 json.dumps 默认分隔（'"session_id": "xxx"'）。
        # 用带 JSON 引号与冒号的精确片段做参数化 contains，SQLite / PostgreSQL 同口径，
        # 避免 SQLAlchemy cast(JSON) 在 SQLite 下生成不带 '$.' 前缀的 json_extract 路径。
        fragment = '"session_id": ' + json.dumps(chat_session_id, ensure_ascii=False)
        # cast 到 String 是必要的：after_json 的 JSONText 类型会对绑定参数做 JSON 合法性校验，
        # 直接 contains(片段) 会把片段当成待写入 JSON 而抛错。
        stmt = stmt.where(cast(AuditLog.after_json, String).contains(fragment, autoescape=True))
    stmt = stmt.order_by(AuditLog.id.desc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return list(reversed(rows))


async def list_group_conversations(
    session: AsyncSession, *, prefix: str = "dingtalk:", limit: int = 50,
) -> list[dict]:
    """按 target_id 聚合群聊会话（action=group_chat_turn），返回最新消息预览。

    群聊共享语义（与 list_group_chat_history 口径一致）：不按 owner 过滤。
    用于前端「群聊」列表：未绑定 chat session 的钉钉对话也在这里回查。
    """
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == "group_chat_turn")
        .where(AuditLog.target_type == "group_chat")
        .where(AuditLog.target_id.like(f"{prefix}%"))
        .order_by(AuditLog.id.desc())
        .limit(max(1, min(int(limit or 50), 200)) * 20)
    )
    rows = (await session.execute(stmt)).scalars().all()
    agg: dict[str, dict] = {}
    for row in rows:  # id 倒序：每组首次出现即最新一条
        gid = str(row.target_id or "")
        g = agg.setdefault(gid, {
            "id": gid, "preview": "", "last_user_text": "", "last_at": "", "messages": 0,
        })
        g["messages"] += 1
        if not g["last_at"]:
            g["last_at"] = str(row.occurred_at or "")
        data = _payload(row)
        text = str(data.get("text") or "")
        if not g["preview"]:
            g["preview"] = text[:120]
        if data.get("role") == "user" and not g["last_user_text"]:
            g["last_user_text"] = text[:120]
    out = sorted(agg.values(), key=lambda x: str(x["last_at"]), reverse=True)
    for g in out:
        if g["last_user_text"]:
            g["preview"] = g["last_user_text"]
    return out[:max(1, min(int(limit or 50), 200))]


def chat_message_payload(row: AuditLog) -> dict:
    """解析聊天审计行的 after_json 载荷，供历史读回复用。"""
    return _payload(row)


async def list_chain_traces(
    session: AsyncSession, *, action: str = "chat_chain_summary",
    trace_id: str = "", actor_ref: str = "", since: str = "", until: str = "",
    limit: int = 100,
) -> list[AuditLog]:
    """复盘查询：按 action 读链路审计行，支持 trace_id / 用户 / 时间过滤。

    - actor_ref 非空时按用户隔离（系统默认行 actor_ref 为空也可见）。
    - since/until 是 occurred_at 字符串（格式 YYYY-MM-DD HH:MM:SS[.mmm]），闭区间。
    - 按 id 倒序取最近 limit 条（审计事实源无更新，id 即时序）。
    """
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == action)
        .where(AuditLog.target_type == "chain_trace")
    )
    if trace_id:
        # 汇总行用 target_id=trace_id；技能行用 target_id=技能名、trace_id 在载荷里，
        # 二者都带 request_id=trace_id，故同时匹配两列以覆盖所有链路行。
        stmt = stmt.where(
            (AuditLog.target_id == trace_id) | (AuditLog.request_id == trace_id)
        )
    if actor_ref:
        stmt = stmt.where(AuditLog.actor_ref == actor_ref)
    if since:
        stmt = stmt.where(AuditLog.occurred_at >= since)
    if until:
        stmt = stmt.where(AuditLog.occurred_at <= until)
    stmt = stmt.order_by(AuditLog.id.desc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return list(rows)


async def list_trace_rows(
    session: AsyncSession, trace_id: str, *, limit: int = 500,
) -> list[AuditLog]:
    """按统一 timeline 投影取一次请求的全部细粒度审计行（单一关联口径）。"""
    from app.core.timeline_projection import list_timeline_rows
    return await list_timeline_rows(session, trace_id=trace_id, limit=limit)


def payload_of(row: AuditLog) -> dict:
    """解析任意审计行的 after_json，供 API 层组装复盘结果。"""
    return _payload(row)


async def latest_case_labels(
    session: AsyncSession, *, actor_ref: str = "", trace_ids: list[str] | None = None,
    label: str = "", limit: int = 500,
) -> dict[str, dict]:
    """取每条链路的最新标记（append-only 的末条即当前标记）。

    返回 {trace_id: payload}。actor_ref 非空时按用户隔离。
    """
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == "case_label")
        .where(AuditLog.target_type == "chain_trace")
    )
    if actor_ref:
        stmt = stmt.where(AuditLog.actor_ref == actor_ref)
    if trace_ids is not None:
        if not trace_ids:
            return {}
        stmt = stmt.where(AuditLog.target_id.in_(list(trace_ids)))
    stmt = stmt.order_by(AuditLog.id.desc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    out: dict[str, dict] = {}
    for row in rows:
        tid = str(row.target_id or "")
        if tid in out:
            continue
        payload = _payload(row)
        if label and payload.get("label") != label:
            continue
        out[tid] = payload
    return out


async def list_case_labels(
    session: AsyncSession, *, actor_ref: str = "", label: str = "",
    limit: int = 200,
) -> list[AuditLog]:
    """列出案例标记行（按 id 倒序，末条在前），支持 label / 用户过滤。"""
    stmt = (
        select(AuditLog)
        .where(AuditLog.action == "case_label")
        .where(AuditLog.target_type == "chain_trace")
    )
    if actor_ref:
        stmt = stmt.where(AuditLog.actor_ref == actor_ref)
    stmt = stmt.order_by(AuditLog.id.desc()).limit(limit * 3)
    rows = (await session.execute(stmt)).scalars().all()
    # label 存在 after_json，需在 Python 过滤并按 trace_id 去重（取最新）。
    seen: set[str] = set()
    out: list[AuditLog] = []
    for row in rows:
        tid = str(row.target_id or "")
        if tid in seen:
            continue
        payload = _payload(row)
        if label and payload.get("label") != label:
            continue
        seen.add(tid)
        out.append(row)
        if len(out) >= limit:
            break
    return out
