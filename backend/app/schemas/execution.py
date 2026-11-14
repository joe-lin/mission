"""B08 · 执行推进出入参。"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class AdvanceResult(BaseModel):
    mission: dict
    advanced: bool
    reason: Optional[str] = None
    step_no: Optional[int] = None
    events: list[dict] = []
    audit: Optional[dict] = None
