"""§7.1 P2 ③ 回归门禁：统一 timeline 投影与全链路审计补全。"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import audit_repo
from app.services import chain_trace_service, run_timeline_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        yield s


async def _insert(session, *, action: str, target_id: str = "", after: dict | None = None,
                  event_id: str | None = None, request_id: str = "", actor_ref: str = ""):
    return await audit_repo.insert_audit(session, {
        "event_id": event_id, "action": action, "target_type": "chain_trace",
        "target_id": target_id, "occurred_at": "2026-01-01 00:00:00",
        "before_json": "{}", "after_json": json.dumps(after or {}, ensure_ascii=False),
        "actor_ref": actor_ref, "request_id": request_id,
    })


@pytest.mark.asyncio
async def test_unified_timeline_no_missing_rows_for_main_chat_tools(db_session):
    trace_id = "p23-trace-main-chat"
    # 主聊天工具调用：event_id=None，仅通过 trace_id / request_id 关联
    rows = [
        await _insert(db_session, action="intent_trace", target_id=trace_id,
                      after={"trace_id": trace_id}, request_id=trace_id),
        await _insert(db_session, action="agent_tool_call", target_id="web_search",
                      after={"trace_id": trace_id, "status": "succeeded"}, request_id=trace_id),
        await _insert(db_session, action="tool_approval_decision", target_id="appr-1",
                      after={"trace_id": trace_id, "decision": "approve"}, request_id=trace_id),
        await _insert(db_session, action="outbound_delivery", target_id="webhook:abc",
                      after={"trace_id": trace_id, "delivered": True}, event_id="evt-p23",
                      request_id=trace_id),
        await _insert(db_session, action="auth_denied", target_id="GET /api/v1/metrics",
                      after={"status": 403, "trace_id": trace_id}, request_id=trace_id),
        await _insert(db_session, action="admin_action", target_id="outbox_drain",
                      after={"trace_id": trace_id}, request_id=trace_id),
    ]
    await db_session.commit()
    expected_ids = {int(r.id) for r in rows}

    timeline = await run_timeline_service.build_timeline(db_session, run_key=trace_id)
    trace_rows = await audit_repo.list_trace_rows(db_session, trace_id)
    audit_ids = {int(s["id"]) for s in timeline["steps"] if s["source"] == "audit"}
    assert expected_ids <= audit_ids
    assert expected_ids == {int(r.id) for r in trace_rows}
    assert {"intent_trace", "agent_tool_call", "tool_approval_decision",
            "outbound_delivery", "auth_denied", "admin_action"} <= {
        r.action for r in trace_rows
    }

    # 清理隔离行
    await db_session.execute(text("DELETE FROM audit_log WHERE request_id = :t"), {"t": trace_id})
    await db_session.commit()


@pytest.mark.asyncio
async def test_chain_summary_persists_token_cost_prompt_and_tool_results(db_session):
    trace_id = "p23-trace-summary"
    usage = {
        "prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500,
        "tool_calls": [{"name": "web_search", "status": "succeeded", "result": "api_key=sk-secret123"}],
    }
    await chain_trace_service.write_chain_summary(
        db_session, message="查一下行情", intent=SimpleNamespace(
            intent_name="stock_query", confidence=0.9, risk_level="low", target_workflow="",
        ),
        intent_payload={}, trace_id=trace_id, request_id=trace_id,
        token_usage=usage, model="gpt-4o-mini", status="succeeded",
        full_prompt="system: Bearer sk-topsecret 查行情",
        tool_results=chain_trace_service.collect_tool_results(usage),
        outbound=[{"channel": "webhook", "body_sha256": "abc"}],
    )
    await db_session.commit()
    rows = await audit_repo.list_trace_rows(db_session, trace_id)
    assert rows
    payload = audit_repo.payload_of(rows[-1])
    assert payload["token_usage"]["total_tokens"] == 1500
    assert payload["model"] == "gpt-4o-mini"
    assert payload["cost"] > 0
    assert payload["status"] == "succeeded"
    assert payload["tool_results"][0]["name"] == "web_search"
    assert payload["outbound"][0]["channel"] == "webhook"
    assert "sk-topsecret" not in payload["full_prompt"]
    assert "sk-secret123" not in json.dumps(payload["tool_results"], ensure_ascii=False)

    await db_session.execute(text("DELETE FROM audit_log WHERE request_id = :t"), {"t": trace_id})
    await db_session.commit()


@pytest.mark.asyncio
async def test_http_403_writes_auth_denied_audit(app_client, migrated_engine, monkeypatch):
    import settings
    import app.main as main_module
    monkeypatch.setattr(main_module, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    resp = await app_client.post("/api/v1/runtime/outbox/drain")
    assert resp.status_code == 403
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        rows = await audit_repo.list_by_action(s, "auth_denied")
        assert any(r.target_id == "POST /api/v1/runtime/outbox/drain" for r in rows)
