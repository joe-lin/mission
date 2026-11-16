"""B13 §2 · 备份脚本测试（候选实现，未替 Joe 定 RPO/RTO）。

不变量：
- 用 sqlite 在线备份 API 产出事务一致快照，覆盖 WAL 未 checkpoint 的数据；
- 备份后 integrity_check 必须 ok；
- 登记 append-only、含 sha256/大小、不含密钥值；
- --dry-run 不落盘；源库以只读方式打开（不被修改）。

Joe 本机：cd backend && python -m pytest tests/test_backup_script.py -q
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from scripts import backup_mission_db as bk


@pytest.fixture
def wal_source(tmp_path):
    """造一个 WAL 模式、数据仍在 WAL 里的源库。"""
    src = tmp_path / "src.db"
    c = sqlite3.connect(str(src))
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE audit(x TEXT)")
    c.execute("INSERT INTO audit VALUES ('wal-row')")
    c.commit()
    c.close()
    return src


def test_backup_covers_wal_and_integrity_ok(tmp_path, wal_source):
    out = tmp_path / "out"
    rec = bk.backup(source=wal_source, out_dir=out, actor="joe", request_id="r1")
    assert rec["status"] == "ok" and rec["integrity"] == "ok"
    assert rec["size_bytes"] > 0 and len(rec["sha256"]) == 64
    bc = sqlite3.connect(rec["target"])
    try:
        assert bc.execute("SELECT x FROM audit").fetchall() == [("wal-row",)]
    finally:
        bc.close()


def test_source_not_modified(tmp_path, wal_source):
    before = wal_source.stat().st_mtime_ns
    bk.backup(source=wal_source, out_dir=tmp_path / "out")
    assert wal_source.stat().st_mtime_ns == before  # 只读打开，源库未被改写


def test_register_append_only_and_no_secret(tmp_path, wal_source, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "agent_run_token", "sk-SUPERSECRETTOKEN123")
    out = tmp_path / "out"
    bk.backup(source=wal_source, out_dir=out, actor="joe")
    bk.backup(source=wal_source, out_dir=out, actor="joe")
    reg = (out / bk.REGISTER_FILE).read_text(encoding="utf-8")
    lines = reg.splitlines()
    assert len(lines) == 2  # 两次备份两行，首行未被改写
    assert "SUPERSECRET" not in reg
    assert all("sha256" in json.loads(x) for x in lines)


def test_dry_run_no_write(tmp_path, wal_source):
    out = tmp_path / "out"
    rec = bk.backup(source=wal_source, out_dir=out, dry_run=True)
    assert rec["status"] == "dry_run"
    assert not out.exists()  # dry-run 不建目录、不落任何文件


def test_missing_source_fails_and_registers(tmp_path):
    out = tmp_path / "out"
    with pytest.raises(FileNotFoundError):
        bk.backup(source=tmp_path / "missing.db", out_dir=out)
    reg = (out / bk.REGISTER_FILE).read_text(encoding="utf-8")
    assert json.loads(reg.splitlines()[0])["status"] == "failed"


def test_cli_main_returns_zero(tmp_path, wal_source):
    code = bk.main(["--source", str(wal_source), "--out-dir", str(tmp_path / "out")])
    assert code == 0


def _write_temp_ledger(tmp_path):
    ledger = tmp_path / "key_rotation_ledger.jsonl"
    ledger.write_text(
        json.dumps({"key_role": "chat", "actor_ref": "joe", "note": "baseline",
                    "request_id": "r1", "occurred_at": "2026-11-15 00:00:00"}) + "\n",
        encoding="utf-8",
    )
    return ledger


def test_key_ledger_copied_into_backup(tmp_path, wal_source):
    ledger = _write_temp_ledger(tmp_path)
    out = tmp_path / "out"
    rec = bk.backup(source=wal_source, out_dir=out, ledger_source=ledger)
    kl = rec["key_ledger"]
    assert kl["status"] == "copied" and len(kl["sha256"]) == 64
    copied = out / kl["file"]
    assert copied.read_text(encoding="utf-8") == ledger.read_text(encoding="utf-8")  # 内容一致
    assert "\\" not in kl["file"] and "/" not in kl["file"]  # 登记只记文件名，不记绝对路径
    assert str(ledger.parent) not in json.dumps(kl, ensure_ascii=False)  # key_ledger 段无目录泄漏
    reg = (out / bk.REGISTER_FILE).read_text(encoding="utf-8")
    assert "SUPERSECRET" not in reg and str(ledger) not in reg  # 登记无密钥值、无台账绝对路径


def test_key_ledger_missing_is_skipped_not_failed(tmp_path, wal_source):
    out = tmp_path / "out"
    rec = bk.backup(source=wal_source, out_dir=out, ledger_source=tmp_path / "nonexistent.jsonl")
    assert rec["status"] == "ok"  # DB 备份仍成功
    assert rec["key_ledger"]["status"] == "skipped_missing"


def test_no_ledger_disables_copy(tmp_path, wal_source):
    ledger = _write_temp_ledger(tmp_path)
    out = tmp_path / "out"
    rec = bk.backup(source=wal_source, out_dir=out, include_ledger=False, ledger_source=ledger)
    assert rec["key_ledger"]["status"] == "disabled"
    assert not list(out.glob("key_rotation_ledger_*.jsonl"))
