"""AgentFlow 执行适配层测试（dry_run，不发起 LLM）。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type='workflow_run'"))
        await s.execute(text("DELETE FROM audit_log WHERE action='agent_run'"))
        await s.commit()
        yield s


def test_attachment_prompt_includes_real_path():
    from agent.runtime.workflow_engine import _attachment_prompt

    text = _attachment_prompt({
        "attachments": {"file": {
            "name": "简历.docx",
            "path": "/workspace/.mission-attachments/cv.docx",
            "text": "林海舟 数据仓库",
        }}
    })
    assert "/workspace/.mission-attachments/cv.docx" in text
    assert "林海舟 数据仓库" in text
    assert "禁止编造其它内容" in text


def test_existing_file_prompt_injects_styled_file(tmp_path, monkeypatch):
    """“保持样式不变、写入现有文件”的任务要把现有文件内容注入，避免覆盖样式。"""
    from agent.runtime import workflow_engine

    styled = "<html><head><style>.paper{color:#c5352a}</style></head><body>林海舟</body></html>"
    (tmp_path / "resume.html").write_text(styled, encoding="utf-8")
    monkeypatch.setattr(workflow_engine, "_SCRIPT_BASE", tmp_path)

    block = workflow_engine._existing_file_prompt({
        "request": "保持样式不变，把简历内容写入resume.html的内容项里。"
    })
    assert block, "现有文件应被注入"
    assert ".paper{color:#c5352a}" in block  # 样式保留
    assert "林海舟" in block
    assert "不要从零重写" in block

    # 从零生成的请求不应注入现有文件
    assert workflow_engine._existing_file_prompt({"request": "生成一个全新 report.html"}) == ""


def test_run_pipeline_dry_run_passes_previous_result():
    from agent.runtime.agentflow_executor import run_pipeline

    result = run_pipeline(
        steps=[
            {"id": "intent", "template": "[意图] {{request}}"},
            {"id": "execute", "template": "[执行] {{intent}}"},
        ],
        inputs={"request": "写 resume.html"},
        mode="dry_run",
    )
    assert result["outputs"]["intent"] == "[意图] 写 resume.html"
    assert result["outputs"]["execute"] == "[执行] [意图] 写 resume.html"
    assert result["output"] == "[执行] [意图] 写 resume.html"


@pytest.mark.asyncio
async def test_default_task_runs_agent_flow_node_in_engine(db_session):
    from agent.runtime.workflow_engine import WorkflowEngine
    from app.workflows import default_task_workflow

    definition = default_task_workflow()
    engine = WorkflowEngine()
    state = await engine.start(
        db_session, definition, "default",
        inputs={"request": "重写 resume.html"},
        mode="dry_run", run_id="agentflow-run-1",
    )
    state = await engine.run(db_session, definition, state, workflow_id="default")
    assert state.status == "succeeded"

    flow_node = next(s for s in state.node_states if s.node_id == "intent_execute")
    assert flow_node.status == "succeeded"
    assert "[意图识别] 重写 resume.html" in flow_node.output
    assert "[任务执行]" in flow_node.output
