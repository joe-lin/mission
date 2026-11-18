"""角色注册表：5 步流程与圆桌议事共用的角色资产事实源。

两种 prompt 粒度都在此登记（**同一张表里的两类角色资产**，不是把两组角色
强行合并为同一身份）：
- **人设型**（议事专家）：prompt_path 指向 prompts/*.txt 的长人设，运行时读取；
- **任务型**（5 步职能）：prompt 直接是任务级短指令（含 JSON 输出契约）。

边界澄清（独立评审 P2-1）：5 步职能（analyst/qa_reviewer/…）与议事专家
（product_expert/senior_reviewer/…）是各自独立的角色 id，各有 prompt 与职责；
role_code 与 agent_name 只是各自系统内的显示/映射元数据，不代表跨系统同一身份。
本模块的价值是「定义集中、改一处两链可见」，不是「两组角色合二为一」。

model 当前统一走全局 settings（与现状一致），RoleSpec.model 预留覆盖位：
非空时优先用它，为空时调用方回退全局模型——「换模型不动引擎代码」的接口就位。

副作用边界：无 DB / 网络 / 迁移副作用；人设文本在调用 resolved_prompt() 时才读盘
（import 期不读）。settings 自身的 dotenv 初始化属既有行为，非本模块引入。
"""
from __future__ import annotations

from dataclasses import dataclass

import settings as app_settings


@dataclass(frozen=True)
class RoleSpec:
    """一个角色的完整定义。所有字段不可变，避免运行时被意外改写。"""

    id: str                      # 稳定角色 id
    agent_name: str              # RunSpec.agent_name（审计/轨迹里的显示名）
    prompt: str = ""             # 任务型：任务级短指令；人设型留空
    prompt_path: str = ""        # 人设型：相对 backend/ 的人设文本路径
    rules: str = ""              # 附加输出规则（人设型议事 / 任务型契约补充）
    role_code: str = ""          # 议事子系统 role_code（pm/eng/...）；非议事角色留空
    model: str = ""              # 模型覆盖位；空=走全局 settings

    def resolved_prompt(self) -> str:
        """人设型读文本（无 import 期副作用），任务型直接返回短指令。"""
        if self.prompt:
            return self.prompt.strip()
        if self.prompt_path:
            return (app_settings.backend_dir / self.prompt_path).read_text(
                encoding="utf-8"
            ).strip()
        return ""


# ── 议事专家（人设型）：对应前端 registry.js 的 6 位角色 ──────────────────
# researcher 按 ADR §6 ②「最小范围不纳入」（前端 ROLES 仅 6 位），保留 prompt 文件
# 供未来启用，但不在默认议事角色表内。
# 议事输出规则单一事实源：6 位议事专家共用，deliberation.py 从此处引用。
DELIBERATION_RULES = (
    "【输出要求】\n"
    "第一行只输出一个立场标签：support / against / cond / close 之一。\n"
    "第二行起输出一段针对本议题的中文发言，120 字以内，直接给判断与理由。\n"
    "不要输出标题、列表、Markdown、提问、密钥或任何个人信息；只依据上面的议题信息作答。"
)

ROLES: dict[str, RoleSpec] = {
    # 议事专家（人设型）：rules 不在每个 spec 上重复挂，
    # 由 role_prompt() 按「议事角色」统一附加 DELIBERATION_RULES（单一事实源）。
    "product_expert": RoleSpec(
        id="product_expert", agent_name="productor", role_code="pm",
        prompt_path=app_settings.product_expert_prompt,
    ),
    "senior_engineer": RoleSpec(
        id="senior_engineer", agent_name="engineer", role_code="eng",
        prompt_path=app_settings.senior_engineer_prompt,
    ),
    "senior_reviewer": RoleSpec(
        id="senior_reviewer", agent_name="reviewer", role_code="review",
        prompt_path=app_settings.senior_reviewer_prompt,
    ),
    "senior_counsel": RoleSpec(
        id="senior_counsel", agent_name="counsel", role_code="legal",
        prompt_path=app_settings.senior_counsel_prompt,
    ),
    "ui_designer": RoleSpec(
        id="ui_designer", agent_name="ui_designer", role_code="design",
        prompt_path=app_settings.ui_designer_prompt,
    ),
    "data_analyst": RoleSpec(
        id="data_analyst", agent_name="data_analyst", role_code="data",
        prompt_path=app_settings.data_analyst_prompt,
    ),
    # researcher：ADR §6 ② 当前不纳入默认议事，人设文本保留供未来启用。
    "researcher": RoleSpec(
        id="researcher", agent_name="researcher", role_code="",
        prompt_path=app_settings.researcher_prompt,
    ),
    # ── 5 步职能（任务型）：agent_name 与既有编排显示名逐字一致 ──────────
    "analyst": RoleSpec(
        id="analyst", agent_name="议题分析师",
        prompt=(
            "你是需求分析师。从议题中提取项目目标与约束，"
            "只输出 JSON：{\"topic\": str, \"goals\": [str], \"constraints\": [str]}。"
        ),
    ),
    "market_researcher": RoleSpec(
        id="market_researcher", agent_name="竞品调研专家",
        prompt=(
            "你是市场研究专家。分析竞品与市场空白，"
            "只输出 JSON：{\"competitors\": [str], \"market_gap\": str, \"recommendations\": [str]}。"
        ),
    ),
    "compliance_expert": RoleSpec(
        id="compliance_expert", agent_name="合规审核专家",
        prompt=(
            "你是法律合规专家。识别数据隐私/知识产权/监管风险，"
            "只输出 JSON：{\"risk_items\": [str], \"passed\": bool, \"fix_suggestions\": [str]}。"
        ),
    ),
    "tech_architect": RoleSpec(
        id="tech_architect", agent_name="技术可行性专家",
        prompt="你是技术架构师。基于调研与合规结论，简要评估技术可行性与关键依赖。",
    ),
    "planner": RoleSpec(
        id="planner", agent_name="项目规划师",
        prompt=(
            "你是资深项目经理。综合前文结论编译执行计划，"
            "只输出 JSON：{\"tasks\": [{\"code\": str, \"title\": str, \"deps\": [str]}], "
            "\"deadline\": str, \"owner\": str}。"
        ),
    ),
    "dispatcher": RoleSpec(
        id="dispatcher", agent_name="执行主管",
        prompt="你是执行主管。按计划书派发并追踪子任务，汇总执行结果，标注未完成项。",
    ),
    "qa_reviewer": RoleSpec(
        id="qa_reviewer", agent_name="质量验收官",
        prompt=(
            "你是质量验收官。对比原始约束与执行结果判断是否通过，"
            "只输出 JSON：{\"status\": \"PASS\"|\"REJECTED\", \"summary\": str, \"issues\": [str]}。"
        ),
    ),
    # 圆桌主持人：收敛共识用，纳入统一 lookup（get_role("moderator") 可用）。
    "moderator": RoleSpec(
        id="moderator", agent_name="moderator",
        prompt=(
            "你是圆桌议事主持人。请把下列逐角色发言收敛成一条可执行的共识，"
            "150 字以内中文，只输出共识正文。\n"
            "不要输出标题、列表、Markdown、立场标签或过程说明；不要编造未出现的指标或结论。"
        ),
    ),
}

# 议事默认角色（前端 ROLES 6 位，role_code 顺序稳定）
DELIBERATION_ROLES: tuple[str, ...] = (
    "product_expert", "senior_engineer", "senior_reviewer",
    "senior_counsel", "ui_designer", "data_analyst",
)

# 5 步职能 → 角色 id；key 与既有 _STEP_PROMPTS 完全对齐，调用方按名取。
FLOW_STEPS: dict[int | str, str] = {
    1: "analyst",
    "2_research": "market_researcher",
    "2_compliance": "compliance_expert",
    "2_tech": "tech_architect",
    3: "planner",
    4: "dispatcher",
    5: "qa_reviewer",
}

# 圆桌主持人别名（定义已在 ROLES 内），供既有引用使用；get_role("moderator") 亦可用。
MODERATOR = ROLES["moderator"]


def get_role(role_id: str) -> RoleSpec:
    """按 id 取角色（主持人也在 ROLES 内）。未知 id 明确报错。"""
    role = ROLES.get(role_id)
    if role is None:
        raise KeyError(f"未知角色 id: {role_id}")
    return role


def role_prompt(role_id: str) -> str:
    """取角色的完整 prompt = 人设/任务指令 + 输出规则。

    议事专家（有 role_code）：统一附加 DELIBERATION_RULES（单一事实源，
    不再依赖每个 spec.rules，避免「改某角色 rules 不生效」）；
    5 步职能 / 主持人：无 rules 时返回裸指令（其 JSON 契约已在 prompt 内）。
    """
    role = get_role(role_id)
    base = role.resolved_prompt()
    rules = DELIBERATION_RULES if role.role_code else role.rules
    return f"{base}\n\n{rules}" if rules else base


def role_agent_name(role_id: str) -> str:
    return get_role(role_id).agent_name


def role_code(role_id: str) -> str:
    return get_role(role_id).role_code


def role_model(role_id: str) -> str:
    """模型覆盖位；空表示沿用全局 settings（调用方回退）。"""
    return get_role(role_id).model
