"""B08 · 执行推进业务逻辑（服务端复刻 FR-13 / BR-13 授权拦截 + 三级失败处置）。

推进模型：mission.exec_step 从 0 推进到 8，每步读 exec_step 表的 writes（upd_json；
B05 seed 当前为 None，用 EXEC_WRITES 兜底，prd.md 2.5 复刻），按任务 code 回写
task_runtime 的 status/progress，受 FR-13 拦截；并写 event_log 与 audit_log（只 INSERT）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.repositories import execution_repo, mission_repo
from app.schemas.execution import AdvanceResult
from app.schemas.mission import EventLogOut
from models.mission import Mission
from models.task_runtime import TaskRuntime

# prd.md 2.5 复刻的 8 步 writes（exec_step.upd_json 在 B05 seed 中为 None，此处兜底；
# 若 seed 补全 upd_json 则优先用 DB 值）。任务 code → [status, progress]。
EXEC_WRITES: dict[int, dict] = {
    1: {"P1": ["running", 25], "P2": ["running", 22], "P3": ["queued", 0], "P4": ["queued", 0], "P5": ["queued", 0]},
    2: {"P1": ["done", 100]},
    3: {"P3": ["blocked", 18]},
    4: {"P3": ["running", 45], "P4": ["running", 30]},
    5: {"P2": ["done", 100], "P3": ["done", 100]},
    6: {"P5": ["review", 80]},
    7: {"P4": ["done", 100], "P5": ["done", 100]},
    8: {},
}

# 三级失败处置文案（plan_item.fail_strategy：重试 / 转人工）。
_FAIL_NOTE = {
    "重试": "主 Agent 按失败策略自动重试",
    "转人工": "已转人工接管，记为未完成项",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _mission_dict(m: Mission) -> dict:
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


def _note_for(status: str) -> str:
    return {
        "queued": "等待主 Agent 派发",
        "assigned": "已派发",
        "running": "执行中",
        "review": "等待人工授权",
        "blocked": "阻塞，等待处置",
        "done": "已完成",
        "escalated": "已转人工，记为未完成项",
    }.get(status, "")


def _parse_writes(upd_json: Optional[str]) -> dict:
    if not upd_json:
        return {}
    try:
        data = json.loads(upd_json)
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _advance_tm(clock: int, step_no: int) -> str:
    total = clock + step_no
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


async def _snapshot(session: AsyncSession, mission_id: int) -> str:
    mission = await mission_repo.get(session, mission_id)
    trs = (
        await session.execute(
            select(TaskRuntime).where(TaskRuntime.mission_id == mission_id)
        )
    ).scalars().all()
    return json.dumps(
        {
            "mission": _mission_dict(mission),
            "task_runtimes": [
                {
                    "plan_item_id": t.plan_item_id,
                    "status": t.status,
                    "progress": t.progress,
                    "out_count": t.out_count,
                }
                for t in trs
            ],
        },
        ensure_ascii=False,
    )


async def _log_blocked(session: AsyncSession, mission_id: int, mission: Mission) -> bool:
    """FR-13 日志层拦截判定：gate_done=0 或 external 任务已 escalated。"""
    if mission.gate_done == 0:
        return True
    ext_pi = await execution_repo.get_external_plan_item(session, mission_id)
    if ext_pi is None:
        return False
    ext_tr = await execution_repo.get_task_runtime(session, mission_id, ext_pi.id)
    return ext_tr is not None and ext_tr.status == "escalated"


def _apply_write(session, tr, pi, status, progress, mission, events, now) -> None:
    """复刻前端 applyWrite + FR-13 拦截 + 三级失败处置。"""
    if tr.status == "escalated":
        # BR-06 / FR-05：escalated 拒绝后续自动推进
        events.append({"kind": "warn", "tx": f"{pi.code} 已转人工接管，主 Agent 不再自动推进"})
        return
    if pi.level == "external" and mission.gate_done == 0 and status == "done":
        # FR-13：仅跳过该任务的 upd 项，STEP 照常推进、其余任务正常回写
        events.append({"kind": "warn", "tx": "未获授权的外部动作不得标记完成"})
        return
    tr.status = status
    tr.progress = progress
    tr.note = _note_for(status)
    tr.out_count = 1 if status == "done" else tr.out_count
    tr.updated_at = now
    # 三级失败处置：失败态（blocked / escalated）按 fail_strategy 追加日志
    if status in ("blocked", "escalated") and pi.fail_strategy in _FAIL_NOTE:
        tr.note = f"{_note_for(status)}；{_FAIL_NOTE[pi.fail_strategy]} {pi.code}"
        events.append({"kind": "warn", "tx": f"{_FAIL_NOTE[pi.fail_strategy]} {pi.code}"})
    session.add(tr)


async def advance(session: AsyncSession, mission_id: int) -> AdvanceResult:
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")

    # FR-06：闸门 2 打开时「推进执行」不可用（无操作，明确告知前端）
    if mission.gate_open == 1:
        return AdvanceResult(mission=_mission_dict(mission), advanced=False, reason="gate_open")
    # 8 步已尽
    if mission.exec_step >= 8:
        return AdvanceResult(mission=_mission_dict(mission), advanced=False, reason="completed")

    now = _now()
    step_no = mission.exec_step + 1
    step = await execution_repo.get_exec_step(session, mission_id, step_no)
    writes = _parse_writes(step.upd_json if step else None) or EXEC_WRITES.get(step_no, {})

    before = await _snapshot(session, mission_id)

    events: list[dict] = []
    for code, payload in writes.items():
        status, progress = payload[0], payload[1]
        pi = await execution_repo.get_plan_item_by_code(session, mission_id, code)
        if pi is None or pi.is_on != 1:
            continue  # BR-02：on=0 不参与回写
        tr = await execution_repo.ensure_task_runtime(session, mission_id, pi.id, now)
        _apply_write(session, tr, pi, status, progress, mission, events, now)

    mission.exec_step = step_no
    if step and step.gate == "Gate 2":
        mission.gate_open = 1

    # STEP 7 日志条件化（FR-13 / prd.md 2.5 白名单例外）：gate_done=0 或 external 任务
    # escalated 时，含「发布完成」的日志替换为 alt_log_text 并降级为 warn。
    tx, kind = (step.log_text if step else "", step.kind if step else "info")
    if step and await _log_blocked(session, mission_id, mission) and "发布完成" in (step.log_text or ""):
        tx = step.alt_log_text or step.log_text
        kind = step.alt_kind or "warn"

    ev = await mission_repo.append_event(
        session,
        mission_id,
        {"tm": _advance_tm(mission.clock, step_no), "kind": kind, "tx": tx},
    )
    for e in events:
        await mission_repo.append_event(
            session,
            mission_id,
            {"tm": _advance_tm(mission.clock, step_no), "kind": e["kind"], "tx": e["tx"]},
        )

    after = await _snapshot(session, mission_id)
    audit = await execution_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "advance",
            "target_type": "mission",
            "occurred_at": now,
            "target_id": str(mission_id),
            "before_json": before,
            "after_json": after,
        },
    )

    await session.commit()
    await session.refresh(mission)
    ev_out = EventLogOut.model_validate(
        {
            "id": ev.id,
            "mission_id": ev.mission_id,
            "seq": ev.seq,
            "tm": ev.tm,
            "kind": ev.kind,
            "tx": ev.tx,
            "created_at": ev.created_at,
            "version": ev.version,
        }
    )
    return AdvanceResult(
        mission=_mission_dict(mission),
        advanced=True,
        step_no=step_no,
        events=[ev_out.model_dump()],
        audit={
            "id": audit.id,
            "action": audit.action,
            "target_type": audit.target_type,
            "occurred_at": audit.occurred_at,
        },
    )
