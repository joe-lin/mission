"""通道注册表：数据驱动启用 + 代码注册扩展。

- 内置适配器：local_event（默认）/ webhook / dingtalk（群机器人，含加签与降级）；
- 配置驱动：settings.notification_channels 决定启用哪些通道及其参数；
- 扩展：register_channel(adapter) 可在启动期注入自定义适配器。
- 内核 event_worker 只依赖本模块与 base 契约，不 import 具体适配器实现。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import settings
from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult

logger = logging.getLogger("mission.channels.registry")

_registry: dict[str, ChannelAdapter] = {}


def register_channel(adapter: ChannelAdapter) -> None:
    """注册/替换一个通道适配器（同名覆盖，便于测试注入与运行时替换）。"""
    if not getattr(adapter, "name", ""):
        raise ValueError("channel adapter requires a name")
    _registry[adapter.name] = adapter


def get(name: str) -> ChannelAdapter | None:
    return _registry.get(name)


def names() -> list[str]:
    return sorted(_registry)


def _load_builtins() -> None:
    # 延迟 import：webhook / dingtalk 适配器含网络能力，仅在注册表初始化时加载。
    from app.channels.local_event import channel as local_event
    from app.channels.webhook import channel as webhook
    from app.channels.dingtalk import channel as dingtalk
    register_channel(local_event)
    register_channel(webhook)
    register_channel(dingtalk)


def configured() -> list[tuple[str, dict[str, Any]]]:
    """返回启用中的 (通道名, 参数)；配置为空时回落到默认站内事件通道。"""
    raw = getattr(settings, "notification_channels", None)
    if isinstance(raw, dict) and raw:
        out: list[tuple[str, dict[str, Any]]] = []
        for name, opts in raw.items():
            if not isinstance(opts, dict) or not opts.get("enabled", True):
                continue
            # enabled 是开关而非适配器参数，下发时不重复传递
            passthrough = {k: v for k, v in opts.items() if k != "enabled"}
            out.append((str(name), passthrough))
        if out:
            return out
    return [("local_event", {})]


async def deliver(
    message: ChannelMessage,
    *,
    channel: str = "",
    session: AsyncSession | None = None,
    actor_ref: str = "",
    request_id: str = "",
) -> list[DeliveryResult]:
    """按配置分发通知；channel 指定时只投递该通道（仍需在注册表内）。"""
    if not _registry:
        _load_builtins()
    targets = configured()
    if channel:
        targets = [(n, o) for n, o in targets if n == channel]
    results: list[DeliveryResult] = []
    for name, opts in targets:
        adapter = _registry.get(name)
        if adapter is None:
            results.append(DeliveryResult(name, False, error="unknown_channel"))
            continue
        try:
            results.append(await adapter.send(
                message, options=opts, session=session,
                actor_ref=actor_ref, request_id=request_id,
            ))
        except Exception as exc:  # noqa: BLE001 - 单通道失败不影响其他通道
            logger.warning("channel %s failed: %s", name, exc)
            results.append(DeliveryResult(name, False, error=f"{type(exc).__name__}: {exc}"))
    return results
