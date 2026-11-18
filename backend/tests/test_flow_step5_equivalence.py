"""#5 阶段 2 · Step 5 输入来源等价性锁。

独立评审曾质疑 handler 拆分后新增的 state["ans4"] 写入改变了 Step 5 prompt。
真实原实现：Step 4 新跑分支 ans4 = _dispatch_tasks 的**汇总文本**（局部变量），
resume 分支 ans4 = _restore_step_state 里的**原始报告**。handler 拆分后局部
变量无法跨函数传递，必须经 state 传递；删掉该键会让完整 run 的 Step 5 错误
fallback 到原始报告。本测试用 monkeypatch 让两种文本带唯一标记，锁定口径。
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from agent.runtime import mission_flow
from models import Base
from models.mission import Mission

_TS = "2026-11-18 00:00:00"
_SUMMARY_MARK = "SUMMARY_TEXT_UNIQUE"
_RAW_MARK = "RAW_REPORT_UNIQUE"


def _mk_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return create_async_engine(f"sqlite+aiosqlite:///{path}"), path


@pytest.mark.asyncio
async def test_step5_prompt_uses_dispatch_summary_text_not_raw_report(monkeypatch):
    """完整 run：Step 5「真实派发执行结果」必须是 _dispatch_tasks 汇总文本。"""
    engine, path = _mk_db()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        S = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with S() as s:
            s.add(Mission(
                id=1, topic="t", budget="B", deadline="D", forbid=None, roles_json="[]",
                stage=4, max_stage=5, clock=542, exec_step=0, seq=0, gate_open=0,
                gate_done=0, gate_manual=0, verified=0, auto=0, auto_running=0,
                auto_paused_by_gate=0, auto_steps=0, created_at=_TS, updated_at=_TS,
            ))
            await s.commit()

        async def fake_dispatch(*args, **kwargs):
            detail = {
                "execution_result": _RAW_MARK,
                "tasks": [],
                "summary": {"total": 0, "done": 0, "failed": 0, "blocked": 0},
                "dispatch": "real_topological", "source": "runner.run",
            }
            return detail, _SUMMARY_MARK, ["fake-summary-run"]

        captured: dict[str, str] = {}
        real_call = mission_flow._call

        async def spy_call(session, mission_id, *, agent_name, prompt, auth, mode,
                           flow_id, request_id):
            if "真实派发执行结果：" in prompt:
                captured["step5"] = prompt
            return json.dumps({"status": "PENDING", "summary": "x", "issues": []}), "run-x"

        monkeypatch.setattr(mission_flow, "_dispatch_tasks", fake_dispatch)
        monkeypatch.setattr(mission_flow, "_call", spy_call)

        async with S() as s:
            out = await mission_flow.run(s, 1, approval_ref="t", mode="dry_run")
        assert out["status"] == "completed", out["reason"]
        p = captured["step5"]
        assert _SUMMARY_MARK in p, "Step 5 应拿到 _dispatch_tasks 汇总文本"
        assert _RAW_MARK not in p, "Step 5 不应拿到 execution_result 原始报告"
    finally:
        await engine.dispose()
        os.unlink(path)
