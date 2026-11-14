"""议题模板出入参（B06）。

roles_json 在 DB 层为 JSONText（读端返回 str），此处统一解析为 JSON 列表。
"""
from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import BaseModel, field_validator


class TopicTemplateOut(BaseModel):
    id: int
    version: int
    code: str
    title: str
    topic: str
    budget: str
    deadline: str
    forbid: Optional[str] = None
    roles: Any = []
    is_enabled: int
    updated_at: str

    @field_validator("roles", mode="before")
    @classmethod
    def _parse_roles(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (ValueError, TypeError):
                return []
        return v or []
