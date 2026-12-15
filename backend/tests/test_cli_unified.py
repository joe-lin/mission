"""CLI adapter 统一派发链路测试。"""
from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
async def test_cli_runs_through_mission_agent_task_team(monkeypatch):
    from agent.runtime import chat_agent
    from agent.production_factory import factory as agent_factory
    from app.services import agent_adapter_service

    await_calls: dict = {}

    def fake_invoke(name, prompt, *, mode=None, session_id="", config=None):
        await_calls["adapter"] = name
        await_calls["prompt"] = prompt
        return "CLI 原始回答", {"tokens": 7}, {"ok": True}

    monkeypatch.setattr(agent_adapter_service, "invoke_sync", fake_invoke)

    def fake_build_mission_agent(instructions, **kwargs):
        from agent.production_factory import _guard_wrap

        await_calls["instructions"] = instructions
        tools = [_guard_wrap(fn, None) for fn in (kwargs.get("tools") or [])]
        return SimpleNamespace(tools=tools)

    def fake_build_chat_task(agent, question):
        await_calls["question"] = question
        return SimpleNamespace(name="mission_chat", agent=agent)

    async def fake_run_chat_team_async(question, agent, task):
        await_calls["team_agent"] = agent
        await_calls["team_task"] = task
        agent.tools[0](request="用户请求")
        return SimpleNamespace(answer="主 Agent 改写结果")

    monkeypatch.setattr(agent_factory, "build_mission_agent", fake_build_mission_agent)
    monkeypatch.setattr(agent_factory, "build_chat_task", fake_build_chat_task)
    monkeypatch.setattr(agent_factory, "run_chat_team_async", fake_run_chat_team_async)

    text, brief, usage = await chat_agent.run(
        "帮我写 resume.html", "live", allow_brief=False,
        adapter_id="fake-cli", adapter_config={}, session_id="s1",
        approval_context={"actor_ref": "tester", "chat_session_id": "s1"},
    )

    assert text == "CLI 原始回答"
    assert brief is None
    assert usage["tokens"] == 7
    assert usage["tool_calls"][0]["name"] == "cli_dispatch"
    assert await_calls["adapter"] == "fake-cli"
    assert "CLI 派发要求" in await_calls["instructions"]
    assert await_calls["team_task"].name == "mission_chat"
    # CLI 必须收到完整 prompt（含人设/技能正文），而非模型生成的精简 request。
    assert await_calls["prompt"] == "帮我写 resume.html"
    assert await_calls["prompt"] != "用户请求"


@pytest.mark.asyncio
async def test_sdk_chat_passes_real_prompt_to_task(monkeypatch):
    """回归：纯聊天必须把真实 prompt 交给 Task/AgentTeam，不能只给通用模板句。"""
    from agent.runtime import chat_agent
    from agent.production_factory import factory as agent_factory

    captured: dict = {}

    def fake_build_mission_agent(instructions, **kwargs):
        return SimpleNamespace(tools=[])

    def fake_build_chat_task(agent, question):
        captured["question"] = question
        return SimpleNamespace(name="mission_chat", agent=agent)

    async def fake_run_chat_team_async(question, agent, task):
        captured["team_question"] = question
        return SimpleNamespace(
            answer="你好，我是 Mission。",
            trace=SimpleNamespace(token_usage={}, tool_calls=[]),
        )

    monkeypatch.setattr(agent_factory, "build_mission_agent", fake_build_mission_agent)
    monkeypatch.setattr(agent_factory, "build_chat_task", fake_build_chat_task)
    monkeypatch.setattr(agent_factory, "run_chat_team_async", fake_run_chat_team_async)

    prompt = "【用户消息】你好呀，你叫什么？"
    text, _brief, _usage = await chat_agent.run(
        prompt, "live", allow_brief=False, use_tools=True, declared_tools=[]
    )

    assert text == "你好，我是 Mission。"
    assert captured["question"] == prompt
    assert captured["team_question"] == prompt
