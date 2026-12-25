"""历史归属分批回填（§8.1 决策 3，幂等 + dry-run 统计）。

顺序：
1. request_id 传播；
2. workflow_run_state 按 run_id；
3. group_chat_turn 按 (group_id, session_id)；
4. event / event_action_log 按 event_id；
5. 剩余标 legacy:unowned（visibility 保持 private，不自动放大可见面）。

默认 dry-run 只输出统计；确认后加 --apply 执行，并在执行后重算 audit_log 哈希链。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import sqlalchemy as sa  # noqa: E402

from app.core.audit_hash import CHAIN_FIELDS, compute_row_hash  # noqa: E402
from settings import SYNC_DB_URI  # noqa: E402

LEGACY = "legacy:unowned"
# 前 4 阶段可基于新证据细化 legacy:unowned；阶段 5 只处理从未归因（NULL/空）的行以保证幂等。
UNOWNED = (None, "")
EMPTY = (None, "", LEGACY)


def _select_all(conn):
    cols = ", ".join(["id", "owner_ref", *CHAIN_FIELDS])
    return conn.execute(sa.text(f"SELECT {cols} FROM audit_log ORDER BY id")).mappings().all()


def _plan(rows) -> tuple[dict[int, str], dict[str, int]]:
    """返回 {id: target_owner_ref} 与每阶段统计。"""
    by_id = {int(r["id"]): dict(r) for r in rows}
    updates: dict[int, str] = {}
    stats: dict[str, int] = defaultdict(int)

    def _assign(row_id: int, owner: str, stage: str) -> None:
        owner = str(owner or "").strip()
        if not owner or row_id in updates:
            return
        if by_id[row_id]["owner_ref"] == owner:
            return
        if by_id[row_id]["owner_ref"] not in EMPTY:
            return
        updates[row_id] = owner
        stats[stage] += 1

    def _propagate(key_fn, stage: str, *, predicate=None) -> None:
        known: dict[object, str] = {}
        for row in rows:
            rid = int(row["id"])
            owner = str(row["owner_ref"] or "").strip()
            if owner and owner != LEGACY and (predicate is None or predicate(row)):
                key = key_fn(row)
                if key is not None:
                    known.setdefault(key, owner)
        for row in rows:
            rid = int(row["id"])
            if row["owner_ref"] in EMPTY and rid not in updates:
                key = key_fn(row)
                if key is not None and key in known:
                    _assign(rid, known[key], stage)

    _propagate(lambda r: str(r["request_id"] or "") or None, "request_id")
    _propagate(
        lambda r: str(r["target_id"] or "") or None,
        "workflow_run_state:run_id",
        predicate=lambda r: r["target_type"] == "workflow_run_state",
    )

    # group_chat_turn 按 (group_id, session_id) 归因
    group_owners: dict[tuple[str, str], str] = {}
    for row in rows:
        owner = str(row["owner_ref"] or "").strip()
        if not owner or owner == LEGACY or row["target_type"] != "group_chat_turn":
            continue
        try:
            payload = json.loads(row["after_json"] or "{}")
        except (ValueError, TypeError):
            payload = {}
        if not isinstance(payload, dict):
            continue
        key = (str(row["target_id"] or ""), str(payload.get("session_id") or ""))
        if key[0] and key[1]:
            group_owners.setdefault(key, owner)
    for row in rows:
        if row["target_type"] != "group_chat_turn" or row["owner_ref"] not in EMPTY:
            continue
        try:
            payload = json.loads(row["after_json"] or "{}")
        except (ValueError, TypeError):
            payload = {}
        if not isinstance(payload, dict):
            continue
        key = (str(row["target_id"] or ""), str(payload.get("session_id") or ""))
        if key in group_owners:
            _assign(int(row["id"]), group_owners[key], "group_chat_turn:(group_id,session_id)")

    _propagate(lambda r: str(r["event_id"] or "") or None, "event_id")

    remaining = sum(1 for r in rows if r["owner_ref"] in UNOWNED and int(r["id"]) not in updates)
    stats["legacy:unowned"] = remaining
    for row in rows:
        if row["owner_ref"] in UNOWNED and int(row["id"]) not in updates:
            updates[int(row["id"])] = LEGACY
    return updates, dict(stats)


def _recompute_chain(conn) -> None:
    prev = ""
    for idx, row in enumerate(conn.execute(
        sa.text(f"SELECT id, {', '.join(CHAIN_FIELDS)} FROM audit_log ORDER BY id")
    ).mappings(), start=1):
        data = {k: row[k] for k in CHAIN_FIELDS}
        data["version"] = idx
        digest = compute_row_hash(data, prev)
        conn.execute(sa.text(
            "UPDATE audit_log SET version = :version, prev_hash = :prev, row_hash = :hash WHERE id = :id"
        ), {"version": idx, "prev": prev, "hash": digest, "id": row["id"]})
        prev = digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-url", default=SYNC_DB_URI, help="同步 SQLAlchemy DB URI")
    parser.add_argument("--apply", action="store_true", help="执行回填（默认仅 dry-run）")
    args = parser.parse_args()

    engine = sa.create_engine(args.db_url)
    with engine.begin() as conn:
        rows = _select_all(conn)
        updates, stats = _plan(rows)
        total = len(rows)
        print(f"audit_log 总行数: {total}；待回填: {len(updates)}")
        for stage, count in stats.items():
            print(f"  {stage}: {count}")
        if not args.apply:
            print("dry-run 完成，未写入数据库；确认统计后追加 --apply 执行。")
        else:
            for rid, owner in updates.items():
                conn.execute(sa.text("UPDATE audit_log SET owner_ref = :o WHERE id = :id"), {"o": owner, "id": rid})
            _recompute_chain(conn)
            print(f"回填完成并重算 {total} 行哈希链。")
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
