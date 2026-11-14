"""B09 · 审计数据访问（gate_approval / audit_log 仅 INSERT 与查询，不暴露改删）。

9.3.5 应用层保证：audit_log / gate_approval 的 append-only 由服务层约束，
本 repo 只提供 INSERT 与 SELECT；不提供 UPDATE / DELETE（B11 断言禁改禁删）。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_log import AuditLog
from models.gate_approval import GateApproval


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
