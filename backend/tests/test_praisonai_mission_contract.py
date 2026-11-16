"""praisonaiagents 1.7.14 结构化输出 API 契约（静态 AST 回归）。

背景：旧写法 `Agent(..., output_pydantic=X)` 与 `result.pydantic` 在
praisonaiagents 1.7.14 下抛
`Agent.__init__() got unexpected keyword argument(s): output_pydantic`。
新版把结构化输出改为 **调用时参数** `astart(..., output_pydantic=X)`，
且直接返回已校验的 Pydantic 实例。

用 AST 静态检查而非 import：该脚本在模块级构造 7 个 Agent（需真实库/
LLM 配置），静态契约测试不依赖 praisonaiagents 安装、不联网、不签票据。

Joe 本机：cd backend && python -m pytest tests/test_praisonai_mission_contract.py -q
"""
import ast
import pathlib

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "agent" / "praisonai_mission.py"


@pytest.fixture(scope="module")
def tree():
    return ast.parse(SRC.read_text(encoding="utf-8"), filename=str(SRC))


def _calls(tree, func_name):
    """收集所有调用 func_name(...) 的 Call 节点。

    只遍历 ast.Call：ast.walk 本身会下钻到 Await.value / create_task(...) 内部，
    若再单独解包 Await 会把同一个调用计两次。
    """
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == func_name:
            out.append(node)
        elif isinstance(node.func, ast.Name) and node.func.id == func_name:
            out.append(node)
    return out


def test_agent_construction_has_no_output_pydantic(tree):
    """构造 Agent 时不得再传 output_pydantic（1.7.14 已移除该 kwarg）。"""
    agent_calls = _calls(tree, "Agent")
    assert agent_calls, "未找到 Agent(...) 调用，脚本结构可能已变"
    bad = [c.lineno for c in agent_calls
           if any(k.arg == "output_pydantic" for k in c.keywords)]
    assert bad == [], f"Agent(...) 仍传 output_pydantic，行号 {bad}"


def test_astart_calls_carry_output_pydantic_and_stream_false(tree):
    """7 个 astart 都必须显式 stream=False，避免 TTY 下返回 Generator；
    其中 5 个结构化步骤必须传 output_pydantic。"""
    calls = _calls(tree, "astart")
    assert len(calls) == 7, f"astart 调用数应为 7，实际 {len(calls)}"
    structured_lines = []
    for c in calls:
        kws = {k.arg: k.value for k in c.keywords}
        assert "stream" in kws, f"astart(L{c.lineno}) 缺 stream=False"
        assert isinstance(kws["stream"], ast.Constant) and kws["stream"].value is False, \
            f"astart(L{c.lineno}) stream 必须为 False"
        if "output_pydantic" in kws:
            structured_lines.append(c.lineno)
    assert len(structured_lines) == 5, \
        f"应有 5 处结构化输出调用，实际 {len(structured_lines)}: {structured_lines}"


def test_no_result_pydantic_attribute_access(tree):
    """1.7.14 的 astart 直接返回实例，.pydantic 已不存在。"""
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "pydantic":
            bad.append(node.lineno)
    assert bad == [], f"仍存在 .pydantic 属性访问，行号 {bad}"


def test_as_model_helper_present(tree):
    """必须保留 as_model 兜底（库在非法 JSON 时原样返回字符串）。"""
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert "as_model" in names
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "as_model":
                return
    pytest.fail("定义了 as_model 但没有任何调用点")
