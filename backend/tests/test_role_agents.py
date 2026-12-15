"""内置智能体的 PraisonAI Agent 化测试。

每个内置角色都应能被构造为真实的 PraisonAI Agent 实例
（name/role/goal/backstory/instructions + sqlite memory + context + hooks + skills），
而不是把人设拼进一个通用 Agent 的 prompt。
"""
import pytest
from types import SimpleNamespace

from agent.roles import registry as role_registry


def test_role_to_praison_fields_maps_engineer():
    fields = role_registry.role_to_praison_fields("senior_engineer")
    assert fields["name"] == "engineer"
    assert fields["role"] == "eng"
    assert fields["goal"]  # 从人设首句拆出
    assert "# " not in fields["goal"]  # 去掉 markdown 标题噪音
    assert "工程师" in fields["instructions"] or "R&D" in fields["instructions"]


def test_role_to_praison_fields_all_builtin_roles():
    """所有内置角色都能映射，身份字段齐全且 instructions 非空。"""
    for role_id in role_registry.ROLES:
        fields = role_registry.role_to_praison_fields(role_id)
        assert fields["name"], role_id
        assert fields["role"], role_id
        assert fields["goal"], role_id
        assert fields["backstory"], role_id
        assert fields["instructions"].strip(), role_id


def test_role_to_praison_fields_persona_override():
    """传入 persona 时用它作为 instructions（保留 capabilities/配置覆盖）。"""
    fields = role_registry.role_to_praison_fields(
        "senior_engineer", persona="自定义人设：只回答 yes 或 no"
    )
    assert fields["instructions"] == "自定义人设：只回答 yes 或 no"


def test_resolve_role_id_by_id_and_display_name():
    assert role_registry.resolve_role_id("senior_engineer") == "senior_engineer"
    assert role_registry.resolve_role_id("engineer") == "senior_engineer"
    assert role_registry.resolve_role_id("productor") == "product_expert"
    assert role_registry.resolve_role_id("不存在") == ""


def test_build_role_agent_configures_praison_identity():
    from agent.production_factory import build_role_agent

    agent = build_role_agent("senior_engineer", persona="你是 engineer，评估技术可行性", user_id="tester")
    assert agent.name == "engineer"
    assert agent.role == "eng"
    assert agent.goal
    assert agent.backstory
    assert "engineer" in agent.instructions
    assert agent._memory_config.user_id == "tester"
    assert agent._memory_config.backend == "sqlite"
    assert agent._context_param is not None
    assert agent._hooks is not None


def test_factory_exposes_build_role_agent():
    from agent.production_factory import factory

    assert hasattr(factory, "build_role_agent")
    agent = factory.build_role_agent("ui_designer", persona="聚焦用户体验")
    assert agent.name == "ui_designer"


@pytest.mark.asyncio
async def test_chat_run_routes_role_to_role_agent(monkeypatch):
    """chat_agent.run 带 role_id 时必须用角色 Agent，而非 Mission 主 Agent。"""
    from agent.runtime import chat_agent
    from agent.production_factory import factory as agent_factory

    captured: dict = {}

    def fake_build_role_agent(role_id, **kwargs):
        captured["role_id"] = role_id
        captured["persona"] = kwargs.get("persona")
        return SimpleNamespace(tools=[])

    def fake_build_mission_agent(instructions, **kwargs):
        captured["mission_used"] = True
        return SimpleNamespace(tools=[])

    def fake_build_chat_task(agent, question):
        captured["question"] = question
        return SimpleNamespace(name="mission_chat", agent=agent)

    async def fake_run_chat_team_async(question, agent, task):
        return SimpleNamespace(
            answer="engineer 的回答",
            trace=SimpleNamespace(token_usage={}, tool_calls=[]),
        )

    monkeypatch.setattr(agent_factory, "build_role_agent", fake_build_role_agent)
    monkeypatch.setattr(agent_factory, "build_mission_agent", fake_build_mission_agent)
    monkeypatch.setattr(agent_factory, "build_chat_task", fake_build_chat_task)
    monkeypatch.setattr(agent_factory, "run_chat_team_async", fake_run_chat_team_async)

    prompt = "【你的角色与人设】\n你是 engineer\n【用户消息】\n评估一下这个方案"
    text, _brief, _usage = await chat_agent.run(
        prompt, "live", allow_brief=False, use_tools=True, declared_tools=[],
        role_id="senior_engineer",
    )

    assert text == "engineer 的回答"
    assert captured["role_id"] == "senior_engineer"
    assert captured["persona"] == prompt  # 完整 prompt 作为 instructions
    assert captured["question"] == prompt
    assert not captured.get("mission_used"), "有 role_id 时不应使用 Mission 主 Agent"
