"""通道插件：Webhook（把通知 POST 到外部 HTTP 端点）。

网络调用只在适配器内发生，内核 event_worker 不 import 本模块、不联网；
适配器通过配置注入 url/token，未配置时安全跳过（不抛错、不阻断队列）。
"""
from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any

from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult

logger = logging.getLogger("mission.channels.webhook")


class WebhookChannel:
    name = "webhook"

    async def send(
        self,
        message: ChannelMessage,
        *,
        options: dict[str, Any] | None = None,
        session: Any = None,
        actor_ref: str = "",
        request_id: str = "",
    ) -> DeliveryResult:
        opts = options or {}
        url = str(opts.get("url") or "")
        if not url:
            return DeliveryResult(self.name, False, error="no_url")
        body = {
            "text": message.text,
            "event_id": getattr(message, "event_id", ""),
            "run_id": message.run_id,
            "status": message.status,
            "event_id": message.event_id,
            "session_id": message.session_id,
            "request_id": request_id,
        }
        headers = {"Content-Type": "application/json"}
        token = str(opts.get("token") or "")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        timeout = float(opts.get("timeout_s") or 5)
        req = urllib.request.Request(
            url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers, method="POST",
        )
        try:
            # 同步标准库：通知是低频旁路，避免为可选通道引入第三方依赖。
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = int(getattr(resp, "status", 200))
            if 200 <= code < 300:
                return DeliveryResult(self.name, True, {"http_status": code})
            return DeliveryResult(self.name, False, {"http_status": code}, f"http_{code}")
        except Exception as exc:  # noqa: BLE001 - 外部通道失败不应阻断 outbox
            logger.warning("webhook delivery failed: %s", exc)
            return DeliveryResult(self.name, False, error=f"{type(exc).__name__}: {exc}")


channel = WebhookChannel()
