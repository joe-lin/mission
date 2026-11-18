"""#5 · 声明式 SOP 规格契约：默认 spec 与既有 5 步逐字等价（行为等价 golden）。

执行路径仍由 test_mission_flow.py 的 30+ 断言锁定；本文件锁 spec 元数据本身。
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from agent.runtime.flow_spec import (
    AuthScope, DEFAULT_FLOW_SPEC, FlowSpec, StepKind, FlowStepSpec, STEP_NAMES,
)
from agent.runtime.mission_flow import STEP_NAMES as ENGINE_STEP_NAMES
from roles import FLOW_STEPS


def test_default_spec_preserves_step_names_and_roles():
    """步骤名与角色 ref 必须与原注册表逐字一致，否则现有审计/金测漂移。"""
    assert STEP_NAMES == ENGINE_STEP_NAMES
    agents = [s for s in DEFAULT_FLOW_SPEC.steps if s.kind is StepKind.AGENT]
    assert [s.no for s in agents][:1] == [1]
    assert {s.ref for s in agents} == set(FLOW_STEPS)
    assert {s.no for s in agents} == {1, 2, 3, 4, 5}
    step4 = next(s for s in agents if s.no == 4)
    assert step4.auth_scope is AuthScope.EXECUTION
    assert all(
        s.auth_scope is AuthScope.DELIBERATION for s in agents if s.no != 4
    )


def test_builtin_kinds_cover_agent_script_and_human_gate():
    kinds = {s.kind for s in DEFAULT_FLOW_SPEC.steps}
    assert kinds == {StepKind.AGENT, StepKind.SCRIPT, StepKind.HUMAN_GATE}
    acceptance = next(s for s in DEFAULT_FLOW_SPEC.steps if s.ref == "acceptance_checks")
    gate = next(s for s in DEFAULT_FLOW_SPEC.steps if s.ref == "gate_open")
    assert acceptance.kind is StepKind.SCRIPT and acceptance.after_step
    assert gate.kind is StepKind.HUMAN_GATE and gate.after_step
    # 默认关闭：一期先把 kind 定义进 spec，不改变既有 5 步行为。
    assert not acceptance.enabled and not gate.enabled


def test_spec_rejects_unknown_dependency_and_agent_without_scope():
    with pytest.raises(ValidationError):
        FlowSpec(steps=[FlowStepSpec(
            id="x", no=1, name="x", kind=StepKind.AGENT,
            ref="x", depends_on=["missing"], auth_scope=AuthScope.DELIBERATION,
        )])
    with pytest.raises(ValidationError):
        FlowSpec(steps=[FlowStepSpec(
            id="x", no=1, name="x", kind=StepKind.AGENT,
            ref="x", depends_on=[], auth_scope=AuthScope.NONE,
        )])
