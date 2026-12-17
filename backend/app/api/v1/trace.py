"""复盘分析 API：查询「用户需求→意图→工具/技能调用」链路埋点，并标记 goodcase/badcase。

数据由 agent_chat_service 在每次 chat 请求结束时写入 audit_log（append-only）。
标记写成 action=case_label 快照，保留改标历史。所有读取按 actor_ref 隔离。
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.responses import success
from app.repositories import audit_repo
from app.services import chain_trace_service as trace_svc
from dependencies import get_session

router = APIRouter(prefix="/trace", tags=["trace"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


def _scope_actor(request: Request, client_id: str = "") -> str:
    """案例标记的作用域。

    登录用户用服务端 actor_ref；未登录时用前端持久化 client_id 派生稳定标识，
    否则 server_actor_ref 的匿名标识每请求都变，标记写入后无法回读。
    """
    actor = server_actor_ref(request)
    if actor.startswith("anon-") and client_id:
        return "anon-" + hashlib.sha256(client_id.encode()).hexdigest()[:12]
    return actor


class CaseLabelIn(BaseModel):
    label: str = Field(pattern=r"^(goodcase|badcase)$")
    note: str = Field(default="", max_length=1000)
    message: str = Field(default="", max_length=2000)
    intent_name: str = Field(default="", max_length=128)
    skill_names: list[str] = Field(default_factory=list)
    client_id: str = Field(default="", max_length=128)


@router.get("/chains")
async def list_chains(
    request: Request,
    trace_id: str = "",
    action: str = "chat_chain_summary",
    since: str = "",
    until: str = "",
    client_id: str = "",
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
):
    """列出链路汇总（skill_invocation 也可通过 action 参数查询），附带当前案例标记。"""
    actor_ref = _scope_actor(request, client_id)
    rows = await audit_repo.list_chain_traces(
        session, action=action, trace_id=trace_id, actor_ref=actor_ref,
        since=since, until=until, limit=max(1, min(limit, 500)),
    )
    trace_ids = [r.target_id for r in rows]
    labels = await audit_repo.latest_case_labels(
        session, actor_ref=actor_ref, trace_ids=trace_ids, limit=max(len(trace_ids), 1) * 2,
    )
    items = []
    for r in rows:
        payload = audit_repo.payload_of(r)
        tid = str(r.target_id or "")
        mark = labels.get(tid)
        items.append({
            "id": r.id, "action": r.action, "occurred_at": r.occurred_at,
            "trace_id": tid, "actor_ref": r.actor_ref,
            "request_id": r.request_id, "payload": payload,
            "case_label": mark.get("label") if mark else "",
            "case_note": mark.get("note", "") if mark else "",
        })
    return success({"items": items, "total": len(items)})


@router.get("/cases")
async def list_cases(
    request: Request,
    label: str = "",
    client_id: str = "",
    limit: int = 200,
    session: AsyncSession = Depends(get_session),
):
    """案例库：列出已标记的链路（按 label 过滤），含标记快照与链路摘要。"""
    actor_ref = _scope_actor(request, client_id)
    rows = await audit_repo.list_case_labels(
        session, actor_ref=actor_ref, label=label, limit=max(1, min(limit, 500)),
    )
    items = [
        {"trace_id": str(r.target_id or ""), "occurred_at": r.occurred_at,
         "actor_ref": r.actor_ref, "label": audit_repo.payload_of(r).get("label", ""),
         "payload": audit_repo.payload_of(r)}
        for r in rows
    ]
    counts = {"all": len(items),
              "goodcase": sum(1 for i in items if i["label"] == "goodcase"),
              "badcase": sum(1 for i in items if i["label"] == "badcase")}
    return success({"items": items, "total": len(items), "counts": counts})


@router.put("/chains/{trace_id}/case")
async def mark_case(
    trace_id: str, body: CaseLabelIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """标记一条链路为 goodcase/badcase（append-only，保留历史）。"""
    actor_ref = _scope_actor(request, body.client_id)
    _, req_id = _ctx(request)
    await trace_svc.write_case_label(
        session, trace_id=trace_id, label=body.label, note=body.note,
        message=body.message, intent_name=body.intent_name,
        skill_names=body.skill_names, actor_ref=actor_ref, request_id=req_id,
    )
    await session.commit()
    return success({"trace_id": trace_id, "label": body.label})


@router.get("/chains/{trace_id}/case")
async def get_case(
    trace_id: str, request: Request, client_id: str = "",
    session: AsyncSession = Depends(get_session),
):
    """取一条链路的当前标记。"""
    actor_ref = _scope_actor(request, client_id)
    labels = await audit_repo.latest_case_labels(
        session, actor_ref=actor_ref, trace_ids=[trace_id], limit=10,
    )
    mark = labels.get(trace_id)
    return success({"trace_id": trace_id, "case": mark or None})


@router.get("/chains/{trace_id}")
async def get_chain(
    trace_id: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    """按 trace_id 回放一次请求的完整链路（汇总 + 技能/意图/工具行）。"""
    actor_ref, _ = _ctx(request)
    rows = await audit_repo.list_trace_rows(session, trace_id)
    # 按用户隔离：只返回属于当前用户的行（系统默认空 actor_ref 也可见）。
    if actor_ref:
        rows = [r for r in rows if (r.actor_ref or "") in ("", actor_ref)]
    items = [
        {"id": r.id, "action": r.action, "target_type": r.target_type,
         "occurred_at": r.occurred_at, "actor_ref": r.actor_ref,
         "payload": audit_repo.payload_of(r)}
        for r in rows
    ]
    return success({"trace_id": trace_id, "items": items, "total": len(items)})
