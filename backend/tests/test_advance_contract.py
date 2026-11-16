"""/advance 服务端驱动推进契约（对应前端 dispatch('advance') 切换）。

覆盖：
- BR-11 服务端纵深防御：verified=1 早返 reason='verified'，不推进 / 不写 runtime；
- AdvanceResult.task_runtimes 带 plan_item.code，供前端拿返回直接刷新（服务端为事实源）；
- gate_open / completed 早返同样回传 runtime 快照（前端可回滚乐观落地）。

自包含临时 SQLite（不污染 mission.db）。
Joe 本机：cd backend && python -m pytest tests/test_advance_contract.py -q
"""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.event_log import EventLog
from models.exec_step import ExecStep
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from app.services import execution_service

PLAN = [
    (1, "P1", "竞品调研", "read"),
    (2, "P2", "合规红线", "read"),
    (3, "P3", "MVP构建", "sandbox"),
    (4, "P4", "埋点", "sandbox"),
    (5, "P5", "落地页发布", "external"),
]
EXEC_TEXT = [
    (1, "info", "路由 5 项任务，3 项并行启动", None),
    (2, "ok", "研究子 Agent 返回竞品对比矩阵", None),
    (3, "warn", "工程子 Agent 报告：缺少商品库凭证，P3 阻塞", None),
    (4, "info", "主 Agent 按失败策略自动重试 P3；P4 启动", None),
    (5, "ok", "合规子 Agent 输出红线清单 6 项；P3 冒烟通过", None),
    (6, "gate", "内容子 Agent 请求执行「发布落地页」— 需人工授权", "Gate 2"),
    (7, "ok", "P4 事件字典就绪；P5 发布完成", None),
    (8, "info", "主 Agent 汇总执行结果，生成目标达成度对照", None),
]
_TS = "2026-11-15 00:00:00"


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    return engine, path


async def _seed(session: AsyncSession, mid: int, *, verified=0, gate_open=0, exec_step=0) -> None:
    session.add(Mission(
        id=mid, topic="t", budget="b", deadline="d", forbid=None,
        roles_json="[]", stage=4, max_stage=5, clock=542, exec_step=exec_step, seq=0,
        gate_open=gate_open, gate_done=0, gate_manual=0, verified=verified, auto=0,
        auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    ))
    for (s, c, t, lv) in PLAN:
        session.add(PlanItem(
            mission_id=mid, seq=s, code=c, title=t, type="research",
            deps_json="[]", dod="dod", level=lv, agent="research",
            is_parallel=1, is_on=1, fail_strategy="重试",
        ))
    for (no, k, lt, g) in EXEC_TEXT:
        session.add(ExecStep(
            mission_id=mid, step_no=no, kind=k, log_text=lt, gate=g,
            upd_json=None, alt_kind=None, alt_log_text=None,
        ))
    # 确保有 runtime 初始行（confirm 落库语义）
    await session.flush()
    for p in (await session.execute(select(PlanItem).where(PlanItem.mission_id == mid))).scalars().all():
        session.add(TaskRuntime(
            mission_id=mid, plan_item_id=p.id, status="queued", progress=0,
            note="等待主 Agent 派发", out_count=0, updated_at=_TS,
        ))
    await session.commit()


@pytest.mark.asyncio
async def test_normal_advance_returns_task_runtimes_with_code():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1)
            out = await execution_service.advance(session, 1)
            assert out.advanced is True and out.step_no == 1
            assert out.mission["exec_step"] == 1
            # 乐观锁：服务端推进必须 bump version，前端拿返回刷新后下次 PUT 才不 409
            m = (await session.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.version == 2 and out.mission["version"] == 2
            codes = {t["code"] for t in out.task_runtimes}
            assert codes == {"P1", "P2", "P3", "P4", "P5"}
            p1 = next(t for t in out.task_runtimes if t["code"] == "P1")
            assert p1["status"] == "running" and p1["progress"] == 25
            # 返回快照与库内一致（服务端为事实源）
            rows = (await session.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == 1)
            )).scalars().all()
            assert len(rows) == len(out.task_runtimes) == 5
            # event_log 由后端写入（前端不再 append，避免双写）
            events = (await session.execute(
                select(EventLog).where(EventLog.mission_id == 1)
            )).scalars().all()
            assert len(events) >= 1
            assert out.events and out.events[0]["tx"] == "路由 5 项任务，3 项并行启动"
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_verified_mission_blocks_advance_server_side():
    """BR-11 纵深防御：验收后服务端拒绝推进，前端切后端不会绕过闸门。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1, verified=1)
            out = await execution_service.advance(session, 1)
            assert out.advanced is False and out.reason == "verified"
            assert out.step_no is None
            assert len(out.task_runtimes) == 5  # 仍回传快照供前端回滚乐观落地
            rows = (await session.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == 1)
            )).scalars().all()
            assert all(r.status == "queued" and r.progress == 0 for r in rows)
            m = (await session.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.exec_step == 0  # 未推进
            assert (await session.execute(select(EventLog).where(EventLog.mission_id == 1))).scalars().first() is None
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_early_returns_include_runtime_snapshot():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1, gate_open=1)
            g = await execution_service.advance(session, 1)
            assert g.advanced is False and g.reason == "gate_open"
            assert len(g.task_runtimes) == 5
            await _seed(session, 2, exec_step=8)
            c = await execution_service.advance(session, 2)
            assert c.advanced is False and c.reason == "completed"
            assert len(c.task_runtimes) == 5
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_advance_api_returns_runtime_snapshot(app_client, migrated_engine):
    """真实 HTTP 端点：前端 repository.advanceMission 拿到的 data 契约。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="t", budget="b", deadline="d", forbid=None, roles_json="[]",
            stage=4, max_stage=5, clock=542, exec_step=0, seq=0,
            gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
            auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        mid = m.id
        for (no, c, t, lv) in PLAN:
            s.add(PlanItem(
                mission_id=mid, seq=no, code=c, title=t, type="research",
                deps_json="[]", dod="dod", level=lv, agent="research",
                is_parallel=1, is_on=1, fail_strategy="重试",
            ))
        await s.flush()
        for p in (await s.execute(select(PlanItem).where(PlanItem.mission_id == mid))).scalars().all():
            s.add(TaskRuntime(
                mission_id=mid, plan_item_id=p.id, status="queued", progress=0,
                note="等待主 Agent 派发", out_count=0, updated_at=_TS,
            ))
        for (no, k, lt, g) in EXEC_TEXT:
            s.add(ExecStep(
                mission_id=mid, step_no=no, kind=k, log_text=lt, gate=g,
                upd_json=None, alt_kind=None, alt_log_text=None,
            ))
        await s.commit()

    r = await app_client.post(f"/api/v1/missions/{mid}/advance", json={})
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["advanced"] is True and out["step_no"] == 1
    assert {t["code"] for t in out["task_runtimes"]} == {"P1", "P2", "P3", "P4", "P5"}
    assert next(t for t in out["task_runtimes"] if t["code"] == "P1")["progress"] == 25
    assert out["mission"]["exec_step"] == 1


# —— 部分确认计划 · 自适应写入（修复「推进执行没进展」）——
LADDER = [12, 28, 45, 60, 75, 88]


async def _seed_partial(session: AsyncSession, mid: int, keep: set[str]) -> None:
    """复用 _seed 全部结构，再只为 keep 里的 code 建 runtime（模拟部分确认派发）。

    「启用集合」以 task_runtime 是否存在为准（confirm 只为确认项建 runtime），
    plan_item.is_on 在 baseline 建题时恒为全 1，不参与判定。
    """
    await _seed(session, mid)
    rows = (await session.execute(select(PlanItem).where(PlanItem.mission_id == mid))).scalars().all()
    for p in rows:
        if p.code in keep:
            continue
        tr = (await session.execute(
            select(TaskRuntime).where(
                TaskRuntime.mission_id == mid, TaskRuntime.plan_item_id == p.id
            )
        )).scalars().first()
        if tr is not None:
            await session.delete(tr)
    await session.commit()


def _rt(out, code):
    return next(t for t in out.task_runtimes if t["code"] == code)


@pytest.mark.asyncio
async def test_resolve_writes_all_selected_returns_original_script():
    """全选恒等：_resolve_writes 必须原样返回原脚本 writes（FR-05 基线不被自适应污染）。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1)
            for step_no in range(1, 8):
                original = execution_service.EXEC_WRITES.get(step_no, {})
                got = await execution_service._resolve_writes(session, 1, step_no, original)
                assert got == original, f"step{step_no} 全选时必须恒等"
            # 端到端：step2 原脚本只写 P1 done，P2 保持 running22（自适应会写成 running28）
            out = await execution_service.advance(session, 1)  # step1
            out = await execution_service.advance(session, 1)  # step2
            assert _rt(out, "P1")["status"] == "done" and _rt(out, "P1")["progress"] == 100
            assert _rt(out, "P2")["status"] == "running" and _rt(out, "P2")["progress"] == 22
            assert _rt(out, "P3")["status"] == "queued" and _rt(out, "P3")["progress"] == 0
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_partial_dispatch_detected_by_runtime_not_is_on():
    """关键守护：baseline 建题时 5 项 is_on 恒为 1，只靠 is_on 判定会误判为「全选」。

    「用户只勾 P4」的服务端事实 = 只有 P4 有 task_runtime；此时必须走自适应，
    否则原脚本对 P1/P2/P3/P5 的写入会落空（或误建 runtime），P4 进度卡 0%。
    """
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed_partial(session, 1, {"P4"})
            # is_on 仍全是 1（confirm 不改写它），但只有 P4 被派发
            all_on = (await session.execute(
                select(PlanItem).where(PlanItem.mission_id == 1)
            )).scalars().all()
            assert all(p.is_on == 1 for p in all_on)
            out = await execution_service.advance(session, 1)
            assert out.advanced is True
            assert {t["code"] for t in out.task_runtimes} == {"P4"}
            assert _rt(out, "P4")["progress"] == 12  # 自适应阶梯，非原脚本 P1=25
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_partial_confirm_single_task_progresses_every_step():
    """只勾 P4：原脚本写入全落空会卡 0%；自适应后每步进度单调递进。"""
    """只勾 P4：原脚本写入全落空会卡 0%；自适应后每步进度单调递进。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed_partial(session, 1, {"P4"})
            for expected in LADDER:
                out = await execution_service.advance(session, 1)
                assert out.advanced is True
                p4 = _rt(out, "P4")
                assert p4["status"] == "running" and p4["progress"] == expected
            # 未派发的 P1 不在 runtime 快照里（服务端只返回已派发任务）
            assert {t["code"] for t in out.task_runtimes} == {"P4"}
            # 未派发项不会被 advance 自动建 runtime（避免污染派发集合）
            rows = (await session.execute(
                select(TaskRuntime).where(TaskRuntime.mission_id == 1)
            )).scalars().all()
            assert len(rows) == 1
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_partial_confirm_external_review_at_step6_and_gate():
    """子集含 external(P5)：step6→review80 且 Gate 2 打开，gate_open 时禁止推进。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed_partial(session, 1, {"P4", "P5"})
            for _ in range(5):
                await execution_service.advance(session, 1)
            out = await execution_service.advance(session, 1)  # step6
            p5 = _rt(out, "P5")
            assert p5["status"] == "review" and p5["progress"] == 80
            m = (await session.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.gate_open == 1
            # 闸门开时推进被拒
            blocked = await execution_service.advance(session, 1)
            assert blocked.advanced is False and blocked.reason == "gate_open"
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_partial_confirm_step7_done_after_approve():
    """纯 P4 子集：approve 关闸后 step7 收尾 done100。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed_partial(session, 1, {"P4"})
            for _ in range(6):
                out = await execution_service.advance(session, 1)
            assert out.advanced is True and out.step_no == 6  # step6 执行后开闸
            m = (await session.execute(select(Mission).where(Mission.id == 1))).scalars().first()
            assert m.gate_open == 1
            # 闸门开时下一次推进被拒
            blocked = await execution_service.advance(session, 1)
            assert blocked.advanced is False and blocked.reason == "gate_open"
            # 授权关闸后 step7 收尾 done100
            m.gate_open = 0
            m.gate_done = 1
            await session.commit()
            out = await execution_service.advance(session, 1)  # step7
            p4 = _rt(out, "P4")
            assert p4["status"] == "done" and p4["progress"] == 100
    finally:
        await engine.dispose()
        os.unlink(path)
