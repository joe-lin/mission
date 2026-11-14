"""B08 / B09 行为测试（P2 行为测试补全，依赖 B08/B09 已落地）。

自包含临时 SQLite（不污染 mission.db），直接驱动 execution_service / audit_service，
覆盖：三级失败处置、FR-13 授权拦截、STEP7 日志条件化、FR-06 gate_open 无操作、
五态决策、撤销 append-only、audit_log only-insert。

Joe 本机：cd backend && python -m pytest tests/test_b08_b09_behavior.py -q
"""
from __future__ import annotations

import json
import os
import tempfile

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from models.audit_log import AuditLog
from models.event_log import EventLog
from models.exec_step import ExecStep
from models.gate_approval import GateApproval
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

from app.services import audit_service, execution_service

PLAN = [
    (1, "P1", "竞品调研", "research", [], "dod", "read", "research", 1, 1, "重试"),
    (2, "P2", "合规红线", "compliance", [], "dod", "read", "legal", 1, 1, "转人工"),
    (3, "P3", "MVP构建", "build", ["P1"], "dod", "sandbox", "eng", 0, 1, "重试"),
    (4, "P4", "埋点", "analytics", ["P1"], "dod", "sandbox", "data", 0, 1, "重试"),
    (5, "P5", "落地页发布", "content", ["P3"], "dod", "external", "content", 0, 1, "转人工"),
]
EXEC_TEXT = [
    (1, "info", "路由 5 项任务，3 项并行启动", None, None, None),
    (2, "ok", "研究子 Agent 返回竞品对比矩阵", None, None, None),
    (3, "warn", "工程子 Agent 报告：缺少商品库凭证，P3 阻塞", None, None, None),
    (4, "info", "主 Agent 按失败策略自动重试 P3；P4 启动", None, None, None),
    (5, "ok", "合规子 Agent 输出红线清单 6 项；P3 冒烟通过", None, None, None),
    (6, "gate", "内容子 Agent 请求执行「发布落地页」— 需人工授权", "Gate 2", None, None),
    (7, "ok", "P4 事件字典就绪；P5 发布完成", None, "ok", "P4 事件字典就绪；P5 未获授权，跳过发布"),
    (8, "info", "主 Agent 汇总执行结果，生成目标达成度对照", None, None, None),
]
_TS = "2026-11-14 00:00:00"


async def _seed(session: AsyncSession, mid: int) -> None:
    for (s, c, t, ty, deps, dod, lv, ag, par, on, fail) in PLAN:
        session.add(PlanItem(
            mission_id=mid, seq=s, code=c, title=t, type=ty,
            deps_json=json.dumps(deps), dod=dod, level=lv, agent=ag,
            is_parallel=par, is_on=on, fail_strategy=fail,
        ))
    for (no, k, lt, g, ak, alt) in EXEC_TEXT:
        session.add(ExecStep(
            mission_id=mid, step_no=no, kind=k, log_text=lt, gate=g,
            upd_json=None, alt_kind=ak, alt_log_text=alt,
        ))


def _mk_session():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    return engine, path


async def _tr_of(session: AsyncSession, mid: int, code: str):
    return (await session.execute(
        select(TaskRuntime)
        .join(PlanItem, TaskRuntime.plan_item_id == PlanItem.id)
        .where(TaskRuntime.mission_id == mid, PlanItem.code == code)
    )).scalars().first()


async def _mission_of(session: AsyncSession, mid: int):
    return (await session.execute(select(Mission).where(Mission.id == mid))).scalars().first()


async def test_three_level_failure_and_retry():
    engine, path = _mk_session()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SM = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=0, seq=1, gate_open=0, gate_done=0, gate_manual=0,
            verified=0, auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        await _seed(s, m.id)
        await s.commit()
        mid = m.id

        await execution_service.advance(s, mid)  # 1
        await execution_service.advance(s, mid)  # 2
        await execution_service.advance(s, mid)  # 3 -> P3 blocked
        p3 = await _tr_of(s, mid, "P3")
        assert p3.status == "blocked"
        assert "自动重试 P3" in p3.note
        await execution_service.advance(s, mid)  # 4 -> P3 running
        p3 = await _tr_of(s, mid, "P3")
        assert p3.status == "running"
        await execution_service.advance(s, mid)  # 5
        await execution_service.advance(s, mid)  # 6 -> gate_open
        m6 = await _mission_of(s, mid)
        assert m6.gate_open == 1 and m6.exec_step == 6
    os.remove(path)


async def test_fr13_intercept_and_step7_condition():
    engine, path = _mk_session()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SM = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=0, seq=1, gate_open=0, gate_done=0, gate_manual=0,
            verified=0, auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        await _seed(s, m.id)
        await s.commit()
        mid = m.id

        for _ in range(6):  # step1-6 -> gate_open
            await execution_service.advance(s, mid)
        await audit_service.decide_gate(s, mid, "cancelled")  # Escape: gate_done=0, P5 保持 review
        m_c = await _mission_of(s, mid)
        assert m_c.gate_done == 0 and m_c.gate_open == 0
        await execution_service.advance(s, mid)  # step7: FR-13 拦截 P5（gate_done=0, 非 escalated）
        p5 = await _tr_of(s, mid, "P5")
        assert p5.status == "review"  # FR-13：未授权 external 不得置 done
        evs = (await s.execute(select(EventLog).where(EventLog.mission_id == mid))).scalars().all()
        assert any("未获授权，跳过发布" in e.tx for e in evs)  # STEP7 条件化
        assert all("发布完成" not in e.tx for e in evs)  # 白名单例外替换，无完成表述
    os.remove(path)


async def test_fr06_gate_open_noop():
    engine, path = _mk_session()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SM = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=0, seq=1, gate_open=0, gate_done=0, gate_manual=0,
            verified=0, auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        await _seed(s, m.id)
        await s.commit()
        mid = m.id
        for _ in range(6):  # step1-6 -> gate_open=1
            await execution_service.advance(s, mid)
        before = (await _mission_of(s, mid)).exec_step
        r = await execution_service.advance(s, mid)  # gate_open 时 no-op
        assert r.advanced is False and r.reason == "gate_open"
        assert (await _mission_of(s, mid)).exec_step == before
    os.remove(path)


async def test_gate_revoke_append_only():
    engine, path = _mk_session()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SM = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=0, seq=1, gate_open=0, gate_done=0, gate_manual=0,
            verified=0, auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        await _seed(s, m.id)
        await s.commit()
        mid = m.id
        for _ in range(6):  # -> gate_open
            await execution_service.advance(s, mid)
        await audit_service.decide_gate(s, mid, "cancelled")
        await audit_service.decide_gate(s, mid, "approved")  # gate_done=1, P5 running 88
        m_a = await _mission_of(s, mid)
        assert m_a.gate_done == 1 and m_a.gate_open == 0
        p5 = await _tr_of(s, mid, "P5")
        assert p5.status == "running" and p5.progress == 88
        await audit_service.decide_gate(s, mid, "revoked")  # 撤销为新增决策行
        m_r = await _mission_of(s, mid)
        assert m_r.gate_done == 0 and m_r.gate_open == 1
        gas = (await s.execute(
            select(GateApproval).where(GateApproval.mission_id == mid).order_by(GateApproval.decided_at)
        )).scalars().all()
        assert len(gas) == 3
        assert {g.decision for g in gas} == {"cancelled", "approved", "revoked"}
        auds = (await s.execute(select(AuditLog).where(AuditLog.mission_id == mid))).scalars().all()
        assert all(a.action in ("advance", "gate_decision") for a in auds)
    os.remove(path)
