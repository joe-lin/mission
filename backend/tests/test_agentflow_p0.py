"""P0 重构契约测试：stock_investment / code_delivery 改用 AgentFlow 编排。

验证红线：
- 角色编排进 agent_flow 节点（step.role 指向真实内置角色）；
- dry_run 模板插值链完整（不依赖 LLM）；
- human_gate 相对位置不变（审批必须在写操作之前）；
- script 副作用节点、auth_scope 保持。
"""
from app.schemas.workflow import WorkflowDefinition


def _wf_ids(wf: WorkflowDefinition):
    return {n.id: n for n in wf.nodes}


def test_stock_debate_is_single_agent_flow():
    from app.workflows.stock_investment.workflow import stock_investment_workflow
    nodes = _wf_ids(stock_investment_workflow())
    assert nodes["debate"].kind == "agent_flow"
    assert nodes["debate"].meta["engine"] == "agentflow"
    assert len(nodes["debate"].meta["steps"]) == 8
    assert all(s.get("role") for s in nodes["debate"].meta["steps"])
    # 副作用节点仍在
    assert nodes["execution"].kind == "script"
    assert nodes["confirm"].kind == "human_gate"
    assert nodes["market-data"].script_path == "scripts/stock_market.py"


def test_stock_dry_run_template_chain():
    """每个 step 的模板只引用 input 或前序 step，保证 dry_run 输出无悬空占位符。"""
    from app.workflows.stock_investment.workflow import stock_investment_workflow
    nodes = _wf_ids(stock_investment_workflow())
    steps = nodes["debate"].meta["steps"]
    known = {"input", "market-data", "social-data", "news-data", "fundamentals-data"}
    for s in steps:
        template = s["template"]
        import re
        for ref in re.findall(r"\{\{([A-Za-z0-9_-]+)\}\}", template):
            assert ref in known, f"{s['id']} 引用未知占位符 {ref}"
        known.add(s["id"])
    assert "{{portfolio-manager}}" in nodes["execution"].meta["template"]


def test_code_delivery_gate_before_rollout():
    from app.workflows.code_delivery.workflow import code_delivery_workflow
    wf = code_delivery_workflow()
    nodes = _wf_ids(wf)
    assert [n.kind for n in wf.nodes] == ["agent_flow", "human_gate", "agent_flow"]
    gate = nodes["merge-gate"]
    assert gate.depends_on == ["preflight"]
    assert nodes["rollout"].depends_on == ["merge-gate"]
    # 驳回重跑目标指向 gate 前的受控节点
    assert gate.meta["rerun_node"] == "preflight"
    assert [s["id"] for s in nodes["preflight"].meta["steps"]] == ["review", "checks"]
    assert [s["id"] for s in nodes["rollout"].meta["steps"]] == ["merge", "deploy", "verify"]


def test_code_delivery_dry_run_template_chain():
    from app.workflows.code_delivery.workflow import code_delivery_workflow
    nodes = _wf_ids(code_delivery_workflow())
    ids = list(nodes)
    assert ids.index("preflight") < ids.index("merge-gate") < ids.index("rollout")
    assert "{{review}}" in nodes["preflight"].meta["steps"][1]["template"]
    assert "{{merge}}" in nodes["rollout"].meta["steps"][1]["template"]


def test_all_roles_resolvable():
    """每个 step.role 必须是 roles.registry 中已有的内置角色。"""
    from agent.roles.registry import resolve_role_id
    from app.workflows.stock_investment.workflow import stock_investment_workflow
    nodes = _wf_ids(stock_investment_workflow())
    for s in nodes["debate"].meta["steps"]:
        assert resolve_role_id(s["role"]), f"未知角色 {s['role']}"


import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type='workflow_run'"))
        await s.execute(text("DELETE FROM audit_log WHERE action='agent_run'"))
        await s.commit()
        yield s


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "factory,workflow_id,flow_node_id",
    [
        ("stock_investment_workflow", "stock-investment", "debate"),
        ("code_delivery_workflow", "code-delivery", "preflight"),
    ],
)
async def test_p0_workflow_dry_run_end_to_end(
    db_session, factory, workflow_id, flow_node_id,
):
    """端到端 dry_run：AgentFlow 节点跑通且终裁/检查输出无悬空占位符。"""
    from agent.runtime.workflow_engine import WorkflowEngine
    from app import workflows

    definition = getattr(workflows, factory)()
    engine = WorkflowEngine()
    state = await engine.start(
        db_session, definition, workflow_id,
        inputs={"request": "分析 600519", "symbol": "600519"},
        mode="dry_run", run_id=f"p0-{workflow_id}",
    )
    state = await engine.run(db_session, definition, state, workflow_id=workflow_id)
    flow_node = next(s for s in state.node_states if s.node_id == flow_node_id)
    assert flow_node.status == "succeeded", f"节点失败: {flow_node.error or flow_node.output}"
    assert "{{" not in (flow_node.output or ""), "dry_run 输出不应残留未替换占位符"
    assert state.prompt_refs, "运行快照应记录已加载的 prompt_ref@version"
    assert all("@" in r for r in state.prompt_refs)
    from app.repositories import chat_repo
    row = await chat_repo.latest_workflow_run(db_session, f"p0-{workflow_id}")
    assert row is not None
    assert chat_repo.payload(row)["state"]["prompt_refs"] == state.prompt_refs


@pytest.mark.asyncio
async def test_stream_run_does_not_pin_db_session(monkeypatch):
    """SSE 长连接不得注入请求级 session，否则占满连接池拖慢普通刷新。"""
    import inspect
    from types import SimpleNamespace
    from app.api.v1.workflow import stream_run
    from app.repositories import chat_repo

    assert "session" not in inspect.signature(stream_run).parameters

    async def fake_latest(_session, _run_id):
        return SimpleNamespace(after_json={
            "state": {"status": "succeeded", "events": [{"event": "node_succeeded"}]},
        })

    monkeypatch.setattr(chat_repo, "latest_workflow_run", fake_latest)
    async def not_disconnected():
        return False

    req = SimpleNamespace(is_disconnected=not_disconnected)
    resp = await stream_run("default", "run-1", req)
    assert resp.headers["cache-control"] == "no-cache"
    assert resp.headers["x-accel-buffering"] == "no"
    chunks = [c async for c in resp.body_iterator]
    text = "".join(chunks)
    assert '"event": "run_end"' in text
    assert '"event": "node_succeeded"' in text


def test_compose_output_keeps_middle_step():
    """compose_output 汇总所有 step 正文，交易员等中间步骤不被末步吞掉。"""
    from agent.runtime.agentflow_executor import run_pipeline

    steps = [
        {"id": "trader", "name": "交易员提案", "template": "[交易员] 建议买入"},
        {"id": "portfolio", "name": "组合经理终裁", "template": "[终裁] {{trader}} → 持有"},
    ]
    res = run_pipeline(
        steps=steps, inputs={"request": "分析 002304"},
        mode="dry_run", compose_output=True,
    )
    assert "交易员提案" in res["output"]
    assert "[交易员] 建议买入" in res["output"]
    assert "组合经理终裁" in res["output"]
    assert res["outputs"]["trader"] == "[交易员] 建议买入"


def test_role_persona_keeps_original_role_prompt():
    """role step 的人设必须以角色原始 prompt 为主体，不被只读边界覆盖。"""
    from agent.runtime.agentflow_executor import build_role_persona

    role_id, persona = build_role_persona("stock_trader", "【本节点任务】给出交易提案")
    assert role_id == "stock_trader"
    assert "你是股票交易员" in persona
    assert "给出明确的买入/卖出/持有建议" in persona
    assert "【本节点任务】给出交易提案" in persona
    assert "【执行边界】" in persona
    assert not persona.startswith("你是只读任务型 Agent")


def test_debate_node_enables_compose_output():
    from app.workflows.stock_investment.workflow import stock_investment_workflow
    nodes = _wf_ids(stock_investment_workflow())
    assert nodes["debate"].meta.get("compose_output") is True
