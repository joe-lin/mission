"""槽位层：四来源优先级与必填槽位补全。"""
from agent.runtime.slot_extractor import extract, merge_llm_slots, missing_required
from app.schemas.intent import IntentDefinition, Slot


def test_extract_user_explicit_slots():
    intent = IntentDefinition(
        name="artifact_task", domain="general", action="generate",
        target_workflow="default", required_slots=["target_file"],
        optional_slots=["skill"],
    )
    slots = extract(
        "用 frontend-design 技能把内容写入 resume.html",
        skill="grill-me", intent=intent,
    )
    assert slots["target_file"].value == "resume.html"
    assert slots["target_file"].source == "user"
    # 消息内技能名优先，inline skill 不覆盖
    assert {s.value for s in [slots["skill"]]} == {"frontend-design"}
    assert missing_required(slots) == []


def test_extract_context_and_attachment_without_fabrication():
    intent = IntentDefinition(
        name="stock_analysis", required_slots=["symbol"],
        optional_slots=["source"], target_workflow="stock-investment",
    )
    slots = extract(
        "这支股票现在能买吗",
        window=[{"role": "assistant", "text": "之前分析过 600519"}],
        attachments={"file": {"name": "report.pdf", "text": "很长正文"}, "image": None},
        intent=intent,
        known_slots={"start_date": "2026-01-01"},
    )
    assert slots["symbol"].value == "600519"
    assert slots["symbol"].source == "context"
    assert slots["symbol"].status == "inferred"
    assert slots["source"].value == "report.pdf"
    assert slots["source"].source == "attachment"
    assert slots["start_date"].source == "context"
    assert slots["attachment_text"].value == "[已提供附件正文]"
    assert missing_required(slots) == []


def test_missing_required_is_marked():
    intent = IntentDefinition(name="picture_book", required_slots=["theme", "target_file"])
    slots = extract("画一本绘本", intent=intent)
    assert missing_required(slots) == ["target_file", "theme"]
    assert slots["theme"].required is True
    assert slots["theme"].status == "missing"


def test_merge_llm_slots_never_overrides_user_value():
    base = {
        "symbol": Slot(name="symbol", value="600519", status="filled", source="user"),
    }
    intent = IntentDefinition(name="stock_analysis", required_slots=["symbol", "end_date"])
    merged = merge_llm_slots(base, {"symbol": "000001", "end_date": "2026-12-15"}, intent)
    assert merged["symbol"].value == "600519"
    assert merged["end_date"].value == "2026-12-15"
    assert merged["end_date"].source == "inferred"
