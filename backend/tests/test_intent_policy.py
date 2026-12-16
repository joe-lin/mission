"""策略层：动作级确认标记、unknown 兜底、多意图展开（阶段三/四）。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import settings
from agent.runtime import intent_router
from app.schemas.agent_catalog import AgentChatIn
from app.schemas.intent import IntentEnvelope, Slot, SubIntent
from app.services import agent_chat_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action IN ('task_state','intent_trace','group_chat_turn')"
        ))
        await s.commit()
        yield s


async def _fake_run(prompt, mode, **kwargs):
    return ("reply", None, {})


@pytest.mark.asyncio
async def test_high_risk_start_carries_confirmation(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(settings, "intent_clarification_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)
    out = await agent_chat_service.chat(
        db_session,
        AgentChatIn(message="把分支合并到 main 并上线", mode="dry_run", group_id="g-confirm"),
    )
    assert out.workflow_starts
    assert out.workflow_starts[0]["workflow_id"] == "code-delivery"
    assert out.workflow_starts[0]["confirmation_required"] is True
    assert out.intent["risk_level"] == "high"


@pytest.mark.asyncio
async def test_unknown_fallback_lists_options_without_dispatch(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)

    async def fake_classify(*args, **kwargs):
        return IntentEnvelope(intent_name="unknown", reason="测试兜底")

    monkeypatch.setattr(intent_router, "classify", fake_classify)
    out = await agent_chat_service.chat(
        db_session, AgentChatIn(message="随便聊点什么", mode="dry_run", group_id="g-unknown"),
    )
    assert out.workflow_starts == []
    assert "没能准确识别" in out.reply
    assert "股票分析" in out.reply


@pytest.mark.asyncio
async def test_multi_intent_expands_to_compatible_starts(db_session, monkeypatch):
    monkeypatch.setattr(settings, "intent_router_enabled", True)
    monkeypatch.setattr(settings, "intent_clarification_enabled", False)
    monkeypatch.setattr(agent_chat_service.chat_agent, "run", _fake_run)

    async def fake_classify(*args, **kwargs):
        return IntentEnvelope(
            intent_name="stock_analysis", domain="stock", action="analyze",
            target_workflow="stock-investment", confidence=0.9,
            slots={
                "symbol": Slot(name="symbol", value="600519", status="filled"),
                "target_file": Slot(name="target_file", value="report.md", status="filled"),
            },
            sub_intents=[SubIntent(name="artifact_task", priority=2,
                                   depends_on=["stock_analysis"])],
        )

    monkeypatch.setattr(intent_router, "classify", fake_classify)
    out = await agent_chat_service.chat(
        db_session, AgentChatIn(message="分析后写成报告", mode="dry_run", group_id="g-multi"),
    )
    assert [s["workflow_id"] for s in out.workflow_starts] == [
        "stock-investment", "default",
    ]
    assert out.workflow_starts[0]["symbol"] == "600519"
    assert out.workflow_starts[1]["parent_id"] == "stock_analysis"
    assert out.workflow_starts[1]["depends_on"] == ["stock_analysis"]
