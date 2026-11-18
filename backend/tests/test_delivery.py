"""#6 · 交付记录与成本采集契约（requirement_id 别名 + token 用量聚合）。

不新增表：token 用量挂在既有 agent_run_* 审计行的 after_json，交付端点只读聚合。
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.mission import Mission
from app.repositories import audit_repo

_TS = "2026-11-18 10:00:00"


async def _mission(s, topic="交付记录议题") -> int:
    m = Mission(
        topic=topic, budget="B", deadline="D", forbid=None, roles_json="[]",
        stage=5, max_stage=5, clock=542, exec_step=8, seq=0,
        gate_open=0, gate_done=1, gate_manual=0, verified=1,
        auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
        created_at=_TS, updated_at=_TS,
    )
    s.add(m)
    await s.commit()
    return m.id


@pytest.mark.asyncio
async def test_delivery_record_aggregates_token_usage(app_client, migrated_engine):
    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        mid = await _mission(s)
        for i, usage in enumerate([
            {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
        ]):
            await audit_repo.insert_audit(s, {
                "mission_id": mid,
                "action": "agent_run_completed",
                "target_type": "agent_run",
                "target_id": f"run-{i}",
                "occurred_at": _TS,
                "after_json": json.dumps(
                    {"run_id": f"run-{i}", "token_usage": usage}, ensure_ascii=False
                ),
            })
        # 未采集用量的行不得当成 0 计入 calls
        await audit_repo.insert_audit(s, {
            "mission_id": mid, "action": "agent_run_completed",
            "target_type": "agent_run", "target_id": "run-2",
            "occurred_at": _TS,
            "after_json": json.dumps({"run_id": "run-2"}, ensure_ascii=False),
        })
        await s.commit()

    r = await app_client.get(f"/api/v1/missions/{mid}/delivery")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["requirement_id"] == mid and d["mission_id"] == mid
    assert d["topic"] == "交付记录议题"
    assert d["token_usage"] == {
        "prompt_tokens": 150, "completion_tokens": 60, "total_tokens": 210,
        "calls": 2, "collected": True,
    }
    assert "单价" in d["cost_note"]


@pytest.mark.asyncio
async def test_delivery_record_includes_step4_dispatch(app_client, migrated_engine):
    """交付清单的派发摘要来自最近一轮 Step 4 artifact.tasks，不是步骤摘要字段。"""
    from agent.runtime import mission_flow

    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        mid = await _mission(s, topic="派发摘要议题")

    async with SM() as s:
        await mission_flow._audit(s, mid, "mission_flow_started", {
            "flow_id": "delivery-flow", "mode": "dry_run", "topic": "派发摘要议题",
        }, flow_id="delivery-flow", actor_ref="test", request_id="r")
        await mission_flow._audit(s, mid, "mission_flow_step", {
            "flow_id": "delivery-flow", "step_no": 4, "name": "派发执行",
            "artifact": {
                "tasks": [
                    {"code": "T01", "status": "done"},
                    {"code": "T02", "status": "failed"},
                ],
                "summary": {"total": 2, "done": 1},
            },
            "run_ids": [], "at": _TS,
        }, flow_id="delivery-flow", actor_ref="test", request_id="r")
        await s.commit()

    r = await app_client.get(f"/api/v1/missions/{mid}/delivery")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["dispatch"] == [
        {"code": "T01", "status": "done"},
        {"code": "T02", "status": "failed"},
    ]


@pytest.mark.asyncio
async def test_delivery_record_empty_usage_and_requirement_alias(app_client, migrated_engine):
    SM = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with SM() as s:
        mid = await _mission(s, topic="无用量议题")

    r = await app_client.get(f"/api/v1/missions/{mid}/delivery")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["requirement_id"] == mid
    assert d["token_usage"]["collected"] is False
    assert d["token_usage"]["total_tokens"] == 0

    # 列表行同样暴露别名，且与 id 一致
    lr = await app_client.get("/api/v1/missions")
    row = next(x for x in lr.json()["data"]["items"] if x["id"] == mid)
    assert row["requirement_id"] == mid

    assert (await app_client.get("/api/v1/missions/999999/delivery")).status_code == 404
