"""议题（mission）数据访问（B07）。

设计要点：
- 不引入 ORM relationship，reconcile 用 4 条按 mission_id FK 索引的独立查询，
  避免 N+1，也不改动 models（关系定义留待后续 ADR）。
- 写操作集中在 create / update / append_event，统一在 service 层事务内调用。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime
from models.event_log import EventLog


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


async def get(session: AsyncSession, mission_id: int) -> Mission | None:
    stmt = select(Mission).where(Mission.id == mission_id)
    res = await session.execute(stmt)
    return res.scalars().first()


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
