"""事件源插件入站端点：POST /api/v1/sources/{source}/ingest。

外部系统归一化后写入 event 表（append-only），按落库分流规则匹配 agent，
每个环节写入 event_action_log。幂等由全局 event_id 保证。
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.responses import success
from app.repositories import event_action_repo, event_repo, event_route_rule_repo
from app.sources import normalize as normalize_event
from app.services import event_worker, rule_extensions

router = APIRouter(prefix="/sources", tags=["event-sources"])

# 生命周期事件是判据而非任务：只更新 resolved，不分派 agent。
# closed（issue/PR）即结案；reopened 表示问题重现，当任务分派 agent 重新处理。
_LIFECYCLE_MARKERS = {"issues.closed", "pull_request.closed"}


def is_lifecycle_marker(source: str, ev_type: str) -> bool:
    return source == "github" and str(ev_type) in _LIFECYCLE_MARKERS


def _ctx_actor(request: Request, source: str = "") -> str:
    # 事件源身份由服务端按入站路径派生，不采信 x-actor-ref 自报值
    return f"svc:{str(source or 'webhook').strip() or 'webhook'}"


@router.post("/{source}/ingest")
async def ingest(
    source: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    # 保留原始 body 字节供插件验签。
    import base64
    import urllib.parse
    raw = await request.body()
    try:
        body = json.loads(raw) if raw else {}
    except (ValueError, UnicodeDecodeError):
        try:
            form = urllib.parse.parse_qs(raw.decode("utf-8", errors="replace"))
            payload = form.get("payload", [""])[0]
            body = json.loads(payload) if payload else {}
        except (ValueError, KeyError):
            body = {}
    headers = {k.lower(): v for k, v in request.headers.items()}
    if raw:
        headers["_raw_body_b64"] = base64.b64encode(raw).decode("ascii")
    try:
        events = normalize_event(source, headers=headers, body=body)
    except ValueError as exc:
        from app.core.errors import ValidationError
        raise ValidationError(str(exc)) from exc

    out = []
    for ev in events:
        event_id = ev.event_id
        existing = await event_repo.get_event(session, event_id)
        if existing is not None:
            out.append({"event_id": event_id, "status": "duplicate"})
            continue
        payload = dict(ev.extra or {}) if hasattr(ev, "extra") else {}
        # NormalizedEvent.detail/summary 不在 extra 里；补进 payload 供 Agent 资料文件读取。
        if getattr(ev, "detail", None):
            payload.setdefault("detail", ev.detail)
        if getattr(ev, "summary", None):
            payload.setdefault("summary", ev.summary)
        # rules.json 扩展：写入合并键与跳数，内核据此合并同事件/熔断。
        ext = rule_extensions.match(source, ev.type)
        defaults = rule_extensions.defaults()
        _probe = type("_Probe", (), {
            "source": source, "type": ev.type, "subject": ev.subject,
            "payload_json": json.dumps(payload, ensure_ascii=False) if payload else None,
        })()
        dedupe_key = rule_extensions.compute_dedupe_key(_probe, ext)
        graph_hops = int(request.headers.get("X-Mission-Hops", "0") or 0) if hasattr(request, "headers") else 0

        # PR→issue 关联：从 Closes #N 解析出的 closes_issue，找到对应 issue 事件建立 parent 关系。
        parent_event_id = ""
        closes_issue = payload.get("closes_issue")
        if source == "github" and closes_issue:
            key = f"github:issues:{payload.get('repo','')}:{closes_issue}"
            related = await event_repo.find_pending_by_dedupe(session, key, window_s=86400)
            if related:
                parent_event_id = related[0].event_id

        # 同一对象（issue/PR）的状态变化合并到原事件：更新原事件状态 + 时间线打点，
        # 不再新建一条独立事件。窗口由 rules.json 的 dedupe.window_s 控制（默认 24h）。
        window_s = int((ext.get("dedupe") or {}).get("window_s") or defaults.get("dedupe_window_s") or 86400)
        # 只对 GitHub issue/PR 做状态合并；通用 webhook 事件各自独立。
        peers = (await event_repo.find_pending_by_dedupe(session, dedupe_key, window_s=window_s)
                 if dedupe_key and source == "github" else [])
        if peers:
            original = peers[0]
            await event_action_repo.record(
                session, event_id=original.event_id, action="state_change",
                actor_type="webhook", actor_ref=_ctx_actor(request, source), status="succeeded",
                detail={
                    "from_event": event_id, "type": ev.type, "subject": ev.subject,
                    "action": payload.get("action", ""),
                },
                request_id=event_id,
            )
            if ev.type.endswith(".closed"):
                await event_repo.set_status(session, original.event_id, "done", resolved=1)
                await event_action_repo.record(
                    session, event_id=original.event_id, action="resolve", status="succeeded",
                    detail={"closed": True, "via": "state_change", "source_event": event_id},
                    request_id=event_id,
                )
            elif ev.type.endswith(".reopened"):
                await event_repo.set_status(session, original.event_id, "pending", resolved=0)
                await event_action_repo.record(
                    session, event_id=original.event_id, action="reopen", status="succeeded",
                    detail={"resolved": 0, "via": "state_change", "source_event": event_id},
                    request_id=event_id,
                )
            out.append({
                "event_id": original.event_id, "status": "merged",
                "dispatched": False, "lifecycle_marker": True,
                "merged_from": event_id, "new_event": False,
            })
            continue

        stored = await event_repo.append_event(
            session, event_id=event_id, source=source, type=ev.type,
            subject=ev.subject, link=ev.link or "",
            tx=getattr(ev, "summary", "") or ev.subject,
            payload=payload,
            actor_ref=_ctx_actor(request, source), request_id=event_id,
            dedupe_key=dedupe_key, graph_hops=graph_hops,
            parent_event_id=parent_event_id,
        )
        await event_action_repo.record(
            session, event_id=event_id, action="ingest",
            actor_type="webhook", actor_ref=_ctx_actor(request, source),
            status="succeeded",
            detail={"source": source, "type": ev.type, "subject": ev.subject},
            request_id=event_id,
        )
        if parent_event_id:
            await event_action_repo.record(
                session, event_id=event_id, action="linked",
                actor_type="webhook", actor_ref=_ctx_actor(request, source),
                status="succeeded",
                detail={"closes_issue": closes_issue, "parent_event_id": parent_event_id},
                request_id=event_id,
            )
        lifecycle_marker = is_lifecycle_marker(source, ev.type)
        dispatched = False
        if source == "github" and ev.type == "issues.reopened":
            # 重新打开 = 问题重现：先清掉此前的 resolved 标记，再当任务分派。
            await event_repo.set_status(session, event_id, "pending", resolved=0)
            await event_action_repo.record(
                session, event_id=event_id, action="reopen",
                status="succeeded", detail={"resolved": 0}, request_id=event_id,
            )
        if lifecycle_marker:
            await event_repo.set_status(session, event_id, "done", resolved=1)
            await event_action_repo.record(
                session, event_id=event_id, action="resolve",
                status="succeeded", detail={"closed": True, "type": ev.type},
                request_id=event_id,
            )
        else:
            dispatched = await _dispatch_to_agent(
                session, source, ev, event_id, actor_ref=_ctx_actor(request, source),
            )
        out.append({
            "event_id": event_id, "status": stored.status,
            "dispatched": dispatched, "lifecycle_marker": lifecycle_marker,
            "new_event": True,
        })
    await session.commit()
    event_worker.notify()
    return success({"source": source, "events": out})


async def _dispatch_to_agent(
    session: AsyncSession, source: str, ev, event_id: str, *, actor_ref: str = "",
) -> bool:
    """按落库规则匹配 agent 并打点；无匹配规则则保持 pending 等人工处理。"""
    rule = await event_route_rule_repo.match(
        session, source=source, event_type=ev.type,
    )
    if rule is None:
        await event_action_repo.record(
            session, event_id=event_id, action="route", status="skipped",
            detail={"source": source, "type": ev.type, "reason": "no_matching_rule"},
        )
        return False
    rule_snapshot = {
        "id": rule.id, "source": rule.source, "types": rule.types_json,
        "priority": rule.priority, "target_agent_id": rule.target_agent_id,
        "target_mode": rule.target_mode,
    }
    await event_action_repo.record(
        session, event_id=event_id, action="route", status="succeeded",
        detail=rule_snapshot,
    )
    # 保持 pending：由 event_worker.claim_pending_events 认领后才置 processing，
    # 这里若提前改 processing，worker 永远抢不到，事件会卡死无人执行。
    await event_repo.set_status(session, event_id, "pending", agent_id=rule.target_agent_id)
    await event_action_repo.record(
        session, event_id=event_id, action="dispatch", status="started",
        actor_ref=actor_ref,
        detail={
            "agent_id": rule.target_agent_id, "mode": rule.target_mode,
            "group_id": rule.target_group_id, "rule": rule_snapshot,
        },
        request_id=event_id,
    )
    return True
