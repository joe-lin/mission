"""内置通道：站内事件（默认通道）。把通知写成事件表的一条记录。"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult
from app.repositories import event_action_repo, event_repo


class LocalEventChannel:
    name = "local_event"

    async def send(
        self, message: ChannelMessage, *, options: dict[str, Any] | None = None,
        session: AsyncSession | None = None, actor_ref: str = "", request_id: str = "",
    ) -> DeliveryResult:
        if session is None or not message.text:
            return DeliveryResult(self.name, False, error="no_target")
        event_id = message.event_id or f"notify:{message.run_id}:{message.text[:40]}"
        ev = await event_repo.append_event(
            session, event_id=event_id, source="notify", type="notification",
            subject=message.text[:120], tx=message.text, status="done",
            session_id=f"run:{message.run_id}" if message.run_id else "",
            request_id=request_id,
        )
        await event_action_repo.record(
            session, event_id=event_id, action="notify",
            actor_type="system", status="succeeded",
            detail={"channel": self.name, "text": message.text[:500]},
            request_id=request_id,
        )
        return DeliveryResult(self.name, True, {"event_id": event_id, "status": ev.status})


channel = LocalEventChannel()
