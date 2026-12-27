"""资源用户隔离回归：审计快照与事件按 actor_ref 分区。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import scope
from app.repositories import audit_repo, chat_repo, event_repo
from app.services import skill_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_id IN "
            "('wf-a','wf-b','custom_skill','run-old','run-new')"
        ))
        await s.execute(text("DELETE FROM event WHERE event_id IN ('e-a','e-b')"))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_audit_snapshot_resources_are_user_scoped(db_session):
    await chat_repo.insert_workflow(
        db_session, "wf-a", {"version": 1, "name": "A"}, actor_ref="user:A",
    )
    await chat_repo.insert_workflow(
        db_session, "wf-b", {"version": 1, "name": "B"}, actor_ref="user:B",
    )
    await chat_repo.insert_catalog_snapshot(
        db_session, "custom_agent", [{"id": "agent-a"}], actor_ref="user:A",
    )
    await chat_repo.insert_catalog_snapshot(
        db_session, "custom_agent", [{"id": "agent-b"}], actor_ref="user:B",
    )
    await chat_repo.insert_global_memory(
        db_session, "A memory", version=1, actor_ref="user:A",
    )
    await chat_repo.insert_global_memory(
        db_session, "B memory", version=2, actor_ref="user:B",
    )
    await db_session.commit()

    token_a = scope.set_actor_ref("user:A")
    try:
        workflows_a = {chat_repo.payload(r).get("workflow_id") for r in await chat_repo.list_workflows(db_session)}
        catalog_a = chat_repo.payload(await chat_repo.latest_catalog_snapshot(db_session, "custom_agent"))
        memory_a = chat_repo.payload(await chat_repo.latest_global_memory(db_session))
    finally:
        scope.reset_actor_ref(token_a)

    assert "wf-a" in workflows_a
    assert "wf-b" not in workflows_a
    assert [i["id"] for i in catalog_a["items"]] == ["agent-a"]
    assert memory_a["text"] == "A memory"

    token_b = scope.set_actor_ref("user:B")
    try:
        workflows_b = {chat_repo.payload(r).get("workflow_id") for r in await chat_repo.list_workflows(db_session)}
        catalog_b = chat_repo.payload(await chat_repo.latest_catalog_snapshot(db_session, "custom_agent"))
        memory_b = chat_repo.payload(await chat_repo.latest_global_memory(db_session))
    finally:
        scope.reset_actor_ref(token_b)

    assert "wf-b" in workflows_b
    assert "wf-a" not in workflows_b
    assert [i["id"] for i in catalog_b["items"]] == ["agent-b"]
    assert memory_b["text"] == "B memory"


@pytest.mark.asyncio
async def test_events_are_user_scoped(db_session):
    await event_repo.append_event(
        db_session, event_id="e-a", source="test", type="t", actor_ref="user:A",
    )
    await event_repo.append_event(
        db_session, event_id="e-b", source="test", type="t", actor_ref="user:B",
    )
    await db_session.commit()

    token = scope.set_actor_ref("user:A")
    try:
        ids_a = {e.event_id for e in await event_repo.list_events(db_session)}
    finally:
        scope.reset_actor_ref(token)

    token = scope.set_actor_ref("user:B")
    try:
        ids_b = {e.event_id for e in await event_repo.list_events(db_session)}
    finally:
        scope.reset_actor_ref(token)

    # 系统默认事件（actor_ref 为空）对所有人可见，因此只断言本人事件可见、他人事件不可见。
    assert "e-a" in ids_a and "e-b" not in ids_a
    assert "e-b" in ids_b and "e-a" not in ids_b


@pytest.mark.asyncio
async def test_custom_skills_are_user_scoped(db_session):
    await skill_service.save_custom(
        db_session,
        {"name": "skill-a", "description": "A", "body": "rules A", "enabled": True},
        actor_ref="user:A",
    )
    await db_session.commit()

    token_a = scope.set_actor_ref("user:A")
    try:
        names_a = [i["name"] for i in await skill_service.list_custom(db_session)]
    finally:
        scope.reset_actor_ref(token_a)

    token_b = scope.set_actor_ref("user:B")
    try:
        names_b = [i["name"] for i in await skill_service.list_custom(db_session)]
        await skill_service.save_custom(
            db_session,
            {"name": "skill-b", "description": "B", "body": "rules B", "enabled": True},
            actor_ref="user:B",
        )
        await db_session.commit()
    finally:
        scope.reset_actor_ref(token_b)

    assert names_a == ["skill-a"]
    assert names_b == []

    token_a = scope.set_actor_ref("user:A")
    try:
        names_a_again = [i["name"] for i in await skill_service.list_custom(db_session)]
    finally:
        scope.reset_actor_ref(token_a)
    assert names_a_again == ["skill-a"]

    token_b = scope.set_actor_ref("user:B")
    try:
        names_b_again = [i["name"] for i in await skill_service.list_custom(db_session)]
    finally:
        scope.reset_actor_ref(token_b)
    assert names_b_again == ["skill-b"]


@pytest.mark.asyncio
async def test_list_workflows_latest_and_deleted_tombstone(db_session):
    """工作流快照 append-only：多次编辑取最新定义；删除墓碑排除。"""
    await chat_repo.insert_workflow(
        db_session, "wf-rev", {"version": 1, "name": "old"}, actor_ref="tester",
    )
    await chat_repo.insert_workflow(
        db_session, "wf-rev", {"version": 2, "name": "new"}, actor_ref="tester",
    )
    await chat_repo.insert_workflow(
        db_session, "wf-del", {"version": 1, "name": "del"}, actor_ref="tester",
    )
    # 删除墓碑：target_id=wf-del, action=workflow_deleted
    await audit_repo.insert_audit(db_session, {
        "action": "workflow_deleted", "target_type": "workflow",
        "target_id": "wf-del", "occurred_at": "2026-01-01 00:00:00",
        "after_json": "{}", "actor_ref": "tester",
    })
    await db_session.commit()

    rows = await chat_repo.list_workflows(db_session, actor_ref="tester")
    by_wid = {chat_repo.payload(r).get("workflow_id"): chat_repo.payload(r) for r in rows}
    assert by_wid["wf-rev"]["definition"]["name"] == "new"  # 最新定义
    assert "wf-del" not in by_wid  # 已删除


@pytest.mark.asyncio
async def test_workflow_runs_latest_state_and_limit(db_session):
    """每条 run 取最新 state；limit 按最新 run 早停。"""
    await chat_repo.insert_workflow_run(
        db_session, "run-old", "wf-runs", {"workflow_id": "wf-runs", "run_id": "run-old", "status": "running"},
    )
    await chat_repo.insert_workflow_run(
        db_session, "run-old", "wf-runs", {"workflow_id": "wf-runs", "run_id": "run-old", "status": "succeeded"},
    )
    await chat_repo.insert_workflow_run(
        db_session, "run-new", "wf-runs", {"workflow_id": "wf-runs", "run_id": "run-new", "status": "failed"},
    )
    await db_session.commit()

    rows = await chat_repo.list_workflow_runs(db_session, "wf-runs")
    states = {chat_repo.payload(r)["state"]["run_id"]: chat_repo.payload(r)["state"]["status"] for r in rows}
    assert states == {"run-old": "succeeded", "run-new": "failed"}  # 旧 run 取最新一条，非首次

    limited = await chat_repo.list_workflow_runs(db_session, "wf-runs", limit=1)
    limited_state = chat_repo.payload(limited[0])["state"]
    assert limited_state["run_id"] == "run-new"  # 倒序早停：保留最新 run
    assert len(limited) == 1


@pytest.mark.asyncio
async def test_list_workflow_runs_filters_workflow_and_version(db_session):
    """SQL 侧下推 workflow_id / workflow_version，隔离其它工作流与版本。"""
    await chat_repo.insert_workflow_run(
        db_session, "r-v1", "wf-a", {"workflow_id": "wf-a", "run_id": "r-v1", "workflow_version": 1},
    )
    await chat_repo.insert_workflow_run(
        db_session, "r-v2", "wf-a", {"workflow_id": "wf-a", "run_id": "r-v2", "workflow_version": 2},
    )
    await chat_repo.insert_workflow_run(
        db_session, "r-b", "wf-b", {"workflow_id": "wf-b", "run_id": "r-b", "workflow_version": 2},
    )
    await db_session.commit()

    rows = await chat_repo.list_workflow_runs(db_session, "wf-a", workflow_version=2)
    assert [chat_repo.payload(r)["state"]["run_id"] for r in rows] == ["r-v2"]


@pytest.mark.asyncio
async def test_run_list_summary_projection(app_client, db_session):
    """运行列表默认返回摘要；?summary=false 才返回完整运行快照。"""
    state = {
        "run_id": "r-summary", "workflow_id": "wf-summary", "workflow_version": 1,
        "status": "succeeded", "inputs": {"symbol": "NVDA"},
        "definition_snapshot": {"name": "snap", "nodes": [{"id": "a"}]},
        "events": [{"event": "run_started", "at": "2026-12-27 10:00:00"}],
        "history": [{"from": "running", "to": "succeeded"}],
        "node_states": [
            {"node_id": "a", "status": "succeeded", "output": "done",
             "inputs": {"secret": "hidden"}},
        ],
    }
    await chat_repo.insert_workflow_run(db_session, "r-summary", "wf-summary", state)
    await db_session.commit()

    r = await app_client.get("/api/v1/workflows/wf-summary/runs")
    assert r.status_code == 200, r.text
    item = r.json()["data"][0]
    assert item["summary"] is True
    assert item["started_at"] == "2026-12-27 10:00:00"
    assert item["node_states"][0]["has_inputs"] is True
    assert item["node_states"][0]["has_output"] is True
    for key in ("definition_snapshot", "inputs", "events", "history"):
        assert key not in item

    full = await app_client.get("/api/v1/workflows/wf-summary/runs?summary=false")
    assert full.status_code == 200, full.text
    assert full.json()["data"][0]["definition_snapshot"]["name"] == "snap"


@pytest.mark.asyncio
async def test_workflow_and_version_lists_use_brief_definitions(app_client):
    """工作流列表与版本列表默认去掉脚本正文和 meta，只保留画布/下拉所需字段。"""
    from app.workflows import default_task_workflow

    wf = default_task_workflow().model_dump(mode="json")
    saved = await app_client.put("/api/v1/workflows/wf-brief-check", json={
        "name": "brief-check", "definition": wf,
    })
    assert saved.status_code == 200, saved.text
    wid = saved.json()["data"]["workflow_id"]

    listed = await app_client.get("/api/v1/workflows")
    assert listed.status_code == 200, listed.text
    item = next(x for x in listed.json()["data"] if x["workflow_id"] == wid)
    assert all("script" not in n and "meta" not in n for n in item["definition"]["nodes"])

    versions = await app_client.get(f"/api/v1/workflows/{wid}/versions")
    assert versions.status_code == 200, versions.text
    assert all(
        "script" not in n and "meta" not in n
        for v in versions.json()["data"] for n in v["definition"]["nodes"]
    )
    full = await app_client.get(f"/api/v1/workflows/{wid}/versions?include_definition=1")
    assert full.status_code == 200, full.text
    assert any("script" in n for v in full.json()["data"] for n in v["definition"]["nodes"])
