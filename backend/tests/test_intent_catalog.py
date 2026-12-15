"""意图目录完整性：稳定 name、工作流映射、必填槽位与风险策略。"""
from agent.runtime.intent_catalog import (
    INTENT_WORKFLOW_IDS, all_intents, catalog_prompt, get_intent, intent_for_workflow,
)
from app.api.v1.workflow import _BUILTIN


def test_catalog_names_stable_and_unique():
    names = [d.name for d in all_intents()]
    assert len(names) == len(set(names))
    assert {"code_delivery", "stock_analysis", "wechat_publish", "picture_book",
            "artifact_task", "chat", "unknown"}.issubset(names)
    for name in names:
        assert get_intent(name) is not None
    assert get_intent("not-an-intent") is None


def test_workflow_mapping_matches_builtin_ids():
    # 目录引用的工作流必须真实存在；旧五步链 default-five-step 不参与新派发。
    assert INTENT_WORKFLOW_IDS.issubset(set(_BUILTIN))
    assert "default-five-step" not in INTENT_WORKFLOW_IDS
    assert intent_for_workflow("stock-investment").name == "stock_analysis"
    assert intent_for_workflow("") is None


def test_required_slots_and_risk_policy():
    assert get_intent("stock_analysis").required_slots == ["symbol"]
    assert get_intent("picture_book").required_slots == ["theme"]
    assert get_intent("artifact_task").required_slots == ["target_file"]
    assert get_intent("chat").target_workflow == ""
    for name in ("code_delivery", "stock_analysis", "wechat_publish"):
        definition = get_intent(name)
        assert definition.confirmation_required is True
        assert definition.risk_level in ("high", "critical")
    assert get_intent("artifact_task").confirmation_required is False


def test_catalog_prompt_is_stable_and_excludes_unknown():
    prompt = catalog_prompt()
    assert "code_delivery" in prompt and "stock_analysis" in prompt
    assert "- unknown:" not in prompt
    assert prompt == catalog_prompt()
