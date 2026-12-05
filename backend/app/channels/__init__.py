"""Outbox 通道插件包。

内核通过 registry.deliver() 分发通知；具体通道实现在独立模块里，
新增通道只需实现 base.ChannelAdapter 并注册，无需改 event_worker。
"""
from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult
from app.channels.registry import deliver, get, names, register_channel

__all__ = [
    "ChannelAdapter", "ChannelMessage", "DeliveryResult",
    "deliver", "get", "names", "register_channel",
]
