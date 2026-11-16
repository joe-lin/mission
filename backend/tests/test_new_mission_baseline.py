"""新建议题复制 B05 基线（真实前后端交互的数据结构前提）。

覆盖：create_mission 后该议题有 5 条 plan_item + 8 条 exec_step；
幂等（重复 ensure 不重复插入）；reconcile 能读回；confirm/advance 能落 runtime。

自包含临时 SQLite（不污染 mission.db）。
Joe 本机：cd backend && python -m pytest tests/test_new_mission_baseline.py -q
"""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.exec_step import ExecStep
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from app.repositories import mission_repo
from app.services import execution_service, mission_service


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return create_async_engine(f"sqlite+aiosqlite:///{path}"), path


_CREATE = {
    "topic": "联调验证议题", "budget": "¥20,000", "deadline": "14 天",
    "forbid": None, "roles": ["PM", "Researcher"], "stage": 1,
    "max_stage": 1, "clock": 542, "exec_step": 0,
}


@pytest.mark.asyncio
async def test_create_mission_seeds_plan_and_exec_baseline():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as s:
            out = await mission_service.create_mission(s, dict(_CREATE))
            mid = out.id
            pis = (await s.execute(
                select(PlanItem).where(PlanItem.mission_id == mid)
            )).scalars().all()
            steps = (await s.execute(
                select(ExecStep).where(ExecStep.mission_id == mid)
            )).scalars().all()
            assert [p.code for p in sorted(pis, key=lambda x: x.seq)] == ["P1", "P2", "P3", "P4", "P5"]
            assert [x.step_no for x in sorted(steps, key=lambda x: x.step_no)] == list(range(1, 9))
            assert all(p.is_on == 1 for p in pis)

            # reconcile 能读回完整事实（前端刷新复原的数据前提）
            rec = await mission_service.reconcile(s, mid)
            assert len(rec.plan_items) == 5 and len(rec.task_runtimes) == 0

            # confirm → 5 条 queued runtime
            cf = await execution_service.confirm_plan(
                s, mid, codes=["P1", "P2", "P3", "P4", "P5"], actor_ref="joe",
            )
            assert cf.confirmed == ["P1", "P2", "P3", "P4", "P5"]
            assert len((await s.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == mid)
            )).scalars().all()) == 5

            # /advance → 服务端回写 runtime，前端能拿返回刷新
            adv = await execution_service.advance(s, mid)
            assert adv.advanced is True and adv.step_no == 1
            assert {t["code"] for t in adv.task_runtimes} == {"P1", "P2", "P3", "P4", "P5"}
            assert next(t for t in adv.task_runtimes if t["code"] == "P1")["progress"] == 25
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_ensure_baseline_is_idempotent():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as s:
            out = await mission_service.create_mission(s, dict(_CREATE))
            mid = out.id
            assert await mission_repo.ensure_baseline(s, mid) == 0
            await s.commit()
            assert (await s.execute(
                select(PlanItem).where(PlanItem.mission_id == mid)
            )).scalars().all().__len__() == 5
            assert (await s.execute(
                select(ExecStep).where(ExecStep.mission_id == mid)
            )).scalars().all().__len__() == 8
    finally:
        await engine.dispose()
        os.unlink(path)
