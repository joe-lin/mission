"""议题（mission）业务逻辑（B07）。

承载业务规则与编排：
- 乐观锁：update 前校验 version，冲突抛 ConflictError（409）。
- 追加事件为 append-only，且对 kind / tm 做前置校验，避免把 DB CHECK 异常泄漏为 500。
- 多步写入在 service 内 commit，统一事务边界。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.repositories import mission_repo
from app.schemas.mission import (
    EventLogOut,
    MissionOut,
    MissionReconcileOut,
    PlanItemOut,
    TaskRuntimeOut,
)

_EVENT_KINDS = ("info", "ok", "warn", "gate")
_TM_RE = re.compile(r"^\d{2}:\d{2}$")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _mission_dict(m: object) -> dict:
    return {
        "id": m.id,
        "version": m.version,
        "topic": m.topic,
        "budget": m.budget,
        "deadline": m.deadline,
        "forbid": m.forbid,
        "roles": m.roles_json,
        "stage": m.stage,
        "max_stage": m.max_stage,
        "clock": m.clock,
        "exec_step": m.exec_step,
        "seq": m.seq,
        "gate_open": m.gate_open,
        "gate_done": m.gate_done,
        "gate_manual": m.gate_manual,
        "verified": m.verified,
        "auto": m.auto,
        "auto_running": m.auto_running,
        "auto_paused_by_gate": m.auto_paused_by_gate,
        "auto_steps": m.auto_steps,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }


def _plan_item_dict(p: object) -> dict:
    return {
        "id": p.id,
        "mission_id": p.mission_id,
        "code": p.code,
        "seq": p.seq,
        "title": p.title,
        "type": p.type,
        "deps": p.deps_json,
        "dod": p.dod,
        "level": p.level,
        "agent": p.agent,
        "fail_strategy": p.fail_strategy,
        "is_parallel": p.is_parallel,
        "is_on": p.is_on,
        "version": p.version,
    }


def _task_runtime_dict(t: object) -> dict:
    return {
        "id": t.id,
        "mission_id": t.mission_id,
        "plan_item_id": t.plan_item_id,
        "status": t.status,
        "progress": t.progress,
        "note": t.note,
        "out_count": t.out_count,
        "updated_at": t.updated_at,
        "version": t.version,
    }


def _event_dict(e: object) -> dict:
    return {
        "id": e.id,
        "mission_id": e.mission_id,
        "seq": e.seq,
        "tm": e.tm,
        "kind": e.kind,
        "tx": e.tx,
        "created_at": e.created_at,
        "version": e.version,
    }


async def create_mission(session: AsyncSession, data: dict) -> MissionOut:
    mission = await mission_repo.create(session, data)
    await session.commit()
    await session.refresh(mission)
    return MissionOut.model_validate(_mission_dict(mission))


async def get_mission(session: AsyncSession, mission_id: int) -> MissionOut:
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    return MissionOut.model_validate(_mission_dict(mission))


async def update_mission(
    session: AsyncSession, mission_id: int, data: dict, expected_version: int
) -> MissionOut:
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    if mission.version != expected_version:
        raise ConflictError(
            f"版本冲突：服务端版本 {mission.version}，客户端携带 {expected_version}，请刷新后重试"
        )
    await mission_repo.update(session, mission, data)
    await session.commit()
    await session.refresh(mission)
    return MissionOut.model_validate(_mission_dict(mission))


async def append_event(session: AsyncSession, mission_id: int, data: dict) -> EventLogOut:
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    kind = data["kind"]
    if kind not in _EVENT_KINDS:
        raise ValidationError(f"kind 必须为 {_EVENT_KINDS} 之一")
    tm = data["tm"]
    m = _TM_RE.match(tm)
    if not m:
        raise ValidationError("tm 必须为 HH:MM 格式")
    hh, mm = int(tm[:2]), int(tm[3:5])
    if hh > 23 or mm > 59:
        raise ValidationError("tm 超出范围（时 00-23，分 00-59）")
    ev = await mission_repo.append_event(session, mission_id, data)
    await session.commit()
    await session.refresh(ev)
    return EventLogOut.model_validate(_event_dict(ev))


async def reconcile(session: AsyncSession, mission_id: int) -> MissionReconcileOut:
    result = await mission_repo.get_reconcile(session, mission_id)
    if result is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    mission, pis, trs, evs = result
    return MissionReconcileOut(
        mission=MissionOut.model_validate(_mission_dict(mission)),
        plan_items=[PlanItemOut.model_validate(_plan_item_dict(p)) for p in pis],
        task_runtimes=[TaskRuntimeOut.model_validate(_task_runtime_dict(t)) for t in trs],
        event_logs=[EventLogOut.model_validate(_event_dict(e)) for e in evs],
        reconciled_at=_now(),
    )
