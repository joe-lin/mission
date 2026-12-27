"""定时器（Timers）：follow-up 一次性 / schedule 周期（零新增表）。

事实源是 audit_log 的 append-only 投影（target_type='timer'）：
- timer_set：新建/更新/取消暂停/恢复（同 timer_id 后行覆盖前行；paused=true 表示已取消但保留配置）；
- timer_cancel：删除（后行覆盖即视为不存在）；
- timer_fired：一次性触发完成；周期触发时推进 next_due_at 写 timer_set 新行。

到期调度由 event_worker 的 scheduler_loop 扫描：把到期 timer 转成 event_log
pending 事件（event_id 幂等）+ outbox(timer_fired) task，走统一 inbox/worker 链路。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.repositories import audit_repo
from models.audit_log import AuditLog

logger = get_logger()

TARGET_TYPE = "timer"
VALID_KINDS = ("follow_up", "schedule")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00").replace(" ", "T"))
    except (ValueError, TypeError):
        return None
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc)


def _fmt(value: str | None) -> str:
    """把任意 due_at（ISO 带 Z / 标准空格格式）归一到项目标准 UTC 时间戳。

    兼容历史数据里带 T/.000Z 的 ISO 串；新数据前端已按标准格式写入，此函数
    幂等。用于事件/文本拼接，避免详情正文混入两种时间格式。
    """
    dt = _parse(value)
    if not dt:
        return str(value or "")
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _dump(row: AuditLog) -> dict[str, Any]:
    data = json.loads(row.after_json or "{}")
    return {
        "timer_id": str(row.target_id or ""),
        "status": str(row.action or ""),
        # 创建者归属取自 audit_log 行级 actor_ref（方案 B：timer 触发事件归属创建它的用户）。
        "created_by": str(row.actor_ref or ""),
        "kind": str(data.get("kind") or "follow_up"),
        "due_at": str(data.get("due_at") or ""),
        "next_due_at": str(data.get("next_due_at") or ""),
        "interval_s": int(data.get("interval_s") or 0),
        "event_id": data.get("event_id"),
        "prompt": str(data.get("prompt") or ""),
        "at": str(data.get("at") or ""),
        "run_id": str(data.get("run_id") or ""),
        "workflow_id": str(data.get("workflow_id") or ""),
        "paused": bool(data.get("paused", False)),
    }


async def set_timer(
    session: AsyncSession,
    *,
    timer_id: str,
    kind: str,
    due_at: str,
    prompt: str = "",
    event_id: int | None = None,
    interval_s: int = 0,
    run_id: str = "",
    workflow_id: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> dict:
    """新建或更新定时器（后行覆盖前行）。"""
    if kind not in VALID_KINDS:
        raise ValueError(f"kind 必须是 {'/'.join(VALID_KINDS)} 之一")
    if not _parse(due_at):
        raise ValueError("due_at 不是合法 ISO 时间")
    if kind == "schedule" and interval_s <= 0:
        raise ValueError("schedule 必须提供 interval_s > 0")

    after = {
        "kind": kind, "due_at": due_at, "next_due_at": due_at,
        "interval_s": int(interval_s), "event_id": event_id,
        "prompt": str(prompt or "")[:2000], "at": _now(),
        "run_id": str(run_id or ""), "workflow_id": str(workflow_id or ""),
        "paused": False,
    }
    await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "timer_set",
        "target_type": TARGET_TYPE,
        "target_id": str(timer_id),
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id,
    })
    return {"timer_id": str(timer_id), **after, "status": "timer_set"}


async def advance_due_at(
    session: AsyncSession, *, timer_id: str, next_due_at: str,
    event_id: int | None = None, actor_ref: str = "", request_id: str = "",
) -> dict:
    """周期定时器触发后推进下次到期时间（追加 set 行覆盖，不改历史）。"""
    timers = await list_timers(session)
    current = next((t for t in timers if t["timer_id"] == timer_id), None) or {}
    after = {
        "kind": str(current.get("kind") or "schedule"),
        "due_at": str(current.get("due_at") or next_due_at),
        "next_due_at": next_due_at,
        "interval_s": int(current.get("interval_s") or 0),
        "event_id": current.get("event_id"),
        "prompt": str(current.get("prompt") or ""),
        "at": _now(),
        "run_id": str(current.get("run_id") or ""),
        "workflow_id": str(current.get("workflow_id") or ""),
        "paused": bool(current.get("paused", False)),
    }
    await audit_repo.insert_audit(session, {
        "event_id": after.get("event_id"),
        "action": "timer_set",
        "target_type": TARGET_TYPE,
        "target_id": str(timer_id),
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        # 周期推进沿用创建者，防止推进一次后归属丢失。
        "actor_ref": actor_ref or current.get("created_by", ""), "request_id": request_id,
    })
    return {"timer_id": str(timer_id), "next_due_at": next_due_at}


async def latest_timer_set(session: AsyncSession, timer_id: str) -> dict | None:
    """读取 timer 最新一行（含 cancel/fired），用于归属校验。"""
    row = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == TARGET_TYPE,
            AuditLog.target_id == str(timer_id),
            AuditLog.action == "timer_set",
        ).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    return _dump(row) if row is not None else None


async def _check_owner(session: AsyncSession, timer_id: str, actor_ref: str) -> None:
    """用户隔离：只要该用户曾创建/更新过这个 timer 就允许操作。

    不能用最新一行的 created_by 判断——历史周期推进曾用 "server" 覆盖归属，
    那之后连原创建者都删不掉（前端还静默失败）。老数据全为空归属则保持兼容放行。
    """
    # 未登录时为请求级 anon-<hash>，每次请求都不同，不作为归属约束。
    if not actor_ref or actor_ref.startswith("anon-"):
        return
    rows = (await session.execute(
        select(AuditLog.actor_ref).where(
            AuditLog.target_type == TARGET_TYPE,
            AuditLog.target_id == str(timer_id),
            AuditLog.action == "timer_set",
        )
    )).scalars().all()
    owners = {str(r or "") for r in rows}
    if owners - {""} and actor_ref not in owners:
        raise ValueError("只能取消自己创建的自动化任务")


async def _set_paused(
    session: AsyncSession, *, timer_id: str, paused: bool,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """追加 timer_set 行切换取消/恢复状态，保留原有配置与归属。"""
    await _check_owner(session, timer_id, actor_ref)
    current = await latest_timer_set(session, timer_id)
    if current is None:
        raise ValueError("自动化任务不存在或已被删除")
    due_at = str(current.get("due_at") or "")
    next_due_at = str(current.get("next_due_at") or due_at)
    if not paused and current.get("kind") == "schedule":
        # 暂停期间错过的到期点不补触发，恢复后对齐到下一个未来周期。
        interval_s = int(current.get("interval_s") or 0)
        now = datetime.now(timezone.utc)
        dt = _parse(next_due_at) or _parse(due_at)
        if dt and interval_s > 0 and dt <= now:
            step = timedelta(seconds=interval_s)
            while dt <= now:
                dt += step
            next_due_at = dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    after = {
        "kind": str(current.get("kind") or "follow_up"),
        "due_at": due_at,
        "next_due_at": next_due_at,
        "interval_s": int(current.get("interval_s") or 0),
        "event_id": current.get("event_id"),
        "prompt": str(current.get("prompt") or ""),
        "at": _now(),
        "run_id": str(current.get("run_id") or ""),
        "workflow_id": str(current.get("workflow_id") or ""),
        "paused": paused,
    }
    await audit_repo.insert_audit(session, {
        "event_id": after.get("event_id"),
        "action": "timer_set",
        "target_type": TARGET_TYPE,
        "target_id": str(timer_id),
        "occurred_at": _now(),
        "before_json": json.dumps({"status": "paused" if current.get("paused") else "active"}, ensure_ascii=False),
        "after_json": json.dumps(after, ensure_ascii=False),
        "actor_ref": actor_ref or str(current.get("created_by") or ""),
        "request_id": request_id,
    })
    return {
        "timer_id": str(timer_id),
        "status": "cancelled" if paused else "active",
        "paused": paused,
        **after,
    }


async def pause_timer(
    session: AsyncSession, *, timer_id: str,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """取消（暂停）定时任务：保留配置，到期扫描不再触发，可恢复。"""
    return await _set_paused(
        session, timer_id=timer_id, paused=True,
        actor_ref=actor_ref, request_id=request_id,
    )


async def resume_timer(
    session: AsyncSession, *, timer_id: str,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """恢复已取消的定时任务。"""
    return await _set_paused(
        session, timer_id=timer_id, paused=False,
        actor_ref=actor_ref, request_id=request_id,
    )


async def cancel_timer(
    session: AsyncSession, *, timer_id: str, event_id: int | None = None,
    actor_ref: str = "", request_id: str = "",
) -> dict:
    """删除定时器（追加 cancel 行，后行覆盖即不再存在）。"""
    await _check_owner(session, timer_id, actor_ref)
    await audit_repo.insert_audit(session, {
        "event_id": event_id,
        "action": "timer_cancel",
        "target_type": TARGET_TYPE,
        "target_id": str(timer_id),
        "occurred_at": _now(),
        "before_json": json.dumps({}, ensure_ascii=False),
        "after_json": json.dumps({"timer_id": str(timer_id), "at": _now()}, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id,
    })
    return {"timer_id": str(timer_id), "status": "cancelled"}


async def list_timers(
    session: AsyncSession, *, event_id: int | None = None,
    actor_ref: str | None = None,
) -> list[dict]:
    """列出活跃定时器；每个 timer_id 只取最新一行，cancel/fired 视为不活跃。

    actor_ref 非空时只返回该用户创建的 timer（用户隔离）；为空时返回全部，
    供 worker 到期扫描（due_timers）使用——定时任务不因用户隔离而漏触发。
    """
    stmt = select(AuditLog).where(AuditLog.target_type == TARGET_TYPE)
    if actor_ref is not None:
        stmt = stmt.where(AuditLog.actor_ref == actor_ref)
    rows = (await session.execute(
        stmt.order_by(AuditLog.id.desc())
    )).scalars().all()
    seen: set[str] = set()
    out: list[dict] = []
    for row in rows:
        tid = str(row.target_id or "")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        if row.action not in ("timer_set",):
            continue
        data = _dump(row)
        if event_id is not None and data.get("event_id") != event_id:
            continue
        out.append(data)
    return out


async def due_timers(session: AsyncSession, *, now: datetime | None = None) -> list[dict]:
    """扫描到期定时器（next_due_at <= now，跳过已取消/暂停的任务）。"""
    now = now or datetime.now(timezone.utc)
    return [
        t for t in await list_timers(session)
        if not t.get("paused")
        and (d := _parse(t.get("next_due_at") or t.get("due_at"))) is not None and d <= now
    ]


async def dispatch_due_timers(session: AsyncSession) -> dict:
    """把到期 timer 转成 inbox 事件 + outbox task（同一事实源驱动）。

    用 event_id='timer:fire:{timer_id}:{due}' 保证同一到期点只入队一次。
    """
    from app.repositories import event_repo
    from app.services import outbox_service

    due = await due_timers(session)
    queued = 0
    for timer in due:
        timer_id = timer["timer_id"]
        due_at = str(timer.get("next_due_at") or timer.get("due_at") or "")
        event_id = timer.get("event_id") or f"timer:fire:{timer_id}:{due_at}"
        # 方案 B：触发事件归属创建该 timer 的用户，事件箱才能按 actor_ref 隔离看到。
        # 无创建者（老数据/系统 timer）时回落空串，保持全局可见兼容旧行为。
        owner = str(timer.get("created_by") or "")

        # 写 inbox 事件（幂等：重复 event_id 返回 dropped）
        if event_id:
            await event_repo.append_event(
                session, event_id=event_id, source="timer", type="timer.fired",
                subject=timer_id,
                tx=f"定时器触发：{timer_id} · {timer.get('prompt', '')[:40]}",
                payload={
                    "status": "done", "session_id": f"timer:{timer_id}",
                    # 用户创建 timer 时填写的任务内容属于本机指令，随事件传给 worker，
                    # 否则 Agent 只拿到泛化的「分析事件」文案，不会执行真正的定时任务。
                    "timer_prompt": str(timer.get("prompt") or ""),
                },
                actor_ref=owner, request_id="",
            )

        # 登记 worker task（topic=timer_fired）
        await outbox_service.enqueue(
            session, topic="timer_fired", task_id=event_id,
            payload_data={
                "timer_id": timer_id, "due_at": due_at,
                "prompt": timer.get("prompt", ""),
                "run_id": timer.get("run_id", ""),
                "workflow_id": timer.get("workflow_id", ""),
                "created_by": owner,
            },
            idempotency_key=event_id, event_id=event_id,
            actor_ref=owner, request_id="",
        )
        queued += 1
    if queued:
        await session.commit()
    return {"due": len(due), "queued": queued}
