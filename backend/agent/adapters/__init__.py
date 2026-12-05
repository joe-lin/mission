"""Agent 后端适配器层。

内核只依赖 `base.AgentAdapter` 与 `registry`，不 import 任何具体 CLI 程序；
具体进程的命令拼装 / stdout 解析放在 `command.py`，扩展实现可注册进注册表。
"""
from .base import AgentAdapter, AgentReading, AgentTurn
from . import registry

__all__ = ["AgentAdapter", "AgentReading", "AgentTurn", "registry"]
