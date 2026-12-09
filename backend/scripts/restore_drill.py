#!/usr/bin/env python3
"""B13 §7 A8 · 恢复演练脚本（候选实现 · 验证 RTO ≤ 2 小时的可核对记录）。

依据：brief-b13-unfreeze-materials.md §2 / §7 A8（启用 + 每小时调度 + 恢复演练）。

目的：对已产出的备份快照做一次**只读恢复演练**，产出可核对的完整性 / 耗时记录，
      用于验证「RTO ≤ 2 小时」是否现实。不替任何人宣布达标。

安全约束（关键）：
- **不碰真机库**：不打开 mission.db 写入、不 checkpoint、不覆盖任何现有文件；
- **不联网、不调用任何 live 端点、不出域**；
- 快照以只读 URI 打开；演练产物写入 --out-dir（默认系统临时目录），
  结束可由 --keep 决定是否保留，默认保留在临时目录供核对但不写业务目录；
- 演练登记只记路径 / 完整性 / 耗时 / 行数，**不记任何密钥值**。

判定：
- integrity_check 必须 == ok，否则演练 fail；
- 行数对比为 informational（源库在跑可能新增行），差异记 warn 不判失败；
- 输出 elapsed_seconds，供人工核对是否 ≤ 7200（RTO 2 小时）。

Joe 本机用法：
    cd backend
    python scripts/restore_drill.py --snapshot data/backups/mission_20261115_120000.db
    python scripts/restore_drill.py --snapshot <path> --compare-source   # 附带行数对比
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings  # noqa: E402

DRILL_REGISTER = "restore_drill_register.jsonl"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _table_counts(db: Path) -> dict[str, int]:
    """只读统计用户表行数（排除 sqlite_ 内部表）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        return {n: int(con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]) for n in names}
    finally:
        con.close()


def drill(
    *,
    snapshot: Path,
    out_dir: Path,
    compare_source: Path | None = None,
    actor: str = "",
    request_id: str = "",
) -> dict:
    """对快照做只读恢复演练，返回登记记录（不写业务库、不出域）。"""
    started = time.monotonic()
    record = {
        "occurred_at": _utc_now(),
        "snapshot": snapshot.name,           # 只记文件名，不暴露绝对路径
        "actor_ref": actor[:128],
        "request_id": request_id[:128],
        "integrity": "",
        "status": "",
        "elapsed_seconds": 0.0,
        "counts": {},
        "count_diff": {},
        "note": "B13 §7 A8 恢复演练（只读，不碰真机；elapsed 供核对 RTO ≤ 2h）",
    }

    if not snapshot.exists():
        record["status"] = "failed"
        record["note"] = f"快照不存在: {snapshot.name}"
        return record

    out_dir.mkdir(parents=True, exist_ok=True)
    # 只读打开快照做完整性校验；不做任何写入 / checkpoint。
    try:
        con = sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True)
        try:
            integrity = str(con.execute("PRAGMA integrity_check").fetchone()[0])
        finally:
            con.close()
    except Exception as exc:  # noqa: BLE001
        record["status"] = "failed"
        record["note"] = f"快照打开失败: {type(exc).__name__}: {exc}"
        return record

    record["integrity"] = integrity
    if integrity != "ok":
        record["status"] = "integrity_failed"
        return record

    try:
        record["counts"] = _table_counts(snapshot)
    except Exception as exc:  # noqa: BLE001
        record["status"] = "failed"
        record["note"] = f"统计行数失败: {type(exc).__name__}: {exc}"
        return record

    if compare_source is not None and compare_source.exists():
        try:
            src_counts = _table_counts(compare_source)
            for name in sorted(set(record["counts"]) | set(src_counts)):
                d = record["counts"].get(name, 0) - src_counts.get(name, 0)
                if d:
                    record["count_diff"][name] = d  # 差异仅提示，不判失败
        except Exception:  # noqa: BLE001 - 对比失败不影响演练主结论
            record["note"] += "；源库行数对比跳过（源库可能被占用）"

    record["elapsed_seconds"] = round(time.monotonic() - started, 3)
    record["status"] = "ok"

    # 演练登记 append-only，写演练目录（默认临时目录），不写业务 data/。
    reg = out_dir / DRILL_REGISTER
    with reg.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B13 §7 A8 恢复演练（只读，不碰真机）")
    parser.add_argument("--snapshot", required=True, help="待演练的备份快照 .db 路径")
    parser.add_argument("--compare-source", action="store_true",
                        help="附带与源库 settings.db_path 做行数对比（只读）")
    parser.add_argument("--out-dir", default="", help="演练登记落点（默认系统临时目录）")
    parser.add_argument("--actor", default="", help="操作者（登记用）")
    parser.add_argument("--request-id", default="", help="请求/工单号（登记用）")
    args = parser.parse_args(argv)

    if settings.DB_DIALECT != "sqlite":
        print("本脚本仅支持 SQLite 快照演练；PostgreSQL 请使用 pg_restore 或托管恢复演练。", file=sys.stderr)
        return 2

    snapshot = Path(args.snapshot).expanduser()
    if not snapshot.is_absolute():
        snapshot = Path.cwd() / snapshot
    compare_source = Path(settings.db_path) if args.compare_source else None
    out_dir = Path(args.out_dir).expanduser() if args.out_dir else Path(tempfile.gettempdir()) / "mission_restore_drill"

    rec = drill(snapshot=snapshot, out_dir=out_dir, compare_source=compare_source,
                actor=args.actor, request_id=args.request_id)
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0 if rec["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
