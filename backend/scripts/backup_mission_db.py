#!/usr/bin/env python3
"""B13 §2 · mission.db 单文件备份脚本（候选实现 · 待 Joe 拍板 RPO/RTO/异地口径）。

依据：signoff-b13-compliance-adr.md §4 前置 2 / §5（单文件损坏风险）、
      brief-b13-unfreeze-materials.md §2（备份边界材料清单）。

性质：**技术候选实现**，不是解冻、不是放行。RPO / RTO / 异地 / 留存策略数值仍由 Joe
签字决定（见材料清单 §2 签字区）；本脚本只把这些参数做成可配置、给保守默认值，
默认**不自动删除任何备份**，不替任何人定策略。

关键正确性（为什么不是 cp）：
- 真机 journal_mode=wal；直接 cp mission.db 会漏掉 WAL 中尚未 checkpoint 的事务，
  备份可能不一致。故用 SQLite 官方在线备份 API `sqlite3.Connection.backup()`，
  它在源库处于 WAL 模式下也能产出**事务一致**的快照，无需停服。
- 备份完成后对目标快照做 `PRAGMA integrity_check`，不通过则判失败并保留现场供排查。

落点：默认 backend/data/backups/（已被 .gitignore 忽略）；可由 --out-dir 覆盖。
安全约束：
- 只读打开源库（mode=ro），不修改 mission.db；
- 每次备份追加一行 JSON 登记（时间 / 源 / 目标 / 大小 / 完整性 / 退出码 / 操作者 / request_id），
  登记文件 append-only、**不记任何密钥值**；
- 随备份纳入 ④ C key 轮换台账（B13 §7 A7）：把脱敏 JSONL 拷成带时间戳副本入同一目录；
  登记只记文件名 / 大小 / sha256，**不记密钥值、不记台账绝对路径**；台账不存在则记 skipped，
  不使备份失败；拷贝异常记 failed 但仍保留已成功的 DB 快照。可用 --no-ledger 关闭。
- 不做异地传输、不联网、不触碰真实议题数据、不调用任何 live 端点。

Joe 本机用法：
    cd backend
    python scripts/backup_mission_db.py                 # 生成一份快照（默认落点）
    python scripts/backup_mission_db.py --actor joe      # 带操作者登记
    python scripts/backup_mission_db.py --out-dir /Volumes/backup/mission  # 异地/离线介质
    python scripts/backup_mission_db.py --dry-run        # 只打印将执行的动作，不落盘
    python scripts/backup_mission_db.py --no-ledger      # 不把 key 台账纳入本次快照
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# 兼容直接 `python scripts/backup_mission_db.py` 运行（backend/ 入 sys.path）。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings  # noqa: E402

REGISTER_FILE = "backup_register.jsonl"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _resolve_out_dir(raw: str | None) -> Path:
    if raw:
        p = Path(raw).expanduser()
        return p if p.is_absolute() else settings.backend_dir / p
    return settings.backend_dir / settings.data_path / "backups"


_BACKUP_FILE_RE = re.compile(r"^(mission_\d{8}_\d{6}\.db|key_rotation_ledger_\d{8}_\d{6}\.jsonl)$")


def default_retention_days() -> int:
    """备份 TTL 真源在 permissions.yaml:privacy.backup_retention_days。"""
    try:
        from app.core import policy
        return int((policy.load_permissions().get("privacy") or {}).get("backup_retention_days") or 30)
    except Exception:  # noqa: BLE001 - 策略文件不可读时保守默认 30 天
        return 30


def prune_expired(
    out_dir: Path, *, retention_days: int | None = None,
    now: float | None = None, apply: bool = False,
) -> dict:
    """按 TTL 清理过期备份快照与 key 台账副本；登记 append-only 不删行。"""
    days = int(retention_days or default_retention_days())
    cutoff = (time.time() if now is None else now) - days * 86400
    expired: list[dict] = []
    if out_dir.is_dir():
        for path in sorted(out_dir.iterdir()):
            if not path.is_file() or not _BACKUP_FILE_RE.match(path.name):
                continue
            mtime = path.stat().st_mtime
            if mtime < cutoff:
                expired.append({"name": path.name, "mtime": mtime, "size_bytes": path.stat().st_size})
    record = {
        "occurred_at": _utc_now(), "action": "backup_prune",
        "retention_days": days, "expired": len(expired),
        "deleted": [e["name"] for e in expired] if apply else [],
        "status": "pruned" if apply else "dry_run",
    }
    if apply and expired:
        for item in expired:
            (out_dir / item["name"]).unlink(missing_ok=True)
        _append_register(out_dir, record)
    return record


def _append_register(out_dir: Path, record: dict) -> Path:
    """追加登记（append-only）；文件本身不含任何密钥值。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / REGISTER_FILE
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def _backup_key_ledger(out_dir: Path, ledger_source: Path | None) -> dict:
    """把 ④ C 脱敏台账拷成带时间戳副本（B13 §7 A7）。

    登记只记文件名 / 大小 / sha256，**不记绝对路径、不记任何密钥值**。
    台账不存在记 skipped（不使备份失败）；拷贝异常记 failed，由调用方保留已成功的 DB 快照。
    """
    if ledger_source is None:
        try:
            from agent.llm.key_ledger import ledger_path
            ledger_source = ledger_path()
        except Exception as exc:  # noqa: BLE001 - 台账能力不可用时降级，不影响 DB 备份
            return {"status": "failed", "note": f"台账路径不可用: {type(exc).__name__}"}

    if not ledger_source.exists():
        return {"status": "skipped_missing", "file": ledger_source.name}

    target = out_dir / f"key_rotation_ledger_{_stamp()}.jsonl"
    try:
        shutil.copy2(ledger_source, target)
    except Exception as exc:  # noqa: BLE001 - 拷贝失败不回滚已成功的 DB 快照
        return {"status": "failed", "file": ledger_source.name,
                "note": f"台账拷贝异常: {type(exc).__name__}"}

    h = hashlib.sha256()
    with target.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return {"status": "copied", "file": target.name,
            "size_bytes": target.stat().st_size, "sha256": h.hexdigest()}


def backup(
    *,
    source: Path,
    out_dir: Path,
    actor: str = "",
    request_id: str = "",
    dry_run: bool = False,
    include_ledger: bool = True,
    ledger_source: Path | None = None,
) -> dict:
    """对 source 做一次事务一致的在线快照，返回登记记录。

    `ledger_source` 仅供测试注入临时台账；生产不传则用 key_ledger.ledger_path()。
    """
    target = out_dir / f"mission_{_stamp()}.db"
    record = {
        "occurred_at": _utc_now(),
        "source": str(source),
        "target": str(target),
        "actor_ref": actor[:128],
        "request_id": request_id[:128],
        "mode": "sqlite_backup_api(wal_safe)",
        "dry_run": dry_run,
        "size_bytes": 0,
        "sha256": "",
        "integrity": "",
        "status": "",
        "note": "B13 §2 候选备份；RPO/RTO/异地口径按 §7 A1–A8 采纳",
        "key_ledger": {"status": "disabled"},
    }

    if dry_run:
        record["status"] = "dry_run"
        return record

    if not source.exists():
        record["status"] = "failed"
        record["note"] = f"源库不存在: {source}"
        _append_register(out_dir, record)
        raise FileNotFoundError(source)

    out_dir.mkdir(parents=True, exist_ok=True)
    # 只读 URI 打开源库：备份不改源库、不 checkpoint、不影响在跑的后端。
    src_uri = f"file:{source}?mode=ro"
    src = sqlite3.connect(src_uri, uri=True)
    dst: sqlite3.Connection | None = None
    try:
        dst = sqlite3.connect(str(target))
        src.backup(dst)          # WAL 安全：产出事务一致快照
        dst.commit()
    except Exception as exc:  # noqa: BLE001 - 收敛后登记失败并保留现场
        record["status"] = "failed"
        record["note"] = f"备份异常: {type(exc).__name__}: {exc}"
        _append_register(out_dir, record)
        raise
    finally:
        if dst is not None:
            dst.close()
        src.close()

    # 目标快照完整性校验（只读打开目标）。
    check = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    try:
        integrity = str(check.execute("PRAGMA integrity_check").fetchone()[0])
    finally:
        check.close()

    record["size_bytes"] = target.stat().st_size
    h = hashlib.sha256()
    with target.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    record["sha256"] = h.hexdigest()
    record["integrity"] = integrity
    record["status"] = "ok" if integrity == "ok" else "integrity_failed"
    if integrity != "ok":
        record["note"] = "快照完整性校验未通过，保留现场待排查（未删除）"

    if include_ledger:
        record["key_ledger"] = _backup_key_ledger(out_dir, ledger_source)

    _append_register(out_dir, record)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B13 §2 mission.db 单文件备份（候选实现）")
    parser.add_argument("--out-dir", default="", help="备份落点目录（默认 data/backups/）")
    parser.add_argument("--source", default="", help="源库路径（默认 settings.db_path）")
    parser.add_argument("--actor", default="", help="操作者（登记用，非鉴权）")
    parser.add_argument("--request-id", default="", help="请求/工单号（登记用）")
    parser.add_argument("--dry-run", action="store_true", help="只打印将执行的动作，不落盘")
    parser.add_argument("--no-ledger", action="store_true", help="不把 key 台账纳入本次快照（默认纳入）")
    parser.add_argument("--prune", action="store_true", help="按 permissions.yaml:privacy.backup_retention_days 清理过期备份（默认只输出待删清单）")
    parser.add_argument("--apply", action="store_true", help="配合 --prune 实际删除过期备份")
    parser.add_argument("--retention-days", type=int, default=0, help="覆盖备份 TTL 天数（默认读策略文件）")
    args = parser.parse_args(argv)

    if settings.DB_DIALECT != "sqlite":
        print("本脚本仅支持 SQLite 单文件备份；PostgreSQL 请使用 pg_dump 或托管备份。", file=sys.stderr)
        return 2

    source = Path(args.source).expanduser() if args.source else Path(settings.db_path)
    if not source.is_absolute():
        source = settings.backend_dir / source
    out_dir = _resolve_out_dir(args.out_dir)

    if args.prune:
        rec = prune_expired(
            out_dir, retention_days=args.retention_days or None,
            apply=args.apply,
        )
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return 0

    rec = backup(
        source=source,
        out_dir=out_dir,
        actor=args.actor,
        request_id=args.request_id,
        dry_run=args.dry_run,
        include_ledger=not args.no_ledger,
    )
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0 if rec["status"] in ("ok", "dry_run") else 1


if __name__ == "__main__":
    raise SystemExit(main())
