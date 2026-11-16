"""D4 执行 · advance 真实通道集成测试（端点级）。

依据 signoff-d4-execution-adr.md §4：authorize → advance(execution_auth) 真实回写
task_runtime；P5 仅 draft（FR-13：gate_done=0 不标记完成）；A1 不持久化；无授权回落 offline。
全程注入假 invoker，不联网。

Joe 本机：cd backend && python -m pytest tests/test_execution_real.py -q
"""
from __future__ import annotations

import json

import pytest
import settings
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.audit_log import AuditLog
from models.mission import Mission
from models.plan_item import PlanItem
from models.task_runtime import TaskRuntime

_TS = "2026-11-15 00:00:00"


def _sm(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


async def _new_mission(engine, *, exec_step: int = 0) -> int:
    SM = _sm(engine)
    async with SM() as s:
        m = Mission(
            topic="t", budget="¥20,000", deadline="14 天", forbid=None,
            roles_json=json.dumps(["PM", "Researcher"]), stage=4, max_stage=5,
            clock=542, exec_step=exec_step, seq=1, gate_open=0, gate_done=0,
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


async def _authorize(app_client, mid, tasks=None):
    r = await app_client.post(
        f"/api/v1/missions/{mid}/execution-authorize",
        json={"tasks": tasks or ["P1", "P2", "P3", "P4"]},
    )
    assert r.status_code == 200
    return r.json()["data"]["approval_ref"]


async def _rt(engine, mid, code):
    async with _sm(engine)() as s:
        pi = (await s.execute(
            select(PlanItem).where(PlanItem.mission_id == mid, PlanItem.code == code)
        )).scalars().first()
        tr = (await s.execute(
            select(TaskRuntime).where(
                TaskRuntime.mission_id == mid, TaskRuntime.plan_item_id == pi.id)
        )).scalars().first()
        return (tr.status, tr.progress) if tr else (None, None)


@pytest.mark.asyncio
async def test_advance_real_writes_p1_p4_done(app_client, migrated_engine, monkeypatch):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: f"real out {spec.plan_item_code}")
    mid = await _new_mission(migrated_engine)
    ref = await _authorize(app_client, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/advance",
        json={"execution_auth": {"actor_ref": "tester", "approval_ref": ref, "mode": "live"}},
    )
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["advanced"] is True
    for code in ("P1", "P2", "P3", "P4"):
        status, progress = await _rt(migrated_engine, mid, code)
        assert status == "done" and progress == 100, (code, status, progress)
    # P5 在 step 1 真实通道中产出 draft（FR-13：external 不标记完成，仅 review/80）
    p5_status, p5_progress = await _rt(migrated_engine, mid, "P5")
    assert p5_status == "review" and p5_progress == 80, (p5_status, p5_progress)
    assert out["real"] and out["real"][0]["code"] == "P5"
    assert out["real"][0]["draft"]


@pytest.mark.asyncio
async def test_advance_real_p5_only_draft_fr13(app_client, migrated_engine, monkeypatch):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "待发布文案 draft 内容")
    mid = await _new_mission(migrated_engine, exec_step=5)  # 下一步写 P5
    ref = await _authorize(app_client, mid, tasks=["P5"])
    r = await app_client.post(
        f"/api/v1/missions/{mid}/advance",
        json={"execution_auth": {"actor_ref": "tester", "approval_ref": ref, "mode": "live"}},
    )
    assert r.status_code == 200
    out = r.json()["data"]
    status, progress = await _rt(migrated_engine, mid, "P5")
    # FR-13：gate_done=0 时 external 任务只到 review/80，绝不 done
    assert status == "review" and progress == 80, (status, progress)
    assert out["real"] and out["real"][0]["code"] == "P5"
    assert "draft" in out["real"][0] and out["real"][0]["draft"]
    # A1：draft 不落 task_runtime（无该列），status 非 done 即证明未持久化完成态


@pytest.mark.asyncio
async def test_advance_offline_fallback_without_auth(app_client, migrated_engine):
    mid = await _new_mission(migrated_engine)
    r = await app_client.post(f"/api/v1/missions/{mid}/advance", json={})
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["real"] == []  # 无授权不触发真实执行
    # step 1 离线写入 EXEC_WRITES[1] 原值（running/25），而非真实 done/100
    status, progress = await _rt(migrated_engine, mid, "P1")
    assert status == "running" and progress == 25, (status, progress)


@pytest.mark.asyncio
async def test_authorize_and_revoke_append_only(app_client, migrated_engine):
    mid = await _new_mission(migrated_engine)
    ref = await _authorize(app_client, mid)
    rv = await app_client.post(
        f"/api/v1/missions/{mid}/execution-revoke",
        json={"approval_ref": ref, "reason": "测试作废"},
    )
    assert rv.status_code == 200 and rv.json()["data"]["status"] == "revoked"
    async with _sm(migrated_engine)() as s:
        actions = [x.action for x in (await s.execute(
            select(AuditLog).where(AuditLog.mission_id == mid).order_by(AuditLog.id)
        )).scalars().all()]
    assert actions == ["execution_authorized", "execution_revoked"]
