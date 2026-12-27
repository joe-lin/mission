"""§7.0 Blocker 2 / 8 回归门禁：三个既有 P0 Bug + 审批参数规范化契约。"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import approval_args, policy
from app.services import approval_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type IN ('tool_approval', 'agent_run') "
            "OR action='group_chat_turn'"
        ))
        await s.commit()
        yield s


def test_resolve_approvable_covers_skill_and_callable_alias():
    from agent.runtime.tool_registry import resolve_approvable

    for name in ("wechat-publisher", "publish_wechat_article", "wechat_publisher"):
        m = resolve_approvable(name)
        assert m is not None, name
        assert m.name == "wechat-publisher"
        assert m.kind == "skill"
        assert m.approval_required is True
        assert m.risk_level == "high"


@pytest.mark.asyncio
async def test_wechat_publisher_approver_not_skipped(monkeypatch):
    import sys
    from types import SimpleNamespace
    from agent.runtime import chat_agent
    from app.services import approval_service

    captured: dict = {}

    class FakeAgent:
        pass

    def fake_build_mission_agent(**kwargs):
        captured.update(kwargs)
        return FakeAgent()

    class FakeResult:
        answer = "ok"
        trace = SimpleNamespace(token_usage={}, tool_calls=[], prompt_refs=[])

    async def fake_run_chat_team_async(*args, **kwargs):
        return FakeResult()

    # 仅验证 chat_agent 的 approver 接线，不拉起 praisonaiagents 重依赖
    fake_factory = SimpleNamespace(
        factory=SimpleNamespace(
            build_mission_agent=fake_build_mission_agent,
            build_chat_task=lambda agent, question: (agent, question),
            run_chat_team_async=fake_run_chat_team_async,
        ),
        drain_process_log_capture=lambda token: {},
        drain_tool_call_capture=lambda token: {},
        start_process_log_capture=lambda: None,
        start_tool_call_capture=lambda: None,
    )
    monkeypatch.setitem(sys.modules, "agent.agent_factory", fake_factory)
    checked: list = []

    def fake_check_tool_approval_sync(**kwargs):
        checked.append(kwargs)
        return {"approved": False}

    monkeypatch.setattr(approval_service, "check_tool_approval_sync", fake_check_tool_approval_sync)
    await chat_agent.run(
        "发公众号", use_tools=True, declared_skills=["wechat-publisher"],
        approval_context={"actor_ref": "owner", "request_id": "req-1"},
    )
    approver = captured.get("approver")
    assert callable(approver)
    assert approver("publish_wechat_article", {"title": "t", "content": "c"}) is False
    assert len(checked) == 1
    assert checked[0]["tool_name"] == "wechat-publisher"
    assert checked[0]["risk_level"] == "high"
    assert checked[0]["args"]["title"] == "t"
    # 未声明 approval_required 的工具不触发审批
    assert approver("memory_write", {"key": "k"}) is True


@pytest.mark.asyncio
async def test_approval_resolve_no_nameerror_ttl_and_self_approve_denied(db_session):
    req = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher",
        args={"title": "t", "content": "c", "timestamp": "t0"},
        risk_level="high", actor_ref="owner", request_id="req-1",
    )
    assert req["approved"] is False
    # self-approve always 禁止（含 admin）
    with pytest.raises(PermissionError, match="不允许自批"):
        await approval_service.resolve(
            db_session, approval_id=req["approval_id"], decision="approve",
            scope="always", actor_ref="owner", request_id="req-2",
        )
    # 他人批 always：30 天 TTL + 不抛 NameError
    result = await approval_service.resolve(
        db_session, approval_id=req["approval_id"], decision="approve",
        scope="always", actor_ref="approver", request_id="req-2",
    )
    assert result["approved"] is True
    assert result["context_id"] == req["context_id"]
    expires = datetime.strptime(result["expires_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    assert 29 <= (expires - datetime.now(timezone.utc)).days <= 30

    allowed = await approval_service._approval_allowed(db_session, req["context_id"], "")
    assert allowed and allowed["scope"] == "always"
    await approval_service.revoke_always(
        db_session, context_id=req["context_id"], actor_ref="admin", request_id="req-3",
    )
    assert await approval_service._approval_allowed(db_session, req["context_id"], "") is None

    with pytest.raises(LookupError):
        await approval_service.resolve(
            db_session, approval_id="unknown-id", decision="approve", actor_ref="approver",
        )
    with pytest.raises(ValueError):
        await approval_service.resolve(
            db_session, approval_id=req["approval_id"], decision="maybe", actor_ref="approver",
        )


@pytest.mark.asyncio
async def test_approval_resolve_recovers_group_id(db_session):
    req = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher", args={"title": "t", "content": "c"},
        risk_level="high", actor_ref="owner", request_id="req-group-1",
        group_id="group-42",
    )
    await approval_service.resolve(
        db_session, approval_id=req["approval_id"], decision="approve",
        scope="once", actor_ref="approver", request_id="req-group-1",
    )
    from models.audit_log import AuditLog
    from app.repositories.chat_repo import payload
    rows = (await db_session.execute(
        __import__("sqlalchemy").select(AuditLog).where(
            AuditLog.action == "group_chat_turn", AuditLog.actor_ref == "approver"
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().all()
    assert rows and payload(rows[0]).get("group_id") == "group-42"


def test_approval_args_canonical_version_and_display_contract():
    args = {"title": "t", "content": "c", "timestamp": "t0", "request_id": "r1"}
    c1 = approval_args.canonicalize_args(
        "tool:call", "wechat-publisher", args, owner_ref="owner", risk_level="high",
    )
    c2 = approval_args.canonicalize_args(
        "tool:call", "wechat-publisher", {**args, "timestamp": "t1", "request_id": "r2"},
        owner_ref="owner", risk_level="high",
    )
    assert c1.bound_hash == c2.bound_hash
    assert "title" in c1.covered_fields and "content" in c1.covered_fields
    assert "timestamp" in c1.ignored_fields and "request_id" in c1.ignored_fields
    assert c1.is_high_risk is True
    assert c1.display_args["title"] == "t"
    assert c1.bound_hash.startswith(f"{c1.canonical_version}:")
    # canonical_version 升版使旧票据失效
    bumped = approval_args.canonicalize_args(
        "tool:call", "wechat-publisher", args, owner_ref="owner", risk_level="high",
        rules={"canonical_version": c1.canonical_version + 1, "volatile_field_denylist": [],
               "semantic_field_allowlist": {}},
    )
    assert bumped.bound_hash != c1.bound_hash
    # 凭证键脱敏
    assert approval_args.redact_payload({"api_key": "sk-abcdefgh1234"})["api_key"] == "<redacted>"


@pytest.mark.asyncio
async def test_live_gate_blocks_agent_nodes_and_rules_autoloop(db_session, monkeypatch, tmp_path):
    import settings
    from agent.runtime import workflow_engine
    from app.core import policy

    monkeypatch.setattr(settings, "agent_live_enabled", False)
    ctx = {"session": db_session, "mode": "live", "run_id": "r-gate", "event_id": ""}
    out, err = await workflow_engine._real_agent_handler({"input": "hi"}, {"_ctx": ctx})
    assert err == "" and "[dry_run]" in out
    # agent_flow 同样受总闸约束，不进入 live 执行
    out2, err2 = await workflow_engine._agent_flow_handler({}, {"_ctx": ctx, "steps": []})
    assert "AgentFlow 节点缺少 steps" in err2 or "steps" in err2

    # 生产启动拒绝 mode=live + 总闸关闭
    monkeypatch.setenv("MISSION_ENV", "prod")
    with pytest.raises(policy.PolicySchemaError, match="AGENT_LIVE_ENABLED=false"):
        policy.startup_validate(settings_module=settings)

    # event_worker 生效 mode 也回落 dry_run
    assert policy.effective_mode("live", live_enabled=False) == "dry_run"
    assert policy.effective_mode("live", live_enabled=True) == "live"
    # 显式 dry_run 不被总闸抬升为 live（否则工作流画布选 dry_run 也会触发 live 审批票据门禁）
    assert policy.effective_mode("dry_run", live_enabled=True) == "dry_run"
    assert policy.effective_mode("dry_run", live_enabled=False) == "dry_run"


@pytest.mark.asyncio
async def test_live_agent_handler_requires_bound_approval(db_session, monkeypatch):
    import settings
    from agent.runtime import workflow_engine

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    ctx = {"session": db_session, "mode": "live", "run_id": "r-no-ticket", "event_id": ""}
    out, err = await workflow_engine._real_agent_handler({"input": "hi"}, {"_ctx": ctx})
    assert out == "" and "禁止 handler 自签" in err
    out2, err2 = await workflow_engine._agent_flow_handler(
        {}, {"_ctx": ctx, "steps": [{"name": "s"}]}
    )
    assert out2 == "" and "禁止 handler 自签" in err2


@pytest.mark.asyncio
async def test_agent_flow_handler_falls_back_to_step_outputs(db_session, monkeypatch):
    """历史快照未开 compose_output 时，step 正文仍汇总为节点产出，避免 succeeded 但 0 字节。"""
    from agent.runtime import agentflow_executor, workflow_engine

    monkeypatch.setattr(agentflow_executor, "run_pipeline", lambda **kw: {
        "output": "",
        "outputs": {"bull": "买入论证", "portfolio-manager": "最终评级：持有"},
    })
    ctx = {"session": db_session, "mode": "dry_run", "run_id": "r-fallback", "event_id": ""}
    steps = [
        {"id": "bull", "name": "多头研究员", "template": ""},
        {"id": "portfolio-manager", "name": "组合经理终裁", "template": ""},
    ]
    out, err = await workflow_engine._agent_flow_handler({}, {"_ctx": ctx, "steps": steps})
    assert err == ""
    assert "买入论证" in out and "最终评级：持有" in out
    assert "多头研究员" in out and "组合经理终裁" in out


@pytest.mark.asyncio
async def test_claim_key_prevents_replay(db_session):
    from agent.runtime.contracts import Authorization, RunMode, RunSpec, SideEffect
    from app.services.permission_provider import provider

    def _spec():
        return RunSpec(
            event_id="evt-claim", prompt="hi", agent_name="tester", mode=RunMode.LIVE,
            authorization=Authorization(
                actor_ref="tester", approval_ref="apr-1",
                scopes=frozenset({SideEffect.AGENT_CALL.value, SideEffect.LLM.value}),
                claim_key="run-1:node-1",
            ),
        )

    assert (await provider.check(db_session, _spec())).allowed is True
    verdict = await provider.check(db_session, _spec())
    assert verdict.allowed is False
    assert "已被占用" in verdict.reason
