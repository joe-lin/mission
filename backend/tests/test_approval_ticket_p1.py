"""§7.1 P1 ③ 回归门禁：统一 ApprovalTicket 签发、审批与 live agent 绑定。"""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services import approval_service
from app.workflows import DEFAULT_TASK_ID


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        yield s


@pytest.mark.asyncio
async def test_approval_ticket_issue_decide_verify_and_revoke(app_client, db_session, monkeypatch):
    revoked: list[str] = []
    monkeypatch.setattr(approval_service, "revoke_logto_token", lambda token: revoked.append(token) or True)

    r = await app_client.post("/api/v1/approvals/tickets", json={
        "tool_name": "wechat-publisher", "risk_level": "high",
        "args": {"title": "t", "content": "c", "timestamp": "t0"},
    })
    assert r.status_code == 200, r.text
    ticket = r.json()["data"]
    assert ticket["status"] == "waiting"
    assert ticket["approval_id"]
    assert ticket["bound_hash"].startswith(f"{ticket['canonical_version']}:")
    assert "title" in ticket["covered_fields"] and "timestamp" in ticket["ignored_fields"]

    # 未批准时无绑定授权
    assert await approval_service.verify_bound_ticket(
        db_session, approval_ref=ticket["approval_id"]
    ) is None

    d = await app_client.post(f"/api/v1/approvals/{ticket['approval_id']}/decision", json={
        "decision": "approve", "scope": "always",
    })
    assert d.status_code == 200, d.text
    authz = await approval_service.verify_bound_ticket(
        db_session, approval_ref=ticket["approval_id"]
    )
    assert authz is not None and authz.approval_ref == ticket["approval_id"]
    assert "llm" in authz.scopes

    await approval_service.revoke_always(
        db_session, context_id=ticket["context_id"], actor_ref="admin",
    )
    assert revoked == [ticket["context_id"]]
    assert await approval_service.verify_bound_ticket(
        db_session, approval_ref=ticket["approval_id"]
    ) is None


@pytest.mark.asyncio
async def test_live_workflow_with_agent_node_start_without_ticket(app_client):
    """live 启动已放开绑定票据门禁，无票据也能直接启动并推进 agent 节点。"""
    url = f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs"
    r = await app_client.post(url, json={
        "workflow_id": DEFAULT_TASK_ID, "mode": "live",
        "input": {"request": "hi"},
    })
    assert r.status_code == 200, r.text
    failed = [n for n in r.json()["data"].get("node_states", []) if n.get("status") == "failed"]
    assert all("缺少绑定审批票据" not in str(n.get("error", "")) for n in failed)

    # 显式携带绑定票据时仍可正常启动
    t = await app_client.post("/api/v1/approvals/tickets", json={
        "tool_name": "wechat-publisher", "risk_level": "high",
        "args": {"title": "t", "content": "c"},
    })
    assert t.status_code == 200, t.text
    aid = t.json()["data"]["approval_id"]
    d = await app_client.post(f"/api/v1/approvals/{aid}/decision", json={
        "decision": "approve", "scope": "once",
    })
    assert d.status_code == 200, d.text
    r2 = await app_client.post(url, json={
        "workflow_id": DEFAULT_TASK_ID, "mode": "live", "background": True,
        "input": {"request": "hi"}, "execution_approval_ref": aid,
    })
    assert r2.status_code == 200, r2.text


@pytest.mark.asyncio
async def test_workflow_live_ticket_flow_for_stock_investment(app_client):
    """前端 live 运行审批闭环：workflow:live 票据 → once 批准 → 带票据启动 live 工作流。"""
    t = await app_client.post("/api/v1/approvals/tickets", json={
        "tool_name": "workflow:live", "risk_level": "high",
        "workflow_id": "stock-investment",
        "args": {
            "workflow_id": "stock-investment",
            "workflow_version": 0,
            "mode": "live",
            "inputs_hash": '{"symbol":"600519"}',
            "start_token": "tok-1",
        },
    })
    assert t.status_code == 200, t.text
    aid = t.json()["data"]["approval_id"]
    d = await app_client.post(f"/api/v1/approvals/{aid}/decision", json={
        "decision": "approve", "scope": "once",
    })
    assert d.status_code == 200, d.text
    r = await app_client.post("/api/v1/workflows/stock-investment/runs", json={
        "workflow_id": "stock-investment", "mode": "live", "background": True,
        "input": {"symbol": "600519"}, "execution_approval_ref": aid,
    })
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_live_node_rerun_accepts_bound_approval_ref(app_client):
    """live 节点重跑可携带新批准的绑定票据，写回运行状态后再推进。"""
    t = await app_client.post("/api/v1/approvals/tickets", json={
        "tool_name": "workflow:rerun", "risk_level": "high",
        "args": {"action": "rerun", "workflow_id": DEFAULT_TASK_ID,
                 "node_id": "intent_execute", "start_token": "tok-rerun-1"},
    })
    assert t.status_code == 200, t.text
    aid = t.json()["data"]["approval_id"]
    d = await app_client.post(f"/api/v1/approvals/{aid}/decision", json={
        "decision": "approve", "scope": "once",
    })
    assert d.status_code == 200, d.text
    r = await app_client.post(f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs", json={
        "workflow_id": DEFAULT_TASK_ID, "mode": "live", "background": True,
        "input": {"request": "hi"}, "execution_approval_ref": aid,
    })
    assert r.status_code == 200, r.text
    run_id = r.json()["data"]["run_id"]
    rr = await app_client.post(
        f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs/{run_id}/nodes/intent_execute/rerun",
        json={"background": True, "execution_approval_ref": aid},
    )
    assert rr.status_code == 200, rr.text
    assert rr.json()["data"]["execution_approval_ref"] == aid


@pytest.mark.asyncio
async def test_live_node_rerun_without_ticket_allowed(db_session, app_client):
    """关闭 require_bound_approval_on_rerun 后，无票 live 节点重跑也能派生 live 授权。"""
    from agent.runtime import workflow_engine
    from app.core import policy

    assert policy.require_bound_approval_on_rerun() is False
    authz = await workflow_engine._live_authorization(db_session, {
        "actor_ref": "user:demo", "run_id": "r-hist", "node_id": "debate",
        "rerun_unbound": True,
    })
    assert authz is not None
    assert "llm" in authz.scopes
    assert authz.claim_key == ""

    # 未标记免票据时，引擎默认仍走绑定票据校验（fail-closed）
    strict = await workflow_engine._live_authorization(db_session, {
        "actor_ref": "user:demo", "run_id": "r-hist", "node_id": "debate",
    })
    assert strict is None

    # 历史无票运行单节点重跑接口不再要求 execution_approval_ref
    t = await app_client.post("/api/v1/approvals/tickets", json={
        "tool_name": "workflow:live", "risk_level": "high",
        "args": {"workflow_id": DEFAULT_TASK_ID, "start_token": "tok-start-1"},
    })
    assert t.status_code == 200, t.text
    aid = t.json()["data"]["approval_id"]
    d = await app_client.post(f"/api/v1/approvals/{aid}/decision", json={
        "decision": "approve", "scope": "once",
    })
    assert d.status_code == 200, d.text
    r = await app_client.post(f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs", json={
        "workflow_id": DEFAULT_TASK_ID, "mode": "live", "background": True,
        "input": {"request": "hi"}, "execution_approval_ref": aid,
    })
    assert r.status_code == 200, r.text
    run_id = r.json()["data"]["run_id"]
    rr = await app_client.post(
        f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs/{run_id}/nodes/intent_execute/rerun",
        json={"background": True},
    )
    assert rr.status_code == 200, rr.text


@pytest.mark.asyncio
async def test_historical_live_run_continue_without_ticket_allowed(db_session, app_client, monkeypatch):
    """实例页运行级「重跑」(/continue) 对历史无票 live 运行同样免绑定审批票据。"""
    from agent.runtime.workflow_engine import engine
    from app.api.v1 import workflow as workflow_api
    from app.services import approval_service

    definition = workflow_api._builtin(DEFAULT_TASK_ID)
    state = await engine.start(
        db_session, definition, DEFAULT_TASK_ID,
        mode="live", actor_ref="user:demo", request_id="r-hist-continue",
    )

    bound_calls: list[dict] = []

    async def _no_bound(session, *, ctx, scopes):
        bound_calls.append(ctx)
        return None

    monkeypatch.setattr(approval_service, "bound_authorization", _no_bound)
    r = await app_client.post(
        f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs/{state.run_id}/continue",
        json={},
    )
    assert r.status_code == 200, r.text
    assert bound_calls == []
    failed = [n for n in r.json()["data"].get("node_states", []) if n.get("status") == "failed"]
    assert all("缺少绑定审批票据" not in str(n.get("error", "")) for n in failed)


@pytest.mark.asyncio
async def test_node_rerun_uses_run_definition_snapshot(db_session, app_client):
    """同版本定义后续被覆盖/缺节点时，重跑仍按实例启动时落库的 definition_snapshot 解析。"""
    from agent.runtime.workflow_engine import engine
    from app.api.v1 import workflow as workflow_api
    from app.repositories import chat_repo

    definition = workflow_api._builtin(DEFAULT_TASK_ID)
    stale = definition.model_copy(update={
        "version": 1,
        "name": "旧版（无辩论节点）",
        "nodes": [n for n in definition.nodes if n.id != "intent_execute"],
    })
    await chat_repo.insert_workflow(
        db_session, DEFAULT_TASK_ID, stale.model_dump(mode="json"),
        actor_ref="user:demo", request_id="r-stale-def",
    )
    run_def = definition.model_copy(update={"version": 1})
    state = await engine.start(
        db_session, run_def, DEFAULT_TASK_ID,
        mode="live", actor_ref="user:demo", request_id="r-snap",
    )

    r = await app_client.post(
        f"/api/v1/workflows/{DEFAULT_TASK_ID}/runs/{state.run_id}/nodes/intent_execute/rerun",
        json={"background": True},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "running"
    assert any(n["node_id"] == "intent_execute" for n in data["node_states"])
    assert all("未知节点" not in str(n.get("error", "")) for n in data["node_states"])


@pytest.mark.asyncio
async def test_definition_for_state_falls_back_on_corrupted_snapshot(db_session):
    """历史快照被 "[max_depth]" 截断时，重跑/继续回退按版本解析，避免 AgentFlow 空步骤。"""
    from app.api.v1 import workflow as workflow_api
    from app.schemas.workflow import WorkflowRunState
    from app.workflows import stock_investment_workflow

    builtin = stock_investment_workflow()
    broken = builtin.model_dump(mode="json")
    for n in broken["nodes"]:
        if n["id"] == "debate":
            for s in n["meta"]["steps"]:
                for k in s:
                    s[k] = "[max_depth]"
    state = WorkflowRunState(
        run_id="r-corrupt", workflow_id="stock-investment", definition_snapshot=broken,
    )
    resolved = await workflow_api._definition_for_state(db_session, state)
    expected = [s["id"] for s in next(n for n in builtin.nodes if n.id == "debate").meta["steps"]]
    actual = [s["id"] for s in next(n for n in resolved.nodes if n.id == "debate").meta["steps"]]
    assert actual == expected
    assert "[max_depth]" not in str(resolved.model_dump())
