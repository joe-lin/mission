"""审计哈希链校验 / 归档 / 告警演练（§7.1 P2 ②）。

用法：
    python3 scripts/audit_chain_archive.py verify
    python3 scripts/audit_chain_archive.py archive --dir /var/lib/mission/audit-archive --before-id 100000
    python3 scripts/audit_chain_archive.py drill --url https://mission.example/api/v1/sources/webhook/ingest --token "$LOGWATCH_TOKEN"

链断裂、version 断档或 WORM 触发器缺失时以非零退出（fail-closed）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.audit_archive import AuditChainError, alert_drill, verify_and_archive
from app.core.audit_hash import verify_audit_chain
from models import AsyncSessionFactory


async def _verify(args) -> int:
    async with AsyncSessionFactory() as s:
        ok, errors = await verify_audit_chain(s)
        print(json.dumps({"ok": ok, "errors": errors}, ensure_ascii=False))
        return 0 if ok else 1


async def _archive(args) -> int:
    async with AsyncSessionFactory() as s:
        try:
            result = await verify_and_archive(s, archive_dir=args.dir, before_id=args.before_id)
        except AuditChainError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, **{k: v for k, v in result.items() if k != "manifest"}}, ensure_ascii=False))
        return 0


async def _drill(args) -> int:
    async with AsyncSessionFactory() as s:
        result = await alert_drill(s, url=args.url, token=args.token, host=args.host)
        print(json.dumps({"ok": bool(result.get("detected")), **result}, ensure_ascii=False))
        return 0 if result.get("detected") else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Mission audit chain verify / archive / alert drill")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify", help="全量校验 audit_log 哈希链与 version 递增")
    arc = sub.add_parser("archive", help="验链通过后导出归档 JSONL + manifest")
    arc.add_argument("--dir", required=True, help="归档输出目录")
    arc.add_argument("--before-id", type=int, default=0, help="仅归档 id <= before-id 的行")
    drill = sub.add_parser("drill", help="模拟篡改验链并产出安全告警事件")
    drill.add_argument("--url", default="", help="可选：投递告警事件的 webhook URL")
    drill.add_argument("--token", default="", help="webhook token")
    drill.add_argument("--host", default="", help="主机名标签")
    args = parser.parse_args()
    return asyncio.run({"verify": _verify, "archive": _archive, "drill": _drill}[args.cmd](args))


if __name__ == "__main__":
    raise SystemExit(main())
