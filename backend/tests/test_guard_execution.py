"""D4 执行 · guard 执行分支（pre-Gate-2 真实执行）契约测试。

依据 signoff-d4-execution-adr.md §4 / §7.1：执行授权与议事同源设计，但不削弱
B10 硬约束（总闸 / actor_ref / scope=llm / publish·notify 拒绝）。全程注入假 invoker，
不联网、不读模型。

Joe 本机：cd backend && python -m pytest tests/test_guard_execution.py -q
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
import settings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from agent.runtime import guard
from agent.runtime.contracts import Authorization, RunMode, RunSpec
from models.audit_log import AuditLog
from models.mission import Mission
from models.plan_item import PlanItem

_TS = "2026-11-15 00:00:00"


def _sm(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


async def _new_mission(engine, *, gate_done: int = 0) -> int:
    SM = _sm(engine)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=0, seq=1, gate_open=0, gate_done=gate_done,
            gate_manual=0, verified=0, auto=0, auto_running=0,
            auto_paused_by_gate=0, auto_steps=0, created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        mid = m.id
        for code, title, level in [
            ("P1", "需求调研", "read"), ("P2", "合规", "read"),
            ("P3", "工程", "read"), ("P4", "数据", "read"),
            ("P5", "落地页发布", "external"),
        ]:
            s.add(PlanItem(
                mission_id=mid, seq=int(code[1:]), code=code, title=title,
                type="research", deps_json="[]", dod="dod", level=level,
                agent="research", is_parallel=0, is_on=1, fail_strategy="转人工",
            ))
        await s.commit()
        return mid


async def _exec_grant(engine, mid: int, ref: str = "exec-test-1", tasks=None) -> str:
    SM = _sm(engine)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    async with SM() as s:
        s.add(AuditLog(
            mission_id=mid, action="execution_authorized",
            target_type="execution", target_id=ref, occurred_at=now,
            before_json=json.dumps({"scope": "execution", "tasks": tasks or ["P1"]}),
            after_json=json.dumps({"status": "authorized"}),
            actor_ref="anon-test", request_id="req-exec",
        ))
        await s.commit()
    return ref


def _spec(mid, code="P1", scopes=("execution", "llm"), ref="exec-test-1"):
    return RunSpec(
        mission_id=mid, prompt="x", agent_name="researcher", mode=RunMode.LIVE,
        authorization=Authorization(
            actor_ref="tester", approval_ref=ref, scopes=frozenset(scopes),
        ),
        plan_item_code=code, execution_stage="pre_gate2",
    )


@pytest.mark.asyncio
async def test_exec_guard_pass_with_valid_grant(migrated_engine, monkeypatch):
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    mid = await _new_mission(migrated_engine)
    ref = await _exec_grant(migrated_engine, mid)
    async with _sm(migrated_engine)() as s:
        v = await guard.check(s, _spec(mid, "P1", ref=ref))
    assert v.allowed is True, v.reason


@pytest.mark.asyncio
async def test_exec_guard_publish_still_rejected(migrated_engine, monkeypatch):
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    mid = await _new_mission(migrated_engine)
    ref = await _exec_grant(migrated_engine, mid)
    async with _sm(migrated_engine)() as s:
        v = await guard.check(s, _spec(mid, "P1", ("execution", "publish"), ref))
    assert v.allowed is False
    assert "publish_not_wired" in v.reason


@pytest.mark.asyncio
async def test_exec_guard_fake_ref_rejected(migrated_engine, monkeypatch):
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    mid = await _new_mission(migrated_engine)
    async with _sm(migrated_engine)() as s:
        v = await guard.check(s, _spec(mid, "P1", ref="exec-forged"))
    assert v.allowed is False
    assert "execution_authorization_bound" in v.reason


@pytest.mark.asyncio
async def test_exec_guard_revoked_rejected(migrated_engine, monkeypatch):
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    mid = await _new_mission(migrated_engine)
    ref = await _exec_grant(migrated_engine, mid)
    SM = _sm(migrated_engine)
    async with SM() as s:
        s.add(AuditLog(
            mission_id=mid, action="execution_revoked",
            target_type="execution", target_id=ref, occurred_at=_TS,
            before_json="{}", after_json="{}", actor_ref="anon-test", request_id="r",
        ))
        await s.commit()
    async with SM() as s:
        v = await guard.check(s, _spec(mid, "P1", ref=ref))
    assert v.allowed is False
    assert "execution_not_revoked" in v.reason
