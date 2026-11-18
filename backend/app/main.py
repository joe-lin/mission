"""v2 FastAPI 服务入口（B06/B07 首批切片）。

- CORS 使用显式来源（读 CORS_ORIGINS 环境变量，禁止通配符）。
- 健康检查：/health（存活）、/ready（依赖就绪，查 DB SELECT 1）。
- 统一错误：AppError / RequestValidationError / 未预期异常 → 归一化 {code,data,message}。
- 请求链路：RequestIDMiddleware 注入 X-Request-ID 并输出结构化 JSON 日志。
"""
from __future__ import annotations

import sys
from pathlib import Path

# flat layout：所有本地包（app / models / agent / db ...）以 backend/ 为 sys.path 根。
# 直接 `python app/main.py`（cwd 为 backend/app/）时，sys.path[0] 是脚本所在目录，
# 找不到顶层包 app；这里把 backend/ 补进 sys.path，使脚本可从任意 cwd 直接启动。
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import json
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import (
    mission, templates, execution, events, gates, agent_runs, deliberation, mission_flow,
)
from app.core.errors import AppError
from app.core.logging import RequestIDMiddleware, get_logger
from app.core.responses import success

logger = get_logger()

app = FastAPI(title="mission v2 API", version="0.9.0")


# ④ C（2026-11-15 Joe 拍板）：启动期 key 存在性校验——只登记布尔，绝不写密钥值。
# 非致命：key 缺失不阻断服务启动（毒丸式 fail-fast 归 ① C 的 AGENT_RUN_TOKEN），
# 缺项以告警形式记录，live 调用仍由 guard + 显式授权 + 总闸三道门控制。
try:
    from agent.llm import key_ledger as _key_ledger

    _presence = _key_ledger.check_key_presence()
    logger.info(
        json.dumps(
            {
                "level": "info",
                "event": "key_presence_check",
                "keys": _presence["keys"],
                "all_configured": _presence["all_configured"],
            },
            ensure_ascii=False,
        )
    )
except Exception:  # noqa: BLE001 - 校验本身不得阻断启动
    logger.warning("key_presence_check 未能完成（不影响启动）")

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
app.include_router(gates.router, prefix="/api/v1")
app.include_router(agent_runs.router, prefix="/api/v1")
app.include_router(deliberation.router, prefix="/api/v1")
app.include_router(mission_flow.router, prefix="/api/v1")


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


if __name__ == "__main__":
    import uvicorn
    # 把同一份 dictConfig 喂给 uvicorn，让 uvicorn.* 走我们的 handler / formatter。
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )