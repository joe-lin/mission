"""Outbox 通道插件契约。

内核只依赖本文件的 Protocol 与数据结构，不认识任何具体通道；
具体投递实现放在 app/channels/ 下的适配器里，可替换、可新增。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ChannelMessage:
    """通道无关的通知载荷：内核产出，适配器只负责呈现与投递。"""
    text: str
    event_id: str = ""
    run_id: str = ""
    status: str = ""
    event_id: str = ""
    session_id: str = ""
    title: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class DeliveryResult:
    """单次投递结果：由 handler 汇总写入审计投影。"""
    channel: str
    delivered: bool
    detail: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel, "delivered": self.delivered,
            "detail": self.detail, "error": self.error,
        }


class ChannelAdapter(Protocol):
    """通道插件接口：实现 name + send 即可注册进注册表。"""
    name: str

    async def send(
        self,
        message: ChannelMessage,
        *,
        options: dict[str, Any],
        session: AsyncSession | None = None,
        actor_ref: str = "",
        request_id: str = "",
    ) -> DeliveryResult: ...
