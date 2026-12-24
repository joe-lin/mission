"""股票投资工作流（双辩论闭环）内置定义。"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

STOCK_INVESTMENT_ID = "stock-investment"

# 数据抓取脚本路径（相对 backend 根目录；由 workflow_engine 以 sys.executable 执行，
# live 且服务端 live 总闸开启时才真跑，dry_run 只预览）。
_MARKET_SCRIPT = "scripts/stock_market.py"
_FUNDAMENTALS_SCRIPT = "scripts/stock_fundamentals.py"
_NEWS_SCRIPT = "scripts/stock_news.py"
_SOCIAL_SCRIPT = "scripts/stock_social.py"

# 运行参数字段：前端据此弹出「运行参数」对话框，用户输入股票代码等。
_RUN_FORM_FIELDS = [
    {"key": "symbol", "label": "股票代码（可逗号分隔最多 3 个，如 600519 / SNDK,NVDA）",
     "type": "text", "required": True, "default": "600519"},
    {"key": "start_date", "label": "开始日期（YYYY-MM-DD，留空默认近 120 天）",
     "type": "text", "required": False, "default": ""},
    {"key": "end_date", "label": "结束日期（YYYY-MM-DD，留空默认今天）",
     "type": "text", "required": False, "default": ""},
]


def stock_investment_workflow() -> WorkflowDefinition:
    """股票投资工作流（双辩论闭环 · AKShare 真实行情版）。

    画布阶段：
      [参数] → [AKShare 行情 / 基本面 / 新闻] + [社媒情绪] → 多头⇄空头辩论
      → 研究经理裁决 → 交易员提案 → [激进/中性/保守] 三路风控
      → 组合经理终裁 → 人工确认 → 执行。

    数据节点：
      - market-data / fundamentals-data / news-data：live 且服务端 live 总闸开启时，
        分别执行 scripts/stock_market.py / stock_fundamentals.py / stock_news.py，
        走 AKShare 抓真实行情、基本面、新闻舆情（标题按关键词推断利好/利空/中性）；
        dry_run 只预览脚本内容。未安装 akshare 时脚本输出提示文本，不阻断工作流。
      - social-data：执行 scripts/stock_social.py，优先 Finnhub 原生社媒情绪
        （配 FINNHUB_API_KEY 即用），无 key 时降级东方财富股吧热度 + 新闻标题关键词，
        三档口径与 news 一致（利好/利空/中性）；全部不可用降级占位，不阻断工作流。
    辩论编排：8 个内置股票角色由 AgentFlow 顺序编排在一个 agent_flow 节点内
    （step.role 指向 roles.registry，真实角色 Agent 身份驱动；每步仍受控只读），
    逐 step 输出写回 inputs，供 confirm 预览与 execution 模板插值使用。
    """
    DATA = ["market-data", "social-data", "news-data", "fundamentals-data"]
    # 辩论阶段：8 个内置角色由 AgentFlow 顺序编排（每步输出写回 inputs）。
    # (step id, 显示名, 角色id, prompt, dry_run模板)
    debate_steps = [
        ("bull", "多头研究员", "bull_researcher",
         "基于四路数据构建买入论证：增长潜力、竞争优势与正面指标。",
         "[多头论证] {{market-data}} {{social-data}} {{news-data}} {{fundamentals-data}}"),
        ("bear", "空头研究员", "bear_researcher",
         "基于四路数据与多头论证构建不投资论证：风险、劣势与过度乐观假设。",
         "[空头论证] 反驳：{{bull}}"),
        ("research-manager", "研究经理裁决", "research_manager",
         "裁决多空辩论，给出买入/卖出/持有结论与投资计划。",
         "[投资计划] 基于多空辩论：{{bull}} | {{bear}}"),
        ("trader", "交易员提案", "stock_trader",
         "依据投资计划给出前瞻性交易提案（买入/卖出/持有与执行步骤）。",
         "[交易提案] 基于投资计划：{{research-manager}}"),
        ("aggressive-risk", "激进风控", "aggressive_risk",
         "从高回报视角审视交易提案，论证上行空间。",
         "[激进风控] 审视提案：{{trader}}"),
        ("neutral-risk", "中性风控", "neutral_risk",
         "权衡收益与风险，质疑激进与保守两端的偏颇。",
         "[中性风控] 权衡：{{trader}}"),
        ("conservative-risk", "保守风控", "conservative_risk",
         "从资产保护视角审视交易提案，揭示潜在损失。",
         "[保守风控] 审视提案：{{trader}}"),
        ("portfolio-manager", "组合经理终裁", "portfolio_manager",
         "综合风控辩论与交易提案，给出最终评级（买入/增持/持有/减持/卖出）与行动计划。",
         "[最终评级] 综合风控：{{aggressive-risk}} {{neutral-risk}} {{conservative-risk}}；提案：{{trader}}"),
    ]
    # (id, 显示名, kind, auth_scope, 依赖, column, row, prompt, dry_run模板)
    steps = [
        ("run-params", "运行参数", "script", "none", [], 0, 0, "", ""),
        ("market-data", "市场数据(AKShare)", "script", "none", ["run-params"], 0, 1, "", "[市场数据] {{input}}"),
        ("fundamentals-data", "基本面(AKShare)", "script", "none", ["run-params"], 0, 2, "", "[基本面] {{input}}"),
        ("social-data", "社媒情绪", "script", "none", [], 0, 3, "", "[社媒情绪] {{input}}"),
        ("news-data", "新闻资讯(AKShare)", "script", "none", ["run-params"], 0, 4, "", "[新闻资讯] {{input}}"),
        ("debate", "多角色辩论（AgentFlow）", "agent_flow", "deliberation", DATA, 1, 0,
         "由 AgentFlow 顺序编排 8 个内置股票角色完成双辩论与终裁。",
         "[辩论终裁] {{market-data}} {{social-data}} {{news-data}} {{fundamentals-data}}"),
        ("confirm", "人工确认决策", "human_gate", "none", ["debate"], 2, 0,
         "请人工确认最终投资评级与行动计划。", ""),
        ("execution", "执行落地", "script", "none", ["confirm"], 3, 0,
         "按终裁结果生成执行清单。", "[执行清单] {{portfolio-manager}}"),
    ]
    # 需要真实取数的脚本节点（其余 script 节点沿用 template 占位）
    script_nodes = {
        "market-data": _MARKET_SCRIPT,
        "fundamentals-data": _FUNDAMENTALS_SCRIPT,
        "news-data": _NEWS_SCRIPT,
        "social-data": _SOCIAL_SCRIPT,
    }

    flow_steps = [
        {
            "id": sid, "name": label, "role": role,
            "prompt": prompt, "template": template,
        }
        for sid, label, role, prompt, template in debate_steps
    ]

    nodes: list[WorkflowNode] = []
    for node_id, name, kind, scope, deps, col, row, prompt, template in steps:
        meta: dict = {"prompt": prompt, "auth_scope": scope, "source": "builtin"}
        node_kwargs: dict = {}
        if template:
            meta["template"] = template
        if kind == "agent_flow":
            meta.update({
                "engine": "agentflow",
                "steps": flow_steps,
                # 汇总各角色正文：交易员提案等中间步骤不因收拢被吞掉。
                "compose_output": True,
            })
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
