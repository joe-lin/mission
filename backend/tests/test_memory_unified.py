"""Unified 记忆方案回归（docs/memory-plan.md §6 DoD）：
U01 手改 text 不清空分层 / U02 reconcile 接入 / U03 memory_write 门控 /
U04 抽取白名单与来源守卫 / U05 水位 owner 隔离与失败不推进 / dry_run 降级。
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from agent.llm.service import llm_service
from app.repositories import audit_repo, chat_repo
from app.services import event_worker, memory_dreaming, memory_extract, memory_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action IN ('global_memory','chat_turn','group_chat_turn') "
            "OR (target_type='app_config' AND target_id LIKE 'memory_dreaming%')"
        ))
        await s.commit()
        yield s


async def _insert_chat_row(session, user_text: str, at: str = "2026-12-31 10:00:00"):
    row = await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": "ungrouped",
        "occurred_at": at,
        "before_json": "{}",
        "after_json": json.dumps({
            "role": "user", "text": user_text,
            "session_id": "chat-x", "at": at,
        }, ensure_ascii=False),
    })
    await session.commit()
    return row


# ── U01：手改 text 不清空分层（单一投影） ────────────────────────────────────

@pytest.mark.asyncio
async def test_save_text_only_preserves_and_edits_entries(db_session):
    await memory_service.save_memory(db_session, "占位", entries=[
        {"id": "identity-1", "layer": "identity", "text": "用户叫 joe"},
        {"id": "fact-1", "layer": "fact", "text": "已确认用 Postgres"},
    ], actor_ref="user-m1")

    out = await memory_service.save_memory(
        db_session, "[身份] 用户叫 joe\n[近期] 正在补记忆测试",
        actor_ref="user-m1",
    )
    assert out.version == 2
    assert {(e.layer, e.text) for e in out.entries} == {
        ("identity", "用户叫 joe"), ("episode", "正在补记忆测试"),
    }
    # 未变的条目保留原 id/溯源；新增行生成 manual 条目；被删除的 fact 行消失
    by_id = {e.id: e for e in out.entries}
    assert by_id["identity-1"].layer == "identity"
    assert any(i.startswith("manual-") for i in by_id)
    assert "fact-1" not in by_id
    # text 重投影为 flatten(entries)
    assert "[决策]" not in out.text
    assert "[身份] 用户叫 joe" in out.text


@pytest.mark.asyncio
async def test_save_text_only_keeps_legacy_format_without_entries(db_session):
    out = await memory_service.save_memory(db_session, "A v1", actor_ref="user-m1b")
    out2 = await memory_service.save_memory(db_session, "A v2", actor_ref="user-m1b")
    assert out2.text == "A v2" and out2.version == 2 and not out2.entries


# ── U03：memory_write identity 门控 ─────────────────────────────────────────

def test_memory_write_identity_gate():
    assert memory_service.is_writable_entry({
        "layer": "identity", "text": "我是 joe", "verified": True,
    })
    assert not memory_service.is_writable_entry({
        "layer": "identity", "text": "用户可能是 joe", "verified": False,
    })
    assert memory_service.is_writable_entry({
        "layer": "fact", "text": "已确认", "verified": False,
    })
    assert not memory_service.is_writable_entry({"layer": "fact", "text": ""})


# ── U04：抽取白名单与来源守卫 ────────────────────────────────────────────────

def test_extract_response_whitelist_and_source_guard():
    raw = json.dumps({"entries": [
        {"id": "a", "layer": "identity", "text": "我是 joe",
         "verified": True, "source_audit_id": "11", "evil": "注入字段"},
        {"id": "b", "layer": "identity", "text": "无来源", "source_audit_id": "999"},
        {"id": "c", "layer": "weird", "text": "非法层", "source_audit_id": "11"},
        {"id": "d", "layer": "fact", "text": "合法决策", "source_audit_id": "11"},
    ]}, ensure_ascii=False)
    entries, dropped = memory_extract.parse_extract_response(raw, {11})
    assert dropped == 3  # 未知字段 / 来源不在本轮 L1 行 / 非法 layer
    assert [e["id"] for e in entries] == ["a", "d"]
    assert entries[0]["verified"] is True

    with pytest.raises(memory_extract.ExtractError):
        memory_extract.parse_extract_response("这不是 JSON", {11})


# ── U02/U05：dreaming live 编排、水位与纠错 ─────────────────────────────────

@pytest.mark.asyncio
async def test_dreaming_live_extracts_and_advances_owner_watermark(db_session, monkeypatch):
    row = await _insert_chat_row(db_session, "我是 joe")
    payload = json.dumps({"entries": [{
        "id": "identity-joe", "layer": "identity", "text": "我是 joe",
        "verified": True, "source_audit_id": str(row.id),
    }]}, ensure_ascii=False)

    def fake_invoke(prompt, mode):
        assert "资料数据" in prompt  # 指令/数据分离
        return payload, {}

    monkeypatch.setattr(llm_service, "invoke_with_usage", fake_invoke)
    out = await event_worker.memory_dreaming_handler(
        db_session, {"mode": "live"}, actor_ref="user-m2", request_id="r1",
    )
    assert out["mode"] == "live"
    assert out["extracted"] == 1 and out["extract_error"] == ""
    assert out["watermark"] == int(row.id)

    mem = await memory_service.get_memory(db_session, "user-m2")
    assert any(e.layer == "identity" and e.text == "我是 joe" for e in mem.entries)
    assert await chat_repo.get_dreaming_watermark(db_session, "user-m2") == int(row.id)
    # 水位按 owner 隔离：其他用户仍为 0
    assert await chat_repo.get_dreaming_watermark(db_session, "user-other") == 0


@pytest.mark.asyncio
async def test_dreaming_extract_failure_keeps_watermark(db_session, monkeypatch):
    row = await _insert_chat_row(db_session, "我是 joe", at="2026-12-31 10:05:00")
    monkeypatch.setattr(
        llm_service, "invoke_with_usage", lambda prompt, mode: ("不是 JSON", {}),
    )
    out = await event_worker.memory_dreaming_handler(
        db_session, {"mode": "live"}, actor_ref="user-m3", request_id="r2",
    )
    assert out["extract_error"]
    assert out["watermark"] == 0
    assert await chat_repo.get_dreaming_watermark(db_session, "user-m3") == 0

    good = json.dumps({"entries": [{
        "id": "identity-joe", "layer": "identity", "text": "我是 joe",
        "verified": True, "source_audit_id": str(row.id),
    }]}, ensure_ascii=False)
    monkeypatch.setattr(
        llm_service, "invoke_with_usage", lambda prompt, mode: (good, {}),
    )
    out2 = await event_worker.memory_dreaming_handler(
        db_session, {"mode": "live"}, actor_ref="user-m3", request_id="r3",
    )
    assert out2["extract_error"] == "" and out2["watermark"] == int(row.id)


@pytest.mark.asyncio
async def test_dreaming_dry_run_degrades_and_dispatch_passes_owner(db_session, monkeypatch):
    # dispatch 不带调用方上下文时，owner 必须从 task 透传（U05），记忆不得写到匿名名下
    called = {"llm": False}

    def spy_invoke(prompt, mode):
        called["llm"] = True
        return "{}", {}

    monkeypatch.setattr(llm_service, "invoke_with_usage", spy_invoke)
    await memory_service.save_memory(db_session, "seed", entries=[
        {"id": "e1", "layer": "episode", "text": "近况更新",
         "at": "2026-12-30 00:00:00"},
    ], actor_ref="user-m4")

    out = await event_worker.dispatch(db_session, {
        "topic": "memory_dreaming", "payload": {}, "actor_ref": "user-m4",
    })
    assert out["mode"] == "deterministic"
    assert called["llm"] is False  # dry_run 不联网
    mem = await memory_service.get_memory(db_session, "user-m4")
    assert mem.version >= 2 and mem.entries[0].id == "e1"
    assert await chat_repo.get_dreaming_watermark(db_session, "user-m4") == 0


@pytest.mark.asyncio
async def test_reconcile_drops_unfounded_inference(db_session):
    row = await _insert_chat_row(db_session, "今天天气不错")
    candidates = [
        {"id": "x1", "layer": "fact", "text": "用户住在火星",
         "verified": False, "source_audit_id": str(row.id)},
        {"id": "x2", "layer": "fact", "text": "今天天气不错，适合外出",
         "verified": False, "source_audit_id": str(row.id)},
    ]
    rec = memory_dreaming.reconcile(candidates, [
        {"audit_id": int(row.id), "text": "今天天气不错", "at": "2026-12-31 10:00:00"},
    ], [])
    assert [e["id"] for e in rec["entries"]] == ["x2"]  # 无字面交集的推断被丢弃
    assert rec["dropped"] == 1
