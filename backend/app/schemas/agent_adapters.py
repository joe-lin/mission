"""Agent 后端适配器的管理契约（零新增表：配置存 audit_log append-only 快照）。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentAdapterIn(BaseModel):
    name: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    kind: str = Field(default="command", max_length=32)
    enabled: bool = True
    program: str = Field(default="", max_length=200)
    command: str = Field(default="", max_length=1000)
    resume: str = Field(default="", max_length=1000)
    timeout_s: int = Field(default=600, ge=1, le=3600)
    cwd: str = Field(default="", max_length=500)
    access: Literal["read", "edit", "full"] = "read"
    link: str = Field(default="", max_length=500)
    actor_ref: str = ""
    request_id: str = ""


class AgentAdapterOut(BaseModel):
    name: str
    kind: str = "command"
    enabled: bool = True
    program: str = ""
    command: str = ""
    resume: str = ""
    timeout_s: int = 600
    cwd: str = ""
    access: str = "read"
    link: str = ""
    builtin: bool = False
    configured: bool = False
    source: str = "builtin"     # builtin | settings | override
    check: str = ""             # 空串表示可用；否则为可直接展示的问题描述


class AgentAdapterListOut(BaseModel):
    adapters: list[AgentAdapterOut] = Field(default_factory=list)
    bindings: dict[str, str] = Field(default_factory=dict)


class BindingIn(BaseModel):
    adapter_id: str = Field(default="", max_length=40)
    actor_ref: str = ""
    request_id: str = ""


class PreviewIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    prompt: str = Field(min_length=1, max_length=8000)
    mode: Literal["live", "dry_run"] = "dry_run"
    session_id: str = Field(default="", max_length=120)


class PreviewOut(BaseModel):
    name: str
    mode: str
    command: str = ""
    reply: str = ""
    receipt: dict = Field(default_factory=dict)
    usage: dict = Field(default_factory=dict)
