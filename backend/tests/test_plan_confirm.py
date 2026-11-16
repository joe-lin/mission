"""Gate 1 计划确认派发落库（长期方案）行为测试。

confirm_plan 把前端启用项 code 落为服务端 task_runtime 初始行：
- 幂等：已存在的 runtime 不重置（刷新 / 重放 confirm 不把进度打回 queued）；
- 跳过不存在的 / is_on=0 的 code（BR-02）；
- 初始态固定 queued/0（不接受客户端传进度）；
- 写 plan_confirm audit（append-only）；
- 议题不存在抛 NotFoundError。

自包含临时 SQLite（不污染 mission.db）。
Joe 本机：cd backend && python -m pytest tests/test_plan_confirm.py -q
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.audit_log import AuditLog
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from app.core.errors import NotFoundError
from app.services import execution_service

PLAN = [
    (1, "P1", "竞品调研", 1),
    (2, "P2", "合规红线", 1),
    (3, "P3", "停用项", 0),  # is_on=0，confirm 应跳过
]
_TS = "2026-11-15 00:00:00"


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    return engine, path


async def _seed(session: AsyncSession, mid: int) -> None:
    session.add(Mission(
        id=mid, topic="t", budget="b", deadline="d", forbid=None,
        roles_json="[]", stage=3, max_stage=5, clock=542, exec_step=0, seq=0,
        gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
        auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    ))
    for (s, c, t, on) in PLAN:
        session.add(PlanItem(
            mission_id=mid, seq=s, code=c, title=t, type="research",
            deps_json="[]", dod="dod", level="read", agent="research",
            is_parallel=1, is_on=on, fail_strategy="重试",
        ))
    await session.commit()


async def _async_runtime_by_code(session, mid, code):
    return (await session.execute(
        select(TaskRuntime)
        .join(PlanItem, TaskRuntime.plan_item_id == PlanItem.id)
        .where(TaskRuntime.mission_id == mid, PlanItem.code == code)
    )).scalars().first()


@pytest.mark.asyncio
async def test_confirm_creates_queued_runtimes_and_skips_disabled():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1)
            out = await execution_service.confirm_plan(
                session, 1, codes=["P1", "P2", "P3", "NOT_EXIST"],
                actor_ref="joe", request_id="r1",
            )
            assert out.confirmed == ["P1", "P2"]
            assert set(out.skipped) == {"P3", "NOT_EXIST"}
            p1 = await _async_runtime_by_code(session, 1, "P1")
            assert p1 is not None and p1.status == "queued" and p1.progress == 0
            assert p1.note == "等待主 Agent 派发" and p1.out_count == 0
            assert await _async_runtime_by_code(session, 1, "P3") is None  # is_on=0 不建
            assert len(out.task_runtimes) == 2
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_confirm_is_idempotent_does_not_reset_progress():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1)
            await execution_service.confirm_plan(session, 1, codes=["P1"])
            p1 = await _async_runtime_by_code(session, 1, "P1")
            p1.status, p1.progress, p1.note = "running", 45, "执行中"
            await session.commit()

            # 重放 confirm：已存在 runtime 不重置
            out2 = await execution_service.confirm_plan(session, 1, codes=["P1"])
            assert out2.confirmed == ["P1"]
            p1b = await _async_runtime_by_code(session, 1, "P1")
            assert p1b.status == "running" and p1b.progress == 45
            assert len(out2.task_runtimes) == 1  # 不重复建行
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_confirm_writes_plan_confirm_audit_append_only():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1)
            await execution_service.confirm_plan(session, 1, codes=["P1"], request_id="r1")
            await execution_service.confirm_plan(session, 1, codes=["P2"], request_id="r2")
            rows = (await session.execute(
                select(AuditLog).where(AuditLog.action == "plan_confirm")
            )).scalars().all()
            assert len(rows) == 2  # 每次 confirm 追加一行
            assert all(r.request_id in ("r1", "r2") for r in rows)
            assert all(json.loads(r.after_json)["confirmed"] == [c] for r, c in zip(rows, ["P1", "P2"]))
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_confirm_missing_mission_raises_not_found():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            with pytest.raises(NotFoundError):
                await execution_service.confirm_plan(session, 999, codes=["P1"])
    finally:
        await engine.dispose()
        os.unlink(path)
