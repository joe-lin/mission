"""Mission 主 Agent 的 PraisonAI 化配置测试。"""
import asyncio

import pytest


def test_mission_memory_config_uses_sqlite_per_user():
    from agent.production_factory import mission_memory_config

    cfg = mission_memory_config("alice")
    assert cfg.backend == "sqlite"
    assert cfg.user_id == "alice"
    assert cfg.config["long_db"].endswith("alice/long_term.db")
    assert cfg.config["short_db"].endswith("alice/short_term.db")


def test_build_mission_agent_configures_role_memory_context_skills_hooks():
    from agent.production_factory import build_mission_agent

    agent = build_mission_agent("补充说明", user_id="tester")
    assert agent.role == "Mission 主助手与任务调度器"
    assert "意图分类" in agent.instructions
    assert agent._memory_config.user_id == "tester"
    assert agent._context_param is not None
    assert agent._hooks is not None
    assert agent._skills


def test_mission_hooks_capture_process_logs():
    from agent.production_factory import (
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
    from agent import production_factory

    captured = {}

    class FakeTeam:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def start(self, content=None, **_kwargs):
            captured["content"] = content
            return {"output": "已派发工作流"}

    monkeypatch.setattr(production_factory, "AgentTeam", FakeTeam)
    agent, task = object(), object()
    result = await production_factory.run_chat_team_async("开始吧", agent, task)

    assert result.answer == "已派发工作流"
    assert captured["agents"] == [agent]
    assert captured["tasks"] == [task]
    assert captured["content"] == "开始吧"
