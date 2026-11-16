"""D4 · 动态议事（真实 Agent / LLM 服务）行为与端点契约测试。

依据 signoff-d4-dynamic-deliberation-adr.md §4 / §7.1：
- 全程注入假 invoker，**不发任何真实外部调用**，验证闸门 / 授权 / 审计 / 写库。
- V8 逐字基线由 tests/test_fixtures_seed_contract.py 与前端 fixtures.spec.js 独立守住，
  本文件只验证「动态段与 seed 基线隔离、dry_run/失败回落」。

Joe 本机：cd backend && /opt/miniconda3/envs/agentenv/bin/python -m pytest tests/test_d4_dynamic_deliberation.py -q
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

import pytest
import settings
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.audit_log import AuditLog
from models.discussion_item import DiscussionItem
from models.mission import Mission
from models.mission_consensus import MissionConsensus

_TS = "2026-11-15 00:00:00"
_ROLES = ["pm", "eng", "review", "legal"]


def _sm(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


async def _new_mission(engine) -> int:
    """Stage 02 场景：gate_done=0、无任何 gate_approval 行（Gate 2 尚未出现）。"""
    async with _sm(engine)() as s:
        m = Mission(
            topic="开发一个 AI 梦想本小程序", budget="¥20,000", deadline="14 天",
            forbid="不做爬虫比价", roles_json=json.dumps(_ROLES),
            stage=2, max_stage=2, clock=542, exec_step=0, seq=1,
            gate_open=0, gate_done=0, gate_manual=0, verified=0,
            auto=0, auto_running=0, auto_paused_by_gate=0, auto_steps=0,
            created_at=_TS, updated_at=_TS,
        )
        s.add(m)
        await s.flush()
        mid = m.id
        await s.commit()
        return mid


async def _discussions(engine, mid: int) -> list[DiscussionItem]:
    async with _sm(engine)() as s:
        return list((await s.execute(
            select(DiscussionItem)
            .where(DiscussionItem.mission_id == mid)
            .order_by(DiscussionItem.sort_order)
        )).scalars().all())


async def _audit_actions(engine, mid: int) -> list[str]:
    async with _sm(engine)() as s:
        rows = list((await s.execute(
            select(AuditLog).where(AuditLog.mission_id == mid).order_by(AuditLog.id)
        )).scalars().all())
    return [r.action for r in rows]


async def _grant(app_client: AsyncClient, mid: int, roles: list[str] | None = None) -> str:
    r = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation/authorize",
        json={"roles": roles or _ROLES},
    )
    assert r.status_code == 200
    return r.json()["data"]["approval_ref"]


def _fake_invoker(spec) -> str:
    """按角色返回「立场标签 + 正文」，不联网、不读模型。"""
    if spec.agent_name == "moderator":
        return "以 AI 梦想本小程序为主线，先完成需求解析与原型，发布动作须人工授权。"
    return f"support\n{spec.agent_name} 针对本议题给出判断：先定完成标准再排期。"


@pytest.fixture
def fake_llm(monkeypatch):
    """开总闸 + 注入假 Agent；D4 端点不使用 X-Agent-Token（议事专用票据为凭证）。"""
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", _fake_invoker)
    return runner


@pytest.mark.asyncio
async def test_describe_registers_d4_chain_without_agent_factory(app_client: AsyncClient):
    """§7.1 #4：describe() 的 call_chain / readonly / non_goals 须登记 D4。"""
    data = (await app_client.get("/api/v1/agent/llm")).json()["data"]
    assert "deliberation" in data["llm"] and "deliberation" in data
    assert "逐角色 RunSpec" in data["deliberation"]["call_chain"]
    assert "prompts/*.txt" in data["llm"]["deliberation"]
    assert "agent.agent_factory" not in data["llm"]["call_chain"]
    assert any("agent_factory" in x for x in data["non_goals"])
    assert "deliberation" in data["revocation"]
    raw = json.dumps(data, ensure_ascii=False)
    for secret in (settings.praison_api_key, settings.chat_api_key):
        if secret:
            assert secret not in raw


@pytest.mark.asyncio
async def test_authorize_writes_append_only_grant(
    app_client: AsyncClient, migrated_engine
):
    mid = await _new_mission(migrated_engine)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation/authorize", json={"roles": _ROLES}
    )
    out = r.json()["data"]
    assert out["approval_ref"].startswith("delib-") and len(out["approval_ref"]) > 20
    assert out["expires_in_s"] > 0 and out["roles"] == _ROLES
    actions = await _audit_actions(migrated_engine, mid)
    assert actions == ["deliberation_authorized"]
    async with _sm(migrated_engine)() as s:
        row = (await s.execute(
            select(AuditLog).where(
                AuditLog.mission_id == mid,
                AuditLog.action == "deliberation_authorized",
            )
        )).scalars().first()
    assert row is not None and row.actor_ref.startswith("anon-")  # ② A 服务端请求级签发


@pytest.mark.asyncio
async def test_forged_grant_blocked_without_writing_tables(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    mid = await _new_mission(migrated_engine)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": "delib-forged", "roles": _ROLES, "mode": "live"},
    )
    out = r.json()["data"]
    assert out["source"] == "failed"
    assert "deliberation_authorization_bound" in out["reason"]
    assert not await _discussions(migrated_engine, mid)
    assert "deliberation_generated" not in await _audit_actions(migrated_engine, mid)


@pytest.mark.asyncio
async def test_live_deliberation_works_before_gate2_and_persists(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    """① A：Stage 02 无 gate_done / 无 gate_approval 仍可合法放行，且不削弱总闸。"""
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "live"},
    )
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["source"] == "dynamic"
    assert len(out["discussion"]) == len(_ROLES)
    assert all(d["tx"] and d["stance"] in ("support", "against", "cond", "close")
               for d in out["discussion"])
    assert out["consensus"]["tx"] and out["consensus"]["meta"]["roles"] == len(_ROLES)
    assert out["consensus"]["meta"]["degree"] == "未评估"  # 不编造共识度

    got = (await app_client.get(f"/api/v1/missions/{mid}/deliberation")).json()["data"]
    assert got["source"] == "dynamic" and got["discussion"] == out["discussion"]

    rows = await _discussions(migrated_engine, mid)
    assert [x.sort_order for x in rows] == [101, 102, 103, 104]  # 不占 seed 的 1..4
    async with _sm(migrated_engine)() as s:
        consensus = await s.get(MissionConsensus, mid)
    assert consensus is not None and consensus.agreement_pct == 0


@pytest.mark.asyncio
async def test_each_role_gets_independent_run_and_audit(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    out = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert len(out["runs"]) == len(_ROLES) + 1  # 4 位角色 + 1 次主持人收敛
    assert len({x["run_id"] for x in out["runs"]}) == len(out["runs"])
    actions = await _audit_actions(migrated_engine, mid)
    assert actions.count("agent_run_completed") == len(out["runs"])
    assert actions.count("deliberation_generated") == 1
    assert actions.count("deliberation_consumed") == 1


@pytest.mark.asyncio
async def test_grant_single_use_and_revoke(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    body = {"approval_ref": ref, "roles": _ROLES, "mode": "live"}
    first = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation", json=body
    )).json()["data"]
    assert first["source"] == "dynamic"
    again = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation", json=body
    )).json()["data"]
    assert again["source"] == "failed"
    assert "deliberation_authorization_unused" in again["reason"]

    ref2 = await _grant(app_client, mid)
    rv = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation/revoke",
        json={"approval_ref": ref2, "reason": "测试作废"},
    )
    assert rv.json()["data"]["status"] == "revoked"
    blocked = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref2, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert "deliberation_not_revoked" in blocked["reason"]
    assert "deliberation_revoked" in await _audit_actions(migrated_engine, mid)


@pytest.mark.asyncio
async def test_dry_run_and_failure_fall_back_to_fixture(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """③ B：dry_run / 总闸关闭都不写业务表，GET 明确回落 fixture。"""
    from agent.runtime.runner import runner

    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    dry = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "dry_run"},
    )).json()["data"]
    assert dry["source"] == "dry_run"
    assert (await app_client.get(
        f"/api/v1/missions/{mid}/deliberation"
    )).json()["data"]["source"] == "fixture"
    assert not await _discussions(migrated_engine, mid)

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "should not be trusted")
    ref2 = await _grant(app_client, mid)
    monkeypatch.setattr(settings, "agent_live_enabled", False)  # 总闸关 → blocked
    failed = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref2, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert failed["source"] == "failed" and "live_total_switch" in failed["reason"]
    assert not await _discussions(migrated_engine, mid)


@pytest.mark.asyncio
async def test_d4_never_imports_agent_factory_or_prompt_loader(
    app_client: AsyncClient, migrated_engine, fake_llm, monkeypatch
):
    """② A：不 import agent.agent_factory；也不用 utils.prompt_loader（其 import 期建目录）。"""
    not_imported = ["agent.agent_factory", "utils.prompt_loader", "utils.logger_handler"]
    for name in not_imported:
        monkeypatch.delitem(sys.modules, name, raising=False)
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    out = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert out["source"] == "dynamic"
    for name in not_imported:
        assert name not in sys.modules


@pytest.mark.asyncio
async def test_unknown_role_rejected_and_no_baseline_drift(
    app_client: AsyncClient, migrated_engine
):
    mid = await _new_mission(migrated_engine)
    bad = await app_client.post(
        f"/api/v1/missions/{mid}/deliberation/authorize",
        json={"roles": ["not-a-role"]},
    )
    assert bad.status_code == 422
    # 白名单过滤后为空不得签发票据（防自报角色绕过授权）。
    assert (await _audit_actions(migrated_engine, mid)) == []


@pytest.mark.asyncio
async def test_read_reports_in_flight_progress(
    app_client: AsyncClient, migrated_engine
):
    """逐角色生成期间刷新：GET 须报「在途 + 进度」，不能只回静默 fixture。"""
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    async with _sm(migrated_engine)() as s:
        s.add(AuditLog(
            mission_id=mid, action="deliberation_started",
            target_type="deliberation", target_id=ref, occurred_at=now,
            after_json=json.dumps({"expected_runs": 5}),
            actor_ref="anon-test", request_id="req-inflight",
        ))
        s.add(AuditLog(
            mission_id=mid, action="agent_run_completed",
            target_type="agent_run", target_id="run-x", occurred_at=now,
            after_json="{}", actor_ref="anon-test", request_id="req-inflight",
        ))
        await s.commit()
    got = (await app_client.get(
        f"/api/v1/missions/{mid}/deliberation"
    )).json()["data"]
    assert got["source"] == "fixture"
    assert got["in_progress"] is True
    assert got["progress"] == {"done": 1, "total": 5}


@pytest.mark.asyncio
async def test_completed_round_closes_in_flight(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    out = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert out["source"] == "dynamic" and out["in_progress"] is False
    actions = await _audit_actions(migrated_engine, mid)
    assert "deliberation_started" in actions
    assert "deliberation_generated" in actions
    got = (await app_client.get(
        f"/api/v1/missions/{mid}/deliberation"
    )).json()["data"]
    assert got["in_progress"] is False and got["source"] == "dynamic"


@pytest.mark.asyncio
async def test_dynamic_speech_carries_real_generated_timestamps(
    app_client: AsyncClient, migrated_engine, fake_llm
):
    """tm 是模拟时钟（表 CHECK 只允许 HH:MM）；真实时刻由 at 承载，且带日期。"""
    mid = await _new_mission(migrated_engine)
    ref = await _grant(app_client, mid)
    out = (await app_client.post(
        f"/api/v1/missions/{mid}/deliberation",
        json={"approval_ref": ref, "roles": _ROLES, "mode": "live"},
    )).json()["data"]
    assert out["source"] == "dynamic"
    assert out["generated_at"] and out["generated_at"].endswith("Z")
    assert len(out["discussion"]) == len(_ROLES)
    assert all(d["at"] and d["at"].endswith("Z") for d in out["discussion"])

    async with _sm(migrated_engine)() as s:
        rows = list((await s.execute(
            select(AuditLog).where(
                AuditLog.mission_id == mid,
                AuditLog.action == "agent_run_completed",
            ).order_by(AuditLog.id)
        )).scalars().all())
    audit_iso = [r.occurred_at.replace(" ", "T") + "Z" for r in rows]
    assert [d["at"] for d in out["discussion"]] == audit_iso[:len(_ROLES)]
    assert out["generated_at"] >= audit_iso[-1]
    # 不新增列：库内 tm 仍只能是 HH:MM，日期只存在于 DTO 的 at。
    dyn = await _discussions(migrated_engine, mid)
    assert all(len(r.tm) == 5 and ":" in r.tm for r in dyn)

    # 无动态段的议题：fixture 回落不带任何真实时间字段。
    mid2 = await _new_mission(migrated_engine)
    empty = (await app_client.get(
        f"/api/v1/missions/{mid2}/deliberation"
    )).json()["data"]
    assert empty["source"] == "fixture" and empty["discussion"] == []
    assert empty["generated_at"] is None
