"""B09 · 审计数据访问（gate_approval / audit_log 仅 INSERT 与查询，不暴露改删）。

9.3.5 应用层保证：audit_log / gate_approval 的 append-only 由服务层约束，
本 repo 只提供 INSERT 与 SELECT；不提供 UPDATE / DELETE（B11 断言禁改禁删）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from models.gate_approval import GateApproval
from models.mission import Mission


async def list_pending_gates(
    session: AsyncSession, *, exclude_mission_ids: set[int] | None = None
) -> list[Mission]:
    """跨议题聚合待人工审批项：gate_open==1，按开门时间（updated_at）倒序。

    只读查询；待处理态来自 mission.gate_open（gate_approval 无 pending 行）。
    """
    stmt = select(Mission).where(Mission.gate_open == 1)
    if exclude_mission_ids:
        stmt = stmt.where(Mission.id.notin_(exclude_mission_ids))
    stmt = stmt.order_by(Mission.updated_at.desc(), Mission.id.desc())
    return list((await session.execute(stmt)).scalars().all())


async def insert_gate_approval(session: AsyncSession, data: dict) -> GateApproval:
    ga = GateApproval(
        mission_id=data["mission_id"],
        plan_item_code=data["plan_item_code"],
        level=data["level"],
        impact_scope=data["impact_scope"],
        dod_snapshot=data["dod_snapshot"],
        dep_state=data["dep_state"],
        decision=data["decision"],
        decided_at=data["decided_at"],
        actor_ref=data.get("actor_ref"),
        reason=data.get("reason"),
    )
    session.add(ga)
    await session.flush()
    return ga


async def insert_audit(session: AsyncSession, data: dict) -> AuditLog:
    audit = AuditLog(
        mission_id=data.get("mission_id"),
        action=data["action"],
        target_type=data["target_type"],
        occurred_at=data["occurred_at"],
        target_id=data.get("target_id"),
        before_json=data.get("before_json"),
        after_json=data.get("after_json"),
        actor_ref=data.get("actor_ref"),
        request_id=data.get("request_id"),
    )
    session.add(audit)
    await session.flush()
    return audit


async def list_gate_approvals(session: AsyncSession, mission_id: int) -> list[GateApproval]:
    stmt = (
        select(GateApproval)
        .where(GateApproval.mission_id == mission_id)
        .order_by(GateApproval.decided_at)
    )
    return list((await session.execute(stmt)).scalars().all())


def _payload(row: AuditLog) -> dict:
    raw = row.after_json
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


async def list_flow_summaries(
    session: AsyncSession, mission_ids: list[int]
) -> dict[int, dict]:
    """批量取每个议题最近一轮 Flow 的状态与验收结论（历史列表只读查询）。

    按审计 id 升序归并，同一议题后来的行覆盖先前的行；只读、不新增表。
    """
    if not mission_ids:
        return {}
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id.in_(mission_ids),
            AuditLog.target_type == "mission_flow",
            AuditLog.action.in_(("mission_flow_completed", "mission_flow_verdict")),
        ).order_by(AuditLog.id)
    )).scalars().all()
    out: dict[int, dict] = {}
    for r in rows:
        p = _payload(r)
        d = out.setdefault(r.mission_id, {})
        if r.action == "mission_flow_completed":
            d.update({
                "flow_id": str(p.get("flow_id") or ""),
                "flow_status": str(p.get("status") or ""),
                "steps_done": p.get("steps_done", 0),
            })
        else:
            d.update({
                "verdict_status": str(p.get("status") or ""),
                "verdict_summary": str(p.get("summary") or ""),
            })
    return out


async def sum_token_usage(
    session: AsyncSession, mission_id: int
) -> dict:
    """从 agent_run_* 审计行聚合某议题的 token 用量（#6 成本采集，只读）。

    返回 {prompt_tokens, completion_tokens, total_tokens, calls, collected}；
    collected=False 表示本议题从未采到用量，不得展示为 0 消耗。
    """
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.mission_id == mission_id,
            AuditLog.target_type == "agent_run",
            AuditLog.action.like("agent_run_%"),
        ).order_by(AuditLog.id)
    )).scalars().all()
    out = {
        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
        "calls": 0, "collected": False,
    }
    for r in rows:
        payload = _payload(r)
        usage = payload.get("token_usage")
        if not isinstance(usage, dict):
            continue
        out["collected"] = True
        out["calls"] += 1
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = usage.get(key, 0)
            out[key] += int(value) if isinstance(value, (int, float)) else 0
    return out


async def set_mission_archived(
    session: AsyncSession, mission_id: int, *, archived: bool,
    actor_ref: str = "", request_id: str = "",
) -> AuditLog:
    """议题逻辑删除：只追加一条生命周期审计行，绝不改删历史行。"""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return await insert_audit(session, {
        "mission_id": mission_id,
        "action": "mission_archived" if archived else "mission_unarchived",
        "target_type": "mission_lifecycle",
        "target_id": str(mission_id),
        "occurred_at": now,
        "before_json": json.dumps(
            {"archived": not archived}, ensure_ascii=False
        ),
        "after_json": json.dumps(
            {"mission_id": mission_id, "archived": archived, "at": now},
            ensure_ascii=False,
        ),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def mission_audit_count(session: AsyncSession, mission_id: int) -> int:
    return int((await session.execute(
        select(func.count(AuditLog.id)).where(AuditLog.mission_id == mission_id)
    )).scalar_one())


async def mission_gate_count(session: AsyncSession, mission_id: int) -> int:
    return int((await session.execute(
        select(func.count(GateApproval.id)).where(GateApproval.mission_id == mission_id)
    )).scalar_one())


async def missions_with_history(session: AsyncSession) -> set[int]:
    """有审计或闸门决策记录的议题 id：这些议题不可物理删除。"""
    audit_ids = (await session.execute(
        select(AuditLog.mission_id).where(AuditLog.mission_id.isnot(None)).distinct()
    )).scalars().all()
    gate_ids = (await session.execute(
        select(GateApproval.mission_id).distinct()
    )).scalars().all()
    return {int(x) for x in [*audit_ids, *gate_ids] if x is not None}


async def archived_mission_ids(session: AsyncSession) -> set[int]:
    """按审计流水归并出当前已归档的议题 id（后行覆盖前行）。"""
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "mission_lifecycle",
            AuditLog.action.in_(("mission_archived", "mission_unarchived")),
        ).order_by(AuditLog.id)
    )).scalars().all()
    state: dict[int, bool] = {}
    for r in rows:
        if r.mission_id is not None:
            state[int(r.mission_id)] = r.action == "mission_archived"
    return {mid for mid, archived in state.items() if archived}
