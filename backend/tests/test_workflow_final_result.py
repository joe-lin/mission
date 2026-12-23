"""工作流终态结论回推聊天：正文回推与幂等去重。"""
import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.schemas.workflow import WorkflowRunState
from app.services import workflow_chat_service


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


def _state(status="succeeded", feedback_output="已按技能生成并落盘 resume.html，14076 字节。"):
    return WorkflowRunState(
        run_id="final-run-1", workflow_id="default", status=status,
        node_states=[
            {"node_id": "intent", "status": "succeeded", "output": "任务简报"},
            {"node_id": "execute", "status": "succeeded", "output": "```html\n...\n```"},
            {"node_id": "materialize", "status": "succeeded", "output": '{"status":"written"}'},
            {"node_id": "feedback", "status": "succeeded", "output": feedback_output},
        ],
    )


async def _chat_rows(session):
    result = await session.execute(
        text("SELECT after_json FROM audit_log WHERE action='group_chat_turn' "
             "AND target_type='group_chat' ORDER BY id")
    )
    return result.scalars().all()


@pytest.mark.asyncio
async def test_post_final_result_writes_feedback_text(db_session):
    ok = await workflow_chat_service.post_final_result(
        db_session, _state(), group_id="g-final", chat_session_id="s-final",
        actor_ref="tester", request_id="r1", title="通用任务",
    )
    assert ok is True
    rows = await _chat_rows(db_session)
    assert len(rows) == 1
    payload = json.loads(rows[0])
    assert "已按技能生成并落盘 resume.html" in payload["text"]
    assert payload["workflow_result_for"] == "final-run-1"
    assert payload["workflow_card"]["status"] == "succeeded"


@pytest.mark.asyncio
async def test_post_final_result_is_idempotent(db_session):
    await workflow_chat_service.post_final_result(
        db_session, _state(), group_id="g-final", chat_session_id="s-final",
    )
    again = await workflow_chat_service.post_final_result(
        db_session, _state(), group_id="g-final", chat_session_id="s-final",
    )
    assert again is False
    assert len(await _chat_rows(db_session)) == 1


@pytest.mark.asyncio
async def test_post_final_result_failed_includes_status(db_session):
    await workflow_chat_service.post_final_result(
        db_session, _state(status="failed", feedback_output="执行异常"),
        group_id="g-final", chat_session_id="s-final",
    )
    payload = json.loads((await _chat_rows(db_session))[0])
    assert "失败" in payload["text"]
    assert "执行异常" in payload["text"]


@pytest.mark.asyncio
async def test_post_final_result_skips_running(db_session):
    ok = await workflow_chat_service.post_final_result(
        db_session, _state(status="running"), group_id="g-final",
    )
    assert ok is False
    assert len(await _chat_rows(db_session)) == 0


@pytest.mark.asyncio
async def test_post_final_result_succeeded_without_output_still_idempotent(db_session):
    """成功但无结论正文时也要写带 workflow_result_for 的终态卡，避免状态卡重复覆盖。"""
    ok = await workflow_chat_service.post_final_result(
        db_session, _state(feedback_output=""), group_id="g-final", chat_session_id="s-final",
    )
    assert ok is True
    rows = await _chat_rows(db_session)
    assert len(rows) == 1
    payload = json.loads(rows[0])
    assert payload["workflow_result_for"] == "final-run-1"
    assert payload["workflow_card"]["status"] == "succeeded"
    assert "已完成" in payload["text"]
    assert await workflow_chat_service.post_final_result(
        db_session, _state(feedback_output=""), group_id="g-final", chat_session_id="s-final",
    ) is False
    assert len(await _chat_rows(db_session)) == 1


def test_final_result_text_prefers_feedback():
    assert "resume.html" in workflow_chat_service._final_result_text(_state())
