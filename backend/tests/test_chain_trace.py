"""复盘链路埋点回归：需求→意图→工具/技能调用写入与查询。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.repositories import audit_repo
from app.schemas.agent_catalog import AgentChatIn
from app.services import agent_chat_service, chain_trace_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='chain_trace'"
        ))
        await s.commit()
        yield s


def test_collect_skills_dedup_and_sources():
    skills = chain_trace_service.collect_skills(
        message="用 frontend-design 技能重写页面",
        inline_skill="grill-me",
        declared_skills=["frontend-design", "wechat-publisher"],
        custom_skill_names=["my-skill"],
        intent_payload={"slots": {"skill": {"value": "grill-me"}}},
    )
    by_name = {s["name"]: s for s in skills}
    assert by_name["grill-me"]["source"] == "inline"          # inline 优先
    assert by_name["frontend-design"]["source"] == "detected"  # 消息点名优先于 agent 声明
    assert by_name["wechat-publisher"]["source"] == "agent"
    assert by_name["my-skill"]["source"] == "custom"
    assert by_name["grill-me"]["executor_binding"] == "prompt_only"


def test_collect_tool_names_dedup():
    usage = {"tool_calls": [
        {"name": "web_search"}, {"tool_name": "web_search"}, {"name": "memory_write"},
    ]}
    assert chain_trace_service.collect_tool_names(usage) == ["web_search", "memory_write"]


def test_collect_prompt_refs_prefers_trace():
    refs = ["roles/analyst@1.0.0", "global/shared/no_parrot@deadbeef"]
    assert chain_trace_service.collect_prompt_refs({"prompt_refs": refs}) == refs
    assert isinstance(chain_trace_service.collect_prompt_refs({"prompt_refs": []}), list)
    assert isinstance(chain_trace_service.collect_prompt_refs(None), list)


@pytest.mark.asyncio
async def test_chat_writes_chain_summary_and_skill_invocation(db_session, monkeypatch):
    from app.services import agent_adapter_service

    async def fake_run(prompt, mode, **kwargs):
        # 模拟工具调用与角色 prompt 加载事实，验证汇总里的 tool_names / prompt_refs
        from agent.roles.prompt_bundle import render
        render("senior_engineer")
        return "已访谈", None, {"tool_calls": [{"name": "web_search"}]}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", lambda s, a: _two(""))
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", lambda s, a: _two([]))
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", lambda s, a: _two([]))

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(
        message="管家小程序，帮我聊透需求", skill="grill-me",
        mode="dry_run", group_id="trace-test",
    )
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="req-chain-1"
    )

    summary = await audit_repo.list_chain_traces(
        db_session, action="chat_chain_summary", trace_id="req-chain-1"
    )
    assert len(summary) == 1
    payload = audit_repo.payload_of(summary[0])
    assert payload["message"] == "管家小程序，帮我聊透需求"
    assert payload["intent"].get("intent_name") or payload["intent_name"]
    assert "grill-me" in payload["skill_names"]
    assert "web_search" in payload["tool_names"]
    assert payload["reply_summary"] == "已访谈"
    assert payload["elapsed_ms"] >= 0
    assert isinstance(payload["prompt_refs"], list)
    assert "roles/senior_engineer@1.0.0" in payload["prompt_refs"]
    assert summary[0].actor_ref == "tester"

    invocations = await audit_repo.list_chain_traces(
        db_session, action="skill_invocation", trace_id="req-chain-1"
    )
    assert any(audit_repo.payload_of(r)["skill_name"] == "grill-me" for r in invocations)
    assert all(audit_repo.payload_of(r)["trace_id"] == "req-chain-1" for r in invocations)

    full = await audit_repo.list_trace_rows(db_session, "req-chain-1")
    actions = {r.action for r in full}
    assert "chat_chain_summary" in actions
    assert "skill_invocation" in actions


@pytest.mark.asyncio
async def test_chain_traces_are_user_scoped(db_session):
    t1 = chain_trace_service.make_trace_id("req-user-a")
    t2 = chain_trace_service.make_trace_id("req-user-b")
    await chain_trace_service.write_chain_summary(
        db_session, message="A", intent=_FakeIntent(), intent_payload={},
        actor_ref="user:A", request_id="req-user-a", trace_id=t1,
    )
    await chain_trace_service.write_chain_summary(
        db_session, message="B", intent=_FakeIntent(), intent_payload={},
        actor_ref="user:B", request_id="req-user-b", trace_id=t2,
    )
    await db_session.commit()

    rows_a = await audit_repo.list_chain_traces(db_session, actor_ref="user:A")
    rows_b = await audit_repo.list_chain_traces(db_session, actor_ref="user:B")
    assert [audit_repo.payload_of(r)["message"] for r in rows_a] == ["A"]
    assert [audit_repo.payload_of(r)["message"] for r in rows_b] == ["B"]


@pytest.mark.asyncio
async def test_trace_api_lists_chains(app_client):
    r = await app_client.get("/api/v1/trace/chains")
    assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert "items" in body and "total" in body


@pytest.mark.asyncio
async def test_case_label_write_relabel_and_query(db_session):
    tid = chain_trace_service.make_trace_id("req-case-1")
    await chain_trace_service.write_case_label(
        db_session, trace_id=tid, label="badcase", note="答非所问",
        message="帮我聊透需求", intent_name="unknown", actor_ref="user:A",
    )
    await chain_trace_service.write_case_label(
        db_session, trace_id=tid, label="goodcase", note="后来改好了",
        message="帮我聊透需求", intent_name="stock_analysis", actor_ref="user:A",
    )
    await db_session.commit()

    latest = await audit_repo.latest_case_labels(db_session, actor_ref="user:A", trace_ids=[tid])
    assert latest[tid]["label"] == "goodcase"  # append-only 取末条

    bad = await audit_repo.list_case_labels(db_session, actor_ref="user:A", label="badcase")
    assert str(bad[0].target_id) == tid  # 历史标记仍可查
    other = await audit_repo.latest_case_labels(db_session, actor_ref="user:B", trace_ids=[tid])
    assert other == {}  # 用户隔离

    with pytest.raises(ValueError):
        await chain_trace_service.write_case_label(db_session, trace_id=tid, label="invalid")


@pytest.mark.asyncio
async def test_trace_api_mark_case(app_client):
    # 未登录时用稳定的 client_id 派生 actor_ref，使标记可跨请求回读。
    cid = "test-client-1"
    r = await app_client.put(
        "/api/v1/trace/chains/req-api-case/case",
        json={"label": "badcase", "note": "测试标记", "message": "需求", "client_id": cid},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["label"] == "badcase"

    r2 = await app_client.get(f"/api/v1/trace/chains/req-api-case/case?client_id={cid}")
    assert r2.status_code == 200, r2.text
    assert r2.json()["data"]["case"]["label"] == "badcase"

    r3 = await app_client.get(f"/api/v1/trace/cases?label=badcase&client_id={cid}")
    assert r3.status_code == 200, r3.text
    assert any(i["trace_id"] == "req-api-case" for i in r3.json()["data"]["items"])


async def _two(value):
    return value


class _FakeIntent:
    intent_name = "unknown"
    confidence = 0.0
    risk_level = "low"
    target_workflow = ""
