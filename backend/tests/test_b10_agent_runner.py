"""B10 · D4 真实 Agent 执行 / LLM 服务行为测试。

自包含临时库（conftest 的 migrated_engine / app_client），全程不联网、
不加载 praisonaiagents：live 路径用注入的假 Agent，验证闸门与审计而非模型效果。

覆盖：默认 dry_run、端点登记不泄露密钥、授权不连带、服务端总闸、
live 成功链路、结果作废 append-only、app.main 不被 rag 依赖组卡住。

Joe 本机：cd backend && python -m pytest tests/test_b10_agent_runner.py -q
"""
from __future__ import annotations

import json
import sys

import pytest
import settings
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.audit_log import AuditLog
from models.gate_approval import GateApproval
from models.mission import Mission
from models.plan_item import PlanItem

_TS = "2026-11-14 00:00:00"


def _sm(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


async def _new_mission(engine, *, gate_done: int = 0, approved: bool = False) -> int:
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
        s.add(PlanItem(
            mission_id=mid, seq=1, code="P5", title="落地页发布", type="content",
            deps_json="[]", dod="dod", level="external", agent="content",
            is_parallel=0, is_on=1, fail_strategy="转人工",
        ))
        if approved:
            s.add(GateApproval(
                mission_id=mid, plan_item_code="P5", level="external",
                impact_scope="落地页发布", dod_snapshot="dod", dep_state="[]",
                decision="approved", decided_at=_TS, actor_ref="tester",
            ))
        await s.commit()
        return mid


async def _audits(engine, mid: int) -> list[AuditLog]:
    async with _sm(engine)() as s:
        return list((await s.execute(
            select(AuditLog).where(AuditLog.mission_id == mid).order_by(AuditLog.id)
        )).scalars().all())


async def _approved_ref(engine, mid: int) -> str:
    """取本议题最新一条 approved 决策行的真实 id（临时库 session 级复用，id 会累加）。"""
    async with _sm(engine)() as s:
        ga = (await s.execute(
            select(GateApproval)
            .where(GateApproval.mission_id == mid, GateApproval.decision == "approved")
            .order_by(GateApproval.id.desc())
            .limit(1)
        )).scalars().first()
    assert ga is not None
    return f"gate-approval-{ga.id}"


async def _add_decision(engine, mid: int, decision: str) -> None:
    async with _sm(engine)() as s:
        s.add(GateApproval(
            mission_id=mid, plan_item_code="P5", level="external",
            impact_scope="落地页发布", dod_snapshot="dod", dep_state="[]",
            decision=decision, decided_at=_TS, actor_ref="tester",
        ))
        await s.commit()


def _live_auth(scopes: list[str], *, approval_ref: str = "gate-approval-1") -> dict:
    return {
        "mode": "live",
        "authorization": {
            "actor_ref": "tester",
            "approval_ref": approval_ref,
            "scopes": scopes,
        },
    }


@pytest.mark.asyncio
async def test_describe_registers_endpoint_without_key(app_client: AsyncClient):
    r = await app_client.get("/api/v1/agent/llm")
    assert r.status_code == 200
    data = r.json()["data"]
    reg = data["llm"]
    assert {"model", "base_url", "timeout_s", "max_retries", "egress"} <= set(reg)
    assert reg["timeout_s"] > 0 and reg["max_calls_per_run"] == reg["max_retries"] + 1
    assert "revocation" in data and "non_goals" in data
    raw = json.dumps(r.json(), ensure_ascii=False)
    for secret in (settings.praison_api_key, settings.chat_api_key):
        if secret:
            assert secret not in raw


@pytest.mark.asyncio
async def test_unknown_mission_returns_404(app_client: AsyncClient):
    r = await app_client.post(
        "/api/v1/missions/999999/agent-runs", json={"prompt": "分析"}
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_dry_run_is_default_and_audited(app_client: AsyncClient, migrated_engine):
    mid = await _new_mission(migrated_engine)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs", json={"prompt": "给出 3 个方案"}
    )
    assert r.status_code == 200
    out = r.json()["data"]
    assert out["mode"] == "dry_run" and out["status"] == "completed"
    assert "[dry_run]" in out["answer"]
    assert out["side_effects"] == ["write_db"]
    assert out["audit_id"]

    rows = await _audits(migrated_engine, mid)
    assert len(rows) == 1 and rows[0].action == "agent_run_completed"
    assert "给出 3 个方案" not in rows[0].before_json  # 不记 prompt 全文
    assert rows[0].request_id


@pytest.mark.asyncio
async def test_live_requires_explicit_authorization(app_client: AsyncClient, migrated_engine):
    mid = await _new_mission(migrated_engine)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", "mode": "live"},
    )
    assert r.status_code == 422  # RunSpec 拒绝无授权的 live
    assert not await _audits(migrated_engine, mid)


@pytest.mark.asyncio
async def test_live_blocked_by_total_switch_and_audited(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    monkeypatch.setattr(settings, "agent_live_enabled", False)
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"])},
    )
    out = r.json()["data"]
    assert out["status"] == "blocked"
    assert "live_total_switch" in out["reason"]
    rows = await _audits(migrated_engine, mid)
    assert len(rows) == 1 and rows[0].action == "agent_run_blocked"


@pytest.mark.asyncio
async def test_authorization_is_not_inherited_from_gate(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """gate_done=1 + approved 只解锁发布基线，不能自动授予 LLM 外部调用。"""
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["publish"])},
    )
    out = r.json()["data"]
    assert out["status"] == "blocked"
    assert "scope_llm_explicit" in out["reason"]
    assert "publish_not_wired" in out["reason"]
    assert out["answer"] == ""


@pytest.mark.asyncio
async def test_live_success_and_invalidate_append_only(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "fake agent answer")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)

    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    out = r.json()["data"]
    assert out["status"] == "completed" and out["answer"] == "fake agent answer"
    assert set(out["side_effects"]) == {"llm", "write_db"}
    # 默认不信任请求体自报的 actor_ref，由服务端按 request_id 签发匿名标识。
    assert out["actor_ref"].startswith("anon-") and out["actor_ref"] != "tester"

    rows = await _audits(migrated_engine, mid)
    assert len(rows) == 1
    before = json.loads(rows[0].before_json)
    after = json.loads(rows[0].after_json)
    assert before["scopes"] == ["llm"] and before["approval_ref"] == ref
    assert after["answer_chars"] == len("fake agent answer")
    for secret in (settings.praison_api_key, settings.chat_api_key):
        if secret:
            assert secret not in rows[0].before_json + rows[0].after_json

    run_id = out["run_id"]
    v = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs/{run_id}/invalidate",
        json={"actor_ref": "tester", "reason": "结果不可用"},
    )
    assert v.status_code == 200 and v.json()["data"]["status"] == "voided"
    rows2 = await _audits(migrated_engine, mid)
    assert len(rows2) == 2  # 只追加，历史行不改
    assert rows2[0].action == "agent_run_completed"
    assert rows2[1].action == "agent_run_invalidated"
    assert "结果不可用" in rows2[1].after_json

    again = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs/{run_id}/invalidate", json={}
    )
    assert again.status_code == 404  # 不可重复作废


@pytest.mark.asyncio
async def test_app_import_does_not_pull_rag_dependency_group(app_client: AsyncClient):
    """只装 .[v2] 也能启动：factory.py / agent_factory.py 必须保持延迟加载。"""
    assert "agent.llm.factory" not in sys.modules
    assert "agent.agent_factory" not in sys.modules
    r = await app_client.get("/health")
    assert r.status_code == 200


def test_llm_service_injected_backend_retry_and_scrub():
    """service.py 的 live / 重试 / 脱敏路径，全程注入假后端、不联网。"""
    from agent.llm.service import LLMService
    from agent.runtime.contracts import AgentRunError, RunMode

    calls: list[str] = []

    def flaky(prompt: str) -> str:
        calls.append(prompt)
        if len(calls) < 2:
            raise RuntimeError("transient")
        return "ok"

    svc = LLMService(invoker=flaky, max_retries=2, timeout=10)
    assert svc.invoke("p", RunMode.DRY_RUN).startswith("[dry_run]")
    assert len(calls) == 0  # dry_run 不碰 invoker
    assert svc.invoke("p", RunMode.LIVE) == "ok"
    assert len(calls) == 2  # 首次失败后按登记策略重试一次

    def bad_invoker(prompt: str) -> str:
        raise RuntimeError(
            f"key={settings.praison_api_key}" if settings.praison_api_key else "boom"
        )

    bad = LLMService(invoker=bad_invoker, max_retries=0)
    with pytest.raises(AgentRunError) as ei:
        bad.invoke("p", RunMode.LIVE)
    for secret in (settings.praison_api_key, settings.chat_api_key):
        if secret:
            assert secret not in str(ei.value)


# ============================================================================
# 代码侧缺口回归（2026-11-15）
# P0：调用链一致 / 无模块级导入副作用 / 授权引用绑定 / 端点凭证 / actor_ref 签发
# P1：超时结果不采信 + escalated 兜底 / 联动 revoked 决策行
# P2：Gate 2 失败分支 / notify 白名单覆盖
# ============================================================================

@pytest.mark.asyncio
async def test_describe_registers_call_chain_and_execution_boundary(app_client: AsyncClient):
    data = (await app_client.get("/api/v1/agent/llm")).json()["data"]
    reg, execution = data["llm"], data["execution"]
    assert "LLMService.invoke(LIVE)" in reg["call_chain"]
    assert "agent.agent_factory" not in reg["call_chain"]
    assert "只读" in reg["readonly"]
    assert execution["max_calls_per_run"] == reg["max_retries"] + 1
    assert "事务不跨 LLM 调用" in execution["transaction"]
    assert "结果不采信" in execution["cancellation"]


@pytest.mark.asyncio
async def test_live_never_imports_agent_factory(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """live 路径不得触发 agent_factory 的模块级发布 / 联网工具加载。"""
    from agent.runtime.runner import runner

    monkeypatch.delitem(sys.modules, "agent.agent_factory", raising=False)
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "fake")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    assert r.json()["data"]["status"] == "completed"
    assert "agent.agent_factory" not in sys.modules


@pytest.mark.asyncio
async def test_forged_approval_ref_blocked(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "should not run")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref="gate-approval-999999")},
    )
    out = r.json()["data"]
    assert out["status"] == "blocked" and out["answer"] == ""
    assert "approval_ref_bound" in out["reason"]


@pytest.mark.asyncio
async def test_revoked_last_decision_blocks_live(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "should not run")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    await _add_decision(migrated_engine, mid, "revoked")
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    out = r.json()["data"]
    assert out["status"] == "blocked"
    assert "latest_decision_approved" in out["reason"]
    assert "approval_ref_bound" in out["reason"]  # 旧 approved 行不得复用


@pytest.mark.asyncio
async def test_gate_done_zero_blocks_live(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "should not run")
    mid = await _new_mission(migrated_engine, gate_done=0, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    out = r.json()["data"]
    assert out["status"] == "blocked" and "gate_done" in out["reason"]


@pytest.mark.asyncio
async def test_notify_scope_not_wired(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "should not run")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["notify"], approval_ref=ref)},
    )
    reason = r.json()["data"]["reason"]
    assert "notify_not_wired" in reason and "scope_llm_explicit" in reason


@pytest.mark.asyncio
async def test_token_required_for_live_when_configured(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_run_token", "secret-token")
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "ok")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    url = f"/api/v1/missions/{mid}/agent-runs"
    body = {"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)}

    no_token = await app_client.post(url, json=body)
    assert no_token.status_code == 401
    assert not await _audits(migrated_engine, mid)  # 未进入业务层

    with_token = await app_client.post(
        url, json=body, headers={"X-Agent-Token": "secret-token"}
    )
    assert with_token.status_code == 200
    assert with_token.json()["data"]["status"] == "completed"

    # dry_run 不产生真实副作用，本地单机仍零凭证可用
    assert (await app_client.post(url, json={"prompt": "分析"})).status_code == 200


@pytest.mark.asyncio
async def test_actor_ref_ignores_claimed_body(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """② A（Joe 2026-11-15 签字）：统一服务端签发，body/header 自报一律忽略。

    原 body 兼容模式已移除；`settings.agent_actor_ref_mode` 固定为 "server"，
    即使调用方 monkeypatch 或请求体自报，也不会采信。
    """
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_actor_ref_mode", "body")
    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "ok")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
        headers={"X-Actor-Ref": "forged"},
    )
    actor_ref = r.json()["data"]["actor_ref"]
    assert actor_ref != "tester" and actor_ref != "forged"
    assert actor_ref.startswith("anon-")  # 服务端按 request_id 派生（请求级）


@pytest.mark.asyncio
async def test_live_timeout_writes_escalation_audit(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """超时后台结果不采信，且新增 append-only 的 escalated 兜底审计行。"""
    import time

    from agent.runtime.runner import runner

    def slow(spec):
        time.sleep(0.2)
        return "late answer"

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", slow)
    monkeypatch.setattr(runner.llm, "timeout", 0.01)
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    out = r.json()["data"]
    assert out["status"] == "failed" and out["answer"] == ""
    assert "超时" in out["reason"]
    actions = [x.action for x in await _audits(migrated_engine, mid)]
    assert "agent_run_failed" in actions and "agent_run_escalated" in actions


@pytest.mark.asyncio
async def test_invalidate_revoke_gate_writes_revoked_decision(
    app_client: AsyncClient, migrated_engine, monkeypatch
):
    """显式 revoke_gate 才联动：新增 revoked 决策行，历史行不改，回到待授权态。"""
    from agent.runtime.runner import runner

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(runner, "_agent_invoker", lambda spec: "ok")
    mid = await _new_mission(migrated_engine, gate_done=1, approved=True)
    ref = await _approved_ref(migrated_engine, mid)
    r = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs",
        json={"prompt": "分析", **_live_auth(["llm"], approval_ref=ref)},
    )
    run_id = r.json()["data"]["run_id"]
    v = await app_client.post(
        f"/api/v1/missions/{mid}/agent-runs/{run_id}/invalidate",
        json={"revoke_gate": True, "reason": "联动撤销"},
    )
    assert v.status_code == 200 and v.json()["data"]["revoked_gate_id"]

    async with _sm(migrated_engine)() as s:
        rows = list((await s.execute(
            select(GateApproval)
            .where(GateApproval.mission_id == mid)
            .order_by(GateApproval.id)
        )).scalars().all())
        mission = await s.get(Mission, mid)
    assert rows[0].decision == "approved"       # 历史行不改
    assert rows[-1].decision == "revoked"       # 只追加
    assert mission.gate_done == 0 and mission.gate_open == 1
    actions = [x.action for x in await _audits(migrated_engine, mid)]
    assert "gate_revoked_by_agent_run" in actions
