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


async def list_enabled_plan_items_by_codes(
    session: AsyncSession, mission_id: int, codes: list[str]
) -> list[PlanItem]:
    """按 code 取启用项（is_on=1）；confirm 派发落 task_runtime 用。空列表返回空。"""
    if not codes:
        return []
    stmt = select(PlanItem).where(
        PlanItem.mission_id == mission_id,
        PlanItem.code.in_(codes),
        PlanItem.is_on == 1,
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_task_runtimes(
    session: AsyncSession, mission_id: int
) -> list[TaskRuntime]:
    """议题下全部 task_runtime（confirm 落库后回执用）。"""
    stmt = select(TaskRuntime).where(TaskRuntime.mission_id == mission_id)
    return list((await session.execute(stmt)).scalars().all())


async def task_runtime_snapshot(
    session: AsyncSession, mission_id: int
) -> list[dict]:
    """带 plan_item.code 的 runtime 快照（advance 回执前端直接刷新用）。"""
    rows = (
        await session.execute(
            select(TaskRuntime, PlanItem.code)
            .join(PlanItem, TaskRuntime.plan_item_id == PlanItem.id)
            .where(TaskRuntime.mission_id == mission_id)
        )
    ).all()
    return [
        {
            "code": code,
            "plan_item_id": t.plan_item_id,
            "status": t.status,
            "progress": t.progress,
            "note": t.note,
            "out_count": t.out_count,
            "updated_at": t.updated_at,
            "version": t.version,
        }
        for t, code in rows
    ]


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
