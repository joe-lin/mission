"""聊天 ↔ 工作流桥接：工具捕获 / 卡片回推 / 历史透传 / worker 消费。"""
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from agent.runtime import tool_registry
from app.repositories import audit_repo, chat_repo
from app.schemas.workflow import WorkflowRunState
from app.services import event_worker, workflow_chat_service
from app.workflows import DEFAULT_ID, default_workflow
from tools.workflow_tool import drain_capture, start_capture, start_workflow


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action='group_chat_turn' "
            "AND target_type='group_chat'"
        ))
        await s.commit()
        yield s


def test_start_workflow_captures_intent():
    token = start_capture()
    try:
        assert "已提交" in start_workflow(
            "stock-investment", "分析洋河", symbol="002304", group_id="g1"
        )
        assert drain_capture() == [{
            "workflow_id": "stock-investment",
            "request": "分析洋河",
            "symbol": "002304",
            "symbols": ["002304"],
            "group_id": "g1",
        }]
    finally:
        drain_capture(token)


def test_start_workflow_normalizes_multi_symbols_and_rejects_invalid():
    """B+A2：混合串归一化为规范代码列表；无法识别/超额标的拒绝启动。"""
    token = start_capture()
    try:
        assert "已提交" in start_workflow("stock-investment", "对比分析", symbol="闪迪 SNDK, NVDA")
        assert "已提交" in start_workflow("stock-investment", "多标的", symbol="600519, 00700.HK, AAPL.US")
        captured = drain_capture()
        assert captured[0]["symbol"] == "SNDK, NVDA"
        assert captured[0]["symbols"] == ["SNDK", "NVDA"]
        assert captured[1]["symbols"] == ["600519", "00700.HK", "AAPL.US"]

        bad = start_workflow("stock-investment", "分析", symbol="600519,000858,300750,002304")
        assert "启动失败" in bad and "上限" in bad
        bad2 = start_workflow("stock-investment", "分析", symbol="闪迪")
        assert "启动失败" in bad2 and "无法识别" in bad2
        assert drain_capture() == []
    finally:
        drain_capture(token)


@pytest.mark.asyncio
async def test_launch_validates_symbol_and_persists_symbols(db_session):
    """B：入口拒绝非法 symbol；合法多标的写入 symbol/symbols 供数据节点消费。"""
    with pytest.raises(ValueError, match="无法识别"):
        await workflow_chat_service.launch(
            db_session, workflow_id="stock-investment", request="分析", symbol="闪迪",
        )
    with pytest.raises(ValueError, match="上限"):
        await workflow_chat_service.launch(
            db_session, workflow_id="stock-investment", request="分析",
            symbol="SNDK, NVDA, AAPL, MSFT",
        )
    out = await workflow_chat_service.launch(
        db_session, workflow_id="stock-investment", request="对比分析",
        symbol="闪迪 SNDK, NVDA", group_id="g-sym",
    )
    state = await workflow_chat_service.get_run_state(db_session, out["run_id"])
    assert state is not None
    assert state.inputs["symbol"] == "SNDK, NVDA"
    assert state.inputs["symbols"] == ["SNDK", "NVDA"]


def test_start_workflow_manifest_registered():
    manifest = tool_registry.get_manifest("start_workflow", "tool")
    assert manifest is not None and manifest.enabled is True
    assert any(m["name"] == "start_workflow" for m in tool_registry.list_manifests("tool"))


@pytest.mark.asyncio
async def test_launch_posts_card_and_history_returns_it(app_client, db_session):
    out = await workflow_chat_service.launch(
        db_session, workflow_id=DEFAULT_ID, request="测试任务",
        group_id="g-wf", actor_ref="tester", request_id="req-1",
    )
    assert out["run_id"]
    r = await app_client.get("/api/v1/agents/chat/history", params={"group_id": "g-wf"})
    assert r.status_code == 200, r.text
    cards = [
        m["workflow_card"] for m in r.json()["data"]["messages"]
        if m.get("workflow_card")
    ]
    assert cards and cards[-1]["run_id"] == out["run_id"]
    assert cards[-1]["status"] == "running"


@pytest.mark.asyncio
async def test_dispatch_workflow_advance_terminal_posts_card(db_session):
    """聊天触发的 run 到终态时回推完成卡片。"""
    run_id = "run-terminal-1"
    state = WorkflowRunState(
        run_id=run_id, workflow_id=DEFAULT_ID, status="succeeded", session_id="g-term",
        inputs={workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
    )
    await chat_repo.insert_workflow_run(
        db_session, run_id, DEFAULT_ID, state.model_dump(), session_id="g-term"
    )
    await db_session.commit()

    task = {
        "topic": "workflow_advance",
        "payload": {
            "run_id": run_id, "workflow_id": DEFAULT_ID, "group_id": "g-term",
            "input": {workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
        },
    }
    out = await event_worker.dispatch(db_session, task)
    assert out["status"] == "succeeded" and out["advanced"] is False
    assert out["card_posted"] is True

    rows = await audit_repo.list_group_chat_history(db_session, "g-term")
    cards = [audit_repo.chat_message_payload(r).get("workflow_card") for r in rows]
    assert any(c and c["run_id"] == run_id and c["status"] == "succeeded" for c in cards)


@pytest.mark.asyncio
async def test_dispatch_management_run_posts_no_card(db_session):
    """管理页触发的 run（无 chat 来源标记）到终态时不回推聊天卡片。"""
    run_id = "run-mgmt-1"
    state = WorkflowRunState(
        run_id=run_id, workflow_id=DEFAULT_ID, status="succeeded", session_id="ng-mgmt"
    )
    await chat_repo.insert_workflow_run(
        db_session, run_id, DEFAULT_ID, state.model_dump(), session_id="ng-mgmt"
    )
    await db_session.commit()

    task = {
        "topic": "workflow_advance",
        "payload": {
            "run_id": run_id, "workflow_id": DEFAULT_ID,
            "input": {"direction": "管理页启动"},
        },
    }
    out = await event_worker.dispatch(db_session, task)
    assert out["status"] == "succeeded" and out["card_posted"] is False

    rows = await audit_repo.list_group_chat_history(db_session, "ng-mgmt")
    cards = [audit_repo.chat_message_payload(r).get("workflow_card") for r in rows]
    assert not [c for c in cards if c and c.get("run_id") == run_id]


@pytest.mark.asyncio
async def test_live_agent_node_without_event_id_uses_run_id(db_session, monkeypatch):
    """live 总闸开启 + 绑定审批票据时，agent 节点派生 run_id 事件并携带票据授权。"""
    import settings
    from agent.runtime import workflow_engine
    from app.services import approval_service

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    req = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher", args={"title": "t", "content": "c"},
        risk_level="high", actor_ref="tester", request_id="req-1",
    )
    await approval_service.resolve(
        db_session, approval_id=req["approval_id"], decision="approve",
        scope="once", actor_ref="approver", request_id="req-1",
    )
    captured = {}

    async def fake_run(self, session, spec):
        captured["event_id"] = spec.event_id
        captured["authorization"] = spec.authorization
        from agent.runtime.contracts import RunOutcome, RunStatus
        return RunOutcome(
            run_id=spec.run_id, event_id=spec.event_id, mode=spec.mode.value,
            status=RunStatus.COMPLETED.value, agent_name=spec.agent_name,
            model="test-model", answer="ok",
        )

    from agent.runtime.runner import runner as runner_instance
    monkeypatch.setattr(type(runner_instance), "run", fake_run)
    out, error = await workflow_engine._real_agent_handler(
        {"input": "hi"},
        {"_ctx": {
            "session": db_session, "mode": "live", "run_id": "run-from-chat",
            "event_id": "", "actor_ref": "tester", "request_id": "req-1",
            "approval_ref": req["approval_id"], "node_id": "agent-1",
        }},
    )
    assert error == ""
    assert out == "ok"
    assert captured["event_id"] == "wf-run-from-chat"
    assert captured["authorization"] is not None
    assert captured["authorization"].approval_ref == req["approval_id"]
    assert captured["authorization"].claim_key == "run-from-chat:agent-1"


@pytest.mark.asyncio
async def test_run_reuses_persisted_inputs(db_session, monkeypatch):
    """worker 分次推进时 symbol 等初始参数不能丢（截图反馈的回归）。"""
    from app.api.v1.workflow import _resolve_definition
    from agent.runtime import workflow_engine

    definition = await _resolve_definition(db_session, "stock-investment")
    state = await workflow_engine.engine.start(
        db_session, definition, "stock-investment",
        inputs={"request": "分析洋河", "symbol": "002304"}, mode="dry_run",
    )
    assert state.inputs["symbol"] == "002304"

    seen = {}

    async def fake_handler(inputs, meta):
        seen.update(inputs)
        return "ok", ""

    monkeypatch.setitem(workflow_engine.engine._handlers, "script", fake_handler)
    await workflow_engine.engine.run(
        db_session, definition, state, workflow_id="stock-investment",
        inputs={"request": "分析洋河"},  # worker advance 传的 input 不含 symbol
    )
    assert seen.get("symbol") == "002304"


@pytest.mark.asyncio
async def test_history_isolated_by_chat_session(app_client, db_session):
    """不同单聊 session 的消息与工作流卡片互不串台。"""
    from app.schemas.agent_catalog import AgentChatIn
    from app.services import agent_chat_service

    async def fake_run(prompt, mode, **kwargs):
        return ("reply", None, {})

    from app.services import agent_chat_service as svc
    original = svc.chat_agent.run
    svc.chat_agent.run = fake_run
    try:
        for sid, msg in (("session-A", "A 的消息"), ("session-B", "B 的消息")):
            await svc.chat(
                db_session,
                AgentChatIn(message=msg, mode="dry_run", session_id=sid),
            )
    finally:
        svc.chat_agent.run = original

    r = await app_client.get("/api/v1/agents/chat/history", params={
        "chat_session_id": "session-A",
    })
    assert r.status_code == 200
    texts = [m["text"] for m in r.json()["data"]["messages"]]
    assert "A 的消息" in texts and "B 的消息" not in texts


@pytest.mark.asyncio
async def test_history_keeps_latest_card_per_run(db_session):
    """同一 run 多次状态卡片只保留最新一张，避免残留过期待审批。"""
    from app.services import agent_chat_service, workflow_chat_service
    from app.schemas.workflow import WorkflowRunState

    out = await workflow_chat_service.launch(
        db_session, workflow_id="stock-investment", request="分析洋河",
        symbol="002304", group_id="g-dedup",
    )
    rid = out["run_id"]
    # 追加两张后续状态卡片（waiting→succeeded）
    for status in ("waiting", "succeeded"):
        state = WorkflowRunState(
            run_id=rid, workflow_id="stock-investment", status=status,
            session_id="g-dedup",
        )
        await workflow_chat_service.post_card(
            db_session, state, group_id="g-dedup", text=f"状态 {status}"
        )

    history = await agent_chat_service.get_history(db_session, "g-dedup")
    cards = [m for m in history.messages if m.workflow_card]
    assert len(cards) == 1
    assert cards[0].workflow_card["status"] == "succeeded"


@pytest.mark.asyncio
async def test_stale_state_persist_cannot_overwrite_newer_state(db_session):
    """并发过期推进不得把已 succeeded 的运行态覆盖回 waiting。"""
    from agent.runtime.workflow_engine import StaleWorkflowStateError, engine
    from app.workflows import DEFAULT_ID

    run_id = "run-stale-guard"
    definition = default_workflow()
    state0 = await engine.start(
        db_session, definition, DEFAULT_ID, run_id=run_id, mode="dry_run"
    )
    base_id = await chat_repo.latest_workflow_run_id(db_session, run_id)

    # Worker B 先把 run 推进到终态
    state_b = state0.model_copy(deep=True)
    state_b.transition("succeeded", reason="all_nodes_completed")
    await engine._persist_and_return(
        db_session, state_b, DEFAULT_ID, "b", "req-b", expected_state_id=base_id
    )

    # Worker A 持旧 base 完成，写回必须被拒绝
    state_a = state0.model_copy(deep=True)
    state_a.transition("waiting", reason="gate_waiting:confirm")
    with pytest.raises(StaleWorkflowStateError):
        await engine._persist_and_return(
            db_session, state_a, DEFAULT_ID, "a", "req-a", expected_state_id=base_id
        )
    latest = await workflow_chat_service.get_run_state(db_session, run_id)
    assert latest is not None and latest.status == "succeeded"


@pytest.mark.asyncio
async def test_advance_skips_card_when_state_is_stale(db_session, monkeypatch):
    """过期 advance 不回推卡片，避免聊天卡片与实例页状态再次分叉。"""
    from agent.runtime.workflow_engine import StaleWorkflowStateError, engine
    from app.workflows import DEFAULT_ID

    run_id = "run-stale-advance"
    state = WorkflowRunState(
        run_id=run_id, workflow_id=DEFAULT_ID, status="running", session_id="g-stale",
        inputs={workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
    )
    await chat_repo.insert_workflow_run(
        db_session, run_id, DEFAULT_ID, state.model_dump(), session_id="g-stale"
    )
    await db_session.commit()

    async def stale_run(*args, **kwargs):
        raise StaleWorkflowStateError(run_id, 1, 2)

    monkeypatch.setattr(engine, "run", stale_run)
    out = await workflow_chat_service.advance(db_session, {
        "payload": {
            "run_id": run_id, "workflow_id": DEFAULT_ID, "group_id": "g-stale",
            "input": {workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
        }
    })
    assert out == {"status": "stale", "advanced": False, "card_posted": False}
    rows = await audit_repo.list_group_chat_history(db_session, "g-stale")
    assert not [r for r in rows if audit_repo.chat_message_payload(r).get("workflow_card")]


@pytest.mark.asyncio
async def test_advance_preserves_launch_actor_ref(db_session, monkeypatch):
    """Worker 推进聊天工作流时沿用任务入队时的 actor_ref，运行状态与卡片归属一致。"""
    from agent.runtime.workflow_engine import engine
    from app.workflows import DEFAULT_ID

    run_id = "run-actor-preserve"
    state = WorkflowRunState(
        run_id=run_id, workflow_id=DEFAULT_ID, status="running", session_id="g-actor",
        inputs={workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
    )
    await chat_repo.insert_workflow_run(
        db_session, run_id, DEFAULT_ID, state.model_dump(),
        actor_ref="user:alice", session_id="g-actor",
    )
    await db_session.commit()

    captured = {}

    async def fake_run(*args, **kwargs):
        captured["actor_ref"] = kwargs.get("actor_ref")
        return state

    monkeypatch.setattr(engine, "run", fake_run)
    out = await workflow_chat_service.advance(db_session, {
        "actor_ref": "user:alice",
        "payload": {
            "run_id": run_id, "workflow_id": DEFAULT_ID, "group_id": "g-actor",
            "input": {workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
        },
    })
    assert out["advanced"] is True
    assert captured["actor_ref"] == "user:alice"
    rows = await audit_repo.list_group_chat_history(db_session, "g-actor", actor_ref="user:alice")
    cards = [r for r in rows if audit_repo.chat_message_payload(r).get("workflow_card")]
    assert cards and cards[-1].actor_ref == "user:alice"


@pytest.mark.asyncio
async def test_ungrouped_history_includes_global_rows(db_session):
    """主聊天历史与运行列表采用一致的作用域：本人 + 历史全局行。"""
    import json
    from app.repositories import audit_repo

    for actor, text in (("user:alice", "本人消息"), ("", "全局旧消息"), ("user:bob", "他人消息")):
        await audit_repo.insert_audit(db_session, {
            "action": "group_chat_turn", "target_type": "group_chat",
            "target_id": "ungrouped", "occurred_at": "2026-12-24 18:00:00",
            "before_json": json.dumps({}, ensure_ascii=False),
            "after_json": json.dumps({"role": "user", "text": text}, ensure_ascii=False),
            "actor_ref": actor,
        })
    await db_session.commit()
    rows = await audit_repo.list_group_chat_history(db_session, "ungrouped", actor_ref="user:alice")
    texts = [audit_repo.chat_message_payload(r).get("text") for r in rows]
    assert texts == ["本人消息", "全局旧消息"]


def test_symbol_fallback_from_agent_reply():
    from app.services.agent_chat_service import _extract_symbol_fallback
    assert _extract_symbol_fallback("我把洋河股份 002304 交给分析流程") == "002304"
    assert _extract_symbol_fallback("洋河股份值得投资吗") == ""
    assert _extract_symbol_fallback("代码 600519.SH") == "600519"


@pytest.mark.asyncio
async def test_launch_prefers_builtin_definition(db_session, monkeypatch):
    """DB 里 stock-investment 存了别的工作流快照时，聊天启动仍用内置定义。"""
    from app.repositories import chat_repo
    from app.workflows import stock_investment_workflow

    # 写入一个同 id 的错定义快照
    wrong = stock_investment_workflow().model_dump(mode="json")
    wrong["name"] = "S1-S2-research 专家论证（默认）"
    await chat_repo.insert_workflow(db_session, "stock-investment", wrong)
    await db_session.commit()

    out = await workflow_chat_service.launch(
        db_session, workflow_id="stock-investment", request="分析洋河", symbol="002304",
    )
    assert out["title"] == "股票投资（双辩论 · AKShare）"

    state = await workflow_chat_service.get_run_state(db_session, out["run_id"])
    assert state.definition_snapshot.get("name") == "股票投资（双辩论 · AKShare）"
    assert any(n["id"] == "market-data" for n in state.definition_snapshot["nodes"])


@pytest.mark.asyncio
async def test_chat_history_order_user_agent_card(db_session, monkeypatch):
    """用户消息 → Agent 回复 → 工作流卡片，顺序不能颠倒。"""
    from app.schemas.agent_catalog import AgentChatIn
    from app.services import agent_chat_service

    async def fake_run(prompt, mode, **kwargs):
        return (
            "我把洋河股份 002304 交给分析流程",
            None,
            {"workflow_starts": [{
                "workflow_id": "stock-investment",
                "request": "分析洋河", "symbol": "002304", "group_id": "g-order",
            }]},
        )

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="分析洋河股份", mode="live", group_id="g-order"),
    )
    assert out.workflow_starts

    out2 = await agent_chat_service.get_history(db_session, "g-order")
    roles = [m.role for m in out2.messages]
    cards = [m.workflow_card for m in out2.messages if m.workflow_card]
    assert len(cards) == 1
    # 卡片必须是最后一条（assistant 角色），user/agent 在其之前
    assert roles[0] == "user"
    assert roles[1] == "assistant"
    assert out2.messages[-1].workflow_card is not None
    assert cards[0]["status"] == "running"


def test_chat_time_millisecond_precision():
    from app.services.agent_chat_service import _now
    from app.services.workflow_chat_service import _now as wf_now
    import re
    assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$", _now())
    assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$", wf_now())


def test_script_stderr_does_not_fail_node(tmp_path):
    """stderr 有内容（如 tqdm 进度条）但退出码 0 时，不应被当成节点错误。"""
    from agent.runtime.workflow_engine import _execute_script_sync

    out, err = _execute_script_sync(
        language="python",
        script="import sys; sys.stderr.write('0%| 1/18 [00:00<00:02]\\n'); print('OK')",
        script_path=None, cwd=tmp_path, timeout_s=10,
        env=dict(__import__("os").environ), inputs={},
    )
    assert "OK" in out
    assert err == ""


def test_fundamentals_script_warning_not_stderr():
    """AKShare 降级 warning 不应写 stderr，否则被 workflow 判节点失败。"""
    src = (Path(__file__).resolve().parents[1] / "scripts" / "stock_market_data.py").read_text(encoding="utf-8")
    assert "logging.getLogger().setLevel(logging.ERROR)" in src


@pytest.mark.asyncio
async def test_chat_launched_live_workflow_uses_unbound_authorization(db_session, monkeypatch):
    """聊天触发的 live 工作流无票据入口，按显式策略派生一次性 live 授权。"""
    import settings
    from agent.runtime import agentflow_executor
    from app.services import approval_service, workflow_chat_service

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(agentflow_executor, "run_pipeline", lambda **kw: {
        "output": "辩论完成", "outputs": {"portfolio-manager": "最终评级：持有"},
    })
    bound_calls: list = []

    async def _no_bound(session, *, ctx, scopes):
        bound_calls.append(ctx)
        return None

    monkeypatch.setattr(approval_service, "bound_authorization", _no_bound)
    out = await workflow_chat_service.launch(
        db_session, workflow_id="stock-investment", request="分析 NVDA",
        symbol="NVDA", group_id="g-unbound",
    )
    await workflow_chat_service.advance(db_session, {
        "payload": {
            "run_id": out["run_id"], "workflow_id": "stock-investment",
            "group_id": "g-unbound",
            "input": {workflow_chat_service.CHAT_SOURCE_KEY: workflow_chat_service.CHAT_SOURCE_VALUE},
        }
    })
    assert bound_calls == []
    state = await workflow_chat_service.get_run_state(db_session, out["run_id"])
    debate = next(n for n in state.node_states if n.node_id == "debate")
    assert "缺少绑定审批票据" not in str(debate.error or "")
