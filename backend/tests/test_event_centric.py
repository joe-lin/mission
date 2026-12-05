"""event-centric 主链路测试：ingest → 规则 → 打点 → 时间线 → 审批。"""
import pytest


@pytest.mark.asyncio
async def test_event_inbox_empty(app_client):
    r = await app_client.get("/api/v1/event-inbox")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["items"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_rule_crud_and_ingest_dispatch(app_client):
    r = await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": ["test.event"], "priority": 0,
        "target_agent_id": "coder", "target_mode": "live",
    })
    assert r.status_code == 200
    rule_id = r.json()["data"]["id"]

    r = await app_client.get("/api/v1/event-inbox/rules")
    assert r.status_code == 200
    rules = r.json()["data"]
    assert any(x["id"] == rule_id and x["target_agent_id"] == "coder" for x in rules)

    r = await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": "evt-test-1", "type": "test.event", "subject": "样例",
        "summary": "摘要",
    })
    assert r.status_code == 200, r.text
    event = r.json()["data"]["events"][0]
    assert event["event_id"] == "evt-test-1"
    assert event["dispatched"] is True

    r = await app_client.get("/api/v1/event-inbox")
    items = r.json()["data"]["items"]
    # 分派后保持 pending，由 event_worker 认领后才置 processing。
    assert any(i["key"] == "evt-test-1" and i["status"] == "pending" for i in items)


@pytest.mark.asyncio
async def test_timeline_records_every_step(app_client):
    await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": [], "priority": 0,
        "target_agent_id": "coder", "target_mode": "live",
    })
    await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": "evt-timeline", "type": "any.event", "subject": "时间线",
    })
    r = await app_client.get("/api/v1/event-inbox/evt-timeline/timeline")
    assert r.status_code == 200
    actions = [e["action"] for e in r.json()["data"]["events"]]
    assert actions == ["ingest", "route", "dispatch"]
    route_step = next(e for e in r.json()["data"]["events"] if e["action"] == "route")
    assert route_step["detail"]["target_agent_id"] == "coder"


@pytest.mark.asyncio
async def test_approval_recorded_in_timeline(app_client):
    await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": [], "priority": 0,
        "target_agent_id": "coder", "target_mode": "live",
    })
    await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": "evt-approval", "type": "any.event",
    })
    r = await app_client.post("/api/v1/event-inbox/evt-approval/approvals", json={
        "action_type": "deploy", "decision": "approved",
        "approver_ref": "u1", "reason": "确认上线",
    })
    assert r.status_code == 200
    assert r.json()["data"]["decision"] == "approved"

    r = await app_client.get("/api/v1/event-inbox/evt-approval/approvals")
    approvals = r.json()["data"]
    assert len(approvals) == 1 and approvals[0]["reason"] == "确认上线"

    r = await app_client.get("/api/v1/event-inbox/evt-approval/timeline")
    actions = [e["action"] for e in r.json()["data"]["events"]]
    assert "approval_decision" in actions


@pytest.mark.asyncio
async def test_status_change_requires_record(app_client):
    await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": [], "priority": 0,
        "target_agent_id": "coder", "target_mode": "live",
    })
    await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": "evt-status", "type": "any.event",
    })
    r = await app_client.post("/api/v1/event-inbox/evt-status/status", json={
        "status": "done", "reason": "人工确认",
    })
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "done"

    r = await app_client.get("/api/v1/event-inbox/evt-status/timeline")
    steps = [e for e in r.json()["data"]["events"] if e["action"] == "status_change"]
    assert len(steps) == 1
    assert steps[0]["detail"]["to"] == "done"


@pytest.mark.asyncio
async def test_duplicate_ingest_is_idempotent(app_client):
    payload = {"event_id": "evt-dup", "type": "any.event", "subject": "重复"}
    for _ in range(2):
        r = await app_client.post("/api/v1/sources/webhook/ingest", json=payload)
        assert r.status_code == 200
    r = await app_client.get("/api/v1/event-inbox")
    matches = [i for i in r.json()["data"]["items"] if i["key"] == "evt-dup"]
    assert len(matches) == 1


@pytest.mark.asyncio
async def test_workflow_clone_and_version_get(app_client):
    definition = {
        "version": 1, "name": "源工作流",
        "nodes": [{"id": "start", "kind": "echo", "position": {"x": 40, "y": 40}, "meta": {"output": "hi"}}],
        "edges": [],
    }
    r = await app_client.put("/api/v1/workflows/wf-src", json={
        "name": "源工作流", "definition": definition,
    })
    assert r.status_code == 200, r.text
    version = r.json()["data"]["version"]

    r = await app_client.get(f"/api/v1/workflows/wf-src?version={version}")
    assert r.status_code == 200
    assert r.json()["data"]["definition"]["name"] == "源工作流"

    r = await app_client.post("/api/v1/workflows/wf-src/clone", json={"name": "复制工作流"})
    assert r.status_code == 200, r.text
    clone = r.json()["data"]
    assert clone["workflow_id"].startswith("wf-")
    assert clone["definition"]["name"] == "复制工作流"
    assert [n["id"] for n in clone["definition"]["nodes"]] == ["start"]


@pytest.mark.asyncio
async def test_script_node_dry_run_and_live(monkeypatch):
    import settings
    from agent.runtime.workflow_engine import _script_handler

    script = "import json,sys; print(json.load(sys.stdin)['x'].upper())"
    meta = {"script": script, "_ctx": {"mode": "dry_run"}}
    out, err = await _script_handler({"x": "hi"}, meta)
    assert "未执行" in out and err == ""

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    out, err = await _script_handler({"x": "hi"}, {**meta, "_ctx": {"mode": "live"}})
    assert out.strip() == "HI" and err == ""

    with pytest.raises(ValueError):
        await _script_handler({}, {
            "script": script, "script_path": "../outside.py",
            "_ctx": {"mode": "live"},
        })
