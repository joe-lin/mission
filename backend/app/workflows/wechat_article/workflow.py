"""公众号 + 头条发布工作流（内置定义，AgentFlow POC v2）。

画布阶段：选题文案（AgentFlow）→ 出封面 → 加字排版（公众号）→ 发布头条。

- 「找选题 → 写文案」由 AgentFlow 顺序编排，两个 step 仍走 Mission 受控 Agent 调用：
  只读、无工具、权限校验、技能注入与逐步审计保留；
- 出封面 / 加字排版仍由 script 节点桥接 wechat-publisher-maxpro 技能；
- 发布头条仍由 script 节点桥接 toutiao-publisher-maxpro 技能；
- layout 与 toutiao 是并行投递渠道（都依赖选题文案与封面），公众号失败不阻断头条；
- dry_run 下 AgentFlow step 只做模板替换，script 节点只预览脚本内容；
  live 且服务端 total live 总闸开启时才真跑外部命令。
"""
from __future__ import annotations

from agent.roles.prompt_bundle import workflow_prompt
from app.schemas.workflow import WorkflowDefinition, WorkflowEdge, WorkflowNode

WECHAT_ARTICLE_ID = "wechat-article"
SCRIPTS_PREFIX = "app/workflows/wechat_article/scripts"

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

    topic_article = WorkflowNode(
        id="topic_article", name="选题文案（AgentFlow）",
        kind="agent_flow", ref="agentflow",
        position={"x": 0.0, "y": 0.0}, depends_on=[],
        meta={
            "engine": "agentflow",
            "auth_scope": "LLM",
            "source": "builtin",
            "form_fields": _FORM_FIELDS,
            "prompt": "由 AgentFlow 顺序编排找选题与写文案两个受控步骤。",
            "template": "[选题文案] 方向：{{input}}",
            "steps": [
                {
                    "id": "topic", "name": "找选题",
                    "prompt": workflow_prompt("wechat_article", "topic"),
                    "template": "[找选题] 方向：{{input}}",
                },
                {
                    "id": "article", "name": "写文案",
                    "prompt": workflow_prompt("wechat_article", "article"),
                    "template": "[写文案] 基于选题：{{topic}}",
                },
            ],
        },
    )
    cover = script_node(
        "cover", "出封面", "build_cover.py", 2, ["topic_article"],
        "[出封面] 基于文案：{{article}}",
        "调用 wechat-publisher 技能根据文案标题生成封面图；live 模式执行，dry_run 仅预览。",
        timeout_s=120,
    )
    # 外发高风险写操作前必须人工确认（§7.1 P0 ⑥），避免 live 总闸开启后直接群发。
    publish_gate = WorkflowNode(
        id="publish-gate", name="人工确认发布", kind="human_gate", ref="publish-gate",
        position={"x": 840.0, "y": 0.0}, depends_on=["cover"],
        meta={
            "prompt": "请人工确认文案与封面后再发布到公众号 / 头条（外部写操作不可逆）。",
            "auth_scope": "outbound:send", "source": "builtin",
        },
    )
    layout = script_node(
        "layout", "加字排版", "publish_article.py", 4, ["publish-gate"],
        "[加字排版] 基于文案：{{article}}；封面：{{cover}}",
        "调用 WeDraft render 排版、Mermaid 渲染、图片上传、微信兼容化，并存入草稿箱；"
        "dry_run 仅预览脚本内容。",
        timeout_s=300,
    )
    # 公众号发布失败不应阻断头条发布（两者是并行的投递渠道）。
    layout.meta["on_failure"] = "skip"
    toutiao = script_node(
        "toutiao", "发布头条", "publish_toutiao.py", 4, ["publish-gate"],
        "[发布头条] 基于文案：{{article}}；封面：{{cover}}",
        "调用项目内 toutiao-publisher-maxpro 技能，复用文案与封面发布到今日头条；"
        "登录态外置复用，失败以 ❌ 返回并由引擎判为节点失败；dry_run 仅预览。",
        timeout_s=300,
    )

    nodes = [topic_article, cover, publish_gate, layout, toutiao]
    edges = [
        WorkflowEdge(id=f"{dep}->{node.id}", source=dep, target=node.id)
        for node in nodes for dep in node.depends_on
    ]
    return WorkflowDefinition(
        version=2, name="公众号+头条发布（AgentFlow 选题文案）",
        nodes=nodes, edges=edges,
    )
