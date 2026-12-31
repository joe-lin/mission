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

import asyncio
import json
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import (
    approvals, auth, memory, agents, workflow, runtime_ops, timers, sources,
    agent_adapters, connectors, event_inbox, chat, cli, trace, privacy, decisions,
)
from agent.runtime.contracts import AgentRateLimitError, AgentRunError
from dependencies import get_current_user, require_agent_token
from settings import AUTH_ENABLED
from app.core.errors import AppError
from app.core.principal import PrincipalScopeError
from app.core.logging import RequestIDMiddleware, build_log_config, get_logger
from app.core import scope as actor_scope
from app.core.responses import success

logger = get_logger()

# 启动期策略门禁（§2 三条 fail-closed 红线之一）：
# permissions.yaml 与 approval_args_canonical.yaml 结构校验；生产开启
# MISSION_POLICY_STARTUP_CHECK=true 时再做 Logto scopes ∩ yaml scopes 交集校验。
# 任一缺项直接抛 PolicySchemaError 使进程非零退出，绝不 warn 后继续。
try:
    from app.core.policy import startup_validate as _startup_policy_validate
    import settings as _settings

    _startup_policy_validate(settings_module=_settings)
except Exception as exc:  # noqa: BLE001 - fail-closed：策略校验失败必须阻断启动
    logger.error("policy startup validation failed: %s: %s", type(exc).__name__, exc)
    raise


@asynccontextmanager
async def lifespan(application: FastAPI):
    """后台常驻任务生命周期：MCP 连接池 + Event Worker + 钉钉 Stream。"""
    # 技能库：扫描 agent/skills/ 目录登记为受控技能。
    # enabled 由 SKILL.md frontmatter 决定（默认启用，写 enabled:false 可停用），
    # 保证面板可见 / 保存校验 / prompt 注入三处一致。
    try:
        from agent.runtime.tool_registry import register_discovered_skills
        added = register_discovered_skills()
        if added:
            logger.info("skills discovered: %s", ", ".join(added))
    except Exception as exc:  # noqa: BLE001
        logger.warning("skill discovery skipped: %s", exc)

    # MCP client：绑定主 loop 并从 DB 注册已启用的 MCP server（失败不阻断启动）。
    try:
        from agent.tools.mcp_client import bind_loop
        from app.services import connector_service
        from models import AsyncSessionFactory

        bind_loop(asyncio.get_running_loop())
        async with AsyncSessionFactory() as _s:
            raw = await connector_service.read_mcp_config_raw(_s)
        try:
            from agent.tools.mcp_client import get_mcp_manager
            get_mcp_manager().register(raw)
        except ImportError:
            logger.warning("MCP SDK 未安装，跳过 MCP client 初始化")
    except Exception as exc:  # noqa: BLE001 - MCP 是可选能力，初始化失败降级
        logger.warning("MCP init skipped: %s: %s", type(exc).__name__, exc)

    # mission.sh 以独立进程管理 Worker/Stream 时，主进程不再重复拉起同任务。
    external = os.getenv("MISSION_EXTERNAL_WORKERS", "").strip().lower() in {"1", "true", "yes"}
    if external:
        logger.info("external workers mode: skip in-process event worker and dingtalk stream")

    from app.services import event_worker
    from app.services import dingtalk_stream

    tasks = []
    stream_task = None
    if not external:
        tasks.extend([
            asyncio.create_task(event_worker.loop()),
            asyncio.create_task(event_worker.scheduler_loop()),
        ])
        stream_task = dingtalk_stream.start()
    try:
        yield
    finally:
        # 关闭 MCP 连接池
        try:
            from agent.tools.mcp_client import get_mcp_manager
            await get_mcp_manager().aclose()
        except Exception:
            pass
        if stream_task is not None:
            await dingtalk_stream.stop(stream_task)
        for background in tasks:
            background.cancel()
        for background in tasks:
            try:
                await background
            except asyncio.CancelledError:
                pass


app = FastAPI(title="Mission v2 API", version="0.9.0", lifespan=lifespan)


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
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    ).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)


@app.middleware("http")
async def actor_scope_middleware(request: Request, call_next):
    """绑定请求级 Principal 与 actor_ref；拿不到已验证 Principal 时 fail-closed。

    Principal 是只读快照，在 middleware reset 前挂到 request.state.principal，
    供 SSE 等跨 middleware 生命周期的生成器使用（§3.3 / §2 红线 1）。
    """
    from app.core.principal import PrincipalScopeError, principal_from_session, principal_scope

    actor_ref = ""
    principal = None
    rid = getattr(request.state, "request_id", "")
    if AUTH_ENABLED:
        try:
            from app.core.auth_session import session_from_request, sid_from_request
            session = session_from_request(request)
            principal = principal_from_session(session, sid=sid_from_request(request))
            actor_ref = principal.actor_ref if principal else ""
        except PrincipalScopeError as exc:
            await _audit_denied(
                request, actor_ref="", request_id=rid, status=403,
                reason=str(exc),
            )
            return JSONResponse(status_code=403, content={"code": 40300, "message": str(exc)})
        except Exception:  # noqa: BLE001 - 鉴权依赖异常时按未登录处理，路由仍会正常鉴权
            principal = None
            actor_ref = ""
    request.state.principal = principal
    p_token = principal_scope.bind(principal)
    token = actor_scope.set_actor_ref(actor_ref)
    try:
        response = await call_next(request)
        if response.status_code in (401, 403) and not getattr(request.state, "auth_denied_logged", False):
            await _audit_denied(
                request, actor_ref=actor_ref, request_id=rid,
                status=response.status_code, reason="",
            )
        return response
    finally:
        actor_scope.reset_actor_ref(token)
        principal_scope.reset(p_token)


async def _audit_denied(
    request: Request, *, actor_ref: str, request_id: str, status: int, reason: str,
) -> None:
    from app.core.security_audit import record_security_audit
    await record_security_audit(
        action="auth_denied", target_type="http_request",
        target_id=f"{request.method} {request.url.path}",
        detail={
            "method": request.method, "path": request.url.path,
            "status": status, "reason": reason[:500],
        },
        actor_ref=actor_ref, request_id=request_id,
    )


# auth 路由本身公开（登录/回调/登出/me）；业务路由在认证开启时统一要求登录。
# sources 的 webhook 入站保持公开（GitHub 用 X-Hub-Signature-256 验签）。
app.include_router(auth.router, prefix="/api/v1")
_auth_deps = [Depends(get_current_user)] if AUTH_ENABLED else []
app.include_router(memory.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(chat.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(agents.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(workflow.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(runtime_ops.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(trace.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(privacy.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(timers.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(sources.router, prefix="/api/v1")
app.include_router(agent_adapters.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(connectors.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(event_inbox.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(approvals.router, prefix="/api/v1", dependencies=_auth_deps)
app.include_router(decisions.router, prefix="/api/v1", dependencies=_auth_deps)
# CLI/脚本：只用 X-Agent-Token 鉴权（配置时），不要求浏览器 BFF 会话。
app.include_router(cli.router, prefix="/api/v1", dependencies=[Depends(require_agent_token)])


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


@app.exception_handler(PrincipalScopeError)
async def handle_principal_scope_error(request: Request, exc: PrincipalScopeError):
    """身份/Principal 校验失败统一 403，不回落成 500（fail-closed）。"""
    from app.core.security_audit import record_security_audit
    request.state.auth_denied_logged = True
    await record_security_audit(
        action="auth_denied", target_type="http_request",
        target_id=f"{request.method} {request.url.path}",
        detail={"method": request.method, "path": request.url.path,
                "status": 403, "reason": str(exc)[:500]},
        actor_ref=str(getattr(getattr(request.state, "principal", None), "actor_ref", "") or ""),
        request_id=getattr(request.state, "request_id", ""),
    )
    return JSONResponse(
        status_code=403,
        content={"code": 40300, "message": str(exc), "data": None},
    )


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message, "data": None},
    )


@app.exception_handler(AgentRateLimitError)
async def handle_agent_rate_limit(request: Request, exc: AgentRateLimitError):
    """CLI Agent 限流（如 CodeBuddy 429）是用户可处置状态，不回落成 500。"""
    return JSONResponse(
        status_code=429,
        content={
            "code": 42900,
            "message": str(exc),
            "data": {"limited_until": exc.limited_until},
        },
    )


@app.exception_handler(AgentRunError)
async def handle_agent_run_error(request: Request, exc: AgentRunError):
    """CLI Agent 执行失败（认证过期/超时/程序缺失等）是可预期的下游错误，
    不回落成「服务器内部错误」；把可读原因透传给前端（文案已由 contracts 保证不含密钥）。
    """
    logger.warning(
        json.dumps(
            {"level": "warning", "event": "agent_run_error", "error": str(exc)},
            ensure_ascii=False,
        )
    )
    return JSONResponse(
        status_code=502,
        content={"code": 50200, "message": str(exc), "data": None},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"code": 42200, "message": "入参校验失败", "data": json.loads(json.dumps(exc.errors(), default=str))},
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
    # 显式 dictConfig：uvicorn.* 与 mission.api 共用同一 handler / formatter / datefmt，
    # 不再出现 `[15:16:00] ...` 与 `2026-... - mission.api - ...` 两种前缀混排。
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("MISSION_PORT", "8003")),
        reload=True,
        # flat layout 下 cwd 通常是 backend/app/；默认只监听该目录会漏掉
        # backend/agent/ 等平级包，导致工作流引擎改动不生效。
        reload_dirs=[str(_BACKEND_ROOT)],
        # 测试文件/缓存改动不应重启服务：否则每次改测试都会断一次钉钉长连接，
        # 刷出 [start] network exception + stop timed out 两条无意义日志。
        reload_excludes=[
            str(_BACKEND_ROOT / "tests"),
            str(_BACKEND_ROOT / "__pycache__"),
            "**/__pycache__",
            "*.pyc",
            ".git",
            ".env*",
        ],
        log_config=build_log_config(),
    )