"""#5 · 流程即配置：声明式 SOP 规格（不新增表，默认 spec 与现有 5 步逐字等价）。

一期 kind：
- agent：走 runner.run（LLM + append-only 审计），默认 5 步全部是这种；
- script：确定性本地函数（如验收机检），无 LLM、无 run_id；
- human_gate：等待 mission.gate_open 的人工关口，复用 #7 收件箱事实源。

step_no 保留为兼容键（审计 / 前端 / 续跑都按整数 1..5），spec 只增加语义元数据。
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator

from roles import FLOW_STEPS

STEP_NAMES: dict[int, str] = {
    1: "提交议题 · 约束解析",
    2: "专家议事 · 调研/合规并行 + 技术评估",
    3: "计划确认 · 编译执行契约",
    4: "编排执行 · 主 Agent 派发追踪",
    5: "结果交付 · 汇总验收",
}


class StepKind(str, Enum):
    AGENT = "agent"
    SCRIPT = "script"
    HUMAN_GATE = "human_gate"


class AuthScope(str, Enum):
    DELIBERATION = "deliberation"
    EXECUTION = "execution"
    NONE = "none"


class FlowStepSpec(BaseModel):
    id: str
    no: int = Field(ge=1, le=99)
    name: str
    kind: StepKind
    ref: str | int  # FLOW_STEPS 的 key 既有 int（1/3/4/5）也有字符串（2_research…）
    depends_on: list[str] = Field(default_factory=list)
    auth_scope: AuthScope = AuthScope.NONE
    enabled: bool = True
    after_step: bool = False  # script/human_gate 挂在某步之后，不占独立 step_no


class FlowSpec(BaseModel):
    version: int = 1
    steps: list[FlowStepSpec]

    @model_validator(mode="after")
    def _validate(self):
        ids = [s.id for s in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("step id 必须唯一")
        after_refs = [s.ref for s in self.steps if s.after_step]
        if len(after_refs) != len(set(after_refs)):
            raise ValueError("after_step ref 必须唯一（避免重复写 checks/verdict 审计）")
        known = set(ids)
        for s in self.steps:
            for dep in s.depends_on:
                if dep not in known:
                    raise ValueError(f"{s.id} 依赖未知 step: {dep}")
            if s.kind is StepKind.AGENT and s.auth_scope is AuthScope.NONE:
                raise ValueError(f"agent step {s.id} 必须声明 auth_scope")
        return self

    def enabled_steps(self) -> list[FlowStepSpec]:
        return [s for s in self.steps if s.enabled]

    def agent_steps(self) -> list[FlowStepSpec]:
        return [s for s in self.enabled_steps() if s.kind is StepKind.AGENT]

    def step_nos(self) -> list[int]:
        """审计 / 前端兼容口径：仅 agent 步占 1..5（同一步多角色调用去重）。"""
        return sorted({s.no for s in self.agent_steps()})


def _agent_step(no: int, ref: str, *, auth: AuthScope, deps: list[str]) -> FlowStepSpec:
    rid = FLOW_STEPS[ref]
    return FlowStepSpec(
        id=f"S{no}" if isinstance(ref, int) else f"S{ref.replace('_', '-')}",
        no=no,
        name=STEP_NAMES[no],
        kind=StepKind.AGENT,
        ref=ref,
        depends_on=deps,
        auth_scope=auth,
    )


DEFAULT_FLOW_SPEC = FlowSpec(steps=[
    _agent_step(1, 1, auth=AuthScope.DELIBERATION, deps=[]),
    _agent_step(2, "2_research", auth=AuthScope.DELIBERATION, deps=["S1"]),
    # 同一步内的另外两个角色调用（合规、技术）不是独立 step，靠 ref 派生。
    FlowStepSpec(
        id="S2-compliance", no=2, name="专家议事·合规", kind=StepKind.AGENT,
        ref="2_compliance", depends_on=["S1"], auth_scope=AuthScope.DELIBERATION,
    ),
    FlowStepSpec(
        id="S2-tech", no=2, name="专家议事·技术", kind=StepKind.AGENT,
        ref="2_tech", depends_on=["S1"], auth_scope=AuthScope.DELIBERATION,
    ),
    _agent_step(3, 3, auth=AuthScope.DELIBERATION,
                deps=["S2-research", "S2-compliance", "S2-tech"]),
    _agent_step(4, 4, auth=AuthScope.EXECUTION, deps=["S3"]),
    _agent_step(5, 5, auth=AuthScope.DELIBERATION, deps=["S4"]),
    # 一期可选 kind：默认关闭，显式启用才改变行为（golden 默认 5 步零漂移）。
    FlowStepSpec(
        id="acceptance", no=5, name="确定性验收机检", kind=StepKind.SCRIPT,
        ref="acceptance_checks", depends_on=["S5"], auth_scope=AuthScope.NONE,
        after_step=True, enabled=False,
    ),
    FlowStepSpec(
        id="publish-gate", no=4, name="人工授权关口", kind=StepKind.HUMAN_GATE,
        ref="gate_open", depends_on=["S4"], auth_scope=AuthScope.NONE,
        after_step=True, enabled=False,
    ),
])
