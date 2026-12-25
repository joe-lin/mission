"""审计分区 TTL 归档与告警入口（§7.1 P2 ⑤）。

用法：
    python3 scripts/audit_retention.py --dir /var/lib/mission/audit-archive --dry-run
    python3 scripts/audit_retention.py --dir /var/lib/mission/audit-archive --apply \
        --alert-url https://mission.example/api/v1/sources/webhook/ingest --token "$LOGWATCH_TOKEN"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.audit_archive import AuditChainError
from app.core.audit_retention import prune_expired_heartbeats, run_retention
from models import AsyncSessionFactory


async def _main(args) -> int:
    async with AsyncSessionFactory() as s:
        try:
            result = await run_retention(
                s, archive_dir=args.dir, apply=args.apply,
                alert_url=args.alert_url, alert_token=args.token, host=args.host,
            )
            if args.apply and args.prune_heartbeats:
                result["heartbeats_pruned"] = await prune_expired_heartbeats(s)
                await s.commit()
        except AuditChainError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, **{k: v for k, v in result.items() if k != "manifest"}}, ensure_ascii=False))
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Mission audit retention / partition archive")
    parser.add_argument("--dir", default="", help="归档目录（默认读 AUDIT_ARCHIVE_DIR）")
    parser.add_argument("--apply", action="store_true", help="执行归档（默认 dry-run）")
    parser.add_argument("--prune-heartbeats", action="store_true", help="同时清理过期 service_heartbeat")
    parser.add_argument("--alert-url", default="", help="验链失败时投递告警的 webhook")
    parser.add_argument("--token", default="", help="webhook token")
    parser.add_argument("--host", default="", help="主机名标签")
    args = parser.parse_args()
    if not args.dir:
        import os
        args.dir = os.getenv("AUDIT_ARCHIVE_DIR", "")
    return asyncio.run(_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
