"""代码交付流水线内置工作流定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

CODE_DELIVERY_ID = "code-delivery"


def code_delivery_workflow() -> WorkflowDefinition:
    """代码交付流水线（AgentFlow 编排版）。

    流水线：审代码 → 跑检查 → [人工确认合并] → 合代码 → 自动上线 → 核对线上版本。

    设计边界：
    - gate 前后的只读步骤各由一个 agent_flow 节点顺序编排（每步 tools=[] 受控只读）：
        preflight（审代码→跑检查）→ merge-gate → rollout（合代码→上线→核对）；
      逐 step 输出写回 inputs，供 gate 预览与下游模板插值；
    - 人工审批必须在合代码/上线之前，因此 gate 不能移到所有步骤之后；
    - 真正的写操作由 event_dispatch 链路与人工 gate 承担；
    - dry_run 下每步走确定性模板替换，便于无 LLM 验证拓扑。
    """
    # (step id, 显示名, prompt, dry_run模板) —— gate 前
    preflight_steps = [
        ("review", "审代码",
         "审查本轮待交付的代码改动。依据审查要点（AGENTS.md 或输入材料里的 review.points）"
         "逐条给出发现：挡上线的问题与建议；只报告不改代码。输出结构化审查结论。",
         "[审代码结论] {{input}}"),
        ("checks", "跑检查",
         "基于审查结论规划需要运行的检查项（CI workflow / job、测试、静态检查），"
         "列出检查命令与通过/失败判据；本步骤只生成检查清单，不实际执行远端操作。",
         "[检查清单] 基于审查：{{review}}"),
    ]
    # gate 后
    rollout_steps = [
        ("merge", "合代码",
         "依据已获人工批准的审查与检查结果，生成合并 PR 的步骤与说明"
         "（含目标分支、合并方式、关联 issue 的 Closes #N）；本步骤输出执行指令，不直接改远端。",
         "[合并指令] 审查：{{review}}；检查：{{checks}}"),
        ("deploy", "自动上线",
         "依据合并结果生成上线步骤（触发 ship workflow、等待部署完成），"
         "列出需核对的部署产物与版本标识；本步骤输出上线指令，不直接改远端。",
         "[上线指令] 合并：{{merge}}"),
        ("verify", "核对线上版本",
         "依据上线指令给出线上版本核对方案：访问 health.url，按 field/pattern 提取 commit SHA，"
         "与本轮合并 commit 比对，输出一致/不一致结论与后续动作。",
         "[版本核对] 上线：{{deploy}}"),
    ]

    def flow_meta(steps, prompt, template):
        return {
            "engine": "agentflow", "auth_scope": "deliberation", "source": "builtin",
            "prompt": prompt, "template": template,
            "steps": [
                {"id": sid, "name": label, "prompt": p, "template": t}
                for sid, label, p, t in steps
            ],
        }

    nodes = [
        WorkflowNode(
            id="preflight", name="审代码+跑检查（AgentFlow）", kind="agent_flow", ref="agentflow",
            position={"x": 0.0, "y": 0.0}, depends_on=[],
            meta=flow_meta(preflight_steps, "由 AgentFlow 顺序编排审代码与跑检查两个受控步骤。",
                           "[审代码+检查] {{input}}"),
        ),
        WorkflowNode(
            id="merge-gate", name="人工确认合并", kind="human_gate", ref="merge-gate",
            position={"x": 260.0, "y": 0.0}, depends_on=["preflight"],
            meta={
                "prompt": "请人工确认审查结论与检查结果，决定是否合代码并上线。",
                "auth_scope": "deliberation", "source": "builtin",
                "rerun_node": "preflight",
            },
        ),
        WorkflowNode(
            id="rollout", name="合代码→上线→核对（AgentFlow）", kind="agent_flow", ref="agentflow",
            position={"x": 520.0, "y": 0.0}, depends_on=["merge-gate"],
            meta=flow_meta(rollout_steps,
                           "由 AgentFlow 顺序编排合代码、自动上线、核对线上版本三个受控步骤。",
                           "[上线核对] 依据审批：{{merge-gate}}"),
        ),
    ]
    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(version=1, name="代码交付流水线",
                              nodes=nodes, edges=edges)
