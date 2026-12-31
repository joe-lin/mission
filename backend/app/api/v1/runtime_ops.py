"""阶段 3 · 运行时运维 API：outbox / artifact / metrics（零新增表）。

drain 入口复用 event_worker.dispatch，保证手动 drain 与后台 Worker 同一套 topic 语义。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import metrics
from app.core.actor_ref import server_actor_ref
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationError
from app.core.principal import principal_scope
from app.core.responses import success
from app.repositories import chat_repo
from app.services import event_worker, outbox_service
from dependencies import get_session

router = APIRouter(prefix="/runtime", tags=["runtime-ops"])


def _ctx(request: Request) -> tuple[str, str]:
    # 身份只由服务端会话派生，绝不采信 x-actor-ref 自报值
    principal = getattr(request.state, "principal", None) or principal_scope.current()
    actor = principal.actor_ref if principal else server_actor_ref(request)
    return actor, str(request.headers.get("x-request-id") or "")


def _current_principal(request: Request):
    return getattr(request.state, "principal", None) or principal_scope.current()


def _require_owner(request: Request, owner_ref: str, *, actor_ref: str = "") -> None:
    """资源归属校验：不一致返回 404（不泄露他人资源存在性）；config:global 放行。

    仅认证态或显式 Principal 上下文启用，本地 AUTH_ENABLED=false 保持兼容。
    """
    import settings
    principal = _current_principal(request)
    if principal is not None and "config:global" in principal.scopes:
        return
    if principal is None and not settings.AUTH_ENABLED:
        return
    expected = principal.owner_ref if principal else actor_ref
    owner = str(owner_ref or "")
    if expected and owner and owner != expected:
        raise NotFoundError()


def _require_config_scope(request: Request) -> None:
    """全局配置/队列写入需要 config:global（§3.3 映射表）。"""
    import settings
    if not settings.AUTH_ENABLED:
        return
    principal = _current_principal(request)
    if principal is None or "config:global" not in principal.scopes:
        raise AppError(code=40300, message="需要 config:global 权限", http_status=403)


async def _audit_admin_action(request: Request, action: str, detail: dict | None = None) -> None:
    """管理员操作留痕（与 401/403、审批拒绝共用统一 timeline）。"""
    from app.core.security_audit import record_security_audit

    actor_ref, request_id = _ctx(request)
    await record_security_audit(
        action="admin_action", target_type="admin",
        target_id=action, detail={"action": action, **(detail or {})},
        actor_ref=actor_ref, request_id=request_id,
    )


@router.get("/outbox/tasks")
async def list_outbox_tasks(
    request: Request, status: str = "", session: AsyncSession = Depends(get_session)
):
    actor_ref, _ = _ctx(request)
    tasks = await outbox_service.list_tasks(session, status)
    import settings
    if _current_principal(request) is not None or settings.AUTH_ENABLED:
        principal = _current_principal(request)
        if principal is None or "config:global" not in principal.scopes:
            expected = principal.owner_ref if principal else actor_ref
            tasks = [t for t in tasks if not str(t.get("actor_ref") or "") or t.get("actor_ref") == expected]
    return success({"tasks": tasks})


@router.post("/outbox/tasks/{task_id}/cancel")
async def cancel_outbox_task(
    task_id: str, request: Request, session: AsyncSession = Depends(get_session)
):
    actor_ref, request_id = _ctx(request)
    tasks = await outbox_service.list_tasks(session)
    task = next((t for t in tasks if str(t.get("task_id") or "") == task_id), None)
    _require_owner(request, str((task or {}).get("actor_ref") or ""), actor_ref=actor_ref)
    await outbox_service.cancel(session, task_id, reason=f"user_cancel:{request_id or actor_ref}")
    return success({"task_id": task_id, "cancelled": True})


@router.post("/outbox/drain")
async def drain_outbox(
    request: Request, limit: int = 4, session: AsyncSession = Depends(get_session)
):
    """恢复 pending/过期 leased 任务；topic 语义与后台 Worker 完全一致。"""
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    _require_config_scope(request)
    actor_ref, request_id = _ctx(request)
    claimed = await outbox_service.claim(session, worker_id=f"api-drain:{request_id or 'local'}", limit=limit)
    results = []
    for task in claimed:
        task_id = str(task["task_id"])
        try:
            result = await event_worker.dispatch(
                session, task, actor_ref=actor_ref, request_id=request_id
            )
            await outbox_service.complete(session, task_id, result)
            results.append({"task_id": task_id, "status": "succeeded", "result": result})
        except ValueError as exc:
            # 未知 topic 属永久错误，直接 dead-letter（与改造前语义一致）。
            error = f"{type(exc).__name__}: {exc}"
            await outbox_service.fail(session, task_id, error, dead_letter=True)
            results.append({"task_id": task_id, "status": "dead", "error": error})
        except Exception as exc:  # noqa: BLE001 - 单任务失败不影响队列里其他任务
            error = f"{type(exc).__name__}: {exc}"
            updated = await outbox_service.fail(session, task_id, error)
            results.append({"task_id": task_id, "status": updated["status"], "error": error})
    await _audit_admin_action(request, "outbox_drain", {"claimed": len(claimed)})
    return success({"claimed": len(claimed), "results": results})


@router.post("/inbox/scan")
async def scan_inbox(
    limit: int = 8, session: AsyncSession = Depends(get_session)
):
    """手动扫描 pending inbox 事件并路由到 waiting run（语义与 Worker 一致）。"""
    return success(await event_worker.scan_pending_events_once(session, limit=limit))


async def _owner_of_audit_resource(
    session: AsyncSession, *, target_id: str,
    target_type: str | None = None, action: str | None = None,
) -> str:
    from sqlalchemy import select
    from models.audit_log import AuditLog

    stmt = select(AuditLog.owner_ref).where(AuditLog.target_id == target_id)
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    row = (await session.execute(stmt.order_by(AuditLog.id.desc()).limit(1))).first()
    return str(row[0] or "") if row else ""


@router.get("/sessions/{session_id}/timeline")
async def session_timeline(
    session_id: str, request: Request, limit: int = 500,
    session: AsyncSession = Depends(get_session),
):
    """会话时间线：消息 / 工具调用 / run 状态迁移的 append-only 完整记录。

    session 保存消息和工具调用完整记录，可跨多次 run 延续。
    """
    from app.repositories import session_repo
    owner = await _owner_of_audit_resource(session, target_id=session_id)
    _require_owner(request, owner)
    return success({"session_id": session_id, "events": await session_repo.timeline(session, session_id, limit=limit)})


# ---------------------------------------------------------------------------
# 钉钉 Stream 双向通道（Phase 2）：状态诊断 + allowlist 配置（零新增表）
# ---------------------------------------------------------------------------

class DingtalkAllowlistIn(BaseModel):
    user_ids: list[str] = Field(default_factory=list)
    chat_ids: list[str] = Field(default_factory=list)
    allow_all: bool = False

    model_config = {"extra": "forbid"}


@router.get("/dingtalk/status")
async def dingtalk_status(session: AsyncSession = Depends(get_session)):
    """钉钉 Stream 运行时状态：连接态、入站计数、最后会话、active 绑定数（脱敏）。"""
    from app.services import dingtalk_stream
    snap = dict(dingtalk_stream.client.status)
    snap["active_bindings"] = len(
        await chat_repo.list_dingtalk_chat_bindings(session, actor_ref=None, limit=500)
    )
    return success(snap)


@router.get("/dingtalk/allowlist")
async def get_dingtalk_allowlist(session: AsyncSession = Depends(get_session)):
    """读取钉钉 allowlist（app_config 最新行；空名单=拒绝全部）。"""
    cfg = await chat_repo.get_dingtalk_allowlist(session)
    return success(cfg)


@router.put("/dingtalk/allowlist")
async def put_dingtalk_allowlist(
    body: DingtalkAllowlistIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """覆盖钉钉 allowlist（append-only 配置行，留痕可审计）。"""
    import settings as app_settings
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    _require_config_scope(request)
    actor_ref, request_id = _ctx(request)
    cfg = await chat_repo.save_dingtalk_allowlist(
        session, user_ids=body.user_ids, chat_ids=body.chat_ids,
        allow_all=body.allow_all, actor_ref=actor_ref, request_id=request_id,
    )
    await _audit_admin_action(request, "dingtalk_allowlist_update", {
        "user_ids": body.user_ids, "chat_ids": body.chat_ids, "allow_all": body.allow_all,
    })
    return success({**cfg, "env_allow_all": app_settings.dingtalk_allow_all_users})


# ---------------------------------------------------------------------------
# 聊天窗口 session ↔ 钉钉会话绑定（零新增表，用户级配置）
# ---------------------------------------------------------------------------

class DingtalkChatBindingIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    conversation_id: str = Field(min_length=1, max_length=160)
    bot_id: str = Field(default="", max_length=128)
    mode: str = Field(default="relay")

    model_config = {"extra": "forbid"}


@router.get("/dingtalk/recent-channels")
async def list_recent_dingtalk_channels(
    limit: int = 20, session: AsyncSession = Depends(get_session),
):
    """最近见过的钉钉会话候选（脱敏，不返回 sessionWebhook）。"""
    channels = await chat_repo.list_recent_dingtalk_channels(session, limit=limit)
    return success({"channels": channels})


@router.get("/dingtalk/chat-bindings")
async def list_dingtalk_chat_bindings(
    request: Request, session_id: str = "",
    session: AsyncSession = Depends(get_session),
):
    """列出当前用户主动创建的 active 绑定。"""
    actor_ref, _ = _ctx(request)
    bindings = await chat_repo.list_dingtalk_chat_bindings(
        session, actor_ref=actor_ref, session_id=session_id
    )
    return success({"bindings": bindings})


@router.get("/dingtalk/chat-bindings/{chat_session_id}")
async def get_dingtalk_chat_binding(
    chat_session_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """读取单个聊天会话的绑定；非本人绑定返回 404。"""
    actor_ref, _ = _ctx(request)
    binding = await chat_repo.get_dingtalk_chat_binding(
        session, chat_session_id, actor_ref=actor_ref
    )
    if binding is None:
        raise NotFoundError()
    _require_owner(request, binding["owner_ref"], actor_ref=actor_ref)
    return success({"binding": binding})


@router.post("/dingtalk/chat-bindings")
async def put_dingtalk_chat_binding(
    body: DingtalkChatBindingIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """为聊天窗口 session 绑定钉钉会话（独占；重复提交幂等）。"""
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    if body.mode not in ("relay", "assist"):
        raise ValidationError("mode 仅支持 relay 或 assist")
    actor_ref, request_id = _ctx(request)
    try:
        binding = await chat_repo.bind_dingtalk_chat_session(
            session, session_id=body.session_id, conversation_id=body.conversation_id,
            bot_id=body.bot_id, mode=body.mode,
            actor_ref=actor_ref, request_id=request_id,
        )
    except ValueError as exc:
        if str(exc) == "conversation_already_bound":
            raise ConflictError("该钉钉会话已绑定到其他聊天窗口")
        raise ValidationError("绑定参数不合法")
    return success({"binding": binding})


@router.delete("/dingtalk/chat-bindings/{chat_session_id}")
async def delete_dingtalk_chat_binding(
    chat_session_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """解绑聊天会话（追加墓碑，保留审计历史）；非本人绑定返回 404。"""
    from app.core.principal_invalidation import enforce_principal_freshness

    await enforce_principal_freshness(request)
    actor_ref, request_id = _ctx(request)
    binding = await chat_repo.get_dingtalk_chat_binding(
        session, chat_session_id, actor_ref=actor_ref
    )
    if binding is None:
        raise NotFoundError()
    _require_owner(request, binding["owner_ref"], actor_ref=actor_ref)
    await chat_repo.unbind_dingtalk_chat_session(
        session, chat_session_id, actor_ref=actor_ref, request_id=request_id
    )
    return success({"unbound": True, "session_id": chat_session_id})


@router.get("/artifacts/{artifact_id}")
async def get_artifact(
    artifact_id: str, request: Request, session: AsyncSession = Depends(get_session),
):
    out = await chat_repo.get_artifact(session, artifact_id)
    if out is None:
        raise NotFoundError()
    _require_owner(request, str(out.get("owner_ref") or ""))
    return success(out)


@router.get("/artifacts")
async def list_artifacts(
    request: Request, run_id: str = "", session: AsyncSession = Depends(get_session),
):
    actor_ref, _ = _ctx(request)
    owner = ""
    principal = _current_principal(request)
    import settings
    if principal is not None or settings.AUTH_ENABLED:
        if principal is None or "config:global" not in principal.scopes:
            owner = principal.owner_ref if principal else actor_ref
    return success({"artifacts": await chat_repo.list_artifacts(session, run_id, owner_ref=owner)})


@router.get("/metrics")
async def get_metrics():
    return success(metrics.snapshot())


@router.get("/security-audit")
async def get_security_audit(
    request: Request, action: str = "", actor_ref: str = "", limit: int = 200,
    verify_chain: bool = False,
    session: AsyncSession = Depends(get_session),
):
    """管理员统一安全审计视图：401/403、审批拒绝/撤销、管理员操作、外发与删除。

    仅 config:global 可见（P3 ②）；返回统一 timeline 投影的安全类事件与链完整性。
    """
    from sqlalchemy import select
    from app.core.audit_hash import verify_audit_chain
    from app.core.principal_invalidation import enforce_principal_freshness
    from app.core.timeline_projection import SECURITY_ACTIONS
    from app.repositories import audit_repo
    from models.audit_log import AuditLog

    await enforce_principal_freshness(request)
    _require_config_scope(request)
    stmt = select(AuditLog).where(
        AuditLog.action.in_(
            [action] if action in SECURITY_ACTIONS else sorted(SECURITY_ACTIONS)
        )
    )
    if actor_ref:
        stmt = stmt.where(AuditLog.actor_ref == actor_ref)
    stmt = stmt.order_by(AuditLog.id.desc()).limit(max(1, min(int(limit or 200), 1000)))
    rows = list((await session.execute(stmt)).scalars().all())
    # 全量验链为 O(N)，默认不随管理视图请求执行；按需 ?verify_chain=true 触发。
    chain_ok, chain_errors = await verify_audit_chain(session) if verify_chain else (None, [])
    return success({
        "actions": sorted(SECURITY_ACTIONS),
        "total": len(rows),
        "chain_ok": chain_ok,
        "chain_errors": chain_errors[:10],
        "items": [
            {
                "id": int(r.id), "action": r.action, "occurred_at": r.occurred_at,
                "actor_ref": r.actor_ref, "owner_ref": r.owner_ref,
                "target_type": r.target_type, "target_id": r.target_id,
                "request_id": r.request_id, "payload": audit_repo.payload_of(r),
            }
            for r in rows
        ],
    })


@router.get("/runs/{run_key}/timeline")
async def get_run_timeline(
    run_key: str, request: Request, limit: int = 500,
    session: AsyncSession = Depends(get_session),
):
    """运行级回放：按 event_id / 工作流 run_id / session_id 聚合全部步骤。"""
    owner = await _owner_of_audit_resource(session, target_id=run_key)
    _require_owner(request, owner)
    from app.services import run_timeline_service
    return success(await run_timeline_service.build_timeline(session, run_key=run_key, limit=limit))


@router.get("/usage")
async def get_usage(
    agent_id: str = "", event_id: str = "", limit: int = 500,
    scoped: int = 0, status: str = "all", search: str = "",
    session: AsyncSession = Depends(get_session),
):
    """Token 用量汇总：从 event_action_log(agent_run) 的 detail 聚合，按 agent/event 维度。

    scoped=1 时与事件箱列表联动：只统计 event 表按 status/search 筛出的事件，
    下方无事件则用量全为 0；event_id/agent_id 精确过滤维持旧行为不变。
    """
    from sqlalchemy import select
    from models.event_action_log import EventActionLog
    from app.repositories import event_repo

    # 联动模式：先按事件箱筛选口径取 event_id 集合，再限定 action_log 只统计这些事件。
    scoped_event_ids: list[str] | None = None
    if scoped and not event_id:
        scoped_event_ids = [
            r.event_id for r in await event_repo.list_events(
                session, status=status, search=search, limit=2000,
            )
        ]
        if not scoped_event_ids:
            empty = {"total": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                     "by_agent": [], "recent": []}
            return success(empty)

    stmt = select(EventActionLog).where(EventActionLog.action == "agent_run")
    if event_id:
        stmt = stmt.where(EventActionLog.event_id == event_id)
    if scoped_event_ids is not None:
        stmt = stmt.where(EventActionLog.event_id.in_(scoped_event_ids))
    stmt = stmt.order_by(EventActionLog.id.desc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()

    by_agent: dict[str, dict[str, int]] = {}
    items: list[dict[str, Any]] = []
    for row in rows:
        detail = {}
        try:
            import json
            detail = json.loads(row.detail_json or "{}")
        except (ValueError, TypeError):
            pass
        usage = detail.get("token_usage") or {}
        aid = str(row.actor_ref or "unknown")
        if agent_id and aid != agent_id:
            continue
        p = int(usage.get("prompt_tokens") or 0)
        c = int(usage.get("completion_tokens") or 0)
        t = int(usage.get("total_tokens") or p + c)
        bucket = by_agent.setdefault(aid, {
            "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
        })
        bucket["calls"] += 1
        bucket["prompt_tokens"] += p
        bucket["completion_tokens"] += c
        bucket["total_tokens"] += t
        items.append({
            "event_id": row.event_id, "agent_id": aid, "status": row.status,
            "at": row.occurred_at,
            "prompt_tokens": p, "completion_tokens": c, "total_tokens": t,
        })
    total = {"calls": len(items), "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for it in items:
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total[k] += it[k]
    return success({
        "total": total,
        "by_agent": [{"agent_id": k, **v} for k, v in by_agent.items()],
        "recent": items[:50],
    })
