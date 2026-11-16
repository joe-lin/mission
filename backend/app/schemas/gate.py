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
