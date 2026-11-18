"""议题（mission）出入参（B07）。

roles_json / deps_json 在 DB 层为 JSONText（读端 str），此处统一在 validator 解析为 JSON。
写端（MissionCreate.roles）接收 list/dict，由 repository 序列化为 JSONText。
"""
from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import BaseModel, computed_field, field_validator


def _parse_json_field(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except (ValueError, TypeError):
            return []
    return v or []


class MissionCreate(BaseModel):
    topic: str
    budget: str
    deadline: str
    forbid: Optional[str] = None
    roles: Any = []
    stage: int = 1
    max_stage: int = 1
    clock: int = 542
    exec_step: int = 0


class MissionUpdate(BaseModel):
    topic: Optional[str] = None
    budget: Optional[str] = None
    deadline: Optional[str] = None
    forbid: Optional[str] = None
    roles: Optional[Any] = None
    stage: Optional[int] = None
    max_stage: Optional[int] = None
    clock: Optional[int] = None
    exec_step: Optional[int] = None
    gate_open: Optional[int] = None
    gate_done: Optional[int] = None
    gate_manual: Optional[int] = None
    verified: Optional[int] = None
    auto: Optional[int] = None
    auto_running: Optional[int] = None
    auto_paused_by_gate: Optional[int] = None
    auto_steps: Optional[int] = None
    version: int  # 乐观锁：客户端必须携带当前版本


class MissionOut(BaseModel):
    id: int
    version: int
    topic: str
    budget: str
    deadline: str
    forbid: Optional[str] = None
    roles: Any = []
    stage: int
    max_stage: int
    clock: int
    exec_step: int
    seq: int
    gate_open: int
    gate_done: int
    gate_manual: int
    verified: int
    auto: int
    auto_running: int
    auto_paused_by_gate: int
    auto_steps: int
    created_at: str
    updated_at: str

    @field_validator("roles", mode="before")
    @classmethod
    def _parse_roles(cls, v):
        return _parse_json_field(v)


class PlanItemOut(BaseModel):
    id: int
    mission_id: int
    code: str
    seq: int
    title: str
    type: str
    deps: Any = []
    dod: str
    level: str
    agent: str
    fail_strategy: str
    is_parallel: int
    is_on: int
    version: int

    @field_validator("deps", mode="before")
    @classmethod
    def _parse_deps(cls, v):
        return _parse_json_field(v)


class TaskRuntimeOut(BaseModel):
    id: int
    mission_id: int
    plan_item_id: int
    status: str
    progress: int
    note: Optional[str] = None
    out_count: int
    updated_at: str
    version: int


class EventLogOut(BaseModel):
    id: int
    mission_id: int
    seq: int
    tm: str
    kind: str
    tx: str
    created_at: str
    version: int


class MissionReconcileOut(BaseModel):
    mission: MissionOut
    plan_items: list[PlanItemOut]
    task_runtimes: list[TaskRuntimeOut]
    event_logs: list[EventLogOut]
    reconciled_at: str


class EventCreate(BaseModel):
    tm: str  # HH:MM，DB CHECK 强制
    kind: str  # info/ok/warn/gate
    tx: str


class MissionListItem(BaseModel):
    """历史提案列表行：mission 标量 + 最近一轮 Flow 摘要（不新增表）。"""
    id: int
    topic: str
    stage: int
    max_stage: int
    verified: int
    created_at: str
    updated_at: str
    flow_id: str = ""
    flow_status: str = ""
    verdict_status: str = ""
    verdict_summary: str = ""
    steps_done: int = 0
    # hard = 无任何审计/闸门记录，可物理删除；soft = 有历史，只能追加归档审计。
    delete_mode: str = "soft"

    # #6：稳定需求主键 = mission.id 别名（零迁移，11 表基线不动）。
    @computed_field
    @property
    def requirement_id(self) -> int:
        return self.id


class MissionListOut(BaseModel):
    items: list[MissionListItem]
    total: int
    limit: int
    offset: int


class FlowRoundOut(BaseModel):
    """某一轮 5 步编排的验收结论（从 append-only 审计复原）。"""
    flow_id: str
    mode: str = ""
    topic: str = ""
    status: str = ""
    reason: str = ""
    steps_done: int = 0
    started_at: str = ""
    completed_at: str = ""
    final_report: Optional[dict] = None
    verdict: Optional[dict] = None


class MissionFlowsOut(BaseModel):
    mission_id: int
    source: str = "audit"
    total: int = 0
    flows: list[FlowRoundOut] = []
