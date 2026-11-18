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

from agent.runtime import mission_flow
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.repositories import audit_repo, mission_repo
from app.schemas.delivery import DeliveryRecordOut, TokenUsageOut
from app.schemas.mission import (
    EventLogOut,
    MissionListItem,
    MissionListOut,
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
    # 同一事务内复制 B05 基线；前端 confirm / advance 才有 plan_item 可读写。
    await mission_repo.ensure_baseline(session, mission.id)
    await session.commit()
    await session.refresh(mission)
    return MissionOut.model_validate(_mission_dict(mission))


async def get_mission(session: AsyncSession, mission_id: int) -> MissionOut:
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    return MissionOut.model_validate(_mission_dict(mission))


async def list_missions(
    session: AsyncSession, limit: int = 50, offset: int = 0
) -> MissionListOut:
    """历史提案列表：mission 标量 + 最近一轮 Flow 结论，一次查两张既有表。"""
    limit = min(max(int(limit), 1), 100)
    offset = max(int(offset), 0)
    archived = await audit_repo.archived_mission_ids(session)
    with_history = await audit_repo.missions_with_history(session)
    rows = await mission_repo.list_recent(session, limit, offset, archived)
    total = await mission_repo.count(session, archived)
    summaries = await audit_repo.list_flow_summaries(session, [m.id for m in rows])
    items = []
    for m in rows:
        s = summaries.get(m.id, {})
        items.append(MissionListItem(
            id=m.id, topic=m.topic, stage=m.stage, max_stage=m.max_stage,
            verified=m.verified, created_at=m.created_at, updated_at=m.updated_at,
            flow_id=str(s.get("flow_id") or ""),
            flow_status=str(s.get("flow_status") or ""),
            verdict_status=str(s.get("verdict_status") or ""),
            verdict_summary=str(s.get("verdict_summary") or ""),
            steps_done=int(s.get("steps_done") or 0),
            delete_mode="hard" if m.id not in with_history else "soft",
        ))
    return MissionListOut(items=items, total=total, limit=limit, offset=offset)


async def get_delivery_record(
    session: AsyncSession, mission_id: int
) -> DeliveryRecordOut:
    """#6 交付记录：requirement_id 别名 + 最近一轮结论 + Step4 派发 + token 用量。

    全部来自既有审计事实源，不新增表；无编排 / 无用量时如实给空态，不伪造。
    """
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    summaries = await audit_repo.list_flow_summaries(session, [mission_id])
    s = summaries.get(mission_id, {})
    usage = await audit_repo.sum_token_usage(session, mission_id)

    dispatch: list[dict] = []
    try:
        # read() 最近一轮带 steps（read_all() 的轮次摘要不带），Step4 artifact 用 tasks。
        data = await mission_flow.read(session, mission_id)
        for step in data.get("steps") or []:
            if int(step.get("step_no", 0)) != 4:
                continue
            artifact = step.get("artifact") or {}
            for item in artifact.get("tasks") or []:
                if isinstance(item, dict):
                    dispatch.append({
                        "code": str(item.get("code") or ""),
                        "status": str(item.get("status") or ""),
                    })
    except Exception:  # noqa: BLE001 - 交付视图只读，审计格式差异不得阻断导出
        dispatch = []

    return DeliveryRecordOut(
        requirement_id=mission.id,
        mission_id=mission.id,
        topic=mission.topic,
        flow_id=str(s.get("flow_id") or ""),
        flow_status=str(s.get("flow_status") or ""),
        verdict_status=str(s.get("verdict_status") or ""),
        verdict_summary=str(s.get("verdict_summary") or ""),
        steps_done=int(s.get("steps_done") or 0),
        dispatch=dispatch,
        token_usage=TokenUsageOut.model_validate(usage),
        created_at=mission.created_at,
    )


async def delete_mission(
    session: AsyncSession, mission_id: int, *,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """按 Joe 拍板分流：从未编排且无审计/闸门记录 → 物理删除；否则 → 软删除。

    安全边界：audit_log 是 RESTRICT 外键且 append-only，gate_approval 同样是 append-only；
    只要二者任一有行，物理删会销毁证据或被数据库拒绝，必须走归档审计。
    """
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    audit_n = await audit_repo.mission_audit_count(session, mission_id)
    gate_n = await audit_repo.mission_gate_count(session, mission_id)
    if audit_n == 0 and gate_n == 0:
        await mission_repo.delete_physical(session, mission)
        await session.commit()
        return {"mission_id": mission_id, "mode": "hard"}
    await audit_repo.set_mission_archived(
        session, mission_id, archived=True,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return {"mission_id": mission_id, "mode": "soft"}


async def archive_mission(
    session: AsyncSession, mission_id: int, *, archived: bool = True,
    actor_ref: str = "", request_id: str = "",
) -> bool:
    """逻辑删除议题：只追加 lifecycle 审计行，mission 与其它表数据原样保留。

    物理删除被 audit_log 的 RESTRICT 外键与 append-only 红线禁止；
    这里用「后行覆盖前行」的审计归并表达状态，直链 GET /missions/{id}
    仍可只读访问，便于追溯（不造假、不销毁证据）。
    """
    if await mission_repo.get(session, mission_id) is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    await audit_repo.set_mission_archived(
        session, mission_id, archived=archived,
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return True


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
