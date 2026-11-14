"""B11 · seed ↔ prd.md 第 2 节 逐字比对（纯 Python，无需 DB）。

事实基线源：frontend/docs/prd.md §2（¥20,000 / 14 天 / 不做爬虫比价 /
roles 4 位 / 4 条发言 / P1–P5 / 8 条 EXEC_STEPS / 9 类枚举）。
seed 各 _*_rows() 必须与之一致；本测试逐条断言，漂移即失败。
"""
from db import seed


def test_facts_mission():
    (m,) = seed._mission_rows()
    assert m.budget == "¥20,000"
    assert m.deadline == "14 天"
    assert m.forbid == "不做爬虫比价"
    assert m.roles_json == ["pm", "eng", "review", "legal"]


def test_facts_template():
    (t,) = seed._topic_template_rows()
    assert t.budget == "¥20,000"
    assert t.deadline == "14 天"
    assert t.forbid == "不做爬虫比价"
    assert t.roles_json == ["pm", "eng", "review", "legal"]
    assert t.is_enabled == 1


def test_registry_nine_kinds():
    rows = seed._registry_rows()
    kinds = {r.kind for r in rows}
    assert kinds == {
        "role", "agent", "type", "level", "status",
        "stance", "event_level", "stage", "gate",
    }


def test_discussion_four_items():
    rows = seed._discussion_rows()
    assert len(rows) == 4


def test_plan_p1_to_p5():
    rows = seed._plan_rows()
    assert [r.code for r in rows] == ["P1", "P2", "P3", "P4", "P5"]
    by_code = {r.code: r for r in rows}
    assert by_code["P3"].deps_json == ["P1"]
    assert by_code["P5"].level == "external"
    assert by_code["P5"].fail_strategy == "转人工"


def test_exec_eight_steps_fr13_exception():
    rows = seed._exec_rows()
    assert len(rows) == 8
    steps = {r.step_no: r for r in rows}
    assert steps[6].gate == "Gate 2"
    # 9.3.4 / 9.3.5：STEP 7 白名单例外，两条日志都入库；未授权时跳过发布。
    assert steps[7].alt_log_text == "P4 事件字典就绪；P5 未获授权，跳过发布"
