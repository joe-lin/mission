"""结构化 JSON 日志 + 请求 ID 中间件。

- 不记录密码、令牌、隐私数据；仅记录请求级元数据。
- 请求 ID 透传回响应头（X-Request-ID），便于链路追踪。
- 日志行均为单行 JSON，便于采集。
"""
from __future__ import annotations

import json
import logging
import sys
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

_logger = logging.getLogger("mission.api")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)


def get_logger() -> logging.Logger:
    return _logger


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = rid
        start = time.time()
        _logger.info(
            json.dumps(
                {
                    "level": "info",
                    "request_id": rid,
                    "event": "request_start",
                    "method": request.method,
                    "path": request.url.path,
                },
                ensure_ascii=False,
            )
        )
        try:
            response = await call_next(request)
        except Exception:
            _logger.exception(
                json.dumps(
                    {"level": "error", "request_id": rid, "event": "request_error"},
                    ensure_ascii=False,
                )
            )
            raise
        cost_ms = int((time.time() - start) * 1000)
        response.headers["X-Request-ID"] = rid
        _logger.info(
            json.dumps(
                {
                    "level": "info",
                    "request_id": rid,
                    "event": "request_end",
                    "status": response.status_code,
                    "cost_ms": cost_ms,
                },
                ensure_ascii=False,
            )
        )
        return response
