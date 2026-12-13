"""公众号 + 头条发布工作流（内置定义）。

画布阶段：找选题 → 写文案 → 出封面 → 加字排版（公众号）→ 发布头条。

- 前两阶段用 agent 节点（use_llm）真实调用 LLM 产出选题与文案；
- 后两阶段用 script 节点桥接 wechat-publisher-maxpro 技能：
  出封面调用 generate_cover.py；加字排版调用 WeDraft render + 微信兼容化 + 存草稿。
- 发布头条节点桥接项目内 toutiao-publisher-maxpro 技能（已安装到 agent/skills/）：
  复用文案与封面发布到头条，登录态外置复用、不入库。
- dry_run 下 script 节点只预览脚本内容、agent 节点只回显 prompt，绝不执行外部命令；
  live 且服务端 total live 总闸开启时才真跑。

零新增表：定义与运行状态全部落 audit_log 投影（与其余内置工作流一致）。
"""
from __future__ import annotations

from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

WECHAT_ARTICLE_ID = "wechat-article"
SCRIPTS_PREFIX = "app/workflows/wechat_article/scripts"

# 传给 script 子进程的环境变量白名单（引擎只透传这些 + PATH/PYTHONPATH）。
_WECHAT_ENV = [
    "WECHAT_SKILL_ROOT", "WECHAT_NODE", "WECHAT_WEDRAFT", "WECHAT_PY",
    "WECHAT_APPID", "WECHAT_APPSECRET", "WECHAT_STEP_TIMEOUT_S",
    "TOUTIAO_PY", "TOUTIAO_PROFILE_DIR", "TOUTIAO_HEADLESS", "CHROME_PATH",
]

_FORM_FIELDS = [
    {"key": "direction", "label": "选题方向 / 领域", "type": "textarea",
     "default": "AI Agent 工程实践：多 worker 会话一致性如何落地", "required": True},
    {"key": "audience", "label": "目标读者", "type": "text",
     "default": "后端 / AI 工程师", "required": False},
    {"key": "style", "label": "文风", "type": "select", "default": "技术干货",
     "options": ["技术干货", "故事化", "轻松口语", "严肃专业"]},
    {"key": "author", "label": "署名", "type": "text", "default": "Mission", "required": False},
    {"key": "publish_mode", "label": "发布模式", "type": "select", "default": "draft",
     "options": ["draft", "publish"]},
    {"key": "body_images", "label": "正文图片路径（逗号分隔，按 IMGPH0/1/2 顺序；无图留空）",
     "type": "text", "default": "", "required": False},
    {"key": "toutiao_headless", "label": "头条无头发布（复用已扫码登录态）", "type": "select",
     "default": "true", "options": ["true", "false"]},
    {"key": "toutiao_allow_duplicate", "label": "头条允许重复发布（跳过查重）", "type": "select",
     "default": "false", "options": ["false", "true"]},
    {"key": "toutiao_draft", "label": "头条只存草稿（不直接发布）", "type": "select",
     "default": "false", "options": ["false", "true"]},
    {"key": "toutiao_mermaid_pngs", "label": "头条 mermaid 图路径（逗号分隔；含 mermaid 块时必填）",
     "type": "text", "default": "", "required": False},
]


def wechat_article_workflow() -> WorkflowDefinition:
    """四阶段发布流水线：找选题 → 写文案 → 出封面 → 加字排版（含存草稿/发布）。"""

    def script_node(
        node_id: str, name: str, script: str, column: int,
        depends_on: list[str], template: str, prompt: str, timeout_s: int = 300,
    ) -> WorkflowNode:
        meta = {
            "script_language": "python",
            "script_path": f"{SCRIPTS_PREFIX}/{script}",
            "timeout_s": timeout_s,
            "cwd": "",
            "env_allowlist": list(_WECHAT_ENV),
            "prompt": prompt,
            "template": template,
            "auth_scope": "network_write",
            "source": "builtin",
        }
        return WorkflowNode(
            id=node_id, name=name, kind="script", ref=node_id,
            position={"x": float(column * 280), "y": 0.0},
            depends_on=list(depends_on),
            script_language="python",
            script_path=f"{SCRIPTS_PREFIX}/{script}",
            timeout_s=timeout_s,
            cwd="",
            env_allowlist=list(_WECHAT_ENV),
            meta=meta,
        )

    topic = WorkflowNode(
        id="topic", name="找选题", kind="agent", ref="topic",
        position={"x": 0.0, "y": 0.0}, depends_on=[],
        meta={
            "use_llm": True,
            "auth_scope": "LLM",
            "source": "builtin",
            "form_fields": _FORM_FIELDS,
            "prompt": (
                "你是公众号选题策划。结合【工作流上下文】中的选题方向（direction）、目标读者与文风，"
                "按《技术分享文章撰写规则》做选题规划。输出：\n"
                "1) 候选切入角度清单（每条一句话，说明切入角度与读者价值）；\n"
                "2) 最终标题：以 Markdown 一级标题（# 开头）单独成行；"
                "【标题必须直接采用用户输入的选题方向（direction）原文，一字不改；"
                "不得改写、扩写、提炼或套用标题公式重新生成】；\n"
                "3) 一句话作用（≤40 字，落在「让谁在什么场景做到什么」，作为全篇心智模型，"
                "末节要原样回响）与文章大纲；大纲按技术分享 D 类七节固定顺序："
                "作用 → 架构特点 → 优劣势 → 经典案例 → 复盘经验 → 如何开始 → 总结。"
            ),
            "template": "[找选题] 方向：{{input}}",
        },
    )
    article = WorkflowNode(
        id="article", name="写文案", kind="agent", ref="article",
        position={"x": 280.0, "y": 0.0}, depends_on=["topic"],
        meta={
            "use_llm": True,
            "auth_scope": "LLM",
            "source": "builtin",
            "prompt": (
                "你是资深技术分享主笔。基于【工作流上下文】里的选题、最终标题与大纲，"
                "严格遵循《技术分享文章撰写规则》，写一篇信息密集、可直接发布的 Markdown 文章。"
                "目标读者是有经验的工程师，正文要给真实的信息增量，不要写成提纲或占位说明。\n"
                "【最重要：只写文章，不写过程】全文禁止出现任何给作者/流程看的旁白或元信息，"
                "包括但不限于：「依据选题候选角度」「候选角度提…」「工作流上下文提供/未提供」"
                "「因上下文未提供故不编造/不附代码」「基于大纲」「生成日期以任务上下文为准」"
                "「本文遵循…规则」。你要像领域专家写技术博客一样，用确定的语气陈述内容；"
                "没有的信息用自己的专业判断补成合理的定性描述并标注可信度，而不是解释你为什么没有。\n"
                "【标题】第一行必须是 Markdown 一级标题（# 开头），原样沿用选题阶段给定的最终标题"
                "（即用户输入的选题方向 direction 原文），一字不改；不得改写、扩写、提炼或"
                "套用标题公式重新生成。\n"
                "【开场钩子】标题后 3 句内给出共鸣场景 / 痛点共鸣 / 立场断言之一，"
                "落到具体读者画像与真实技术场景（具体到组件、调用链、故障现象），"
                "不铺垫公司发展史；第一段就是钩子。\n"
                "【内容密度】每节都要写出机制与权衡，不要只给结论标签：\n"
                "- 一、一句话作用（≤40 字，全篇心智模型）；\n"
                "- 二、架构特点：3~5 个特点，每个写清「设计是什么 / 怎么运作 / 解决什么痛点」"
                "三段，并附可核验的来源或源码线索；带入官方原始架构图（有则必带，禁止凭印象重画），"
                "图后 1~2 句解读；如果上下文没有原始图，用 flowchart LR 画一张基于机制理解的流程图，"
                "并说明这是原理示意而非官方原图；\n"
                "- 三、优劣势：必须用一张表（维度 / 本技术 / 同类方案 / 判断），优劣同表，"
                "点名 2~3 个真实同类产品；每行给具体维度（性能/生态/运维/学习曲线）与判断依据，"
                "不写「需基准测试验证」这类空结论；\n"
                "- 四、经典案例：≥2 个可核验案例，按「场景→接入方式→结果与代价」写，数字标来源；"
                "若确实没有公开案例，不要只写一句「暂无公开可核验案例」就结束——"
                "要说明该类技术通常落地在哪类场景、典型接入形态与已知代价，"
                "并点明「以下为同类模式的归纳，非该项目官方披露」，给读者可用信息；\n"
                "- 五、复盘经验：3~5 条能迁移到别的项目的技术判断，写清适用条件，"
                "至少 1 条是边界/代价（什么场景不该用、隐性成本）；\n"
                "- 六、如何开始：给最短可跑路径（环境/安装→最小示例→第一个可验证结果），"
                "代码要真实可运行、标语言、关键处中文注释并标注版本；"
                "若该主题无法给出有意义的代码，就用一条具体的操作步骤序列替代，"
                "不要写「不附伪代码」之类的说明；\n"
                "- 七、总结：原样回响第一节那句话 + 一句适用边界，与开场呼应，不写废话收尾。\n"
                "【TL;DR】长文开头放「## 0. TL;DR（太长不看版）」两列表（维度 / 结论）。"
                "各行语义必须严格区分，不得串味：\n"
                "- 核心诉求：该技术要解决的根本问题（技术视角，如「解耦与可追溯」），"
                "不写成读者痛点；\n"
                "- 技术定位：技术本身的定位——它是什么、属于哪一类、在技术版图中扮演什么角色"
                "（如「轻量级服务编排与模型代理运行时」「云原生消息中枢」）。"
                "禁止写成「帮读者/工程师做什么」「适合谁读」等读者收益或写作视角；\n"
                "- 一句话作用：让谁在什么场景做到什么（≤40 字），须与正文第一节那句话逐字一致；\n"
                "- 落地路径：从集成/嵌入/运维等角度给出上手主线（如「先 PoC 后推广」）。\n"
                "【表达】先事实后观点，差异对比一律用表格不用散文罗列；"
                "架构/管线用 flowchart LR、交互时序用 sequenceDiagram，节点文字用引号包裹，"
                "不用纵向超长图/蜘蛛网图，图后附解读；版本号 + 发布日期成对出现，"
                "数据标核实日期与来源分级；文末用 > 引用段做信源与版本锚定"
                "（单个引用块 ≤ 300 字）。\n"
                "【红线】不编造版本号/Star/性能数字，不写跑不通的伪代码，不堆无对比罗列，"
                "不用空泛词标题，不把传闻当事实；尤其禁止任何流程自述与占位说明。\n"
                "直接输出 Markdown 正文，不要解释、不要加前后缀。"
            ),
            "template": "[写文案] 基于选题：{{topic}}",
        },
    )
    cover = script_node(
        "cover", "出封面", "build_cover.py", 2, ["article"],
        "[出封面] 基于文案：{{article}}",
        "调用 wechat-publisher 技能根据文案标题生成封面图；live 模式执行，dry_run 仅预览。",
        timeout_s=120,
    )
    layout = script_node(
        "layout", "加字排版", "publish_article.py", 3, ["article", "cover"],
        "[加字排版] 基于文案：{{article}}；封面：{{cover}}",
        "调用 WeDraft render 排版、Mermaid 渲染、图片上传、微信兼容化，并存入草稿箱；"
        "dry_run 仅预览脚本内容。",
        timeout_s=300,
    )
    # 公众号发布失败不应阻断头条发布（两者是并行的投递渠道）。
    layout.meta["on_failure"] = "skip"
    toutiao = script_node(
        "toutiao", "发布头条", "publish_toutiao.py", 4, ["article", "cover"],
        "[发布头条] 基于文案：{{article}}；封面：{{cover}}",
        "调用项目内 toutiao-publisher-maxpro 技能，复用文案与封面发布到今日头条；"
        "登录态外置复用，失败以 ❌ 返回并由引擎判为节点失败；dry_run 仅预览。",
        timeout_s=300,
    )
    # 头条节点与公众号并行展示在画布下一列，依赖前序文案与封面（不依赖公众号发布结果）。

    nodes = [topic, article, cover, layout, toutiao]
    edges = [
        WorkflowEdge(id=f"{dep}->{node.id}", source=dep, target=node.id)
        for node in nodes for dep in node.depends_on
    ]
    return WorkflowDefinition(
        version=1, name="公众号+头条发布",
        nodes=nodes, edges=edges,
    )
