"""意图评估骨架：JSONL 数据集 + Wrong Action Rate 等专用指标。"""
import json
from pathlib import Path

import pytest

from agent.runtime.intent_router import classify
from eval.judge import score_intent_case, summarize_intents

DATASET = Path(__file__).resolve().parents[1] / "eval" / "intents.jsonl"


def test_dataset_shape():
    cases = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(cases) >= 16
    for case in cases:
        assert {"text", "intent", "slots", "need_clarification", "risk_level"}.issubset(case)
        assert case["intent"] in {
            "code_delivery", "stock_analysis", "wechat_publish", "picture_book",
            "artifact_task", "chat", "unknown",
        }
        assert isinstance(case["slots"], dict)


def test_score_intent_case_perfect_vs_wrong_action():
    case = {"text": "上线", "intent": "code_delivery", "slots": {},
            "need_clarification": False, "risk_level": "high"}
    perfect = score_intent_case(case, {
        "intent_name": "code_delivery", "target_workflow": "code-delivery",
        "slots": {}, "need_clarification": False,
    })
    assert perfect["intent_hit"] is True
    assert perfect["wrong_action"] is False
    assert perfect["slot_f1"] == 1.0

    wrong = score_intent_case(case, {
        "intent_name": "artifact_task", "target_workflow": "default",
        "slots": {}, "need_clarification": False,
    })
    assert wrong["intent_hit"] is False
    assert wrong["wrong_action"] is True


@pytest.mark.asyncio
async def test_dataset_can_be_scored_by_rule_layer():
    cases = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    results = []
    for case in cases:
        predicted = await classify(case["text"], mode="dry_run", use_llm=False)
        results.append(score_intent_case(case, predicted.model_dump(mode="json")))
    summary = summarize_intents(results)
    assert summary["case_count"] == len(cases)
    assert 0 <= summary["intent_accuracy"] <= 1
    assert 0 <= summary["wrong_action_rate"] <= 1
    assert 0 <= summary["slot_f1"] <= 1
    assert set(summary["by_intent_accuracy"])
    # 规则层覆盖明确关键词场景，不应大面积误派发。
    assert summary["wrong_action_rate"] < 0.35


def test_summarize_empty_dataset():
    summary = summarize_intents([])
    assert summary["case_count"] == 0
    assert summary["wrong_action_rate"] == 0.0
