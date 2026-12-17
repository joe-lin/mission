"""事件收件箱服务（event-centric 精简版）。

列表从 event 表读取；处理过程明细从 event_action_log 读取（单一事实源），
不再跨 audit_log / workflow_run_state / gate_approval 拼装。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.repositories import event_action_repo, event_case_repo, event_repo


def _case_dict(row) -> dict[str, Any]:
    return {
        "event_id": row.event_id, "label": row.label, "note": row.note,
        "operator": row.operator, "rule_versions": row.rule_versions,
        "agent_id": row.agent_id, "cwd": row.cwd,
        "version": int(row.version or 1),
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def _event_dict(row) -> dict[str, Any]:
    return {
        "key": row.event_id,
        "event_id": row.event_id,
        "source": row.source,
        "type": row.type,
        "subject": row.subject,
        "link": row.link,
        "tx": row.tx,
        "status": row.status,
        "resolved": bool(row.resolved),
        "overdue": False,
        "processed": row.status != "pending",
        "session_id": row.session_id or "",
        "agent_id": row.agent_id or "",
        "attempts": int(row.attempts or 0),
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


async def list_inbox(
    session: AsyncSession, *, status: str = "all", source: str = "",
    search: str = "", page: int = 1, page_size: int = 20,
) -> dict[str, Any]:
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    # 分页与总数下推 SQL：只取当页 page_size 行 + 一次 count，
    # 不再拉 20000 行大字段到 Python 切片（首屏 30s 超时根因）。
    total = await event_repo.count_events(
        session, status=status, source=source, search=search,
    )
    page_rows = await event_repo.list_events(
        session, status=status, source=source, search=search,
        limit=page_size, offset=(page - 1) * page_size,
    )
    return {
        "items": [_event_dict(r) for r in page_rows],
        "total": total,
        "status": status,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


async def timeline(session: AsyncSession, *, key: str, limit: int = 500) -> dict[str, Any]:
    row = await event_repo.get_event(session, key)
    if row is None:
        raise NotFoundError(f"event {key} 不存在")
    steps = await event_action_repo.timeline(session, key, limit=limit)
    return {
        "event_key": key,
        "status": row.status,
        "events": steps,
    }


async def why(session: AsyncSession, *, event_key: str = "", limit: int = 20) -> dict[str, Any]:
    """按 append-only 账本还原一轮任务：规则版本、派活、执行、终态。"""
    from sqlalchemy import select
    from models.event import Event

    if event_key:
        row = await event_repo.get_event(session, event_key)
        rows = [row] if row else []
    else:
        rows = list((await session.execute(
            select(Event).order_by(Event.id.desc()).limit(limit)
        )).scalars().all())
    if not rows:
        return {"rounds": []}
    rounds = []
    for row in rows:
        steps = await event_action_repo.timeline(session, row.event_id, limit=500)
        dispatch = [s for s in steps if s.get("action") == "dispatch" and s.get("status") == "succeeded"]
        rule_versions = sorted({str((s.get("detail") or {}).get("rules_version", "")) for s in dispatch if (s.get("detail") or {}).get("rules_version")})
        rounds.append({
            "event_id": row.event_id,
            "source": row.source, "type": row.type, "subject": row.subject,
            "status": row.status, "agent_id": row.agent_id,
            "dedupe_key": row.dedupe_key, "graph_hops": row.graph_hops,
            "parent_event_id": row.parent_event_id,
            "rule_versions": rule_versions,
            "steps": [{"action": s.get("action"), "status": s.get("status"),
                       "at": s.get("at"), "detail": s.get("detail")} for s in steps],
        })
    return {"rounds": rounds}


async def change_status(
    session: AsyncSession, *, key: str, status: str, reason: str = "",
    actor_ref: str = "",
) -> dict[str, Any]:
    """人工状态变更：同时写 event 状态与 event_action_log 打点。"""
    valid = {"pending", "processing", "done", "failed", "dropped"}
    if status not in valid:
        from app.core.errors import BadRequestError
        raise BadRequestError(f"非法状态: {status}")
    row = await event_repo.get_event(session, key)
    if row is None:
        raise NotFoundError(f"event {key} 不存在")
    previous = row.status
    await event_repo.set_status(session, key, status)
    await event_action_repo.record(
        session, event_id=key, action="status_change",
        actor_type="human", actor_ref=actor_ref or "user",
        status="succeeded",
        detail={"from": previous, "to": status, "reason": reason},
    )
    return {"key": key, "status": status, "previous": previous}


async def mark_case(
    session: AsyncSession, *, key: str, label: str, note: str = "",
    operator: str = "",
) -> dict[str, Any]:
    """标记事件为 goodcase/badcase；快照规则版本/agent/目录供规则优化。"""
    from app.core.errors import ValidationError
    if label not in ("goodcase", "badcase"):
        raise ValidationError("label 必须是 goodcase 或 badcase")
    event = await event_repo.get_event(session, key)
    if event is None:
        raise NotFoundError(f"event {key} 不存在")

    # 从时间线快照当前规则版本 / agent / cwd（append-only 账本）。
    steps = await event_action_repo.timeline(session, key, limit=500)
    rule_versions: list[str] = []
    agent_id = event.agent_id or ""
    cwd = ""
    for s in steps:
        detail = s.get("detail") or {}
        rv = detail.get("rules_version")
        if rv and str(rv) not in rule_versions:
            rule_versions.append(str(rv))
        if detail.get("agent_id") and not agent_id:
            agent_id = str(detail["agent_id"])
        if detail.get("cwd") and not cwd:
            cwd = str(detail["cwd"])
    row = await event_case_repo.upsert(
        session, event_id=key, label=label, note=note, operator=operator,
        rule_versions=",".join(rule_versions), agent_id=agent_id, cwd=cwd,
    )
    await event_action_repo.record(
        session, event_id=key, action="case_mark",
        actor_type="human", actor_ref=operator or "user", status="succeeded",
        detail={"label": label, "note": note[:500], "version": row.version},
    )
    return _case_dict(row)


async def get_case(session: AsyncSession, *, key: str) -> dict[str, Any] | None:
    row = await event_case_repo.get(session, key)
    return _case_dict(row) if row else None


async def cases(
    session: AsyncSession, *, label: str = "", search: str = "",
) -> dict[str, Any]:
    # 统计始终基于未筛选标签的全量结果，避免切到 goodcase/badcase 后
    # all/badcase 等计数被当前筛选集误算成 0。
    all_rows = await event_case_repo.list_cases(session, label="", search=search)
    if label in ("goodcase", "badcase"):
        rows = [r for r in all_rows if r.label == label]
    else:
        rows = all_rows
    items = []
    for row in rows:
        item = _case_dict(row)
        event = await event_repo.get_event(session, row.event_id)
        if event:
            item["subject"] = event.subject
            item["source"] = event.source
            item["type"] = event.type
            item["status"] = event.status
            item["created_at"] = event.created_at
        items.append(item)
    counts = {
        "all": len(all_rows),
        "goodcase": sum(1 for r in all_rows if r.label == "goodcase"),
        "badcase": sum(1 for r in all_rows if r.label == "badcase"),
    }
    return {"items": items, "counts": counts}
