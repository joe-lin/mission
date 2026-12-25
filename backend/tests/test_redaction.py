"""§7.1 P1 ⑤ 回归门禁：写库统一脱敏层与附件去 base64。"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import approval_args, redaction
from app.repositories import audit_repo
from models.audit_log import AuditLog


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log"))
        await s.commit()
        yield s


def test_redact_payload_covers_keys_tokens_and_base64_attachments():
    data_url = "data:image/png;base64," + ("A" * 120)
    payload = {
        "text": f"请联系我，key=sk-abcdefgh123456，附图 {data_url}",
        "access_token": "secret-value",
        "tool_args": {"password": "p", "query": "hello"},
        "items": [{"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9"}],
    }
    out = redaction.redact_payload(payload)
    assert out["access_token"] == "<redacted>"
    assert out["tool_args"]["password"] == "<redacted>"
    assert out["tool_args"]["query"] == "hello"
    assert out["items"][0]["Authorization"] == "<redacted>"
    assert "sk-abcdefgh123456" not in out["text"]
    assert "<base64_redacted>" in out["text"]
    assert "data:image/png;base64" in out["text"]
    assert "AAAA" not in out["text"]


@pytest.mark.asyncio
async def test_insert_audit_redacts_chat_body_attachment_tool_args_and_outbox(db_session):
    data_url = "data:image/jpeg;base64," + ("B" * 200)
    await audit_repo.insert_audit(db_session, {
        "action": "chat_turn", "target_type": "group_chat", "target_id": "g1",
        "occurred_at": "2026-12-25 00:00:00", "actor_ref": "user:u1",
        "before_json": json.dumps({"api_key": "sk-secret12345678"}),
        "after_json": json.dumps({
            "text": f"正文 {data_url} Bearer abcdefgh1234",
            "intent_trace": {"data": {"content": "sk-abcdefgh123456"}},
            "tool_calls": [{"arguments": {"appsecret": "s3cr3t", "title": "ok"}}],
            "outbox_payload": {"input": {"image": data_url}},
        }, ensure_ascii=False),
    })
    await db_session.commit()
    row = (await db_session.execute(
        select(AuditLog).where(AuditLog.action == "chat_turn")
    )).scalars().first()
    raw = (row.before_json or "") + (row.after_json or "")
    assert "<redacted>" in raw
    assert "<base64_redacted>" in raw
    assert "sk-secret12345678" not in raw
    assert "sk-abcdefgh123456" not in raw
    assert "Bearer abcdefgh1234" not in raw
    assert "s3cr3t" not in raw
    assert "BBBB" not in raw
    assert '"title": "ok"' in raw


def test_approval_canonical_hash_keeps_long_content_exact():
    long_a = "a" * 5000
    long_b = "b" * 5000
    c1 = approval_args.canonicalize_args(
        "tool:call", "wechat-publisher", {"title": "t", "content": long_a},
        owner_ref="u1", risk_level="high",
    )
    c2 = approval_args.canonicalize_args(
        "tool:call", "wechat-publisher", {"title": "t", "content": long_b},
        owner_ref="u1", risk_level="high",
    )
    assert c1.bound_hash != c2.bound_hash
