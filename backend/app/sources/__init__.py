"""事件源插件包：外部事件归一化后进入 mission 的 append-only 账本。"""
from app.sources.base import EventSource, NormalizedEvent
from app.sources.registry import configured, get, names, normalize, register_source

__all__ = [
    "EventSource", "NormalizedEvent",
    "configured", "get", "names", "normalize", "register_source",
]
