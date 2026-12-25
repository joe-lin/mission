"""审计哈希链归档、WORM 校验与安全告警演练（§7.1 P2 ② / §6.3）。

- 归档前必须全量校验哈希链与 version 递增，任一异常即 fail-closed，不产出归档；
- 归档产出自包含 JSONL + manifest.json（含文件 sha256、链首尾哈希、version 区间），
  不删除 audit_log 行（WORM 禁改）；
- 告警规则真源在 backend/logwatch/alert_rules.yaml，供 logwatch 与演练共用。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select, text

from app.core import policy
from app.core.audit_hash import CHAIN_FIELDS, compute_row_hash, verify_audit_chain

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ALERT_RULES_FILE = BACKEND_ROOT / "logwatch" / "alert_rules.yaml"


class AuditChainError(RuntimeError):
    """审计哈希链或 WORM 状态异常（fail-closed）。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_alert_rules(path: Path | None = None) -> list[dict[str, Any]]:
    data = policy.load_yaml(path or ALERT_RULES_FILE)
    return [r for r in (data.get("rules") or []) if isinstance(r, dict)]


def match_alert_rules(line: str, *, rules: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """按规则集匹配安全告警（大小写不敏感，返回命中规则列表）。"""
    text_line = str(line or "")
    hits: list[dict[str, Any]] = []
    for rule in (rules if rules is not None else load_alert_rules()):
        rid = str(rule.get("id") or "")
        patterns = rule.get("patterns") or []
        if any(re.search(str(p), text_line, re.IGNORECASE) for p in patterns):
            hits.append({"id": rid, "severity": str(rule.get("severity") or "high")})
    return hits


def build_alert_event(rule_id: str, detail: str, *, service: str = "mission-audit", host: str = "") -> dict[str, Any]:
    """生成与 logwatch.collector.build_event 同形状的安全告警事件。"""
    from logwatch.collector import build_event, fingerprint, redact

    clean_detail = redact(detail)
    fp = fingerprint(service, f"security-alert:{rule_id}:{clean_detail[:120]}")
    return {
        **build_event(
            service=service, line=clean_detail, fp=fp, count=1,
            first_seen=_now(), last_seen=_now(),
            severity="critical" if rule_id in ("audit_chain_broken", "audit_write_failed") else "error",
            host=host,
        ),
        "type": "security.alert",
        "rule_id": rule_id,
        "event_id": f"security-{rule_id}-{fp[:12]}",
    }


async def worm_trigger_status(session) -> dict[str, bool]:
    """检测 DB 级禁 UPDATE/DELETE 触发器是否安装。"""
    dialect = session.get_bind().dialect.name.lower()
    if dialect.startswith("sqlite"):
        result = await session.execute(text("SELECT name FROM sqlite_master WHERE type='trigger'"))
        names = {str(r[0]) for r in result.all()}
    else:
        result = await session.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"))
        names = {str(r[0]) for r in result.all()}
    return {
        "no_update": "trg_audit_log_no_update" in names,
        "no_delete": "trg_audit_log_no_delete" in names,
    }


def _serialize(row) -> dict[str, Any]:
    return {k: getattr(row, k, None) for k in ("id", *CHAIN_FIELDS, "prev_hash", "row_hash")}


async def verify_and_archive(
    session, *, archive_dir: str | Path, before_id: int = 0,
    cutoff: str = "", max_rows: int = 100000,
) -> dict[str, Any]:
    """全量验链后归档指定区间；链断裂或 WORM 触发器缺失即拒绝归档。"""
    ok, errors = await verify_audit_chain(session)
    triggers = await worm_trigger_status(session)
    if not ok or not (triggers["no_update"] and triggers["no_delete"]):
        if not triggers["no_update"] or not triggers["no_delete"]:
            errors.append("WORM 触发器缺失")
        raise AuditChainError("; ".join(errors))

    from models.audit_log import AuditLog

    stmt = select(AuditLog).order_by(AuditLog.id)
    if before_id > 0:
        stmt = stmt.where(AuditLog.id <= before_id)
    if cutoff:
        stmt = stmt.where(AuditLog.occurred_at < cutoff)
    stmt = stmt.limit(max_rows)
    rows = (await session.execute(stmt)).scalars().all()
    if not rows:
        return {"archived": 0, "files": []}

    out_dir = Path(archive_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    first_id, last_id = int(rows[0].id), int(rows[-1].id)
    jsonl_path = out_dir / f"audit-{first_id:012d}-{last_id:012d}.jsonl"
    lines: list[str] = []
    for item in rows:
        lines.append(json.dumps(_serialize(item), ensure_ascii=False, sort_keys=True, default=str))
    content = "\n".join(lines) + "\n"
    jsonl_path.write_text(content, encoding="utf-8")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    manifest = {
        "created_at_utc": _now(),
        "rows": len(rows),
        "first_id": first_id,
        "last_id": last_id,
        "first_version": int(rows[0].version),
        "last_version": int(rows[-1].version),
        "first_prev_hash": str(rows[0].prev_hash or ""),
        "last_row_hash": str(rows[-1].row_hash or ""),
        "jsonl_sha256": digest,
        "worm_triggers": triggers,
        "chain_valid": True,
    }
    manifest_path = jsonl_path.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "archived": len(rows),
        "files": [str(jsonl_path), str(manifest_path)],
        "manifest": manifest,
    }


async def alert_drill(
    session, *, url: str = "", token: str = "", host: str = "",
) -> dict[str, Any]:
    """演练：内存篡改一条审计行 → 验链检出 → 产出安全告警事件并按配置投递。"""
    ok, errors = await verify_audit_chain(session)
    if not ok:
        return {"detected": True, "reason": "existing_chain_broken", "errors": errors, "event": None}

    from models.audit_log import AuditLog

    row = (await session.execute(
        select(AuditLog).order_by(AuditLog.id.desc()).limit(1)
    )).scalars().first()
    if row is None:
        return {"detected": False, "reason": "empty_audit_log", "event": None}
    tampered = _serialize(row)
    tampered["after_json"] = '{"drill": "tampered"}'
    if compute_row_hash(tampered, str(row.prev_hash or "")) == str(row.row_hash or ""):
        return {"detected": False, "reason": "hash_collision", "event": None}
    errors = [f"id={row.id} row_hash 不匹配（演练）"]
    event = build_alert_event("audit_chain_broken", "; ".join(errors), host=host)
    sent = None
    if url:
        from logwatch.sender import post_event
        result = post_event(url, token, event, retries=1)
        sent = {"ok": result.ok, "status": result.status, "error": result.error}
    return {"detected": True, "reason": "simulated_tamper", "errors": errors, "event": event, "sent": sent}
