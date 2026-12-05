"""内置工作流定义工厂。

五步编排引擎已下线；`default_workflow` 仅作为通用工作流引擎的示例定义保留
（自包含，不依赖声明式 flow_spec）。股票投资工作流为产品主用定义。
"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode
from roles import FLOW_STEPS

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


CODE_DELIVERY_ID = "code-delivery"


def code_delivery_workflow() -> WorkflowDefinition:
    """代码交付流水线。

    流水线：审代码 → 跑检查 → 合代码 → 自动上线 → 核对线上版本。
    这里按 mission 的 DAG 语义落成 5 个 agent 节点 + 合代码前的人工审批关口：

      审代码 → 跑检查 → 人工确认合并 → 合代码 → 自动上线 → 核对线上版本

    设计边界（与方案 A 一致）：
    - 节点为 agent 类型，用 prompt 描述每步任务；编排与展示可跑可见。
    - mission 的 runner 对 CLI agent 注入只读前缀，故本工作流节点负责
      「分析/审查/生成指令」，真正的写操作（merge / push / PR）由
      event_dispatch 链路与人工 gate 承担，不在本工作流里直写远端。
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


STOCK_INVESTMENT_ID = "stock-investment"


def stock_investment_workflow() -> WorkflowDefinition:
    """股票投资工作流（双辩论闭环）。

    画布阶段：
      [市场/社媒/新闻/基本面] 四路并列数据 → 多头⇄空头辩论 → 研究经理裁决
      → 交易员提案 → [激进/中性/保守] 三路并列风控 → 组合经理终裁
      → 人工确认 → 执行。

    四路数据用 script 节点做确定性占位（读取本轮 input/materials），
    外部行情 API 由调用方在输入材料中提供；agent 节点复用 roles.registry
    中已有的 8 个股票投资角色（零新增表/依赖）。
    """
    DATA = ["market-data", "social-data", "news-data", "fundamentals-data"]
    # (id, 显示名, kind, 角色 id, auth_scope, 依赖, prompt, column, row, dry_run 模板)
    steps = [
        ("market-data", "市场数据", "script", "", "none", [], "", 0, 0,
         "[市场数据] {{input}}"),
        ("social-data", "社媒情绪", "script", "", "none", [], "", 0, 1,
         "[社媒情绪] {{input}}"),
        ("news-data", "新闻资讯", "script", "", "none", [], "", 0, 2,
         "[新闻资讯] {{input}}"),
        ("fundamentals-data", "基本面数据", "script", "", "none", [], "", 0, 3,
         "[基本面] {{input}}"),
        ("bull", "多头研究员", "agent", "bull_researcher", "deliberation", DATA,
         "基于四路数据构建买入论证：增长潜力、竞争优势与正面指标。", 1, 0,
         "[多头论证] {{market-data}} {{social-data}} {{news-data}} {{fundamentals-data}}"),
        ("bear", "空头研究员", "agent", "bear_researcher", "deliberation", DATA + ["bull"],
         "基于四路数据与多头论证构建不投资论证：风险、劣势与过度乐观假设。", 1, 1,
         "[空头论证] 反驳：{{bull}}"),
        ("research-manager", "研究经理裁决", "agent", "research_manager", "deliberation",
         ["bull", "bear"], "裁决多空辩论，给出买入/卖出/持有结论与投资计划。", 2, 0,
         "[投资计划] 基于多空辩论：{{bull}} | {{bear}}"),
        ("trader", "交易员提案", "agent", "stock_trader", "execution", ["research-manager"],
         "依据投资计划给出前瞻性交易提案（买入/卖出/持有与执行步骤）。", 3, 0,
         "[交易提案] 基于投资计划：{{research-manager}}"),
        ("aggressive-risk", "激进风控", "agent", "aggressive_risk", "deliberation", ["trader"],
         "从高回报视角审视交易提案，论证上行空间。", 4, 0,
         "[激进风控] 审视提案：{{trader}}"),
        ("neutral-risk", "中性风控", "agent", "neutral_risk", "deliberation", ["trader"],
         "权衡收益与风险，质疑激进与保守两端的偏颇。", 4, 1,
         "[中性风控] 权衡：{{trader}}"),
        ("conservative-risk", "保守风控", "agent", "conservative_risk", "deliberation", ["trader"],
         "从资产保护视角审视交易提案，揭示潜在损失。", 4, 2,
         "[保守风控] 审视提案：{{trader}}"),
        ("portfolio-manager", "组合经理终裁", "agent", "portfolio_manager", "deliberation",
         ["aggressive-risk", "neutral-risk", "conservative-risk"],
         "综合风控辩论与交易提案，给出最终评级（买入/增持/持有/减持/卖出）与行动计划。", 5, 0,
         "[最终评级] 综合风控：{{aggressive-risk}} {{neutral-risk}} {{conservative-risk}}；提案：{{trader}}"),
        ("confirm", "人工确认决策", "human_gate", "", "none", ["portfolio-manager"],
         "请人工确认最终投资评级与行动计划。", 6, 0, ""),
        ("execution", "执行落地", "script", "", "none", ["confirm"],
         "按终裁结果生成执行清单。", 7, 0,
         "[执行清单] {{portfolio-manager}}"),
    ]
    nodes: list[WorkflowNode] = []
    for node_id, name, kind, agent_id, scope, deps, prompt, col, row, template in steps:
        meta: dict = {"prompt": prompt, "auth_scope": scope, "source": "builtin"}
        if agent_id:
            meta["agent_id"] = agent_id
        if template:
            meta["template"] = template
        nodes.append(WorkflowNode(
            id=node_id, name=name, kind=kind, ref=node_id,
            position={"x": float(col * 260), "y": float(row * 120)},
            depends_on=list(deps), meta=meta,
        ))
    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(version=1, name="股票投资（双辩论）",
                              nodes=nodes, edges=edges)
