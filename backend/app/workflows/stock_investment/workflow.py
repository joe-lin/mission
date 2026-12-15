"""股票投资工作流（双辩论闭环）内置定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

STOCK_INVESTMENT_ID = "stock-investment"

# 数据抓取脚本路径（相对 backend 根目录；由 workflow_engine 以 sys.executable 执行，
# live 且服务端 live 总闸开启时才真跑，dry_run 只预览）。
_MARKET_SCRIPT = "scripts/stock_market.py"
_FUNDAMENTALS_SCRIPT = "scripts/stock_fundamentals.py"
_NEWS_SCRIPT = "scripts/stock_news.py"

# 运行参数字段：前端据此弹出「运行参数」对话框，用户输入股票代码等。
_RUN_FORM_FIELDS = [
    {"key": "symbol", "label": "股票代码（如 600519 / 00700.HK / AAPL.US）",
     "type": "text", "required": True, "default": "600519"},
    {"key": "start_date", "label": "开始日期（YYYY-MM-DD，留空默认近 120 天）",
     "type": "text", "required": False, "default": ""},
    {"key": "end_date", "label": "结束日期（YYYY-MM-DD，留空默认今天）",
     "type": "text", "required": False, "default": ""},
]


def stock_investment_workflow() -> WorkflowDefinition:
    """股票投资工作流（双辩论闭环 · AKShare 真实行情版）。

    画布阶段：
      [参数] → [AKShare 行情 / 基本面] + [社媒/新闻占位] → 多头⇄空头辩论
      → 研究经理裁决 → 交易员提案 → [激进/中性/保守] 三路风控
      → 组合经理终裁 → 人工确认 → 执行。

    数据节点：
      - market-data / fundamentals-data / news-data：live 且服务端 live 总闸开启时，
        分别执行 scripts/stock_market.py / stock_fundamentals.py / stock_news.py，
        走 AKShare 抓真实行情、基本面、新闻舆情（标题按关键词推断利好/利空/中性）；
        dry_run 只预览脚本内容。未安装 akshare 时脚本输出提示文本，不阻断工作流。
      - social-data：仍为确定性占位（AKShare 不覆盖社媒情绪，由调用方在
        input.materials 提供或后续接入其它源）。
    agent 节点复用 agent.roles.registry 中已有的 8 个股票投资角色（零新增表）。
    """
    DATA = ["market-data", "social-data", "news-data", "fundamentals-data"]
    # (id, 显示名, kind, 角色id, auth_scope, 依赖, prompt, column, row, dry_run模板)
    steps = [
        ("run-params", "运行参数", "script", "", "none", [], "", 0, 0, ""),
        ("market-data", "市场数据(AKShare)", "script", "", "none", ["run-params"], "", 0, 1,
         "[市场数据] {{input}}"),
        ("fundamentals-data", "基本面(AKShare)", "script", "", "none", ["run-params"], "", 0, 2,
         "[基本面] {{input}}"),
        ("social-data", "社媒情绪", "script", "", "none", [], "", 0, 3,
         "[社媒情绪] {{input}}"),
        ("news-data", "新闻资讯(AKShare)", "script", "", "none", ["run-params"], "", 0, 4,
         "[新闻资讯] {{input}}"),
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
    # 需要真实取数的脚本节点（其余 script 节点沿用 template 占位）
    script_nodes = {
        "market-data": _MARKET_SCRIPT,
        "fundamentals-data": _FUNDAMENTALS_SCRIPT,
        "news-data": _NEWS_SCRIPT,
    }

    nodes: list[WorkflowNode] = []
    for node_id, name, kind, agent_id, scope, deps, prompt, col, row, template in steps:
        meta: dict = {"prompt": prompt, "auth_scope": scope, "source": "builtin"}
        node_kwargs: dict = {}
        if agent_id:
            meta["agent_id"] = agent_id
        if template:
            meta["template"] = template
        if node_id == "run-params":
            # 前端从 form_fields 弹出运行参数输入框；本节点自身不产生输出。
            meta["form_fields"] = _RUN_FORM_FIELDS
        if node_id in script_nodes:
            # 顶层 script_* 字段是引擎执行时读取的权威来源；meta 同步一份供画布查看。
            node_kwargs = {
                "script_path": script_nodes[node_id],
                "script_language": "python",
                "timeout_s": 120,
            }
            meta.update(node_kwargs)
        nodes.append(WorkflowNode(
            id=node_id, name=name, kind=kind, ref=node_id,
            position={"x": float(col * 260), "y": float(row * 120)},
            depends_on=list(deps), meta=meta, **node_kwargs,
        ))

    edges = [
        WorkflowEdge(id=f"{d}->{n.id}", source=d, target=n.id)
        for n in nodes for d in n.depends_on
    ]
    return WorkflowDefinition(version=1, name="股票投资（双辩论 · AKShare）",
                              nodes=nodes, edges=edges)
