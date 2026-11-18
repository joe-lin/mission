"""#6 · 交付记录契约（只读；requirement_id = mission.id 别名，零迁移）。

成本口径：只展示实际采集到的 token 计数；金额需按供应商当期单价换算，
本系统不内置价目表，故 collected=False 时前端必须明示「成本未采集」。
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class TokenUsageOut(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    calls: int = 0
    collected: bool = False


class DeliveryRecordOut(BaseModel):
    requirement_id: int          # = mission.id，对外稳定主键别名
    mission_id: int
    topic: str
    flow_id: str = ""
    flow_status: str = ""
    verdict_status: str = ""
    verdict_summary: str = ""
    steps_done: int = 0
    dispatch: list[dict] = []    # Step 4 子任务摘要（code/status）
    token_usage: TokenUsageOut = TokenUsageOut()
    cost_note: str = "token 用量按供应商当期单价换算；本系统不内置价目表"
    created_at: str = ""
