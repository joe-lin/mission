"""/advance 可观测性契约：请求 ID 可追溯 + 自适应事件文案不虚报任务。

对应 2026-11-16 事故「后端看不到推进请求记录」查出的两处缺陷：
1. RequestIDMiddleware 注入的 request_id 未透传到 advance 审计行 → access log 与
   audit_log 对不上账（本文件 test_01 / test_02）；
2. 自适应路径直接沿用种子 exec_step.log_text（逐字提到 P1–P5），动态裁剪后
   事件流出现不存在的 P3/P5「发布完成」→ 虚报且踩 BR-13（test_03 / test_04）。

自包含临时 SQLite（不污染 mission.db）。
Joe 本机：cd backend && python -m pytest tests/test_advance_observability.py -q
"""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.audit_log import AuditLog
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
    return create_async_engine(f"sqlite+aiosqlite:///{path}"), path


async def _seed(session: AsyncSession, mid: int, enabled: set[str]) -> None:
    session.add(Mission(
        id=mid, topic="t", budget="b", deadline="d", forbid=None,
        roles_json="[]", stage=4, max_stage=5, clock=542, exec_step=0, seq=0,
        gate_open=0, gate_done=0, gate_manual=0, verified=0, auto=0,
        auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    ))
    for (seq, code, title, level) in PLAN:
        session.add(PlanItem(
            mission_id=mid, seq=seq, code=code, title=title, type="research",
            deps_json="[]", dod="dod", level=level, agent="research",
            is_parallel=1, is_on=1, fail_strategy="重试",
        ))
    for (no, kind, text, gate) in EXEC_TEXT:
        session.add(ExecStep(
            mission_id=mid, step_no=no, kind=kind, log_text=text, gate=gate,
            upd_json=None, alt_kind=None, alt_log_text=None,
        ))
    await session.flush()
    # 启用集合以 task_runtime 存在性为准（confirm 只为确认项派发）。
    for p in (await session.execute(
        select(PlanItem).where(PlanItem.mission_id == mid)
    )).scalars().all():
        if p.code in enabled:
            session.add(TaskRuntime(
                mission_id=mid, plan_item_id=p.id, status="queued", progress=0,
                note="等待主 Agent 派发", out_count=0, updated_at=_TS,
            ))
    await session.commit()


@pytest.mark.asyncio
async def test_01_service_passes_request_id_to_audit():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1, {"P1", "P2", "P3", "P4", "P5"})
            out = await execution_service.advance(
                session, 1, request_id="d2bfe56c8ef9487d"
            )
            assert out.advanced is True
            assert out.audit["request_id"] == "d2bfe56c8ef9487d"
            row = (await session.execute(
                select(AuditLog).where(
                    AuditLog.mission_id == 1, AuditLog.action == "advance"
                )
            )).scalars().first()
            assert row is not None and row.request_id == "d2bfe56c8ef9487d"
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_02_endpoint_forwards_x_request_id(app_client, migrated_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        await _seed(s, 901, {"P1", "P2", "P3", "P4", "P5"})

    r = await app_client.post(
        "/api/v1/missions/901/advance", json={},
        headers={"X-Request-ID": "abcdef0123456789"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["audit"]["request_id"] == "abcdef0123456789"
    # 响应头也带同一个 ID（RequestIDMiddleware 原行为），三处可对账。
    assert r.headers["X-Request-ID"] == "abcdef0123456789"

    async with SM() as s:
        row = (await s.execute(
            select(AuditLog).where(
                AuditLog.mission_id == 901, AuditLog.action == "advance"
            )
        )).scalars().first()
        assert row is not None and row.request_id == "abcdef0123456789"


@pytest.mark.asyncio
async def test_03_adaptive_events_reference_only_real_tasks():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1, {"P1"})  # 只有 1 项任务被派发
            for step in range(1, 9):
                out = await execution_service.advance(session, 1)
                assert out.advanced is True, f"step{step} 未推进：{out.reason}"
                if step == 6:
                    # 模拟 Gate 2 授权后继续（服务端驱动 approve 的等价状态）
                    m = (await session.execute(select(Mission).where(Mission.id == 1))).scalars().first()
                    assert m.gate_open == 1
                    m.gate_open, m.gate_done = 0, 1
                    await session.commit()

            evs = (await session.execute(
                select(EventLog).where(EventLog.mission_id == 1).order_by(EventLog.seq)
            )).scalars().all()
            advance_texts = [e.tx for e in evs]  # 全新议题，seq1..8 即 step1..8 主事件
            assert len(advance_texts) == 8
            assert all("P1" in t for t in advance_texts), advance_texts
            # 关键守护：原剧本里那些不存在的任务不得再出现在事件流里
            for bogus in ("P2", "P3", "P4", "P5", "5 项任务", "发布完成", "发布落地页"):
                assert all(bogus not in t for t in advance_texts), (bogus, advance_texts)
            # Gate 2 仍按 step6 固有语义打开，但文案不借用 P5 的原剧本叙事
            gate = [e for e in evs if e.kind == "gate"]
            assert gate and all("Gate 2" in e.tx for e in gate)
            assert any("1/1 项任务收敛完成" in t for t in advance_texts)
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_04_full_selection_keeps_prd_script_text():
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await _seed(session, 1, {"P1", "P2", "P3", "P4", "P5"})
            out = await execution_service.advance(session, 1)
            assert out.events[0]["tx"] == "路由 5 项任务，3 项并行启动"
            assert out.events[0]["kind"] == "info"
    finally:
        await engine.dispose()
        os.unlink(path)
