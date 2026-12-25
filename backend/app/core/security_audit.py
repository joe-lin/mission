"""安全审计统一写入（401/403、管理员操作、外发投递；§6.2 / §7.1 P2 ③）。

使用独立会话 best-effort 落 audit_log，绝不阻断主请求；
所有载荷经 audit_repo.insert_audit 统一脱敏并纳入哈希链。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.core.logging import get_logger


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


async def record_security_audit(
    *, action: str, target_type: str = "security", target_id: str = "",
    detail: dict[str, Any] | None = None, actor_ref: str = "",
    request_id: str = "", event_id: str | None = None,
) -> None:
    try:
        from app.repositories import audit_repo
        from models import AsyncSessionFactory

        async with AsyncSessionFactory() as s:
            await audit_repo.insert_audit(s, {
                "event_id": event_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id or request_id or "unknown",
                "occurred_at": _now(),
                "before_json": "{}",
                "after_json": json.dumps(detail or {}, ensure_ascii=False, default=str),
                "actor_ref": actor_ref or "",
                "request_id": request_id or "",
            })
            await s.commit()
    except Exception as exc:  # noqa: BLE001 - 审计写入失败不得影响主流程
        get_logger().warning("security audit write failed: %s: %s", type(exc).__name__, exc)
