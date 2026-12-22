#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""历史数据迁移到统一数据根（data/），幂等、可回滚、先校验。

用法（在 backend/ 目录执行）：
    python3 scripts/migrate_to_data_root.py --plan       # 只看计划，不改动（默认）
    python3 scripts/migrate_to_data_root.py --apply      # 执行迁移（搬数据 + 建软链）
    python3 scripts/migrate_to_data_root.py --verify     # 校验新旧位置
    python3 scripts/migrate_to_data_root.py --rollback   # 回滚到迁移前

设计：
- 每个迁移项：把旧位置的数据移动到新位置，然后在旧位置建一个指向新位置的符号链接。
  应用代码始终可通过旧路径访问（软链透明），settings.paths 检测到软链即返回新位置。
- 迁移状态写入 data/.migration_state.json，--rollback 依据它精确还原。
- 幂等：已迁移的项（旧位置是软链且指向新位置）会跳过。
- 安全：同名目标已存在且非空时拒绝覆盖，避免数据丢失；移动前后校验文件数/大小。
- 不处理 mission.db（生产走 PostgreSQL，SQLite 仅开发用；如需迁移用 --include-db）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATE_FILE = DATA / ".migration_state.json"

# (名称, 旧路径相对 ROOT, 新路径相对 DATA, 是否默认包含)
ITEMS: list[tuple[str, str, str, bool]] = [
    ("logs",       "logs",                       "logs",                   True),
    ("output",     "output",                     "output",                 True),
    ("attachments", ".mission-attachments",     "attachments",            True),
    ("memory",     ".mission/memory",            "memory",                 True),
    ("praisonai",  ".praisonai",                 "praisonai",              True),
    ("rag_state",  "rag/md5.txt",                "rag_state/md5.txt",      True),
    ("picture_book_output", "app/workflows/picture_book/output",
                            "output/picture_book",                        True),
    ("mission_db", "mission.db",                 "mission.db",             False),
]


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if path.is_dir():
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return 0


def _count(path: Path) -> int:
    if path.is_file():
        return 1
    if path.is_dir():
        return sum(1 for p in path.rglob("*") if p.is_file())
    return 0


def _already_migrated(old: Path, new: Path) -> bool:
    return old.is_symlink() and old.resolve() == new.resolve()


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _move(src: Path, dst: Path) -> None:
    """把 src 移动到 dst；目标父目录自动创建；同名目标非空则拒绝。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if dst.is_dir() and not any(dst.iterdir()):
            dst.rmdir()
        else:
            raise RuntimeError(f"目标已存在且非空，拒绝覆盖: {dst}")
    shutil.move(str(src), str(dst))


def _link(old: Path, new: Path) -> None:
    """在旧位置建指向新位置的符号链接（相对链接，便于整体搬迁项目）。"""
    rel = os.path.relpath(new, old.parent)
    old.symlink_to(rel, target_is_directory=new.is_dir())


def plan(include_db: bool) -> None:
    print(f"数据根: {DATA}")
    print(f"状态文件: {STATE_FILE}")
    print("-" * 72)
    for name, old_rel, new_rel, default in ITEMS:
        if name == "mission_db" and not include_db:
            continue
        old = ROOT / old_rel
        new = DATA / new_rel
        status = "已迁移" if _already_migrated(old, new) else (
            "旧位置存在" if old.exists() else ("新位置存在" if new.exists() else "无数据")
        )
        print(f"{name:22} {status:10} {old_rel}  ->  data/{new_rel}"
              f"  ({_count(old) if old.exists() else 0} files, {_size(old) if old.exists() else 0} B)")


def apply(include_db: bool) -> None:
    state = _load_state()
    errors: list[str] = []
    for name, old_rel, new_rel, default in ITEMS:
        if name == "mission_db" and not include_db:
            continue
        old = ROOT / old_rel
        new = DATA / new_rel
        if _already_migrated(old, new):
            print(f"[skip] {name}: 已迁移")
            continue
        if not old.exists():
            print(f"[skip] {name}: 旧位置不存在")
            continue
        if new.exists() and _has_content(new):
            errors.append(f"{name}: 新位置已有数据，拒绝覆盖 {new}")
            continue
        src_count, src_size = _count(old), _size(old)
        try:
            _move(old, new)
            dst_count, dst_size = _count(new), _size(new)
            if (src_count, src_size) != (dst_count, dst_size):
                raise RuntimeError(
                    f"校验失败: 源 {src_count}/{src_size} != 目标 {dst_count}/{dst_size}"
                )
            _link(old, new)
            state[name] = {"old": old_rel, "new": new_rel, "count": dst_count, "size": dst_size}
            print(f"[ok]   {name}: {old_rel} -> data/{new_rel} ({dst_count} files, {dst_size} B)")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    _save_state(state)
    if errors:
        print("\n迁移遇到错误（其余项已成功，可修复后重跑 --apply）:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    print("\n迁移完成。建议执行 --verify 校验。")


def verify(include_db: bool) -> None:
    errors: list[str] = []
    for name, old_rel, new_rel, default in ITEMS:
        if name == "mission_db" and not include_db:
            continue
        old = ROOT / old_rel
        new = DATA / new_rel
        if not old.exists() and not new.exists():
            print(f"[none] {name}: 无数据")
            continue
        if _already_migrated(old, new):
            print(f"[ok]   {name}: 旧路径软链 -> {new} ({_count(new)} files)")
            continue
        if old.exists() and not old.is_symlink():
            print(f"[old]  {name}: 仍在旧位置（未迁移）")
            continue
        errors.append(f"{name}: 状态异常 old={old} new={new}")
    if errors:
        print("\n校验失败:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    print("\n校验通过。")


def rollback(include_db: bool) -> None:
    state = _load_state()
    if not state:
        print("无迁移状态，无需回滚。")
        return
    errors: list[str] = []
    for name, rec in state.items():
        old = ROOT / rec["old"]
        new = DATA / rec["new"]
        try:
            if old.is_symlink():
                old.unlink()
            if new.exists():
                _move(new, old)
            print(f"[ok]   {name}: 已回滚到 {rec['old']}")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    if errors:
        print("\n回滚遇到错误:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    STATE_FILE.unlink(missing_ok=True)
    print("\n回滚完成。")


def _has_content(path: Path) -> bool:
    try:
        if path.is_dir():
            return any(path.iterdir())
        return path.exists()
    except OSError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plan", action="store_true", help="只打印计划（默认）")
    group.add_argument("--apply", action="store_true", help="执行迁移")
    group.add_argument("--verify", action="store_true", help="校验迁移状态")
    group.add_argument("--rollback", action="store_true", help="回滚迁移")
    parser.add_argument("--include-db", action="store_true", help="包含 SQLite mission.db（默认不含）")
    args = parser.parse_args()

    if args.apply:
        apply(args.include_db)
    elif args.verify:
        verify(args.include_db)
    elif args.rollback:
        rollback(args.include_db)
    else:
        plan(args.include_db)


if __name__ == "__main__":
    main()
