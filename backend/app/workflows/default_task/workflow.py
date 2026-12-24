"""通用任务工作流（id: default）内置定义。

四阶段：意图识别 → 任务执行 → 产物落盘 → 结果反馈。
其中「意图识别 → 任务执行」由 PraisonAI AgentFlow 编排（POC），但每个 step 仍是
Mission 受控 Agent 调用：只读、无工具、技能正文注入、权限校验与逐步审计保留。

外部写操作仍由受控 script 节点 materialize 承担：仅 live 执行、文件名取自 request、
限定 backend 根目录。
"""
from __future__ import annotations

from agent.roles.prompt_bundle import workflow_prompt
from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

DEFAULT_TASK_ID = "default"

_MATERIALIZE_PATH = "app/workflows/default_task/scripts/materialize.py"

def default_task_workflow() -> WorkflowDefinition:
    nodes = [
        WorkflowNode(
            id="intent_execute", name="意图识别→任务执行（AgentFlow）",
            kind="agent_flow", ref="agentflow",
            position={"x": 0.0, "y": 0.0}, depends_on=[],
            meta={
                "engine": "agentflow",
                "prompt": "由 AgentFlow 顺序编排意图识别与任务执行两个受控步骤。",
                "template": "[AgentFlow] {{request}}",
                "auth_scope": "deliberation",
                "source": "builtin",
                "steps": [
                    {
                        "id": "intent", "name": "意图识别",
                        "prompt": workflow_prompt("default_task", "intent"),
                        "template": "[意图识别] {{request}}",
                    },
                    {
                        "id": "execute", "name": "任务执行",
                        "prompt": workflow_prompt("default_task", "execute", shared_blocks=("real_data",)),
                        "template": "[任务执行] 依据意图：{{intent}}",
                    },
                ],
            },
        ),
        WorkflowNode(
            id="materialize", name="产物落盘", kind="script", ref="materialize",
            position={"x": 260.0, "y": 0.0}, depends_on=["intent_execute"],
            script_language="python", script_path=_MATERIALIZE_PATH, timeout_s=60,
            meta={
                "script_language": "python",
                "script_path": _MATERIALIZE_PATH,
                "timeout_s": 60,
                "prompt": (
                    "从执行产物提取代码块，按 request 指定的文件名写入 backend 根目录；"
                    "仅 live 执行，dry_run 只预览。无明确文件名或无代码块时跳过，绝不编造落盘成功。"
                ),
                "template": "[产物落盘] 依据执行：{{intent_execute}}",
                "auth_scope": "workspace_write",
                "source": "builtin",
            },
        ),
        WorkflowNode(
            id="feedback", name="结果反馈", kind="agent", ref="feedback",
            position={"x": 520.0, "y": 0.0}, depends_on=["materialize"],
            meta={
                "prompt": workflow_prompt("default_task", "feedback"),
                "template": (
                    "[结果反馈] 依据执行：{{intent_execute}}；落盘：{{materialize}}"
                ),
                "auth_scope": "deliberation",
                "source": "builtin",
            },
        ),
    ]
    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(
        version=3,
        name="通用任务（AgentFlow 意图识别→执行→产物落盘→结果反馈）",
        nodes=nodes, edges=edges,
    )
