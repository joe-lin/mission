"""议题（mission）数据访问（B07）。

设计要点：
- 不引入 ORM relationship，reconcile 用 4 条按 mission_id FK 索引的独立查询，
  避免 N+1，也不改动 models（关系定义留待后续 ADR）。
- 写操作集中在 create / update / append_event，统一在 service 层事务内调用。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.mission import Mission
from models.plan_item import PlanItem
from models.exec_step import ExecStep
from models.task_runtime import TaskRuntime
from models.event_log import EventLog

from db.baseline import PLAN, EXEC


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def create(session: AsyncSession, data: dict) -> Mission:
    now = _now()
    roles = data.get("roles", [])
    roles_json = roles if isinstance(roles, str) else json.dumps(roles, ensure_ascii=False)
    mission = Mission(
        topic=data["topic"],
        budget=data["budget"],
        deadline=data["deadline"],
        forbid=data.get("forbid"),
        roles_json=roles_json,
        stage=data.get("stage", 1),
        max_stage=data.get("max_stage", 1),
        clock=data.get("clock", 542),
        exec_step=data.get("exec_step", 0),
        seq=1,
        created_at=now,
        updated_at=now,
    )
    session.add(mission)
    await session.flush()
    return mission


async def ensure_baseline(session: AsyncSession, mission_id: int) -> int:
    """新建议题复制 B05 事实基线（plan_item + exec_step），返回新增行数。

    幂等：该议题已有任一 plan_item 则直接返回 0。此前 seed 只给 mission_id=1
    建基线，前端新建议题在后端是空壳，导致 confirm 全 skipped、/advance 无
    task_runtime 可写——「前后端数据真实交互」的硬阻塞。基线唯一事实源在
    db/baseline.py，与 seed / frontend fixtures 逐字一致。
    """
    exists = (
        await session.execute(
            select(PlanItem.id).where(PlanItem.mission_id == mission_id).limit(1)
        )
    ).first()
    if exists:
        return 0

    for (s, c, t, ty, deps, dod, lv, ag, par, fail) in PLAN:
        session.add(PlanItem(
            mission_id=mission_id, seq=s, code=c, title=t, type=ty,
            deps_json=deps, dod=dod, level=lv, agent=ag,
            is_parallel=1 if par else 0, is_on=1, fail_strategy=fail,
        ))
    for (no, k, lt, g, ak, alt) in EXEC:
        session.add(ExecStep(
            mission_id=mission_id, step_no=no, kind=k, log_text=lt, gate=g,
            upd_json=None, alt_kind=ak, alt_log_text=alt,
        ))
    await session.flush()
    return len(PLAN) + len(EXEC)


async def get(session: AsyncSession, mission_id: int) -> Mission | None:
    stmt = select(Mission).where(Mission.id == mission_id)
    res = await session.execute(stmt)
    return res.scalars().first()


async def list_recent(
    session: AsyncSession, limit: int = 50, offset: int = 0,
    exclude_ids: set[int] | None = None,
) -> list[Mission]:
    """历史提案列表：按 id 倒序分页；已逻辑删除（归档）的议题不返回。"""
    stmt = select(Mission)
    if exclude_ids:
        stmt = stmt.where(Mission.id.notin_(exclude_ids))
    stmt = stmt.order_by(Mission.id.desc()).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all())


async def count(session: AsyncSession, exclude_ids: set[int] | None = None) -> int:
    stmt = select(func.count(Mission.id))
    if exclude_ids:
        stmt = stmt.where(Mission.id.notin_(exclude_ids))
    return int((await session.execute(stmt)).scalar_one())


async def delete_physical(session: AsyncSession, mission: Mission) -> None:
    """物理删议题行（其它业务表由 DB CASCADE 处理）。

    调用方必须先确认该议题没有任何 audit_log / gate_approval 行：它们是
    append-only 事实源，且 audit_log.mission_id 是 RESTRICT 外键。
    """
    await session.delete(mission)
    await session.flush()


async def update(session: AsyncSession, mission: Mission, data: dict) -> None:
    for k, v in data.items():
        if k == "roles" and not isinstance(v, str):
            v = json.dumps(v, ensure_ascii=False)
        setattr(mission, k, v)
    mission.version = mission.version + 1
    mission.updated_at = _now()
    await session.flush()


async def append_event(session: AsyncSession, mission_id: int, data: dict) -> EventLog:
    seq_stmt = (
        select(EventLog.seq)
        .where(EventLog.mission_id == mission_id)
        .order_by(EventLog.seq.desc())
        .limit(1)
    )
    cur = (await session.execute(seq_stmt)).scalars().first()
    next_seq = (cur or 0) + 1
    ev = EventLog(
        mission_id=mission_id,
        seq=next_seq,
        tm=data["tm"],
        kind=data["kind"],
        tx=data["tx"],
        created_at=_now(),
    )
    session.add(ev)
    await session.flush()
    return ev


async def get_reconcile(session: AsyncSession, mission_id: int):
    """一次拉齐 mission + plan_item + task_runtime + event_log（服务端为事实源）。

    返回 (mission, plan_items, task_runtimes, event_logs)；mission 不存在返回 None。
    """
    mission = await get(session, mission_id)
    if mission is None:
        return None
    pi = (
        await session.execute(
            select(PlanItem)
            .where(PlanItem.mission_id == mission_id)
            .order_by(PlanItem.seq)
        )
    ).scalars().all()
    tr = (
        await session.execute(
            select(TaskRuntime).where(TaskRuntime.mission_id == mission_id)
        )
    ).scalars().all()
    ev = (
        await session.execute(
            select(EventLog)
            .where(EventLog.mission_id == mission_id)
            .order_by(EventLog.seq)
        )
    ).scalars().all()
    return mission, list(pi), list(tr), list(ev)
