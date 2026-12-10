"""聊天 ↔ 工作流桥接：工具捕获 / 卡片回推 / 历史透传 / worker 消费。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from agent.runtime import tool_registry
from app.repositories import audit_repo, chat_repo
from app.schemas.workflow import WorkflowRunState
from app.services import event_worker, workflow_chat_service
from app.workflows import DEFAULT_ID
from tools.workflow_tool import drain_capture, start_capture, start_workflow


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE action='group_chat_turn' "
            "AND target_type='group_chat'"
        ))
        await s.commit()
        yield s


def test_start_workflow_captures_intent():
    token = start_capture()
    try:
        assert "已提交" in start_workflow(
            "stock-investment", "分析洋河", symbol="002304", group_id="g1"
        )
        assert drain_capture() == [{
            "workflow_id": "stock-investment",
            "request": "分析洋河",
            "symbol": "002304",
            "group_id": "g1",
        }]
    finally:
        drain_capture(token)


def test_start_workflow_manifest_registered():
    manifest = tool_registry.get_manifest("start_workflow", "tool")
    assert manifest is not None and manifest.enabled is True
    assert any(m["name"] == "start_workflow" for m in tool_registry.list_manifests("tool"))


@pytest.mark.asyncio
async def test_launch_posts_card_and_history_returns_it(app_client, db_session):
    out = await workflow_chat_service.launch(
        db_session, workflow_id=DEFAULT_ID, request="测试任务",
        group_id="g-wf", actor_ref="tester", request_id="req-1",
    )
    assert out["run_id"]
    r = await app_client.get("/api/v1/agents/chat/history", params={"group_id": "g-wf"})
    assert r.status_code == 200, r.text
    cards = [
        m["workflow_card"] for m in r.json()["data"]["messages"]
        if m.get("workflow_card")
    ]
    assert cards and cards[-1]["run_id"] == out["run_id"]
    assert cards[-1]["status"] == "running"


@pytest.mark.asyncio
async def test_dispatch_workflow_advance_terminal_posts_card(db_session):
    run_id = "run-terminal-1"
    state = WorkflowRunState(
        run_id=run_id, workflow_id=DEFAULT_ID, status="succeeded", session_id="g-term"
    )
    await chat_repo.insert_workflow_run(
        db_session, run_id, DEFAULT_ID, state.model_dump(), session_id="g-term"
    )
    await db_session.commit()

    task = {
        "topic": "workflow_advance",
        "payload": {
            "run_id": run_id, "workflow_id": DEFAULT_ID, "group_id": "g-term",
        },
    }
    out = await event_worker.dispatch(db_session, task)
    assert out["status"] == "succeeded" and out["advanced"] is False

    rows = await audit_repo.list_group_chat_history(db_session, "g-term")
    cards = [audit_repo.chat_message_payload(r).get("workflow_card") for r in rows]
    assert any(c and c["run_id"] == run_id and c["status"] == "succeeded" for c in cards)
