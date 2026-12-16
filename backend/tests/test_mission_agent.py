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
