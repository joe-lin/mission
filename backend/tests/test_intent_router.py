"""统一意图路由：规则层、LLM JSON 解析、reconcile 否决与策略分档。"""
import json

import pytest

import settings
from agent.runtime import intent_router
from agent.runtime.intent_router import (
    _parse_strict_json, _reconcile, classify,
)
from app.schemas.intent import IntentEnvelope, Slot, SubIntent


@pytest.mark.asyncio
async def test_rule_classify_covers_task_routes():
    delivery = await classify("把分支合并到 main 并上线", use_llm=False)
    assert delivery.intent_name == "code_delivery"
    assert delivery.target_workflow == "code-delivery"
    assert delivery.confirmation_required is True
    assert delivery.confidence >= 0.9

    stock = await classify("分析洋河股份 600519 现在能买吗", use_llm=False)
    assert stock.intent_name == "stock_analysis"
    assert stock.target_workflow == "stock-investment"
    assert stock.slots["symbol"].value == "600519"
    assert stock.missing_slots == []
    assert "stock_data_search" in stock.allowed_tools

    wechat = await classify("写一篇公众号文章", use_llm=False)
    assert wechat.target_workflow == "wechat-article"
    assert wechat.confirmation_required is True

    picture = await classify("做一个关于小熊的绘本", use_llm=False)
    assert picture.target_workflow == "picture-book"
    assert picture.slots["theme"].value == "小熊"

    artifact = await classify("根据附件把内容写入 resume.html", use_llm=False)
    assert artifact.target_workflow == "default"
    assert artifact.slots["target_file"].value == "resume.html"


@pytest.mark.asyncio
async def test_chat_never_dispatches():
    envelope = await classify("什么是微服务架构？", use_llm=False)
    assert envelope.intent_name == "chat"
    assert envelope.target_workflow == ""
    assert envelope.need_clarification is False


@pytest.mark.asyncio
async def test_slash_skill_and_inline_skill_go_to_allowed_tools():
    envelope = await classify("帮我写一个页面", skill="frontend-design", use_llm=False)
    assert "frontend-design" in envelope.allowed_tools


def test_parse_strict_json_strips_fence_and_rejects_junk():
    assert _parse_strict_json('```json\n{"intent_name": "chat"}\n```') == {"intent_name": "chat"}
    assert _parse_strict_json("前文 {\"a\": 1} 后文") == {"a": 1}
    assert _parse_strict_json("not-json") is None
    assert _parse_strict_json("[]") is None


@pytest.mark.asyncio
async def test_llm_layer_parses_structured_output(monkeypatch):
    payload = {
        "intent_name": "picture_book", "domain": "content", "action": "generate",
        "target_workflow": "picture-book", "confidence": 0.88,
        "slots": {"theme": "秋天"}, "sub_intents": [
            {"name": "artifact_task", "priority": 2, "depends_on": ["picture_book"]},
        ],
    }
    monkeypatch.setattr(intent_router.llm_service, "invoke", lambda *a, **k: json.dumps(payload))
    envelope = await classify("画一本绘本", mode="live", use_llm=True)
    assert envelope.intent_name == "picture_book"
    assert envelope.slots["theme"].value == "秋天"
    assert envelope.sub_intents[0].depends_on == ["picture_book"]


@pytest.mark.asyncio
async def test_dry_run_never_calls_llm(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("dry_run 不得调用 LLM")
    monkeypatch.setattr(intent_router.llm_service, "invoke", fail)
    envelope = await classify("写一个页面", mode="dry_run", use_llm=True)
    assert envelope.target_workflow == "default"


def test_reconcile_high_risk_veto_and_workflow_override():
    rule = IntentEnvelope(
        intent_name="code_delivery", target_workflow="code-delivery",
        confidence=0.95, risk_level="high", confirmation_required=True,
        slots={"symbol": Slot(name="symbol", value="600519", status="filled")},
        reason="代码交付关键词",
    )
    llm = IntentEnvelope(
        intent_name="chat", target_workflow="", confidence=0.98,
        risk_level="low", reason="LLM 认为闲聊",
    )
    out = _reconcile(rule, llm)
    assert out.target_workflow == "code-delivery"
    assert out.confirmation_required is True
    assert out.risk_level == "high"
    assert out.slots["symbol"].value == "600519"
    assert "代码交付关键词" in out.reason


@pytest.mark.asyncio
async def test_clarification_policy_is_opt_in(monkeypatch):
    monkeypatch.setattr(settings, "intent_clarification_enabled", True)
    envelope = await classify("分析洋河股份今天是否适合买入", use_llm=False)
    assert envelope.need_clarification is True
    assert "symbol" in envelope.clarification
    assert envelope.target_workflow == ""

    monkeypatch.setattr(settings, "intent_clarification_enabled", False)
    plain = await classify("分析洋河股份今天是否适合买入", use_llm=False)
    assert plain.need_clarification is False


def test_confidence_and_risk_are_bounded():
    envelope = IntentEnvelope(confidence=9.9, risk_level="nonsense")
    assert envelope.confidence == 1.0
    assert envelope.risk_level == "low"
    assert IntentEnvelope(confidence=-1).confidence == 0.0


def test_sub_intents_and_filled_slots():
    envelope = IntentEnvelope(
        sub_intents=[SubIntent(name="artifact_task", depends_on=["stock_analysis"])],
        slots={"symbol": Slot(name="symbol", value="600519", status="filled"),
               "theme": Slot(name="theme", status="missing")},
    )
    assert envelope.filled_slots() == {"symbol": "600519"}
    assert envelope.sub_intents[0].depends_on == ["stock_analysis"]
