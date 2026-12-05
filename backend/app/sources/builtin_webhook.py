"""内置事件源：通用 webhook（外部系统 JSON → 归一化事件）。

支持两种载荷：
- 显式标准格式：{event_id,type,subject,summary,detail,link,session_id}
- 裸事件：{id 或 event_id, type 或 event, ...}（兼容常见 webhook）
secret 用于校验 X-Webhook-Token；配置未给 secret 时不校验（便于本地接入）。
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Any

from app.sources.base import EventSource, NormalizedEvent


class WebhookSource:
    name = "webhook"

    def normalize(
        self, *, headers: dict[str, str], body: dict[str, Any], secret: str = "",
        config: dict[str, Any] | None = None,
    ) -> list[NormalizedEvent]:
        if secret:
            supplied = str(headers.get("x-webhook-token") or headers.get("X-Webhook-Token") or "")
            if not hmac.compare_digest(supplied, secret):
                raise ValueError("invalid_webhook_token")

        raw_list = body.get("events") if isinstance(body.get("events"), list) else [body]
        out: list[NormalizedEvent] = []
        for raw in raw_list:
            if not isinstance(raw, dict):
                continue
            event_id = str(raw.get("event_id") or raw.get("id") or "").strip()
            if not event_id:
                # 无显式 id 时按内容生成稳定 id（幂等键）
                canonical = str(sorted((k, str(v)) for k, v in raw.items()))
                event_id = "wh-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
            out.append(NormalizedEvent(
                event_id=event_id,
                type=str(raw.get("type") or raw.get("event") or "webhook.event"),
                subject=str(raw.get("subject") or raw.get("object") or ""),
                summary=str(raw.get("summary") or raw.get("title") or ""),
                detail=str(raw.get("detail") or raw.get("payload") or ""),
                link=str(raw.get("link") or ""),
                session_id=str(raw.get("session_id") or ""),
                status=str(raw.get("status") or "pending"),
                extra={k: v for k, v in raw.items()
                       if k not in {"event_id", "id", "type", "event", "subject", "object",
                                    "summary", "title", "detail", "payload", "link",
                                    "session_id", "status"}},
            ))
        return out


source = WebhookSource()
