"""股票投资工作流（双辩论闭环）内置定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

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
