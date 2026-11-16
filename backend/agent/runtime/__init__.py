"""B10 · Agent 执行运行层：由 agent/agent_factory.py 衍生。

只 re-export 纯标准库契约，runner / guard 需显式导入（它们会触碰 models 与
延迟加载的 rag 依赖），避免 import 本包就产生副作用。
"""
from .contracts import (
    ALL_SCOPES,
    AgentRunError,
    Authorization,
    RunMode,
    RunOutcome,
    RunSpec,
    RunStatus,
    SideEffect,
    new_run_id,
)

__all__ = [
    "ALL_SCOPES",
    "AgentRunError",
    "Authorization",
    "RunMode",
    "RunOutcome",
    "RunSpec",
    "RunStatus",
    "SideEffect",
    "new_run_id",
]
