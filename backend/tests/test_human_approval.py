"""人工审核嵌入测试：workflow human_gate 与工具调用审批。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.schemas.workflow import WorkflowDefinition, WorkflowNode


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type IN ('workflow_run', 'tool_approval')"))
        await s.execute(text("DELETE FROM audit_log WHERE action='group_chat_turn' AND target_type='group_chat'"))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_human_gate_reject_with_reason_reruns(db_session):
    from agent.runtime.workflow_engine import WorkflowEngine
    from app.services import workflow_chat_service

    definition = WorkflowDefinition(
        version=1, name="审批重跑示例",
        nodes=[
            WorkflowNode(id="draft", kind="agent", meta={"template": "初稿：{{approval_feedback}}"}),
            WorkflowNode(
                id="review", kind="human_gate", depends_on=["draft"],
                meta={"human_review": {
                    "prompt": "请审核初稿", "risk_level": "high",
                    "on_reject": "rerun", "max_retries": 1,
                    "requires_reason": True,
                }},
            ),
        ],
    )
    engine = WorkflowEngine()
    state = await engine.start(
        db_session, definition, "approval-wf", inputs={"input": "主题"},
        mode="dry_run", run_id="approval-run-1",
    )
    state = await engine.run(db_session, definition, state, workflow_id="approval-wf")
    assert state.status == "waiting"
    card = workflow_chat_service.build_card(state)
    assert card["review"]["prompt"] == "请审核初稿"
    assert card["review"]["risk_level"] == "high"

    state = await engine.approve(
        db_session, state, "review", "reject", workflow_id="approval-wf",
        definition=definition, reason="语气太生硬",
    )
    assert state.status == "running"
    assert state.approval_feedback["review"] == "语气太生硬"
    assert state.inputs["approval_feedback"] == "语气太生硬"
    assert state.approval_retries["review"] == 1

    state = await engine.run(db_session, definition, state, workflow_id="approval-wf")
    assert state.status == "waiting"
    draft = next(s for s in state.node_states if s.node_id == "draft")
    assert "语气太生硬" in draft.output

    state = await engine.approve(
        db_session, state, "review", "approve", workflow_id="approval-wf",
        definition=definition, reason="已修正",
    )
    state = await engine.run(db_session, definition, state, workflow_id="approval-wf")
    assert state.status == "succeeded"


@pytest.mark.asyncio
async def test_tool_approval_once_is_consumed(db_session):
    from app.services import approval_service

    common = dict(
        tool_name="wechat-publisher", args={"title": "周报"},
        risk_level="high", actor_ref="tester", chat_session_id="chat-1",
    )
    asked = await approval_service.check_or_request(
        db_session, request_id="req-1", **common
    )
    assert asked["approved"] is False
    approval_id = asked["approval_id"]

    resolved = await approval_service.resolve(
        db_session, approval_id=approval_id, decision="approve",
        reason="确认发布到草稿箱", scope="once", actor_ref="reviewer",
        request_id="req-2",
    )
    assert resolved["approved"] is True
    assert resolved["reason"] == "确认发布到草稿箱"

    allowed = await approval_service.check_or_request(
        db_session, request_id="req-3", **common
    )
    assert allowed["approved"] is True
    assert allowed["scope"] == "once"

    again = await approval_service.check_or_request(
        db_session, request_id="req-4", **common
    )
    assert again["approved"] is False
    assert again["approval_id"] != approval_id
