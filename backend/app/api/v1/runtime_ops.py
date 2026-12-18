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
from app.core.responses import success
from app.repositories import chat_repo
from app.services import event_worker, outbox_service
from dependencies import get_session

router = APIRouter(prefix="/runtime", tags=["runtime-ops"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


@router.get("/outbox/tasks")
async def list_outbox_tasks(
    status: str = "", session: AsyncSession = Depends(get_session)
):
    return success({"tasks": await outbox_service.list_tasks(session, status)})


@router.post("/outbox/tasks/{task_id}/cancel")
async def cancel_outbox_task(
    task_id: str, request: Request, session: AsyncSession = Depends(get_session)
):
    actor_ref, request_id = _ctx(request)
    await outbox_service.cancel(session, task_id, reason=f"user_cancel:{request_id or actor_ref}")
    return success({"task_id": task_id, "cancelled": True})


@router.post("/outbox/drain")
async def drain_outbox(
    request: Request, limit: int = 4, session: AsyncSession = Depends(get_session)
):
    """恢复 pending/过期 leased 任务；topic 语义与后台 Worker 完全一致。"""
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
    return success({"claimed": len(claimed), "results": results})


@router.post("/inbox/scan")
async def scan_inbox(
    limit: int = 8, session: AsyncSession = Depends(get_session)
):
    """手动扫描 pending inbox 事件并路由到 waiting run（语义与 Worker 一致）。"""
    return success(await event_worker.scan_pending_events_once(session, limit=limit))


@router.get("/sessions/{session_id}/timeline")
async def session_timeline(session_id: str, limit: int = 500, session: AsyncSession = Depends(get_session)):
    """会话时间线：消息 / 工具调用 / run 状态迁移的 append-only 完整记录。

    session 保存消息和工具调用完整记录，可跨多次 run 延续。
    """
    from app.repositories import session_repo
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
async def dingtalk_status():
    """钉钉 Stream 运行时状态：连接态、入站计数、最后会话、错误信息。"""
    from app.services import dingtalk_stream
    return success(dingtalk_stream.client.status)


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
    actor_ref, request_id = _ctx(request)
    cfg = await chat_repo.save_dingtalk_allowlist(
        session, user_ids=body.user_ids, chat_ids=body.chat_ids,
        allow_all=body.allow_all, actor_ref=actor_ref, request_id=request_id,
    )
    return success({**cfg, "env_allow_all": app_settings.dingtalk_allow_all_users})


@router.get("/artifacts/{artifact_id}")
async def get_artifact(artifact_id: str, session: AsyncSession = Depends(get_session)):
    out = await chat_repo.get_artifact(session, artifact_id)
    if out is None:
        raise NotFoundError()
    return success(out)


@router.get("/artifacts")
async def list_artifacts(run_id: str = "", session: AsyncSession = Depends(get_session)):
    return success({"artifacts": await chat_repo.list_artifacts(session, run_id)})


@router.get("/metrics")
async def get_metrics():
    return success(metrics.snapshot())


@router.get("/runs/{run_key}/timeline")
async def get_run_timeline(
    run_key: str, limit: int = 500, session: AsyncSession = Depends(get_session),
):
    """运行级回放：按 event_id / 工作流 run_id / session_id 聚合全部步骤。"""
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
