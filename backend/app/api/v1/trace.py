"""复盘分析 API：查询「用户需求→意图→工具/技能调用」链路埋点。

数据由 agent_chat_service 在每次 chat 请求结束时写入 audit_log（append-only）。
本路由只做读取，按 actor_ref 隔离，不改动任何事实源。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.responses import success
from app.repositories import audit_repo
from dependencies import get_session

router = APIRouter(prefix="/trace", tags=["trace"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


@router.get("/chains")
async def list_chains(
    request: Request,
    trace_id: str = "",
    action: str = "chat_chain_summary",
    since: str = "",
    until: str = "",
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
):
    """列出链路汇总（skill_invocation 也可通过 action 参数查询）。"""
    actor_ref, _ = _ctx(request)
    rows = await audit_repo.list_chain_traces(
        session, action=action, trace_id=trace_id, actor_ref=actor_ref,
        since=since, until=until, limit=max(1, min(limit, 500)),
    )
    items = [
        {"id": r.id, "action": r.action, "occurred_at": r.occurred_at,
         "trace_id": r.target_id, "actor_ref": r.actor_ref,
         "request_id": r.request_id, "payload": audit_repo.payload_of(r)}
        for r in rows
    ]
    return success({"items": items, "total": len(items)})


@router.get("/chains/{trace_id}")
async def get_chain(
    trace_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """按 trace_id 回放一次请求的完整链路（汇总 + 技能/意图/工具行）。"""
    rows = await audit_repo.list_trace_rows(session, trace_id)
    items = [
        {"id": r.id, "action": r.action, "target_type": r.target_type,
         "occurred_at": r.occurred_at, "actor_ref": r.actor_ref,
         "payload": audit_repo.payload_of(r)}
        for r in rows
    ]
    return success({"trace_id": trace_id, "items": items, "total": len(items)})
