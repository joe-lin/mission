"""定期重放删除标记并产出 WORM 审计脱敏重建副本（§5.3 / §7.1 P3 ①）。

用法：
    python3 scripts/privacy_replay.py --out-dir /var/lib/mission/privacy --dry-run
    python3 scripts/privacy_replay.py --out-dir /var/lib/mission/privacy --apply

语义：
- 再次覆写可变表敏感字段（幂等，覆盖标记之后新增的行）；
- append-only 审计表不 UPDATE/DELETE（保证哈希链与 WORM 完整），
  仅按 owner_ref 导出脱敏 JSONL 重建副本供下游按备份 TTL 重建；
- 默认 dry-run，只有 --apply 才写副本。
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import privacy_service
from models import AsyncSessionFactory


async def _replay(out_dir: Path, *, apply: bool) -> dict:
    async with AsyncSessionFactory() as session:
        from sqlalchemy import text
        cols = {str(r[1]) for r in (await session.execute(text("PRAGMA table_info(audit_log)"))).all()} \
            if session.get_bind().dialect.name.startswith("sqlite") else None
        if cols is not None and "owner_ref" not in cols:
            raise RuntimeError("数据库未执行归属迁移（audit_log.owner_ref 缺失），请先运行 alembic upgrade head")
        markers = await privacy_service.deletion_markers(session)
        owners = sorted({str(m.target_id or "") for m in markers if m.target_id})
        summary = {"owners": len(owners), "markers": len(markers), "applied": apply, "files": []}
        if apply and owners:
            out_dir.mkdir(parents=True, exist_ok=True)
        for owner in owners:
            overwritten = await privacy_service.overwrite_mutable_sensitive_fields(
                session, owner_ref=owner
            )
            scrubbed = await privacy_service.scrubbed_worm_rows(session, owner_ref=owner)
            entry = {
                "owner_digest": hashlib.sha256(owner.encode("utf-8")).hexdigest()[:16],
                "overwritten": overwritten,
                "worm_rows": {k: len(v) for k, v in scrubbed.items()},
            }
            if apply:
                digest = entry["owner_digest"]
                for table, rows in scrubbed.items():
                    target = out_dir / f"privacy-{digest}-{table}.jsonl"
                    target.write_text(
                        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows),
                        encoding="utf-8",
                    )
                    entry.setdefault("files", []).append(str(target))
                manifest = out_dir / f"privacy-{digest}.manifest.json"
                manifest.write_text(json.dumps({
                    "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "owner_digest": digest,
                    "overwritten": overwritten,
                    "worm_rows": entry["worm_rows"],
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                entry.setdefault("files", []).append(str(manifest))
            summary.setdefault("details", []).append(entry)
        if apply:
            await session.commit()
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Mission privacy deletion replay")
    parser.add_argument("--out-dir", required=True, help="脱敏重建副本输出目录")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写入（默认行为）")
    parser.add_argument("--apply", action="store_true", help="执行覆写与副本导出（默认 dry-run）")
    args = parser.parse_args()
    result = asyncio.run(_replay(Path(args.out_dir), apply=args.apply))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
