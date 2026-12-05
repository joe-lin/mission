"""Agent 适配器契约。

一个 Agent 后端 = 一个进程：给它 prompt，从它打印的内容里读最后一条回复。
内核只依赖这里的 Protocol 与数据结构；命令模板、进程执行、回执解析都在
具体适配器里完成。`command` / `read` 是必选，`check` / `link` 可选；
适配器需声明 `name` 以便配置驱动注册。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class AgentTurn:
    """一次启动：prompt 为本轮输入，session/resume 用于跨轮延续。"""
    prompt: str
    session: str = ""
    resume: str | None = None
    cwd: str = ""
    model: str = ""
    access: str = "read"


@dataclass
class AgentReading:
    """一次启动的读取结果：`text` 是去掉结构回执后的人话正文。"""
    text: str = ""
    session: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    limited_until: str = ""
    finished: bool = True
    started: bool = False
    receipt: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "text": self.text, "session": self.session, "usage": dict(self.usage),
            "error": self.error, "limited_until": self.limited_until,
            "finished": self.finished, "started": self.started,
            "receipt": dict(self.receipt) if self.receipt else None,
        }


class AgentAdapter(Protocol):
    """插件接口：实现 name + command + read 即可注册；check/link 可选。"""
    name: str

    def command(self, turn: AgentTurn) -> list[str]: ...

    def read(self, stdout: str, code: int | None, stderr: str) -> AgentReading: ...

    def check(self, program: str = "") -> str | None: ...

    def link(self, session: str) -> str: ...
