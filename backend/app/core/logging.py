"""结构化日志 + 请求 ID 中间件。

- 不记录密码、令牌、隐私数据；仅记录请求级元数据。
- 请求 ID 透传回响应头（X-Request-ID），便于链路追踪。
- 日志行以可读格式输出（时间 - logger - 级别 - 文件:行号 - 摘要），摘要由 JSON
  渲染成 key=value：既保留结构化字段（测试/采集仍可 json.loads 原 msg），又便于人读。
  格式串与 utils.logger_handler.DEFAULT_LOG_FORMAT 同源；此处不 import 该模块，
  以守住 D4「议事链路不 import logger_handler（其 import 期 os.makedirs）」边界。
"""
from __future__ import annotations

import copy
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

# 与 utils.logger_handler.DEFAULT_LOG_FORMAT 逐字一致（可读前缀）。
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s"
# 统一时间格式：秒级，不带毫秒。uvicorn 与项目 logger 必须用同一 datefmt。
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


def utc_stamp(dt: datetime | None = None) -> str:
    """项目统一 UTC 时间戳：YYYY-MM-DD HH:MM:SS（与 LOG_DATEFMT / docs/event-flow.md 一致）。

    落库与审计日志统一使用本格式，避免毫秒串 / ISO 串混用导致展示层解析分叉。
    """
    return (dt or datetime.now(timezone.utc)).strftime(LOG_DATEFMT)
# 与 JSON 摘要里重复的字段：前缀已有 level，摘要不再展示它。
_HIDE_IN_SUMMARY = {"level"}

# uvicorn 日志用的宏；与 LOG_DATEFMT 同源，确保所有 logger 输出格式一致。
_LOG_CONFIG_LOGGERS = ("mission.api", "uvicorn", "uvicorn.error", "uvicorn.access")


def build_log_config() -> dict:
    """返回 uvicorn 可直接使用的 dictConfig：所有 logger 共用同一 formatter。

    uvicorn 默认给 uvicorn.* 配自己的 formatter（形如 `[15:16:00] ...`），
    与 mission.api 的 `2026-... - mission.api - ...` 不一致。这里统一走
    ReadableJsonFormatter + LOG_FORMAT + LOG_DATEFMT，且关闭 propagate 防重复输出。
    """
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "readable": {
                "()": "app.core.logging.ReadableJsonFormatter",
                "fmt": LOG_FORMAT,
                "datefmt": LOG_DATEFMT,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "readable",
                "level": "INFO",
            },
        },
        "loggers": {
            name: {
                "handlers": ["console"],
                "level": "INFO",
                "propagate": False,
            }
            for name in _LOG_CONFIG_LOGGERS
        },
        "root": {"handlers": ["console"], "level": "INFO"},
    }


def _readable_summary(message: str) -> str:
    """把 JSON 字符串渲染成 `key=value` 可读摘要；非 JSON 原样返回。

    只用于 formatter 的展示层，不改 record.msg（底层仍是 JSON，测试/采集不变）。
    """
    try:
        obj = json.loads(message)
    except (ValueError, TypeError):
        return message
    if not isinstance(obj, dict):
        return message
    parts = []
    for key, value in obj.items():
        if key in _HIDE_IN_SUMMARY:
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}={value}")
    return " ".join(parts)


class ReadableJsonFormatter(logging.Formatter):
    """在 DEFAULT_LOG_FORMAT 前缀后，把 JSON message 渲染成可读 key=value。"""

    def format(self, record: logging.LogRecord) -> str:
        # 临时把展示用 message 换成可读摘要，借基类套用 LOG_FORMAT 前缀；
        # 用浅拷贝避免改动传入的 record（底层 msg 仍是 JSON，测试/采集不受影响）。
        view = copy.copy(record)
        view.msg = _readable_summary(record.getMessage())
        view.args = ()
        return super().format(view)


_logger = logging.getLogger("mission.api")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(ReadableJsonFormatter(LOG_FORMAT, datefmt=LOG_DATEFMT))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False  # 避免冒泡到 root 被别的 handler 再打一遍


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
