"""B10 · D4 真实 Agent 执行 / LLM 服务的 HTTP 出入参。

领域契约在 agent/runtime/contracts.py（RunSpec / Authorization / RunOutcome），
本文件只负责传输层校验：把 HTTP 请求转成 RunSpec，响应交给统一包裹。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# D4 ① A：授权 scope（真实出域/执行仍须同时显式给 "llm"）。
# A3：补上 domain 已定义但 HTTP Literal 遗漏的 "execution"（D4 执行专用票据）。
Scope = Literal["llm", "publish", "notify", "write_db", "deliberation", "execution"]


class AuthorizationIn(BaseModel):
    actor_ref: str = Field(min_length=1, max_length=128)
    approval_ref: str = Field(min_length=1, max_length=128)
    scopes: list[Scope] = Field(default_factory=list)


class AgentRunIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    agent_name: str = Field(default="productor", max_length=64)
    mode: Literal["dry_run", "live"] = "dry_run"
    authorization: AuthorizationIn | None = None


class InvalidateIn(BaseModel):
    actor_ref: str = Field(default="", max_length=128)
    reason: str = Field(default="", max_length=500)
    # 显式开启才联动撤销 Gate 2 授权（新增 revoked 决策行，不改历史行）。
    # 默认 False：作废一次运行结果不等于撤销议题的发布授权。
    revoke_gate: bool = False
