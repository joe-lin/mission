"""B13 §7 A8 · 恢复演练脚本测试（只读，不碰真机）。

不变量：
- 对有效快照演练返回 ok，记 integrity / elapsed / 行数，不修改快照；
- 损坏快照判 integrity_failed；
- 演练登记 append-only、只记文件名、不含密钥值 / 绝对路径；
- compare_source 行数差异只记 warn，不判失败。

Joe 本机：cd backend && python -m pytest tests/test_restore_drill.py -q
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from scripts import restore_drill as rd


def _make_snapshot(tmp_path: Path) -> Path:
    db = tmp_path / "mission_snapshot.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE audit(x TEXT)")
    c.execute("INSERT INTO audit VALUES ('row-1')")
    c.execute("INSERT INTO audit VALUES ('row-2')")
    c.commit()
    c.close()
    return db


def test_drill_ok_and_readonly(tmp_path):
    snap = _make_snapshot(tmp_path)
    before = snap.stat().st_mtime_ns
    out = tmp_path / "drill"
    rec = rd.drill(snapshot=snap, out_dir=out, actor="joe")
    assert rec["status"] == "ok" and rec["integrity"] == "ok"
    assert rec["counts"]["audit"] == 2
    assert rec["elapsed_seconds"] >= 0
    assert snap.stat().st_mtime_ns == before  # 只读演练不修改快照
    assert "\\" not in rec["snapshot"] and "/" not in rec["snapshot"]  # 只记文件名


def test_drill_corrupt_snapshot_fails(tmp_path):
    snap = tmp_path / "bad.db"
    snap.write_bytes(b"this is not a sqlite database" * 50)
    rec = rd.drill(snapshot=snap, out_dir=tmp_path / "drill")
    assert rec["status"] in ("integrity_failed", "failed")


def test_drill_missing_snapshot_fails(tmp_path):
    rec = rd.drill(snapshot=tmp_path / "nope.db", out_dir=tmp_path / "drill")
    assert rec["status"] == "failed"


def test_drill_register_append_only_no_secret_no_abs_path(tmp_path, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "agent_run_token", "sk-SUPERSECRET123")
    snap = _make_snapshot(tmp_path)
    out = tmp_path / "drill"
    rd.drill(snapshot=snap, out_dir=out, actor="joe")
    rd.drill(snapshot=snap, out_dir=out, actor="joe")
    reg = (out / rd.DRILL_REGISTER).read_text(encoding="utf-8")
    lines = reg.splitlines()
    assert len(lines) == 2  # append-only
    assert "SUPERSECRET" not in reg
    assert str(snap.parent) not in reg  # 不暴露绝对路径


def test_compare_source_diff_is_warn_not_fail(tmp_path):
    snap = _make_snapshot(tmp_path)
    src = tmp_path / "live.db"
    c = sqlite3.connect(str(src))
    c.execute("CREATE TABLE audit(x TEXT)")
    c.execute("INSERT INTO audit VALUES ('only-one')")
    c.commit()
    c.close()
    rec = rd.drill(snapshot=snap, out_dir=tmp_path / "drill", compare_source=src)
    assert rec["status"] == "ok"  # 行数差异不判失败
    assert rec["count_diff"]["audit"] == 1  # 快照 2 - 源 1
