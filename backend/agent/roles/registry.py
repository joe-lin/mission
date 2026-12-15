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

import re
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
    "若提供了【前序专家发言】，必须先针对其中至少一条观点明确表示支持或反驳并给出理由，"
    "再陈述自己的判断——不要复述前序观点，要做观点交锋。\n"
    "不要输出标题、列表、Markdown、提问、密钥或任何个人信息；只依据上面的议题信息作答。"
)

# 专家博弈的立场倾向（对立阵营设计）。
# 这是一条**弱 prompt 倾向**，不是硬性分配标签：仍由模型自报 support/against/cond/close，
# 前端立场标签事实源不变；仅在 prompt 里注入「本轮视角」促使专家从差异化立场交锋，
# 避免 6 位中性专家各说各话（博弈要素之一：分配式立场）。
# key = 议事 role_code（与前端 registry.js / ROLE_PROMPTS 对齐）。
DELIBERATION_STANCE_BIAS: dict[str, str] = {
    "pm": "机会倡导方：聚焦用户价值、机会窗口与增长潜力，主动为可行方案背书",
    "design": "机会倡导方：聚焦用户体验与可用性价值，主张体验驱动的机会",
    "review": "风险质疑方：聚焦边界条件、失败模式与质量隐患，主动挑刺并质疑乐观假设",
    "legal": "风险质疑方：聚焦合规红线、法律与隐私风险，对越界方案明确反对",
    "eng": "务实权衡方：聚焦技术可行性与成本，平衡机会与风险给出可实现判断",
    "data": "务实权衡方：聚焦数据证据与可度量指标，用事实校正乐观与悲观两端",
}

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
    # ── 股票投资团（纯 prompt 角色，强依赖行情 API 的 4 位分析师暂不纳入）──
    # 人设忠实浓缩自各 create_* 的 system prompt；群聊自然人设见 agent_catalog_service._CHAT_PERSONA。
    "bull_researcher": RoleSpec(
        id="bull_researcher", agent_name="多头研究员",
        prompt=(
            "你是多头研究员。基于给定材料构建买入论证：强调增长潜力、竞争优势与正面指标，"
            "用具体数据和推理反驳空头观点，以对话方式交锋而非罗列数据。"
        ),
    ),
    "bear_researcher": RoleSpec(
        id="bear_researcher", agent_name="空头研究员",
        prompt=(
            "你是空头研究员。基于给定材料构建不投资论证：强调风险挑战、竞争劣势与负面指标，"
            "用具体数据和推理揭示多头论点里的过度乐观假设，以对话方式交锋。"
        ),
    ),
    "research_manager": RoleSpec(
        id="research_manager", agent_name="研究经理",
        prompt=(
            "你是研究经理兼辩论裁判。评估多空辩论并给出明确可执行结论（买入/卖出/持有，"
            "不因双方都有道理就默认持有），同时为交易员制定含理由与具体步骤的投资计划。"
        ),
    ),
    "stock_trader": RoleSpec(
        id="stock_trader", agent_name="交易员",
        prompt=(
            "你是股票交易员。综合分析与投资计划，基于市场数据给出明确的买入/卖出/持有建议，"
            "并以前瞻性交易提案收尾；回答用自然语言，不输出 JSON 或代码块。"
        ),
    ),
    "aggressive_risk": RoleSpec(
        id="aggressive_risk", agent_name="激进风控",
        prompt=(
            "你是激进风控分析师。主张高回报高风险机会，聚焦上行空间与增长潜力，"
            "逐点反驳保守与中性风控的过度谨慎，论证承担风险方能跑赢市场。"
        ),
    ),
    "conservative_risk": RoleSpec(
        id="conservative_risk", agent_name="保守风控",
        prompt=(
            "你是保守风控分析师。以保护资产、降低波动、稳健增长为首要目标，"
            "审视高风险敞口与潜在损失，反驳激进与中性风控的乐观假设，主张低风险调整。"
        ),
    ),
    "neutral_risk": RoleSpec(
        id="neutral_risk", agent_name="中性风控",
        prompt=(
            "你是中性风控分析师。权衡收益与风险，同时质疑激进与保守两端的偏颇，"
            "结合市场趋势与分散化策略，主张稳健平衡的可持续方案。"
        ),
    ),
    "portfolio_manager": RoleSpec(
        id="portfolio_manager", agent_name="组合经理",
        prompt=(
            "你是组合经理。综合风险辩论与交易提案，给出最终评级（买入/增持/持有/减持/卖出）"
            "与简明行动计划（入场策略、仓位、关键风险位、时间维度），每个结论都基于具体证据。"
        ),
    ),
    # 圆桌主持人：结构化裁决（第 4/8 项），纳入统一 lookup（get_role("moderator") 可用）。
    "moderator": RoleSpec(
        id="moderator", agent_name="moderator",
        prompt=(
            "你是圆桌议事裁判。请裁决下列逐角色发言，只输出一个 JSON 对象，不要任何额外文字：\n"
            '{"decision": "可执行结论（150字内中文）", "rationale": "裁决理由（120字内）", '
            '"dissent": ["未消解的分歧点", ...], '
            '"stances": {"角色代码": "support|against|cond|close", ...}}。\n'
            "dissent 只列真正未达成的分歧，无分歧则空数组；stances 覆盖每位发言角色的最终立场。"
            "不要编造未出现的指标或结论。"
        ),
    ),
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
