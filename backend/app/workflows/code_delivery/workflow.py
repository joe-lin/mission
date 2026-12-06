"""代码交付流水线内置工作流定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

CODE_DELIVERY_ID = "code-delivery"


def code_delivery_workflow() -> WorkflowDefinition:
    """代码交付流水线。

    流水线：审代码 → 跑检查 → 合代码 → 自动上线 → 核对线上版本。
    按 mission 的 DAG 语义落成 5 个 agent 节点 + 合代码前的人工审批关口：

      审代码 → 跑检查 → 人工确认合并 → 合代码 → 自动上线 → 核对线上版本

    设计边界：
    - 节点为 agent 类型，用 prompt 描述每步任务；编排与展示可跑可见。
    - runner 对 CLI agent 注入只读前缀，节点负责「分析/审查/生成指令」，
      真正的写操作由 event_dispatch 链路与人工 gate 承担。
    - 所有节点 auth_scope=deliberation（只读），合代码前由 human_gate 拍板。
    - dry_run 下每个 agent 节点给出确定性摘要模板，便于无 LLM 验证拓扑。
    """
    steps = [
        # (id, 名称, kind, 依赖, prompt, dry_run 模板)
        ("review", "审代码", "agent", [],
         "审查本轮待交付的代码改动。依据审查要点（AGENTS.md 或输入材料里的 review.points）"
         "逐条给出发现：挡上线的问题与建议；只报告不改代码。输出结构化审查结论。",
         "[审代码结论] {{input}}"),
        ("checks", "跑检查", "agent", ["review"],
         "基于审查结论规划需要运行的检查项（CI workflow / job、测试、静态检查），"
         "列出检查命令与通过/失败判据；本节点只生成检查清单，不实际执行远端操作。",
         "[检查清单] 基于审查：{{review}}"),
        ("merge-gate", "人工确认合并", "human_gate", ["checks"],
         "请人工确认审查结论与检查结果，决定是否合代码并上线。", ""),
        ("merge", "合代码", "agent", ["merge-gate"],
         "依据已获人工批准的审查与检查结果，生成合并 PR 的步骤与说明"
         "（含目标分支、合并方式、关联 issue 的 Closes #N）；本节点输出执行指令，不直接改远端。",
         "[合并指令] 审查：{{review}}；检查：{{checks}}"),
        ("deploy", "自动上线", "agent", ["merge"],
         "依据合并结果生成上线步骤（触发 ship workflow、等待部署完成），"
         "列出需核对的部署产物与版本标识；本节点输出上线指令，不直接改远端。",
         "[上线指令] 合并：{{merge}}"),
        ("verify", "核对线上版本", "agent", ["deploy"],
         "依据上线指令给出线上版本核对方案：访问 health.url，按 field/pattern 提取 commit SHA，"
         "与本轮合并 commit 比对，输出一致/不一致结论与后续动作。",
         "[版本核对] 上线：{{deploy}}"),
    ]
    nodes: list[WorkflowNode] = []
    for index, (node_id, name, kind, deps, prompt, template) in enumerate(steps):
        meta: dict = {
            "prompt": prompt, "auth_scope": "deliberation",
            "source": "builtin",
        }
        if template:
            meta["template"] = template
        if node_id == "merge-gate":
            meta["prompt"] = prompt
        nodes.append(WorkflowNode(
            id=node_id, name=name, kind=kind, ref=node_id,
            position={"x": float(index * 260), "y": 0.0},
            depends_on=list(deps), meta=meta,
        ))
    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(version=1, name="代码交付流水线",
                              nodes=nodes, edges=edges)
