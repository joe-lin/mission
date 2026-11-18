"""B09 · Gate 2 授权决策出入参。"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class GateDecisionIn(BaseModel):
    # ② A（Joe 2026-11-15 签字）：actor_ref 由服务端签发，请求体不再接受自报。
    decision: str  # approved / rejected / cancelled / reopened / revoked
    reason: Optional[str] = None


class GateApprovalOut(BaseModel):
    id: int
    mission_id: int
    plan_item_code: str
    level: str
    impact_scope: str
    dod_snapshot: str
    dep_state: str
    decision: str
    decided_at: str
    actor_ref: Optional[str] = None
    reason: Optional[str] = None
    revoked_at: Optional[str] = None


class GateDecisionOut(BaseModel):
    mission: dict
    decision: str
    gate_approval: dict
    audit: Optional[dict] = None


class GatePendingItem(BaseModel):
    """跨议题收件箱的一行待处理 Gate（只读，事实源 mission.gate_open）。"""
    mission_id: int
    topic: str
    gate_label: str
    opened_at: str          # mission.updated_at（开门时同步刷新）的代理值
    budget: str
    deadline: str
    stage: int
    exec_step: int


class GatePendingOut(BaseModel):
    items: list[GatePendingItem]
    total: int
