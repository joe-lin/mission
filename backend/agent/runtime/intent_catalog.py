"""意图目录：结构化定义 + 工作流映射 + 注册查询（阶段一基础设施）。

意图 name 稳定，不随用户措辞变化；allowed_tools 与 tool_registry.MANIFESTS
的能力目录按 name 关联。工作流 id 与 app/api/v1/workflow.py 的 _BUILTIN 同域。
"""
from __future__ import annotations

from app.schemas.intent import IntentDefinition

# 兼容设计稿中的 `from agent.runtime.intent_catalog import IntentDefinition`。
__all__ = [
    "IntentDefinition", "get_intent", "all_intents", "catalog_prompt",
    "intent_for_workflow", "INTENT_WORKFLOW_IDS",
]

_INTENTS: dict[str, IntentDefinition] = {
    "code_delivery": IntentDefinition(
        name="code_delivery", domain="code", action="deliver",
        target_workflow="code-delivery",
        confirmation_required=True, risk_level="high",
        description="合并/上线/发版/部署代码",
        examples=["把分支合并到 main 并上线", "发版到生产"],
    ),
    "stock_analysis": IntentDefinition(
        name="stock_analysis", domain="stock", action="analyze",
        target_workflow="stock-investment",
        required_slots=["symbol"],
        optional_slots=["start_date", "end_date"],
        allowed_tools=["stock_data_search"],
        confirmation_required=True, risk_level="high",
        description="股票行情/投资分析",
        examples=["分析洋河股份今天是否适合买入", "600519 现在能买吗"],
    ),
    "wechat_publish": IntentDefinition(
        name="wechat_publish", domain="content", action="publish",
        target_workflow="wechat-article",
        optional_slots=["title"],
        allowed_tools=["wechat-publisher"],
        confirmation_required=True, risk_level="high",
        description="公众号/头条文章生成与发布",
        examples=["写一篇公众号文章并发布到草稿箱"],
    ),
    "picture_book": IntentDefinition(
        name="picture_book", domain="content", action="generate",
        target_workflow="picture-book",
        required_slots=["theme"],
        confirmation_required=True, risk_level="medium",
        description="绘本创作",
        examples=["做一个关于春天的小熊绘本"],
    ),
    "artifact_task": IntentDefinition(
        name="artifact_task", domain="general", action="generate",
        target_workflow="default",
        required_slots=["target_file"],
        optional_slots=["skill", "source"],
        description="写文件/生成页面/报告等通用产物任务",
        examples=["根据附件简历把内容写入 resume.html", "写一个登录页面"],
    ),
    "chat": IntentDefinition(
        name="chat", domain="general", action="answer",
        target_workflow="",
        description="闲聊/常识问答/纯分析",
        examples=["什么是微服务架构？", "聊聊你的看法"],
    ),
    "unknown": IntentDefinition(
        name="unknown", domain="general", action="answer",
        target_workflow="",
        description="无法匹配的输入：列出理解并请用户选择，不强行分类",
    ),
}

# 目录覆盖的工作流 id（default-five-step 是旧五步链，不参与新意图派发）。
INTENT_WORKFLOW_IDS: frozenset[str] = frozenset(
    d.target_workflow for d in _INTENTS.values() if d.target_workflow
)


def get_intent(name: str) -> IntentDefinition | None:
    return _INTENTS.get(str(name or "").strip())


def all_intents() -> list[IntentDefinition]:
    return list(_INTENTS.values())


def intent_for_workflow(workflow_id: str) -> IntentDefinition | None:
    """按目标工作流反查意图（路由 reconcile 时补全 domain/action/风险策略）。"""
    key = str(workflow_id or "").strip()
    if not key:
        return None
    for definition in _INTENTS.values():
        if definition.target_workflow == key:
            return definition
    return None


def catalog_prompt() -> str:
    """渲染意图目录为 LLM 选择提示：意图名稳定，不随用户措辞变化。"""
    lines = ["可选意图（只输出 name，不要自造）："]
    for d in _INTENTS.values():
        if d.name == "unknown":
            continue
        slots = ",".join(d.required_slots) or "无"
        lines.append(
            f"- {d.name}: {d.description}；domain={d.domain}；action={d.action}；"
            f"必填槽位=[{slots}]；目标工作流={d.target_workflow or '无(直接回答)'}"
        )
    return "\n".join(lines)
