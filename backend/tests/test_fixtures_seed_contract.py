"""F08 · 前端 fixtures.js ↔ 后端 db.seed 跨语言契约逐字比对。

设计：fixtures.js（前端唯一事实源）与 db.seed（后端种子）都必须与 prd.md §2 一致。
前端侧已有 frontend/tests/fixtures.spec.js（fixtures ↔ prd）、后端侧已有
backend/tests/test_seed_facts.py（seed ↔ prd）。本测试补齐最后一块：把两份事实源
**直接对齐**——用 node 把 ESM 的 fixtures.js 导出为 JSON，再与 db.seed 的
_PLAN / _EXEC / _DISCUSSION / _mission 元组逐字段断言。任一侧漂移即失败，从而
保证「前端状态机复刻」与「后端种子」描述的是同一份业务事实。

关键口径（与 B08/B09 服务端复刻一致）：
- EXEC_STEPS[i].tx 对应 ExecStep.log_text（base），绝不可比到 alt_log_text；
  STEP 7 在 gateDone=false / escalated 时才用 alt_log_text，前端 fixtures 始终是 base。
- PLAN_SEED 的 parallel(bool) ↔ PlanItem.is_parallel(int 0/1)；fail ↔ fail_strategy。

运行：Joe 本机 `cd backend && python -m pytest tests/test_fixtures_seed_contract.py -q`
（需 node 在 PATH；沙箱起不了 pytest runner，但 python + node subprocess 可真跑验证）
"""
import json
import os
import shutil
import subprocess

import pytest

from db import seed

_HERE = os.path.dirname(__file__)
_FIXTURES = os.path.abspath(
    os.path.join(_HERE, "..", "..", "frontend", "src", "domain", "fixtures.js")
)


def _node() -> str:
    n = shutil.which("node")
    if not n:
        pytest.skip("node not found in PATH; cannot load frontend fixtures.js")
    return n


def _fixtures_json() -> dict:
    """用 node 把 ESM fixtures.js 导出为 JSON（避免手写 JS 解析器）。"""
    node = _node()
    js = (
        "import('" + _FIXTURES + "').then(m => {"
        " const o = {"
        "  BUDGET_DEFAULT: m.BUDGET_DEFAULT,"
        "  DEADLINE_DEFAULT: m.DEADLINE_DEFAULT,"
        "  FORBID_DEFAULT: m.FORBID_DEFAULT,"
        "  ROLES_DEFAULT: m.ROLES_DEFAULT,"
        "  DISCUSSION: m.DISCUSSION,"
        "  PLAN_SEED: m.PLAN_SEED,"
        "  EXEC_STEPS: m.EXEC_STEPS"
        " };"
        " process.stdout.write(JSON.stringify(o));"
        "}).catch(e => { console.error(e); process.exit(1); })"
    )
    out = subprocess.check_output(
        [node, "--input-type=module"], input=js.encode("utf-8")
    )
    return json.loads(out)


def test_mission_facts_match():
    f = _fixtures_json()
    (m,) = seed._mission_rows()
    assert f["BUDGET_DEFAULT"] == m.budget
    assert f["DEADLINE_DEFAULT"] == m.deadline
    assert f["FORBID_DEFAULT"] == m.forbid
    assert f["ROLES_DEFAULT"] == m.roles_json


def test_discussion_four_items_match():
    f = _fixtures_json()
    rows = seed._discussion_rows()
    assert len(f["DISCUSSION"]) == 4
    assert len(rows) == 4
    by_so = {r.sort_order: r for r in rows}
    for i, d in enumerate(f["DISCUSSION"]):
        r = by_so[i + 1]
        assert d["tm"] == r.tm
        assert d["role"] == r.role_code
        assert d["stance"] == r.stance
        assert d["tx"] == r.text


def test_plan_p1_to_p5_match():
    f = _fixtures_json()
    rows = seed._plan_rows()
    assert [r.code for r in rows] == [p["id"] for p in f["PLAN_SEED"]]
    seed_by = {r.code: r for r in rows}
    for p in f["PLAN_SEED"]:
        r = seed_by[p["id"]]
        assert r.title == p["title"]
        assert r.type == p["type"]
        assert r.deps_json == p["deps"]
        assert r.level == p["level"]
        assert r.agent == p["agent"]
        assert bool(r.is_parallel) == p["parallel"]
        assert r.fail_strategy == p["fail"]


def test_exec_eight_steps_match_base_log():
    f = _fixtures_json()
    rows = seed._exec_rows()
    assert len(rows) == 8
    assert len(f["EXEC_STEPS"]) == 8
    seed_by = {r.step_no: r for r in rows}
    for st in f["EXEC_STEPS"]:
        r = seed_by[st["step"]]
        assert r.kind == st["kind"]
        # gate 字段对齐（仅 STEP 6 = 'Gate 2'）
        assert r.gate == (st["gate"] or None)
        # 关键：前端 fixtures 永远是 base log_text，绝不可比到 alt_log_text
        assert r.log_text == st["tx"], f"step {st['step']} base log_text 不一致"
        # 反向护栏：STEP 7 的 alt 是「未获授权，跳过发布」，不得外泄到 base
        if st["step"] == 7:
            assert r.alt_log_text == "P4 事件字典就绪；P5 未获授权，跳过发布"
            assert "发布完成" not in r.alt_log_text
