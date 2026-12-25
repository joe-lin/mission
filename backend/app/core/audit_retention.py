"""审计留存、分区归档与告警（§6.3 / §7.1 P2 ⑤）。

- 分区口径：以 occurred_at（UTC 规范化字符串）按天/月逻辑分区，心跳已剥离至
  service_heartbeat（留存 heartbeat_retention_days 天）；
- 归档前置：全量验链 + WORM 触发器检查，任一失败即 fail-closed 并产出告警事件；
- 不删除 audit_log 行（DB WORM 禁改），归档仅产出 JSONL + manifest，物理清理由
  WORM 存储生命周期策略按 manifest 执行。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select, text

from app.core import audit_archive, policy
from app.core.audit_archive import AuditChainError
from app.core.audit_hash import verify_audit_chain
from models.audit_log import AuditLog


@dataclass(frozen=True)
class RetentionPlan:
    after_days: int
    cutoff: str
    before_id: int
    max_rows: int
    archive_dir: str
    heartbeat_retention_days: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


def build_plan(
    *, permissions: dict[str, Any] | None = None, archive_dir: str = "",
    now: datetime | None = None,
) -> RetentionPlan:
    cfg = (permissions or policy.load_permissions()).get("audit_retention") or {}
    days = int(cfg.get("archive_after_days") or 90)
    cutoff = (_now() if now is None else now) - timedelta(days=days)
    return RetentionPlan(
        after_days=days,
        cutoff=cutoff.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        before_id=0,
        max_rows=int(cfg.get("max_rows_per_archive") or 100000),
        archive_dir=str(archive_dir or ""),
        heartbeat_retention_days=int(cfg.get("heartbeat_retention_days") or 7),
    )


def _partition_key(occurred_at: str) -> str:
    return str(occurred_at or "")[:10].replace("-", "")


async def expired_rows(session, plan: RetentionPlan) -> list[AuditLog]:
    """取超过留存窗口的审计行（occurred_at 小于 cutoff）。"""
    stmt = (
        select(AuditLog)
        .where(AuditLog.occurred_at < plan.cutoff)
        .order_by(AuditLog.id)
        .limit(plan.max_rows)
    )
    return list((await session.execute(stmt)).scalars().all())


async def run_retention(
    session, *, permissions: dict[str, Any] | None = None,
    archive_dir: str = "", apply: bool = False,
    alert_url: str = "", alert_token: str = "", host: str = "",
) -> dict[str, Any]:
    """校验链 → 统计/归档过期分区 → 失败时产出安全告警。"""
    plan = build_plan(permissions=permissions, archive_dir=archive_dir)
    ok, errors = await verify_audit_chain(session)
    if not ok:
        event = audit_archive.build_alert_event("audit_chain_broken", "; ".join(errors), host=host)
        if alert_url:
            from logwatch.sender import post_event
            post_event(alert_url, alert_token, event, retries=1)
        raise AuditChainError("; ".join(errors))

    rows = await expired_rows(session, plan)
    partitions = sorted({_partition_key(r.occurred_at) for r in rows})
    result: dict[str, Any] = {
        "cutoff": plan.cutoff,
        "after_days": plan.after_days,
        "expired_rows": len(rows),
        "partitions": partitions,
        "applied": False,
        "files": [],
    }
    if not apply or not rows:
        return result

    if not plan.archive_dir:
        raise AuditChainError("AUDIT_ARCHIVE_DIR 未配置，拒绝归档（fail-closed）")
    arc = await audit_archive.verify_and_archive(
        session, archive_dir=Path(plan.archive_dir), cutoff=plan.cutoff,
        max_rows=plan.max_rows,
    )
    result["applied"] = True
    result["files"] = arc["files"]
    result["manifest"] = arc["manifest"]
    return result


async def prune_expired_heartbeats(session, *, now: datetime | None = None) -> int:
    """清理超过 heartbeat_retention_days 的旧心跳（可变表，允许 DELETE）。"""
    cfg = (policy.load_permissions()).get("audit_retention") or {}
    days = int(cfg.get("heartbeat_retention_days") or 7)
    cutoff = (_now() if now is None else now) - timedelta(days=days)
    res = await session.execute(
        text("DELETE FROM service_heartbeat WHERE published_at < :cutoff"),
        {"cutoff": cutoff.timestamp()},
    )
    return int(res.rowcount or 0)
