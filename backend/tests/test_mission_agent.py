"""Mission 主 Agent 的 PraisonAI 化配置测试。"""
import asyncio

import pytest


def test_mission_memory_config_uses_sqlite_per_user():
    from agent.agent_factory import mission_memory_config

    cfg = mission_memory_config("alice")
    assert cfg.backend == "sqlite"
    assert cfg.user_id == "alice"
    assert cfg.config["long_db"].endswith("alice/long_term.db")
    assert cfg.config["short_db"].endswith("alice/short_term.db")


def test_mission_memory_config_accepts_only_user_id():
    """记忆只按 user 粒度：不再接受 session_id（本地 SQLite 不消费它）。"""
    import inspect
    from agent.agent_factory import build_mission_agent, build_role_agent, mission_memory_config

    assert "session_id" not in inspect.signature(mission_memory_config).parameters
    assert "session_id" not in inspect.signature(build_mission_agent).parameters
    assert "session_id" not in inspect.signature(build_role_agent).parameters
    # 同一 user 多次构造落盘路径一致（跨会话共享记忆）。
    assert mission_memory_config("alice").config["long_db"] == mission_memory_config("alice").config["long_db"]
    assert mission_memory_config("alice").config["long_db"] != mission_memory_config("bob").config["long_db"]


def test_stable_memory_user_id():
    """登录用户用稳定 actor_ref；未登录用 chat session 派生，保证记忆可累积。"""
    from agent.runtime.chat_agent import _stable_memory_user_id

    # 登录用户：稳定 Logto sub 直接用
    assert _stable_memory_user_id({"actor_ref": "user_abc", "chat_session_id": "s1"}) == "user_abc"
    # 未登录：请求级随机 anon- 改用会话 id 派生
    assert _stable_memory_user_id({"actor_ref": "anon-abc123", "chat_session_id": "s1"}) == "chat-s1"
    # 未登录且无会话 id：保留请求级 anon-xxx（至少不串台；无稳定标识就无法累积）
    assert _stable_memory_user_id({"actor_ref": "anon-abc123", "chat_session_id": ""}) == "anon-abc123"
    # 缺省
    assert _stable_memory_user_id(None) == ""
    # session_id 兜底参数
    assert _stable_memory_user_id({"actor_ref": "anon-abc123"}, "s2") == "chat-s2"


def test_build_mission_agent_configures_role_memory_context_skills_hooks():
    from agent.agent_factory import build_mission_agent

    agent = build_mission_agent("补充说明", user_id="tester")
    assert agent.role == "Mission 主助手与任务调度器"
    assert "意图分类" in agent.instructions
    assert agent._memory_config.user_id == "tester"
    assert agent._context_param is not None
    assert agent._hooks is not None
    assert agent._skills


def test_mission_hooks_capture_process_logs():
    from agent.agent_factory import (
        drain_process_log_capture,
        mission_hooks,
        start_process_log_capture,
    )

    token = start_process_log_capture()
    hooks = mission_hooks()
    hooks.on_step({"model": "gpt-4o-mini", "tokens": 12})
    hooks.on_tool_call({"tool_name": "web_search"})
    logs = drain_process_log_capture(token)

    assert [log["event"] for log in logs] == ["after_llm", "before_tool"]
    assert logs[0]["model"] == "gpt-4o-mini"
    assert logs[1]["tool_name"] == "web_search"


@pytest.mark.asyncio
async def test_run_chat_team_async_executes_single_task_team(monkeypatch):
    from agent import agent_factory

    captured = {}

    class FakeTeam:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def start(self, content=None, **_kwargs):
            captured["content"] = content
            return {"output": "已派发工作流"}

    monkeypatch.setattr(agent_factory, "AgentTeam", FakeTeam)
    agent, task = object(), object()
    result = await agent_factory.run_chat_team_async("开始吧", agent, task)

    assert result.answer == "已派发工作流"
    assert captured["agents"] == [agent]
    assert captured["tasks"] == [task]
    assert captured["content"] == "开始吧"


def test_p0_conflict_fixes():
    """主 Agent 指令与实际工具一致、工作流清单完整、公共约束单一事实源。"""
    from agent import agent_factory as af
    from agent.runtime import agentflow_executor, runner

    assert "picture-book" in af._MISSION_INSTRUCTIONS
    assert af._HANDOFF_DELIVERY_RULES in af._PRD_HANDOFF_SPECIALIST.instructions

    def cli_dispatch(request: str) -> str:
        return request

    agent = af.build_mission_agent(
        "【CLI 派发要求】请使用 cli_dispatch 工具。",
        tools=[cli_dispatch],
        enable_handoffs=False,
    )
    assert "transfer_to_" not in agent.instructions
    assert "必须真正调用 start_workflow" not in agent.instructions
    assert "【CLI 派发要求】" in agent.instructions

    # 只读边界单一事实源，避免两份不同定义叠加。
    assert runner._READONLY_INSTRUCTIONS is agentflow_executor._READONLY_BOUNDARY


def test_mission_instructions_define_generic_handoff_criteria():
    """转交条件、通用命名规则与边界在指令中显式声明，避免模型随意转交或代写。"""
    from agent.agent_factory import _MISSION_INSTRUCTIONS, build_handoff_specialists
    from agent.roles import registry as role_registry

    assert "transfer_to_<role_id>" in _MISSION_INSTRUCTIONS
    assert "transfer_to_product_manager" in _MISSION_INSTRUCTIONS
    assert "transfer_to_product_expert" in _MISSION_INSTRUCTIONS
    assert "一轮只转交一次" in _MISSION_INSTRUCTIONS
    assert "原样返回专家产出的正文" in _MISSION_INSTRUCTIONS

    specs = {spec.id: spec for spec in build_handoff_specialists()}
    assert set(role_registry.ROLES).issubset(specs)
    assert "product_manager" in specs

    # 通用角色转交：不但含人设正文，还带统一交付约束，且不带议事立场标签/JSON 契约。
    eng = specs["senior_engineer"]
    assert eng.tool_name == "transfer_to_senior_engineer"
    assert "【转交交付约束】" in eng.instructions
    assert "不调用工具" in eng.instructions
    assert "第一行只输出一个立场标签" not in eng.instructions
    assert "只输出 JSON" not in specs["analyst"].instructions

    pm = specs["product_manager"]
    assert pm.tool_name == "transfer_to_product_manager"
    assert "PRD" in pm.description and "PRD" in pm.instructions
    assert "transfer_to_product_manager" in specs["product_expert"].description


def test_build_mission_agent_registers_all_role_handoffs():
    pytest.importorskip("praisonaiagents")
    from praisonaiagents.agent.handoff import ContextPolicy, Handoff

    from agent.agent_factory import build_mission_agent
    from agent.roles import registry as role_registry

    agent = build_mission_agent(user_id="tester")
    expected = len(role_registry.ROLES) + 1  # 全部内置角色 + PRD 特例
    assert len(agent.handoffs) == expected
    by_name = {item.tool_name: item for item in agent.handoffs}
    for rid in role_registry.ROLES:
        assert f"transfer_to_{rid}" in by_name
    assert "transfer_to_product_manager" in by_name

    for item in agent.handoffs:
        assert isinstance(item, Handoff)
        assert item.config.max_depth == 1
        assert item.config.detect_cycles is True
        assert item.config.context_policy == ContextPolicy.SUMMARY
        assert item.config.tool_policy.mode == "intersect"
        assert item.agent.tools == []

    tool_names = [getattr(t, "__name__", getattr(t, "name", "")) for t in agent.tools]
    assert "transfer_to_senior_engineer" in tool_names
    assert "transfer_to_product_manager" in tool_names

    # handoff_roles 可收窄白名单；CLI 绑定链路则完全关闭 handoff。
    subset = build_mission_agent(user_id="tester", handoff_roles=["senior_engineer"])
    assert {item.tool_name for item in subset.handoffs} == {
        "transfer_to_senior_engineer", "transfer_to_product_manager",
    }
    no_handoff = build_mission_agent(user_id="tester", enable_handoffs=False)
    assert not no_handoff.handoffs
    names = [getattr(t, "__name__", getattr(t, "name", "")) for t in no_handoff.tools]
    assert "transfer_to_senior_engineer" not in names
    assert "transfer_to_product_manager" not in names


def test_handoff_tool_delegates_prd_request_and_logs_process(monkeypatch):
    pytest.importorskip("praisonaiagents")
    from agent import agent_factory as af

    class FakeSpecialist:
        name = "ProductManager"
        role = "产品经理（PRD）"
        goal = "输出 PRD"

        def __init__(self):
            self.prompts: list[tuple[str, object]] = []

        def chat(self, prompt, tools=None):
            self.prompts.append((prompt, tools))
            return "# PRD\n\n## 背景与目标\n打卡小程序"

    fake = FakeSpecialist()
    monkeypatch.setattr(af, "build_handoff_specialist", lambda spec: fake)
    token = af.start_process_log_capture()
    try:
        agent = af.build_mission_agent(user_id="tester")
        tool = next(t for t in agent.tools if getattr(t, "__name__", "") == "transfer_to_product_manager")
        result = tool(task="做一个打卡小程序，期望输出 PRD")

        assert "ProductManager response" in result
        assert "# PRD" in result
        assert len(fake.prompts) == 1
        assert "做一个打卡小程序" in fake.prompts[0][0]
        assert fake.prompts[0][1] == []  # intersect 策略：专家拿不到主 Agent 的工具

        logs = af.drain_process_log_capture(token)
        assert [log["event"] for log in logs] == ["handoff", "handoff_complete"]
        assert logs[0]["target"] == "ProductManager"
        assert logs[1]["success"] is True
    finally:
        af.drain_process_log_capture(token)


def test_handoff_tool_delegates_to_arbitrary_role(monkeypatch):
    """除产品经理外，任意内置角色（如工程师）也走同一条通用 handoff 链路。"""
    pytest.importorskip("praisonaiagents")
    from agent import agent_factory as af

    class FakeSpecialist:
        name = "engineer"
        role = "engineer"
        goal = "技术可行性评估"

        def chat(self, prompt, tools=None):
            self.prompt = prompt
            self.tools = tools
            return "技术结论：可复用现有 SQLite 链路。"

    fake = FakeSpecialist()
    monkeypatch.setattr(af, "build_handoff_specialist", lambda spec: fake)
    token = af.start_process_log_capture()
    try:
        agent = af.build_mission_agent(user_id="tester")
        tool = next(t for t in agent.tools if getattr(t, "__name__", "") == "transfer_to_senior_engineer")
        result = tool(task="评估这个方案的技术可行性")

        assert "engineer response" in result
        assert "技术结论" in result
        assert "评估这个方案的技术可行性" in fake.prompt
        assert fake.tools == []
        logs = af.drain_process_log_capture(token)
        assert [log["event"] for log in logs] == ["handoff", "handoff_complete"]
        assert logs[0]["target"] == "engineer"
    finally:
        af.drain_process_log_capture(token)
