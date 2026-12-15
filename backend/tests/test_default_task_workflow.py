"""通用任务工作流（default）：AgentFlow 编排 → 产物落盘 → 结果反馈。"""
from app.api.v1.workflow import _BUILTIN
from app.workflows import DEFAULT_TASK_ID, default_task_workflow


def test_default_task_workflow_stages_in_order():
    assert DEFAULT_TASK_ID == "default"
    assert _BUILTIN.get(DEFAULT_TASK_ID) is default_task_workflow

    d = default_task_workflow()
    assert d.version == 3
    assert [n.id for n in d.nodes] == ["intent_execute", "materialize", "feedback"]
    assert [n.kind for n in d.nodes] == ["agent_flow", "script", "agent"]
    assert d.nodes[0].depends_on == []
    assert d.nodes[1].depends_on == ["intent_execute"]
    assert d.nodes[2].depends_on == ["materialize"]
    assert {(e.source, e.target) for e in d.edges} == {
        ("intent_execute", "materialize"),
        ("materialize", "feedback"),
    }


def test_agent_flow_node_has_intent_and_execute_steps():
    d = default_task_workflow()
    node = next(n for n in d.nodes if n.id == "intent_execute")
    assert node.kind == "agent_flow"
    assert node.meta["engine"] == "agentflow"
    steps = node.meta["steps"]
    assert [s["id"] for s in steps] == ["intent", "execute"]
    assert all(s.get("prompt") and s.get("template") for s in steps)
    assert "frontend-design" in steps[0]["prompt"]


def test_materialize_node_is_controlled_script():
    d = default_task_workflow()
    node = next(n for n in d.nodes if n.id == "materialize")
    assert node.kind == "script"
    assert node.script_language == "python"
    assert node.script_path.endswith("scripts/materialize.py")
    assert node.timeout_s >= 1
    assert node.meta.get("auth_scope") == "workspace_write"


def test_default_task_nodes_have_prompt_and_template():
    d = default_task_workflow()
    for n in d.nodes:
        assert n.meta.get("prompt"), f"{n.id} 缺少 prompt"
        assert n.meta.get("template"), f"{n.id} 缺少 dry_run 模板"
        assert n.meta.get("auth_scope"), f"{n.id} 缺少 auth_scope"
        assert n.meta.get("source") == "builtin", f"{n.id} 非内置定义"
