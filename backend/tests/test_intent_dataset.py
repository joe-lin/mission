"""专门意图评测集（eval/intent_cases.jsonl）的结构与驱动器校验。

与 test_intent_eval.py（针对旧 intent_case-first 骨架 intents.jsonl）分离，
本文件校验新增的、按方案第 9 节覆盖全面的意图评测集。
"""
import json
from pathlib import Path

from eval.intent_runner import VALID_INTENTS, _load, validate_dataset

DATASET = Path(__file__).resolve().parents[1] / "eval" / "intent_cases.jsonl"


def test_dataset_shape_and_validity():
    cases = _load(DATASET)
    assert len(cases) >= 50
    assert validate_dataset(cases) == []
    for c in cases:
        assert {"case_id", "text", "intent", "slots", "need_clarification", "risk_level"}.issubset(c)
        assert c["intent"] in VALID_INTENTS
        assert c["risk_level"] in {"low", "medium", "high", "critical"}
        assert isinstance(c["slots"], dict)


def test_dataset_covers_all_expression_categories():
    """覆盖方案第 9 节要求的表达类型。"""
    cases = _load(DATASET)
    categories = {c.get("category") for c in cases}
    for cat in ("synonym", "colloquial", "typo", "code_switch", "missing_slot",
                "coreference", "negation", "interrogative", "multi_intent",
                "out_of_scope", "adversarial", "chat", "slot_explicit"):
        assert cat in categories, f"缺少表达类型 {cat}"


def test_dataset_all_intents_present():
    cases = _load(DATASET)
    intents = {c["intent"] for c in cases}
    assert intents == VALID_INTENTS, "评测集应覆盖全部 7 个合法意图"


def test_dataset_unique_ids():
    cases = _load(DATASET)
    ids = [c["case_id"] for c in cases]
    assert len(ids) == len(set(ids))
