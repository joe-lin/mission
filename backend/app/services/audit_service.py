"""B09 · Gate 2 授权审计与可撤销（audit_log only-append；撤销为新增决策行）。

五态决策 approve / reject / cancel / reopen / revoke，对应 FR-06 / design.md §3.3：
- approve：gate_open=0, gate_done=1；external 任务（非 escalated）置 running 88「已授权，正在发布」
- reject：gate_open=0；external 任务 escalated 80「用户拒绝授权，已转人工」；auto_running=0
- cancel（Escape）：gate_open=0；external 任务 note=「审批被取消，等待重新授权」（不置 escalated）；auto_running=0
- reopen：gate_open=1（不自动续跑）
- revoke：gate_done=0, gate_open=1；**新增一行 decision='revoked'，不 UPDATE 历史行**（append-only 可追溯）

每次决策写 gate_approval 行 + audit_log 镜像（只 INSERT）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationError
from app.repositories import audit_repo, execution_repo, mission_repo
from app.schemas.gate import GateApprovalOut, GateDecisionOut, GatePendingOut
from models.mission import Mission
from models.task_runtime import TaskRuntime

_DECISIONS = ("approved", "rejected", "cancelled", "reopened", "revoked")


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


async def decide_gate(
    session: AsyncSession,
    mission_id: int,
    decision: str,
    actor_ref: str | None = None,
    reason: str | None = None,
) -> GateDecisionOut:
    if decision not in _DECISIONS:
        raise ValidationError(f"decision 必须为 {_DECISIONS}")
    mission = await mission_repo.get(session, mission_id)
    if mission is None:
        raise NotFoundError(f"mission {mission_id} 不存在")
    now = _now()

    # v1 仅一个 external 任务（BR-13）；多 external 须改按任务 ID 记录（档位重评触发）。
    ext_pi = await execution_repo.get_external_plan_item(session, mission_id)
    ext_tr = (
        await execution_repo.get_task_runtime(session, mission_id, ext_pi.id)
        if ext_pi
        else None
    )

    before = await _snapshot(session, mission_id)

    if decision == "approved":
        mission.gate_open = 0
        mission.gate_done = 1
        if ext_tr and ext_tr.status != "escalated":
            ext_tr.status = "running"
            ext_tr.progress = 88
            ext_tr.note = "已授权，正在发布"
            ext_tr.out_count = 0
            ext_tr.updated_at = now
    elif decision == "rejected":
        mission.gate_open = 0
        if ext_tr:
            ext_tr.status = "escalated"
            ext_tr.progress = 80
            ext_tr.out_count = 0
            ext_tr.note = "用户拒绝授权，已转人工"
            ext_tr.updated_at = now
        mission.auto_running = 0
    elif decision == "cancelled":  # Escape 取消
        mission.gate_open = 0
        if ext_tr and ext_tr.status != "escalated":
            ext_tr.note = "审批被取消，等待重新授权"
        mission.auto_running = 0
    elif decision == "reopened":
        mission.gate_open = 1
    elif decision == "revoked":
        # 撤销为新增决策行，不 UPDATE 历史行；回到「待重新授权」态
        mission.gate_done = 0
        mission.gate_open = 1

    ga = await audit_repo.insert_gate_approval(
        session,
        {
            "mission_id": mission_id,
            "plan_item_code": ext_pi.code if ext_pi else "",
            "level": ext_pi.level if ext_pi else "",
            "impact_scope": ext_pi.title if ext_pi else "",
            "dod_snapshot": ext_pi.dod if ext_pi else "",
            "dep_state": ext_pi.deps_json if ext_pi else "",
            "decision": decision,
            "decided_at": now,
            "actor_ref": actor_ref,
            "reason": reason,
        },
    )
    after = await _snapshot(session, mission_id)
    audit = await audit_repo.insert_audit(
        session,
        {
            "mission_id": mission_id,
            "action": "gate_decision",
            "target_type": "gate_approval",
            "occurred_at": now,
            "target_id": str(ga.id),
            "before_json": before,
            "after_json": after,
        },
    )

    await session.commit()
    await session.refresh(mission)
    ga_out = GateApprovalOut.model_validate(
        {
            "id": ga.id,
            "mission_id": ga.mission_id,
            "plan_item_code": ga.plan_item_code,
            "level": ga.level,
            "impact_scope": ga.impact_scope,
            "dod_snapshot": ga.dod_snapshot,
            "dep_state": ga.dep_state,
            "decision": ga.decision,
            "decided_at": ga.decided_at,
            "actor_ref": ga.actor_ref,
            "reason": ga.reason,
            "revoked_at": ga.revoked_at,
        }
    )
    return GateDecisionOut(
        mission=_mission_dict(mission),
        decision=decision,
        gate_approval=ga_out.model_dump(),
        audit={
            "id": audit.id,
            "action": audit.action,
            "target_type": audit.target_type,
            "occurred_at": audit.occurred_at,
        },
    )


async def list_gate_approvals(session: AsyncSession, mission_id: int) -> list[dict]:
    rows = await audit_repo.list_gate_approvals(session, mission_id)
    return [
        GateApprovalOut.model_validate(
            {
                "id": r.id,
                "mission_id": r.mission_id,
                "plan_item_code": r.plan_item_code,
                "level": r.level,
                "impact_scope": r.impact_scope,
                "dod_snapshot": r.dod_snapshot,
                "dep_state": r.dep_state,
                "decision": r.decision,
                "decided_at": r.decided_at,
                "actor_ref": r.actor_ref,
                "reason": r.reason,
                "revoked_at": r.revoked_at,
            }
        ).model_dump()
        for r in rows
    ]


async def list_pending_gates(
    session: AsyncSession, *, include_archived: bool = False
) -> GatePendingOut:
    """跨议题待我处理收件箱：聚合所有 gate_open==1 的议题。

    归档议题默认不进入收件箱（与历史列表口径一致）；待处理事实源是
    mission.gate_open，而非 gate_approval（后者无 pending 态）。
    """
    exclude: set[int] | None = None
    if not include_archived:
        exclude = await audit_repo.archived_mission_ids(session)
    rows = await audit_repo.list_pending_gates(session, exclude_mission_ids=exclude)
    items = [
        {
            "mission_id": m.id,
            "topic": m.topic,
            "gate_label": "Gate 2",
            "opened_at": m.updated_at,
            "budget": m.budget,
            "deadline": m.deadline,
            "stage": m.stage,
            "exec_step": m.exec_step,
        }
        for m in rows
    ]
    return GatePendingOut.model_validate({"items": items, "total": len(items)})
