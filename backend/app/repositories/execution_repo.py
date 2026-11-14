"""B08 · 执行推进数据访问（task_runtime / exec_step / audit_log 读写；mission 复用 mission_repo）。

设计要点：
- task_runtime 在前端 confirm 时创建；后端无 confirm 端点，故 advance 时对涉及的 plan_item
  按需确保 task_runtime 存在（缺失则建 queued 初始行），对齐前端 confirm 语义。
- audit_log 只 INSERT，不暴露改删（B09 亦同；B11 断言禁改禁删，9.3.5 应用层保证）。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from models.exec_step import ExecStep
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime


async def get_exec_step(
    session: AsyncSession, mission_id: int, step_no: int
) -> ExecStep | None:
    stmt = select(ExecStep).where(
        ExecStep.mission_id == mission_id, ExecStep.step_no == step_no
    )
    return (await session.execute(stmt)).scalars().first()


async def get_plan_item_by_code(
    session: AsyncSession, mission_id: int, code: str
) -> PlanItem | None:
    stmt = select(PlanItem).where(
        PlanItem.mission_id == mission_id, PlanItem.code == code
    )
    return (await session.execute(stmt)).scalars().first()


async def get_external_plan_item(
    session: AsyncSession, mission_id: int
) -> PlanItem | None:
    stmt = select(PlanItem).where(
        PlanItem.mission_id == mission_id, PlanItem.level == "external", PlanItem.is_on == 1
    )
    return (await session.execute(stmt)).scalars().first()


async def get_task_runtime(
    session: AsyncSession, mission_id: int, plan_item_id: int
) -> TaskRuntime | None:
    stmt = select(TaskRuntime).where(
        TaskRuntime.mission_id == mission_id,
        TaskRuntime.plan_item_id == plan_item_id,
    )
    return (await session.execute(stmt)).scalars().first()


async def ensure_task_runtime(
    session: AsyncSession, mission_id: int, plan_item_id: int, now: str
) -> TaskRuntime:
    tr = await get_task_runtime(session, mission_id, plan_item_id)
    if tr is None:
        tr = TaskRuntime(
            mission_id=mission_id,
            plan_item_id=plan_item_id,
            status="queued",
            progress=0,
            note="等待主 Agent 派发",
            out_count=0,
            updated_at=now,
        )
        session.add(tr)
        await session.flush()
    return tr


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
