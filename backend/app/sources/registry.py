"""事件源注册表：配置驱动 + 代码注册扩展。

- 内置源：webhook（通用外部 JSON → 归一化事件）；
- 配置：settings.event_sources（JSON：源名 → {enabled, secret}）；
- 扩展：register_source(source) 注入自定义 EventSource 实现。
"""
from __future__ import annotations

import logging
from typing import Any

import settings
from app.sources.base import EventSource, NormalizedEvent

logger = logging.getLogger("mission.sources.registry")

_registry: dict[str, EventSource] = {}


def register_source(source: EventSource) -> None:
    if not getattr(source, "name", ""):
        raise ValueError("event source requires a name")
    _registry[source.name] = source


def get(name: str) -> EventSource | None:
    return _registry.get(name)


def names() -> list[str]:
    return sorted(_registry)


def _load_builtins() -> None:
    from app.sources.builtin_webhook import source as webhook
    from app.sources.builtin_github import source as github
    register_source(webhook)
    register_source(github)


def configured() -> dict[str, dict[str, Any]]:
    raw = getattr(settings, "event_sources", None)
    if isinstance(raw, dict):
        return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict) and v.get("enabled", True)}
    return {"webhook": {"enabled": True}}


def normalize(
    source_name: str, *, headers: dict[str, str], body: dict[str, Any],
) -> list[NormalizedEvent]:
    """按配置取 secret 并调用源插件归一化；未知源抛 ValueError。"""
    if not _registry:
        _load_builtins()
    if source_name not in configured():
        raise ValueError(f"source_not_enabled: {source_name}")
    source = _registry.get(source_name)
    if source is None:
        raise ValueError(f"unknown_source: {source_name}")
    src_cfg = configured().get(source_name, {})
    secret = str(src_cfg.get("secret") or "")
    # 向后兼容：老插件的 normalize() 不接受 config，用 inspect 探测后再决定是否传。
    import inspect
    try:
        params = inspect.signature(source.normalize).parameters
        accepts_config = "config" in params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
    except (ValueError, TypeError):
        accepts_config = False
    if accepts_config:
        return source.normalize(headers=headers, body=body, secret=secret, config=src_cfg)
    return source.normalize(headers=headers, body=body, secret=secret)
