"""角色注册表：5 步流程与圆桌议事共用的角色身份事实源。

本模块只登记稳定 id / 显示名 / role_code 等身份元数据；23 个角色的 prompt 正文
统一存放在 `prompts/roles/<role_id>/` bundle，由 `resolved_prompt()` 按场景渲染。

边界澄清（独立评审 P2-1）：5 步职能（analyst/qa_reviewer/…）与议事专家
（product_expert/senior_reviewer/…）是各自独立的角色 id，各有 prompt 与职责；
role_code 与 agent_name 只是各自系统内的显示/映射元数据，不代表跨系统同一身份。
本模块的价值是「定义集中、改一处两链可见」，不是「两组角色合二为一」。

model 当前统一走全局 settings（与现状一致），RoleSpec.model 预留覆盖位：
非空时优先用它，为空时调用方回退全局模型——「换模型不动引擎代码」的接口就位。

副作用边界：无 DB / 网络 / 迁移副作用；人设文本在调用 resolved_prompt() 时才读盘
（import 期不读）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RoleSpec:
    """一个角色的身份定义。所有字段不可变，避免运行时被意外改写。"""

    id: str                      # 稳定角色 id
    agent_name: str              # RunSpec.agent_name（审计/轨迹里的显示名）
    prompt: str = ""             # 临时覆盖位；常规角色留空，统一读 bundle
    rules: str = ""              # 附加输出规则（议事角色由 DELIBERATION_RULES 统一附加）
    role_code: str = ""          # 议事子系统 role_code（pm/eng/...）；非议事角色留空
    model: str = ""              # 模型覆盖位；空=走全局 settings

    def resolved_prompt(self) -> str:
        """从 prompt bundle 渲染角色正文（5 块场景化渲染）。"""
        from agent.roles.prompt_bundle import render

        text, _ = render(self.id, scenario="deliberation")
        return text or self.prompt.strip()


# ── 议事专家（人设型）：对应前端 registry.js 的 6 位角色 ──────────────────
# researcher 按 ADR §6 ②「最小范围不纳入」（前端 ROLES 仅 6 位），保留人设
# 供未来启用，但不在默认议事角色表内。
# 议事输出规则单一事实源：6 位议事专家共用，deliberation.py 从此处引用。
# 单一事实源：prompts/global/shared/deliberation_rules.md
from agent.roles.prompt_bundle import shared as _shared_constraint

DELIBERATION_RULES = _shared_constraint("deliberation_rules")

# 身份事实源：prompt 正文统一在 prompts/roles/<role_id>/ bundle。
# agent_name 与既有编排显示名逐字一致；role_code 仅议事角色有值。
ROLES: dict[str, RoleSpec] = {
    # 议事专家（人设型）：rules 不在每个 spec 上重复挂，
    # 由 role_prompt() 按「议事角色」统一附加 DELIBERATION_RULES（单一事实源）。
    "product_expert": RoleSpec(id="product_expert", agent_name="productor", role_code="pm"),
    "senior_engineer": RoleSpec(id="senior_engineer", agent_name="engineer", role_code="eng"),
    "senior_reviewer": RoleSpec(id="senior_reviewer", agent_name="reviewer", role_code="review"),
    "senior_counsel": RoleSpec(id="senior_counsel", agent_name="counsel", role_code="legal"),
    "ui_designer": RoleSpec(id="ui_designer", agent_name="ui_designer", role_code="design"),
    "data_analyst": RoleSpec(id="data_analyst", agent_name="data_analyst", role_code="data"),
    # researcher：ADR §6 ② 当前不纳入默认议事，人设保留供未来启用。
    "researcher": RoleSpec(id="researcher", agent_name="researcher", role_code=""),
    # ── 5 步职能（任务型）──────────────────────────────────────────────
    "analyst": RoleSpec(id="analyst", agent_name="议题分析师"),
    "market_researcher": RoleSpec(id="market_researcher", agent_name="竞品调研专家"),
    "compliance_expert": RoleSpec(id="compliance_expert", agent_name="合规审核专家"),
    "tech_architect": RoleSpec(id="tech_architect", agent_name="技术可行性专家"),
    "planner": RoleSpec(id="planner", agent_name="项目规划师"),
    "dispatcher": RoleSpec(id="dispatcher", agent_name="执行主管"),
    "qa_reviewer": RoleSpec(id="qa_reviewer", agent_name="质量验收官"),
    # ── 股票投资团（纯 prompt 角色，强依赖行情 API 的 4 位分析师暂不纳入）──
    "bull_researcher": RoleSpec(id="bull_researcher", agent_name="多头研究员"),
    "bear_researcher": RoleSpec(id="bear_researcher", agent_name="空头研究员"),
    "research_manager": RoleSpec(id="research_manager", agent_name="研究经理"),
    "stock_trader": RoleSpec(id="stock_trader", agent_name="交易员"),
    "aggressive_risk": RoleSpec(id="aggressive_risk", agent_name="激进风控"),
    "conservative_risk": RoleSpec(id="conservative_risk", agent_name="保守风控"),
    "neutral_risk": RoleSpec(id="neutral_risk", agent_name="中性风控"),
    "portfolio_manager": RoleSpec(id="portfolio_manager", agent_name="组合经理"),
    # 圆桌主持人：结构化裁决（第 4/8 项），纳入统一 lookup（get_role("moderator") 可用）。
    "moderator": RoleSpec(id="moderator", agent_name="moderator"),
}

# 议事默认角色（前端 ROLES 6 位，role_code 顺序稳定）
DELIBERATION_ROLES: tuple[str, ...] = (
    "product_expert", "senior_engineer", "senior_reviewer",
    "senior_counsel", "ui_designer", "data_analyst",
)

# 股票投资团成员顺序（双辩论闭环，去掉强依赖行情 API 的 4 位分析师）：
# 多头/空头交锋 → 研究经理裁决 → 交易员提案 → 风控三角交锋 → 组合经理终裁。
STOCK_INVESTMENT_ROLES: tuple[str, ...] = (
    "bull_researcher", "bear_researcher", "research_manager", "stock_trader",
    "aggressive_risk", "conservative_risk", "neutral_risk", "portfolio_manager",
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


def resolve_role_id(identifier: str) -> str:
    """把 role_id 或显示名（agent_name）解析为稳定 role_id；找不到返回空串。

    RunSpec.agent_name 存的是显示名（如 engineer），而 ROLES 的 key 是 role_id
    （如 senior_engineer）。这里做一次确定性映射，供工作流节点/团队复用。
    """
    key = str(identifier or "").strip()
    if not key:
        return ""
    if key in ROLES:
        return key
    for rid, spec in ROLES.items():
        if spec.agent_name == key:
            return rid
    return ""


def role_code(role_id: str) -> str:
    return get_role(role_id).role_code


def role_model(role_id: str) -> str:
    """模型覆盖位；空表示沿用全局 settings（调用方回退）。"""
    return get_role(role_id).model


def role_to_praison_fields(role_id: str, *, persona: str = "") -> dict:
    """把内置角色映射为 PraisonAI Agent 的身份字段。

    这是「每个智能体都用 PraisonAI Agent 框架重构」的纯函数落点：
    不改 ROLES 结构、不碰前端/审计契约，只把 RoleSpec + 运行时 persona
    转成 Agent(name/role/goal/backstory/instructions) 的构造参数。

    - name：审计/轨迹里用的显示名（agent_name）
    - role：议事角色用 role_code，其余用稳定 role_id
    - goal/backstory：从人设首句稳定拆出，避免每个角色手写
    - instructions：优先用调用方已解析好的 persona（含 capabilities/配置覆盖），
      否则回退到 role_prompt()；人设原文始终完整保留。
    """
    role = get_role(role_id)
    instructions = (persona or "").strip() or role_prompt(role_id)

    # goal 取人设第一句（到句号/换行为止），去掉 markdown 标题符号等前导噪音。
    flat = " ".join(instructions.split())
    flat = re.sub(r"^[#*\s]+", "", flat).strip()
    first_sentence = re.split(r"[。！？.!?]", flat, maxsplit=1)[0].strip()
    goal = first_sentence[:200] if first_sentence else f"以{role.agent_name}身份完成本轮任务"
    backstory = (
        f"你是 Mission 工作台的{role.agent_name}（角色 id：{role_id}"
        + (f"，议事角色代码：{role.role_code}" if role.role_code else "")
        + "）。严格遵循下方人设与输出约定履行职责。"
    )
    return {
        "name": role.agent_name,
        "role": role.role_code or role_id,
        "goal": goal,
        "backstory": backstory,
        "instructions": instructions,
        "model": role.model,
    }
