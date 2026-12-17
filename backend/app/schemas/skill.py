"""用户自定义 Skill 的 API schema。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class CustomSkillIn(BaseModel):
    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    description: str = Field(default="", max_length=300)
    body: str = Field(min_length=1, max_length=20000)
    enabled: bool = True
