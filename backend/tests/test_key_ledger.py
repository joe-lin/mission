"""④ C · API key 轻量轮换台账测试（2026-11-15 Joe 拍板，brief §2 ④ / §6.4）。

不变量：
- 存在性校验只回布尔，绝不回密钥值；
- 台账 append-only、白名单字段；任何疑似密钥值拒写（fail-closed）；
- describe() / 只读端点均不含密钥字面量；
- 不落 SQLite / 不新增表列（alembic 零漂移由全量回归保证）。

Joe 本机：cd backend && python -m pytest tests/test_key_ledger.py -q
"""
from __future__ import annotations

import json

import pytest
import settings

from agent.llm import key_ledger


@pytest.fixture
def tmp_ledger(tmp_path, monkeypatch):
    """把台账落点重定向到临时文件，绝不碰真机 data/。"""
    p = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("KEY_ROTATION_LEDGER_PATH", str(p))
    return p


# ---------------------------------------------------------------------------
# 存在性校验：只布尔、不回值
# ---------------------------------------------------------------------------

def test_check_presence_only_booleans_no_secret(monkeypatch):
    monkeypatch.setattr(settings, "chat_api_key", "sk-SUPERSECRETVALUE123456")
    monkeypatch.setattr(settings, "praison_api_key", "")
    monkeypatch.setattr(settings, "embedding_api_key", "sk-EMBEDSECRET123456789")
    out = key_ledger.check_key_presence()
    assert out["keys"] == {
        "chat": True, "praison": False, "embedding": True, "rerank": True,
    }
    assert out["all_configured"] is False
    raw = json.dumps(out, ensure_ascii=False)
    assert "SUPERSECRET" not in raw and "EMBEDSECRET" not in raw


# ---------------------------------------------------------------------------
# 台账写入：白名单字段 + append-only + 拒写密钥
# ---------------------------------------------------------------------------

def test_append_and_read_append_only(tmp_ledger):
    r1 = key_ledger.append_rotation(
        key_role="chat", actor_ref="joe", note="月度轮换", request_id="req-1",
        occurred_at="2026-11-15 01:00:00",
    )
    r2 = key_ledger.append_rotation(
        key_role="embedding", actor_ref="joe", note="", request_id="req-2",
        occurred_at="2026-12-15 01:00:00",
    )
    assert r1["key_role"] == "chat" and r2["key_role"] == "embedding"
    rows = key_ledger.read_ledger()
    assert len(rows) == 2
    assert rows[0]["occurred_at"] == "2026-11-15 01:00:00"
    assert rows[1]["occurred_at"] == "2026-12-15 01:00:00"
    # 首行未被后续写入改写
    assert rows[0]["note"] == "月度轮换"


def test_reject_non_whitelist_key_role(tmp_ledger):
    with pytest.raises(key_ledger.LedgerWriteError):
        key_ledger.append_rotation(key_role="CHAT_API_KEY", note="x")


def test_reject_secret_literal_in_note(tmp_ledger, monkeypatch):
    monkeypatch.setattr(settings, "chat_api_key", "sk-THISISAREALKEY123456")
    with pytest.raises(key_ledger.LedgerWriteError):
        key_ledger.append_rotation(key_role="chat", note="新 key=sk-THISISAREALKEY123456")
    assert tmp_ledger.exists() is False  # 整条拒写，不产生文件


def test_reject_key_shaped_value_even_if_new(tmp_ledger):
    with pytest.raises(key_ledger.LedgerWriteError):
        key_ledger.append_rotation(key_role="chat", note="换成 sk-A1B2C3D4E5F6G7H8I9J0")


def test_read_ledger_missing_file_returns_empty(tmp_ledger):
    assert key_ledger.read_ledger() == []
    info = key_ledger.ledger_info()
    assert info["append_only"] is True and info["exists"] is False


# ---------------------------------------------------------------------------
# describe() / 只读端点裸露检查
# ---------------------------------------------------------------------------

def test_describe_exposes_presence_and_ledger_without_secret():
    from agent.llm.service import LLMService

    reg = LLMService().describe()
    assert {"key_presence", "rotation_ledger"} <= set(reg)
    assert set(reg["key_presence"]["keys"]) == {"chat", "praison", "embedding", "rerank"}
    raw = json.dumps(reg, ensure_ascii=False)
    for secret in (settings.chat_api_key, settings.praison_api_key, settings.embedding_api_key):
        if secret:
            assert secret not in raw


@pytest.mark.asyncio
async def test_key_rotation_endpoint_has_no_secret(app_client, tmp_ledger, monkeypatch):
    monkeypatch.setattr(settings, "chat_api_key", "sk-ENDPOINTECRET1234567")
    key_ledger.append_rotation(key_role="chat", actor_ref="joe", note="轮换", occurred_at="2026-11-15 02:00:00")
    r = await app_client.get("/api/v1/agent/key-rotation")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["ledger"][0]["key_role"] == "chat"
    raw = json.dumps(r.json(), ensure_ascii=False)
    assert "ENDPOINTECRET" not in raw
