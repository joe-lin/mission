"""统一角色注册表契约测试（第一梯队 #2 方案 B）。

验证：议事与 5 步流程从同一份注册表取角色定义，且改造后运行时字符串
与改造前逐字一致——这是「行为等价」的回归锁。
"""
from dataclasses import FrozenInstanceError

import pytest

import settings as app_settings
from roles import (
    DELIBERATION_ROLES,
    DELIBERATION_RULES,
    FLOW_STEPS,
    MODERATOR,
    ROLES,
    get_role,
    role_agent_name,
    role_model,
    role_prompt,
)
from agent.runtime import deliberation, mission_flow


def test_deliberation_role_mapping_matches_legacy():
    """议事 6 角色的 role_code→agent_name 与改造前逐字一致。"""
    expected_agents = {
        "pm": "productor", "eng": "engineer", "review": "reviewer",
        "legal": "counsel", "design": "ui_designer", "data": "data_analyst",
    }
    # 值是 (agent_name, prompt_path) 元组，与改造前逐字一致（含精确人设路径）
    expected_full = {
        "pm": ("productor", "prompts/product_expert.txt"),
        "eng": ("engineer", "prompts/senior_engineer.txt"),
        "review": ("reviewer", "prompts/senior_reviewer.txt"),
        "legal": ("counsel", "prompts/senior_counsel.txt"),
        "design": ("ui_designer", "prompts/ui_designer.txt"),
        "data": ("data_analyst", "prompts/data_analyst.txt"),
    }
    assert deliberation.ROLE_PROMPTS == expected_full
    assert {code: name for code, (name, _) in deliberation.ROLE_PROMPTS.items()} == expected_agents
    # 6 个 role_code 都能反查到注册表里的唯一角色 id
    assert len({ROLES[rid].role_code for rid in DELIBERATION_ROLES}) == 6
    assert all(rid in ROLES for rid in DELIBERATION_ROLES)


def test_all_deliberation_roles_resolvable():
    for rid in DELIBERATION_ROLES:
        spec = get_role(rid)
        assert spec.role_code in ("pm", "eng", "review", "legal", "design", "data")
        assert spec.agent_name
        # 人设型：prompt_path 存在且可读
        assert spec.prompt_path.endswith(".txt")
        assert (app_settings.backend_dir / spec.prompt_path).exists()
        # role_prompt = 人设 + 议事 rules
        rp = role_prompt(rid)
        assert "support / against / cond / close" in rp
        assert len(rp) > 200  # 人设型：全文人设 + 规则，远长于规则本身


def test_flow_step_prompts_unchanged():
    """7 个 step 任务指令全文与改造前逐字一致（golden baseline，独立评审 P1-1）。

    这些字面量是改造前的原文副本，不从 registry 派生——registry 里任一字符被改，
    本测试即失败，真正守住「行为等价」。dry_run 基线与 as_model fallback 依赖此。
    """
    golden = {
        1: (
            "你是需求分析师。从议题中提取项目目标与约束，"
            '只输出 JSON：{"topic": str, "goals": [str], "constraints": [str]}。'
        ),
        "2_research": (
            "你是市场研究专家。分析竞品与市场空白，"
            '只输出 JSON：{"competitors": [str], "market_gap": str, "recommendations": [str]}。'
        ),
        "2_compliance": (
            "你是法律合规专家。识别数据隐私/知识产权/监管风险，"
            '只输出 JSON：{"risk_items": [str], "passed": bool, "fix_suggestions": [str]}。'
        ),
        "2_tech": "你是技术架构师。基于调研与合规结论，简要评估技术可行性与关键依赖。",
        3: (
            "你是资深项目经理。综合前文结论编译执行计划，"
            '只输出 JSON：{"tasks": [{"code": str, "title": str, "deps": [str]}], '
            '"deadline": str, "owner": str}。'
        ),
        4: "你是执行主管。按计划书派发并追踪子任务，汇总执行结果，标注未完成项。",
        5: (
            "你是质量验收官。对比原始约束与执行结果判断是否通过，"
            '只输出 JSON：{"status": "PASS"|"REJECTED", "summary": str, "issues": [str]}。'
        ),
    }
    assert mission_flow._STEP_PROMPTS == golden
    assert set(mission_flow._STEP_AGENT) == set(FLOW_STEPS)


def test_flow_agent_names_unchanged():
    expected = {
        1: "议题分析师", "2_research": "竞品调研专家", "2_compliance": "合规审核专家",
        "2_tech": "技术可行性专家", 3: "项目规划师", 4: "执行主管", 5: "质量验收官",
    }
    assert mission_flow._STEP_AGENT == expected
    for key, agent in expected.items():
        assert role_agent_name(FLOW_STEPS[key]) == agent


def test_roles_are_single_source():
    """议事规则是单一全局常量、主持人在 ROLES 内，两处引用同源（独立评审 P1-2）。"""
    # rules 是全局单一常量，不再挂在每个议事 spec 上（改一处生效）
    assert deliberation._ROLE_RULES == DELIBERATION_RULES
    assert all(ROLES[rid].rules == "" for rid in DELIBERATION_ROLES)
    assert deliberation._MODERATOR_RULES == get_role("moderator").prompt == MODERATOR.prompt
    # 5 步 prompt 与注册表 resolved_prompt 同源
    for step_key, rid in FLOW_STEPS.items():
        assert mission_flow._STEP_PROMPTS[step_key] == get_role(rid).resolved_prompt()
    # 主持人纳入统一 lookup（get_role 可用）
    assert get_role("moderator") is MODERATOR


def test_deliberation_rules_and_moderator_golden():
    """议事规则与主持人提示全文 golden（独立于 registry 的改造前原文副本）。"""
    assert DELIBERATION_RULES == (
        "【输出要求】\n"
        "第一行只输出一个立场标签：support / against / cond / close 之一。\n"
        "第二行起输出一段针对本议题的中文发言，120 字以内，直接给判断与理由。\n"
        "不要输出标题、列表、Markdown、提问、密钥或任何个人信息；只依据上面的议题信息作答。"
    )
    assert get_role("moderator").prompt == (
        "你是圆桌议事主持人。请把下列逐角色发言收敛成一条可执行的共识，"
        "150 字以内中文，只输出共识正文。\n"
        "不要输出标题、列表、Markdown、立场标签或过程说明；不要编造未出现的指标或结论。"
    )


def test_model_override_slot():
    """model 覆盖位当前全空（走全局 settings），接口就位供未来按角色换模型。"""
    for spec in ROLES.values():
        assert spec.model == ""
        assert role_model(spec.id) == ""


def test_unknown_role_raises():
    with pytest.raises(KeyError):
        get_role("nonexistent")
    with pytest.raises(KeyError):
        role_prompt("nonexistent")


def test_role_spec_immutable():
    spec = get_role("analyst")
    with pytest.raises(FrozenInstanceError):
        spec.agent_name = "篡改"  # frozen dataclass
