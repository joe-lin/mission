"""推送到 Mission webhook（HTTPS + X-Webhook-Token + 退避重试）。"""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class SendResult:
    ok: bool
    status: int = 0
    error: str = ""


def post_event(
    url: str, token: str, event: dict[str, Any], *,
    timeout: float = 10.0, retries: int = 3,
) -> SendResult:
    body = json.dumps(event, ensure_ascii=False).encode("utf-8")
    last = SendResult(False, error="not_attempted")
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(
            url, data=body, method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Token": token,
                "User-Agent": "mission-logwatch/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
                return SendResult(True, status=resp.status)
        except urllib.error.HTTPError as exc:
            # 4xx（除 429）是永久错误，不重试。
            if 400 <= exc.code < 500 and exc.code != 429:
                return SendResult(False, status=exc.code, error=f"http_{exc.code}")
            last = SendResult(False, status=exc.code, error=f"http_{exc.code}")
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            last = SendResult(False, error=f"{type(exc).__name__}: {exc}")
        if attempt < retries - 1:
            time.sleep(2 ** attempt)
    return last
