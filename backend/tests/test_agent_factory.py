"""生产级 PraisonAI Agent 工厂测试。

验证统一到 AgentFactory 后，既有生产边界能力（技能注入、工具门禁、contextvars
capture、异步执行）仍然保住。
"""
import asyncio
import contextvars

import pytest

pytest.importorskip("praisonaiagents", reason="生产工厂测试需要 PraisonAI（agentenv）")

from agent.agent_factory import (
    drain_tool_call_capture, factory, build_agent, _collect_answer, _guard_wrap,
    async_run, start_tool_call_capture,
)


def test_build_agent_injects_skill_body():
    agent = build_agent("designer", "你是一个前端设计师。", skills=["frontend-design"], tools=[])
    assert "Design Thinking" in agent.instructions
    assert "frontend-design" in agent.instructions


def test_build_agent_no_skill_keeps_instructions():
    agent = build_agent("plain", "你是助手。", tools=[])
    assert agent.instructions.strip() == "你是助手。"


def test_build_agent_loads_project_agents_md():
    """backend/AGENTS.md 应作为项目规范被所有 Agent 自动发现并注入。"""
    from agent.agent_factory import mission_rules_config
    from praisonaiagents.memory.rules_manager import RulesManager

    cfg = mission_rules_config()
    assert cfg.workspace_path.endswith("backend")
    manager = RulesManager(workspace_path=cfg.workspace_path)
    active = manager.get_active_rules()
    agents_md = [r for r in active if r.name == "agents"]
    assert len(agents_md) == 1
    assert "目录怎么组织" in agents_md[0].content
    assert "单一事实源" in agents_md[0].content
    context = manager.build_rules_context(max_chars=cfg.char_budget)
    assert "OpenAI Codex CLI instructions" in context
    assert "Mission Agent 项目规范" in context


def test_build_agent_injects_full_skill_catalog_for_skill_questions():
    """配了技能目录时，instructions 必须带完整技能清单，防止回答"有哪些技能"漏项。"""
    from agent.agent_factory import mission_skill_dirs

    agent = build_agent("mission", "你是助手。", tools=[], skill_dirs=mission_skill_dirs())
    assert "【当前已配置技能清单（回答技能问题时必须逐项列全）】" in agent.instructions
    for name in ("frontend-design", "grilling", "skill-creator", "workflow"):
        assert f"- {name}：" in agent.instructions
    # grill-me 标了 disable-model-invocation，SDK 的 <available_skills> 也看不到，不能列。
    assert "- grill-me：" not in agent.instructions
    assert "禁止使用" in agent.instructions  # 禁止"主要有两个/除此之外"这类取舍表述


def test_guard_wrap_blocks_unauthorized_tool():
    calls = []

    def ok_tool(x: str) -> str:
        calls.append(x)
        return f"ran:{x}"

    wrapped = _guard_wrap(ok_tool, lambda name, args: False)
    assert "拒绝" in wrapped("hi")
    assert calls == []


def test_guard_wrap_allows_and_preserves_metadata():
    def ok_tool(x: str) -> str:
        """doc of tool"""
        return f"ran:{x}"

    wrapped = _guard_wrap(ok_tool, lambda name, args: True)
    assert wrapped("hi") == "ran:hi"
    assert wrapped.__name__ == "ok_tool"
    assert wrapped.__doc__ == "doc of tool"


def test_guard_wrap_blocks_when_approver_rejects():
    def publish(title: str) -> str:
        return f"published:{title}"

    token = start_tool_call_capture()
    wrapped = _guard_wrap(publish, None, lambda _name, _args: False)
    assert "需要人工审批" in wrapped(title="周报")
    calls = drain_tool_call_capture(token)
    assert calls[0]["status"] == "failed"
    assert "pending_approval" in calls[0]["error"]


def test_collect_answer_variants():
    assert _collect_answer("abc") == "abc"
    assert _collect_answer(None) == ""
    assert _collect_answer(["a", "b"]) == "['a', 'b']"


def test_contextvars_propagate_via_copy_context():
    """验证 async_run 采用 copy_context 传播 capture 的机制（不依赖真实 LLM）。

    主线程先 set 缓冲（等价 start_capture），copy_context 传给 executor 线程；
    线程内追加（等价工具 drain 前写入），主线程仍能从原 ctx.run 读回全部内容。
    """
    box: contextvars.ContextVar[list] = contextvars.ContextVar("box", default=[])
    box.set(["base"])

    def worker():
        assert box.get() == ["base"]  # 线程看到了主线程 set 的值
        box.set(box.get() + ["written-in-thread"])

    async def scenario():
        ctx = contextvars.copy_context()
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, ctx.run, worker)
        return ctx.run(lambda: list(box.get()))

    result = asyncio.run(scenario())
    assert result == ["base", "written-in-thread"]


def test_guard_wrap_records_each_tool_call():
    def ok_tool(query: str) -> str:
        return f"ran:{query}"

    token = start_tool_call_capture()
    wrapped = _guard_wrap(ok_tool, lambda _name, args: args.get("query") != "blocked")
    assert wrapped(query="hi") == "ran:hi"
    assert "拒绝" in wrapped(query="blocked")

    calls = drain_tool_call_capture(token)
    assert len(calls) == 2
    assert calls[0]["name"] == "ok_tool"
    assert calls[0]["arguments"] == {"query": "hi"}
    assert calls[0]["status"] == "succeeded"
    assert calls[0]["duration_ms"] >= 0
    assert calls[1]["status"] == "failed"
    assert "未被授权" in calls[1]["error"]
    assert drain_tool_call_capture() == []


def test_async_run_propagates_tool_capture_to_trace():
    def search_tool(query: str) -> str:
        return "ok"

    wrapped = _guard_wrap(search_tool, None)

    class FakeAgent:
        def run(self, _question: str) -> str:
            wrapped(query="threaded")
            return "done"

    token = start_tool_call_capture()

    async def scenario():
        result = await async_run("question", FakeAgent())
        return result, drain_tool_call_capture(token)

    result, calls = asyncio.run(scenario())
    assert result.answer == "done"
    assert [call["name"] for call in calls] == ["search_tool"]
    assert [call.get("name") for call in result.trace.tool_calls] == ["search_tool"]
