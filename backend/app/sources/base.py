"""事件源插件契约。

外部事件先经 Source 适配器归一化为统一结构，再写入 mission 的
append-only event_log（幂等由 append_event 的 event_id 保证）；
内核不认识具体外部系统（GitHub / webhook / 告警），只消费归一化事件。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass
class NormalizedEvent:
    """归一化事件字段。"""
    event_id: str
    type: str
    subject: str = ""
    summary: str = ""
    detail: str = ""
    link: str = ""
    session_id: str = ""
    status: str = "pending"
    extra: dict[str, Any] = field(default_factory=dict)

    def to_event_log(self) -> dict[str, Any]:
        """映射到既有 event_log 列（零新增表/列）。"""
        tx = self.summary or f"[{self.type}] {self.subject}".strip()
        if self.detail and self.detail != tx:
            tx = f"{tx} · {self.detail}"
        return {
            "tm": datetime.now(timezone.utc).strftime("%H:%M"),
            "kind": "info",
            "tx": tx[:2000],
            "event_id": self.event_id,
            "status": self.status,
            "session_id": self.session_id or None,
        }


class EventSource(Protocol):
    """事件源插件接口：把外部请求归一化为零或多个标准事件。"""
    name: str

    def normalize(
        self, *, headers: dict[str, str], body: dict[str, Any], secret: str = "",
        config: dict[str, Any] | None = None,
    ) -> list[NormalizedEvent]: ...
