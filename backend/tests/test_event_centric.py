"""event-centric 主链路测试：ingest → 规则 → 打点 → 时间线 → 审批。"""
import importlib.util
from pathlib import Path

import pytest


@pytest.mark.asyncio
async def test_event_inbox_empty(app_client):
    r = await app_client.get("/api/v1/event-inbox")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["items"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_inbox_pagination_and_search(app_client):
    """分页下推 SQL 后：total/pages 正确、各页无重叠、search 生效。"""
    for i in range(5):
        r = await app_client.post("/api/v1/sources/webhook/ingest", json={
            "event_id": f"evt-page-{i}", "type": "page.event",
            "subject": f"分页测试-{i}",
        })
        assert r.status_code == 200, r.text

    r = await app_client.get("/api/v1/event-inbox?search=分页测试&page=1&page_size=2")
    assert r.status_code == 200, r.text
    p1 = r.json()["data"]
    assert p1["total"] == 5
    assert p1["pages"] == 3
    assert len(p1["items"]) == 2

    r = await app_client.get("/api/v1/event-inbox?search=分页测试&page=2&page_size=2")
    p2 = r.json()["data"]
    r = await app_client.get("/api/v1/event-inbox?search=分页测试&page=3&page_size=2")
    p3 = r.json()["data"]

    keys1 = {i["key"] for i in p1["items"]}
    keys2 = {i["key"] for i in p2["items"]}
    keys3 = {i["key"] for i in p3["items"]}
    assert keys1.isdisjoint(keys2) and keys1.isdisjoint(keys3) and keys2.isdisjoint(keys3)
    assert keys1 | keys2 | keys3 == {f"evt-page-{i}" for i in range(5)}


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
async def test_workflow_version_bumps_only_after_run(app_client):
    wid = "wf-version-rule"

    async def save(name: str) -> int:
        payload = {
            "name": name,
            "definition": {
                "version": 1, "name": name,
                "nodes": [{
                    "id": "start", "name": name, "kind": "echo",
                    "position": {"x": 40, "y": 40}, "meta": {"output": "hi"},
                }],
                "edges": [],
            },
        }
        r = await app_client.put(f"/api/v1/workflows/{wid}", json=payload)
        assert r.status_code == 200, r.text
        return r.json()["data"]["version"]

    assert await save("v1") == 1
    # 当前版本尚未被实例跑过：多次改动仍归属 v1。
    assert await save("v1-改1") == 1
    assert await save("v1-改2") == 1

    for version in (1, 2):
        r = await app_client.post(
            f"/api/v1/workflows/{wid}/runs",
            json={"workflow_id": wid, "workflow_version": version, "mode": "dry_run"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["data"]["workflow_version"] == version
        expected = version + 1
        assert await save(f"v{version}-跑后改动") == expected
        # 新版本跑之前，连续改动仍停在同一版本。
        assert await save(f"v{expected}-改2") == expected


@pytest.mark.asyncio
async def test_repeated_background_node_rerun_enqueues_each_time(app_client):
    """同一节点连续两次 background 重跑必须各自入队，第二次不得被幂等去重。

    回归：此前 rerun 的 outbox 幂等键用 request_id[:8] or 'bg'，前端不传
    request_id 时恒为 'bg'，第二次重跑被 enqueue 去重、节点停在 pending。
    """
    wid = "wf-rerun-idem"
    r = await app_client.put(f"/api/v1/workflows/{wid}", json={
        "name": "rerun demo",
        "definition": {
            "version": 1, "name": "rerun demo",
            "nodes": [{
                "id": "a", "name": "A", "kind": "echo",
                "position": {"x": 40, "y": 40}, "meta": {"output": "hi"},
            }],
            "edges": [],
        },
    })
    assert r.status_code == 200, r.text

    r = await app_client.post(f"/api/v1/workflows/{wid}/runs", json={
        "workflow_id": wid, "mode": "dry_run",
    })
    assert r.status_code == 200, r.text
    run_id = r.json()["data"]["run_id"]

    for _ in range(2):
        resp = await app_client.post(
            f"/api/v1/workflows/{wid}/runs/{run_id}/nodes/a/rerun",
            json={"background": True, "only_node": True},
        )
        assert resp.status_code == 200, resp.text

    from app.services import outbox_service
    from dependencies import get_session

    # 用与 app_client 相同的库读出队任务（TestClient 共享应用依赖的 session factory）。
    async for session in get_session():
        tasks = await outbox_service.list_tasks(session)
        rerun_tasks = [t for t in tasks if t.get("run_id") == run_id
                       and str(t.get("task_id", "")).startswith("node-rerun-")]
        assert len(rerun_tasks) == 2, rerun_tasks
        assert rerun_tasks[0]["task_id"] != rerun_tasks[1]["task_id"]
        break


def test_builtin_workflows_registered_from_app_workflows():
    from app.api.v1.workflow import _BUILTIN
    from app.workflows import (
        CODE_DELIVERY_ID, DEFAULT_ID, DEFAULT_TASK_ID, PICTURE_BOOK_ID,
        STOCK_INVESTMENT_ID, WECHAT_ARTICLE_ID,
    )

    assert set(_BUILTIN) == {
        DEFAULT_ID, DEFAULT_TASK_ID, STOCK_INVESTMENT_ID, CODE_DELIVERY_ID,
        PICTURE_BOOK_ID, WECHAT_ARTICLE_ID,
    }
    for workflow_id, factory in _BUILTIN.items():
        definition = factory()
        assert definition.nodes
        # default v3 / wechat-article v2 已升级到 AgentFlow；其余内置保持 v1。
        expected_version = {
            DEFAULT_TASK_ID: 3,
            WECHAT_ARTICLE_ID: 2,
        }.get(workflow_id, 1)
        assert definition.version == expected_version


@pytest.mark.asyncio
async def test_picture_book_builtin_workflow(app_client):
    r = await app_client.get("/api/v1/workflows/picture-book")
    assert r.status_code == 200, r.text
    definition = r.json()["data"]["definition"]
    assert definition["name"] == "绘本制作（StoryCraft）"
    assert [n["id"] for n in definition["nodes"]] == [
        "book-inputs", "config", "story", "story-review", "illustrate",
        "assets", "pdf-review", "pdf",
    ]
    scripts = [n["script_path"] for n in definition["nodes"] if n["kind"] == "script"]
    assert scripts == [
        "app/workflows/picture_book/scripts/collect_inputs.py",
        "app/workflows/picture_book/scripts/validate_config.py",
        "app/workflows/picture_book/scripts/generate_story.py",
        "app/workflows/picture_book/scripts/generate_images.py",
        "app/workflows/picture_book/scripts/validate_assets.py",
        "app/workflows/picture_book/scripts/compose_pdf.py",
    ]
    inputs = next(n for n in definition["nodes"] if n["id"] == "book-inputs")
    assert [f["key"] for f in inputs["meta"]["form_fields"]][:3] == [
        "idea", "character", "num_scenes",
    ]
    for node in definition["nodes"]:
        if node["kind"] != "script":
            continue
        assert node["meta"]["script_path"] == node["script_path"]
        assert node["meta"]["script_path"].startswith("app/workflows/picture_book/scripts/")


def test_prepare_node_rerun_only_node_keeps_downstream():
    from agent.runtime.workflow_engine import engine
    from app.schemas.workflow import WorkflowDefinition, WorkflowRunState

    definition = WorkflowDefinition(version=1, name="demo", nodes=[
        {"id": "a", "kind": "echo"},
        {"id": "b", "kind": "echo", "depends_on": ["a"]},
        {"id": "c", "kind": "echo", "depends_on": ["b"]},
    ], edges=[])
    state = WorkflowRunState(run_id="r1", workflow_id="wf-demo", status="running", node_states=[
        {"node_id": "a", "status": "succeeded", "output": "A"},
        {"node_id": "b", "status": "succeeded", "output": "B"},
        {"node_id": "c", "status": "succeeded", "output": "C"},
    ])

    engine.prepare_node_rerun(definition, state, "b", only_node=True)
    by_id = {n.node_id: n for n in state.node_states}
    assert [by_id[k].status for k in ("a", "b", "c")] == ["succeeded", "pending", "succeeded"]
    assert [by_id[k].output for k in ("a", "b", "c")] == ["A", "", "C"]
    evt = next(e for e in state.events if e["event"] == "node_rerun")
    assert evt["only_node"] is True and evt["downstream"] == []

    state2 = WorkflowRunState(run_id="r2", workflow_id="wf-demo", status="running", node_states=[
        {"node_id": "a", "status": "succeeded", "output": "A"},
        {"node_id": "b", "status": "succeeded", "output": "B"},
        {"node_id": "c", "status": "succeeded", "output": "C"},
    ])
    engine.prepare_node_rerun(definition, state2, "b")
    by_id2 = {n.node_id: n for n in state2.node_states}
    assert [by_id2[k].status for k in ("a", "b", "c")] == ["succeeded", "pending", "pending"]
    assert by_id2["c"].output == ""


@pytest.mark.asyncio
async def test_engine_merges_top_level_script_fields_into_handler_meta():
    from agent.runtime.workflow_engine import WorkflowEngine
    from app.schemas.workflow import WorkflowDefinition, WorkflowRunState

    captured = {}

    async def capture(inputs, meta):
        captured.update({k: meta.get(k) for k in ("script_path", "script_language", "timeout_s")})
        return "ok", ""

    async def noop_persist(*args, **kwargs):
        return None

    eng = WorkflowEngine(handlers={"script": capture})
    eng._persist = noop_persist
    definition = WorkflowDefinition(version=1, name="demo", nodes=[{
        "id": "s1", "kind": "script",
        "script_path": "app/workflows/picture_book/scripts/collect_inputs.py",
        "timeout_s": 60,
    }])
    state = WorkflowRunState(
        run_id="r1", workflow_id="wf-demo", status="running",
        node_states=[{"node_id": "s1", "status": "pending"}],
    )
    await eng.run(None, definition, state, workflow_id="wf-demo", inputs={})

    assert captured["script_path"] == "app/workflows/picture_book/scripts/collect_inputs.py"
    assert captured["script_language"] == "python"
    assert captured["timeout_s"] == 60


@pytest.mark.asyncio
async def test_script_node_live_executes(app_client, monkeypatch):
    import settings

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    definition = {
        "version": 1, "name": "live-script",
        "nodes": [{
            "id": "s1", "kind": "script",
            "script": "import sys,json; print(json.load(sys.stdin)['x'].upper())",
        }],
        "edges": [],
    }
    r = await app_client.put("/api/v1/workflows/wf-live-script", json={
        "name": "live-script", "definition": definition,
    })
    assert r.status_code == 200, r.text
    r = await app_client.post("/api/v1/workflows/wf-live-script/runs", json={
        "workflow_id": "wf-live-script", "mode": "live", "input": {"x": "hi"},
    })
    assert r.status_code == 200, r.text
    node = r.json()["data"]["node_states"][0]
    assert node["status"] == "succeeded"
    assert node["output"].strip() == "HI"


@pytest.mark.asyncio
async def test_node_inputs_snapshot_recorded(app_client):
    definition = {
        "version": 1, "name": "inputs-demo",
        "nodes": [
            {"id": "s1", "kind": "script", "script": "import sys,json; print(json.load(sys.stdin)['x'])"},
            {"id": "s2", "kind": "script", "script": "import sys,json; print(json.load(sys.stdin)['s1'])"},
        ],
        "edges": [],
    }
    r = await app_client.put("/api/v1/workflows/wf-node-inputs", json={
        "name": "inputs-demo", "definition": definition,
    })
    assert r.status_code == 200, r.text
    r = await app_client.post("/api/v1/workflows/wf-node-inputs/runs", json={
        "workflow_id": "wf-node-inputs", "mode": "live",
        "input": {"x": "hello", "api_key": "sk-secret"},
    })
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["inputs"]["x"] == "hello"
    nodes = {n["node_id"]: n for n in data["node_states"]}
    assert nodes["s1"]["inputs"]["x"] == "hello"
    assert nodes["s1"]["inputs"]["api_key"] == "<redacted>"
    assert nodes["s2"]["inputs"]["x"] == "hello"
    assert nodes["s2"]["inputs"]["s1"] == nodes["s1"]["output"]
    assert "服务端 live 总闸未开启" in nodes["s2"]["output"]


def test_picture_book_scripts_use_vendored_storycraft():
    script = (Path(__file__).resolve().parents[1]
              / "app/workflows/picture_book/scripts/_common.py")
    spec = importlib.util.spec_from_file_location("picture_book_common", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    root = script.resolve().parents[1]
    assert mod.VENDOR_ROOT.resolve() == root
    assert (root / "storycraft" / "api_server" / "services.py").is_file()
    assert (root / "storycraft" / "core" / "pdf_generator.py").is_file()


@pytest.mark.asyncio
async def test_resume_after_gate_hydrates_upstream_outputs():
    from agent.runtime.workflow_engine import WorkflowEngine
    from app.schemas.workflow import WorkflowDefinition, WorkflowRunState

    captured = {}

    async def first(inputs, meta):
        return "UPSTREAM_OUTPUT", ""

    async def second(inputs, meta):
        captured.update(inputs)
        return "done", ""

    async def noop_persist(*args, **kwargs):
        return None

    eng = WorkflowEngine(handlers={"first": first, "second": second})
    eng._persist = noop_persist
    definition = WorkflowDefinition(version=1, name="demo", nodes=[
        {"id": "a", "kind": "script", "ref": "first"},
        {"id": "gate", "kind": "human_gate", "depends_on": ["a"]},
        {"id": "b", "kind": "script", "ref": "second", "depends_on": ["gate"]},
    ])
    state = WorkflowRunState(run_id="r1", workflow_id="wf-demo", status="running", node_states=[
        {"node_id": "a", "status": "pending"},
        {"node_id": "gate", "status": "pending"},
        {"node_id": "b", "status": "pending"},
    ])

    await eng.run(None, definition, state, workflow_id="wf-demo")
    assert state.status == "waiting"
    await eng.approve(None, state, "gate", "approve", workflow_id="wf-demo")
    await eng.run(None, definition, state, workflow_id="wf-demo")

    assert state.status == "succeeded"
    assert captured["a"] == "UPSTREAM_OUTPUT"


def test_picture_book_logger_does_not_emit_stderr():
    import logging

    root = Path(__file__).resolve().parents[1] / "app/workflows/picture_book/storycraft/core"
    spec = importlib.util.spec_from_file_location("picture_book_logger", root / "logger.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    logger = mod.setup_logger("test_picture_book_no_stderr", str(root / "test.log"))
    assert not any(type(h) is logging.StreamHandler for h in logger.handlers)
    assert any(isinstance(h, logging.FileHandler) for h in logger.handlers)

    pdf_source = (root / "pdf_generator.py").read_text(encoding="utf-8")
    assert "print(" not in pdf_source


@pytest.mark.skipif(importlib.util.find_spec("PIL") is None, reason="缺少绘本工作流可选依赖")
def test_picture_book_preload_imports_vendored_modules():
    script = (Path(__file__).resolve().parents[1]
              / "app/workflows/picture_book/scripts/_common.py")
    spec = importlib.util.spec_from_file_location("picture_book_common_preload", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    root, services, state, config = mod.preload()
    assert root == script.resolve().parents[1]
    assert callable(services.make_text_generator)
    assert state.resolve_output_dir().parent == root
    assert hasattr(config, "IMAGE_SERVICE")

    gen = services.make_image_generator(session_dir="test-session")
    assert gen.output_dir == state.resolve_output_dir() / "test-session"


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
