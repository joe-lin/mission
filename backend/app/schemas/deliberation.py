"""D4 · 动态议事 HTTP 出入参（只做传输层校验，业务规则在 agent/runtime/deliberation.py）。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DeliberationAuthorizeIn(BaseModel):
    # 前端 registry.js 的 ROLES 最多 6 位；未知角色由服务端白名单过滤。
    roles: list[str] = Field(default_factory=list, max_length=6)


class DeliberationRunIn(BaseModel):
    approval_ref: str = Field(min_length=1, max_length=128)
    roles: list[str] = Field(default_factory=list, max_length=6)
    # 默认 dry_run：不联网、不写业务表，③ B 明确此时回落离线基线。
    mode: Literal["dry_run", "live"] = "dry_run"
    # 博弈轮数 1..3，默认 1 与既有行为一致；多轮增加真实 LLM 调用，需显式传入。
    rounds: int = Field(default=1, ge=1, le=3)


class DeliberationRevokeIn(BaseModel):
    approval_ref: str = Field(min_length=1, max_length=128)
    reason: str = Field(default="", max_length=500)
