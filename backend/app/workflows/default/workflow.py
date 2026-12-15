"""五步 Agent 编排（默认）内置工作流定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode
from agent.roles import FLOW_STEPS

DEFAULT_ID = "default-five-step"

# (id, no, name, kind, ref, depends_on, auth_scope, enabled, after_step)
_SAMPLE_STEPS: list[tuple[str, int, str, str, str | int, list[str], str, bool, bool]] = [
    ("S1", 1, "提交议题 · 约束解析", "agent", 1, [], "deliberation", True, False),
    ("S2-research", 2, "专家议事 · 调研/合规并行 + 技术评估", "agent", "2_research", ["S1"], "deliberation", True, False),
    ("S2-compliance", 2, "专家议事·合规", "agent", "2_compliance", ["S1"], "deliberation", True, False),
    ("S2-tech", 2, "专家议事·技术", "agent", "2_tech", ["S1"], "deliberation", True, False),
    ("S3", 3, "计划确认 · 编译执行契约", "agent", 3,
     ["S2-research", "S2-compliance", "S2-tech"], "deliberation", True, False),
    ("S4", 4, "编排执行 · Mission 派发追踪", "agent", 4, ["S3"], "execution", True, False),
    ("S5", 5, "结果交付 · 汇总验收", "agent", 5, ["S4"], "deliberation", True, False),
    ("acceptance", 5, "确定性验收机检", "script", "acceptance_checks", ["S5"], "none", False, True),
    ("publish-gate", 4, "人工授权关口", "human_gate", "gate_open", ["S4"], "none", False, True),
]


def default_workflow() -> WorkflowDefinition:
    """通用工作流引擎示例定义（历史 id `default-five-step`，仅作回归夹具）。"""
    nodes: list[WorkflowNode] = []
    for step_id, no, name, kind, ref, deps, scope, enabled, after_step in _SAMPLE_STEPS:
        col = no
        row = sum(1 for s in _SAMPLE_STEPS if s[1] == col and s[0] < step_id)
        nodes.append(WorkflowNode(
            id=step_id, name=name, kind=kind, ref=str(ref),
            position={"x": float((col - 1) * 260), "y": float(row * 120)},
            depends_on=list(deps),
            meta={"after_step": after_step, "auth_scope": scope,
                  "enabled": enabled, "no": no,
                  "agent_id": FLOW_STEPS.get(ref, str(ref))},
        ))
    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(version=1, name="五步 Agent 编排（默认）",
                              nodes=nodes, edges=edges)
