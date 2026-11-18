"""#5 阶段 2 · 声明式 kind 执行语义（script / human_gate）。

默认 spec 的 5 步等价性由 test_mission_flow.py 的 30+ golden 锁定；
本文件只验证「显式启用 kind 后才改变行为」以及 gate 未放行时的中止语义。
全程 dry_run + 独立临时库，不联网、不碰共享测试库。
"""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from agent.runtime import mission_flow
from agent.runtime.flow_spec import (
    DEFAULT_FLOW_SPEC, FlowSpec, FlowStepSpec, StepKind,
)
from models import Base
from models.audit_log import AuditLog
from models.mission import Mission

_TS = "2026-11-18 00:00:00"


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return create_async_engine(f"sqlite+aiosqlite:///{path}"), path


async def _seed(session: AsyncSession, *, gate_open: int = 0) -> None:
    session.add(Mission(
        id=1, topic="声明式执行议题", budget="B", deadline="D", forbid=None,
        roles_json="[]", stage=4, max_stage=5, clock=542, exec_step=0, seq=0,
        gate_open=gate_open, gate_done=0, gate_manual=0, verified=0,
        auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    ))
    await session.commit()


def _enabled_spec(ref: str) -> FlowSpec:
    steps = [
        s.model_copy(update={"enabled": True}) if s.ref == ref else s
        for s in DEFAULT_FLOW_SPEC.steps
    ]
    return FlowSpec(steps=steps)


async def _run(engine, spec: FlowSpec) -> dict:
    S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with S() as s:
        return await mission_flow.run(
            s, 1, approval_ref="delib-spec", mode="dry_run",
            actor_ref="joe", request_id="r-spec", spec=spec,
        )


@pytest.mark.asyncio
async def test_script_kind_enabled_still_produces_checks_and_verdict():
    """script=acceptance_checks 显式启用：由 kind handler 执行，机检/verdict 不丢。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            await _seed(s)
        out = await _run(engine, _enabled_spec("acceptance_checks"))
        assert out["status"] == "completed", out["reason"]
        assert out["steps_done"] == 5
        assert out["acceptance"]["checks"][0]["id"] == "status_enum"
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            actions = [r.action for r in (await s.execute(select(AuditLog))).scalars().all()]
        assert "mission_flow_checks" in actions
        assert "mission_flow_verdict" in actions
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_human_gate_blocks_when_gate_open():
    """human_gate：gate_open==1（待审批）→ 中止，且不放行验收。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            await _seed(s, gate_open=1)
        out = await _run(engine, _enabled_spec("gate_open"))
        assert out["status"] == "failed"
        assert "人工关口未放行" in out["reason"]
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            actions = [r.action for r in (await s.execute(select(AuditLog))).scalars().all()]
        assert "mission_flow_human_gate" not in actions
        assert "mission_flow_verdict" not in actions   # 关口未过，不回灌验收
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_human_gate_passes_and_keeps_default_checks_when_no_pending_gate():
    """human_gate：gate_open==0 → 放行留痕；未显式启用 script 时机检仍执行。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            await _seed(s, gate_open=0)
        out = await _run(engine, _enabled_spec("gate_open"))
        assert out["status"] == "completed", out["reason"]
        assert out["acceptance"] is not None
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            actions = [r.action for r in (await s.execute(select(AuditLog))).scalars().all()]
        assert "mission_flow_human_gate" in actions
        assert "mission_flow_checks" in actions
        assert "mission_flow_verdict" in actions
    finally:
        await engine.dispose()
        os.unlink(path)


@pytest.mark.asyncio
async def test_unknown_kind_ref_fails_with_clear_reason():
    """自定义 spec 引用未注册的 after_step ref → 明确失败，不静默跳过。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)() as s:
            await _seed(s)
        unknown = FlowStepSpec(
            id="custom-hook", no=5, name="自定义钩子", kind=StepKind.SCRIPT,
            ref="not_registered", depends_on=["S5"], after_step=True, enabled=True,
        )
        spec = FlowSpec(steps=list(DEFAULT_FLOW_SPEC.steps) + [unknown])
        out = await _run(engine, spec)
        assert out["status"] == "failed"
        assert "未支持的声明式步骤" in out["reason"]
    finally:
        await engine.dispose()
        os.unlink(path)
