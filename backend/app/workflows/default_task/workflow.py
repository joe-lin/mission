"""通用任务工作流（id: default）内置定义。

四阶段：意图识别 → 任务执行 → 产物落盘 → 结果反馈。
其中「意图识别 → 任务执行」由 PraisonAI AgentFlow 编排（POC），但每个 step 仍是
Mission 受控 Agent 调用：只读、无工具、技能正文注入、权限校验与逐步审计保留。

外部写操作仍由受控 script 节点 materialize 承担：仅 live 执行、文件名取自 request、
限定 backend 根目录。
"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

DEFAULT_TASK_ID = "default"

_MATERIALIZE_PATH = "app/workflows/default_task/scripts/materialize.py"

_INTENT_PROMPT = (
    "你是任务编排的意图识别器。解析用户本轮需求（见输入里的 request），"
    "若上下文含【结构化意图】，必须以它为准补全执行细节：不得重新决定工作流、"
    "目标文件名、技能或数据来源；slots 里的已填值直接作为事实，missing_slots"
    " 只列待确认项且不编造。\n"
    "输出结构化任务简报：①任务类型（写代码/改文件/生成页面/生成报告/数据分析/其它）；"
    "②具体目标与交付物；③成功标准与验收方式；④关键约束与缺失信息。\n"
    "⑤指定技能：若用户明确要求使用某技能（如 frontend-design），原样列出技能名，"
    "供下游节点加载其完整规则；没有则写「无」。\n"
    "若用户指定了目标文件名（如 resume.html），必须在简报中明确写出，供下游落盘使用。\n"
    "⑥数据来源：若上下文含用户附件正文，必须在简报中写明「数据以附件正文为唯一事实源，"
    "禁止用占位/示例数据替换」，并摘出关键字段（姓名/公司/时间/联系方式等）供下游核对。\n"
    "只做识别与澄清，不执行任务；若信息不足，明确列出待确认项但不编造答案。"
)

_EXECUTE_PROMPT = (
    "你是任务执行器。基于意图识别简报执行任务：给出可落地的具体产出（代码/文件内容/"
    "分析结论/操作步骤），并对关键假设与风险做标注。\n"
    "需要落盘的产物必须用**目标语言的单个 Markdown 代码块**包裹完整文件内容"
    "（例如写 resume.html 就用 ```html ... ```），不要只写摘要或片段。\n"
    "**绝对不要输出用于生成文件的 Python/Node 脚本或模板字符串**；"
    "下游脚本只会提取与目标扩展名一致的代码块，脚本不会被当作产物落盘。\n"
    "【真实数据铁律】若上下文含【用户附件】或【附件正文】，产物里的姓名、公司、时间、"
    "联系方式、经历、项目、技能等所有事实必须逐字来自附件正文，禁止用示例/占位数据"
    "（如「林知远」「example.com」「138-0000-0000」「上海·徐汇」等）替换或填充；"
    "附件中确实没有的字段才用明确占位符并标注「附件未提供」，绝不臆造。\n"
    "只有当完全没有任何附件/真实数据源时，才允许用标注清楚的占位示例。"
    "本步骤负责产出内容本身，不直接宣称已写盘，写盘由下游受控脚本完成。"
)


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
                        "prompt": _INTENT_PROMPT,
                        "template": "[意图识别] {{request}}",
                    },
                    {
                        "id": "execute", "name": "任务执行",
                        "prompt": _EXECUTE_PROMPT,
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
                "prompt": (
                    "你是结果反馈汇总器。基于执行产出与产物落盘结果整理可回推到聊天的最终结论："
                    "①任务是否达成成功标准（必须以 materialize 节点的落盘结果为核验依据）；"
                    "②交付物清单（实际落盘路径/字节数/内容摘要/产物标识）；"
                    "③关键取舍与遗留项；④一句话结论。\n"
                    "只陈述有据可核验的结果：未实际落盘必须明确标注未完成，禁止把'生成了内容'说成'已保存文件'。"
                ),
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
