"""v2 FastAPI 服务入口（B06/B07 首批切片）。

- CORS 使用显式来源（读 CORS_ORIGINS 环境变量，禁止通配符）。
- 健康检查：/health（存活）、/ready（依赖就绪，查 DB SELECT 1）。
- 统一错误：AppError / RequestValidationError / 未预期异常 → 归一化 {code,data,message}。
- 请求链路：RequestIDMiddleware 注入 X-Request-ID 并输出结构化 JSON 日志。
"""
from __future__ import annotations

import json
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import mission, templates, execution, events
from app.core.errors import AppError
from app.core.logging import RequestIDMiddleware, get_logger
from app.core.responses import success

logger = get_logger()

app = FastAPI(title="mission v2 API", version="0.9.0")

# CORS：显式来源，禁用通配符（生产安全底线）。
_allowed = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:4173"
    ).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)

app.include_router(templates.router, prefix="/api/v1")
app.include_router(mission.router, prefix="/api/v1")
app.include_router(execution.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")


@app.get("/health")
async def health():
    return success({"status": "ok"})


@app.get("/ready")
async def ready():
    from models import AsyncSessionFactory

    try:
        async with AsyncSessionFactory() as s:
            await s.execute(text("SELECT 1"))
        return success({"status": "ready", "db": "ok"})
    except Exception as exc:  # noqa: BLE001
        logger.error(
            json.dumps(
                {"level": "error", "event": "ready_check_failed", "error": str(exc)},
                ensure_ascii=False,
            )
        )
        return JSONResponse(
            status_code=503,
            content={"code": 50300, "message": "数据库不可用", "data": None},
        )


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message, "data": None},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"code": 42200, "message": "入参校验失败", "data": exc.errors()},
    )


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception):
    logger.error(
        json.dumps(
            {"level": "error", "event": "unexpected_error", "error": str(exc)},
            ensure_ascii=False,
        )
    )
    return JSONResponse(
        status_code=500,
        content={"code": 50000, "message": "服务器内部错误", "data": None},
    )
