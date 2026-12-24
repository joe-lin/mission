"""聊天自处理路径的技能注入测试。

用户选中技能（body.skill）后，无论 agent 走 SDK 还是 CLI adapter，
回答用户的 agent 都应在 prompt 里真正拿到 SKILL.md 规则正文。
"""
import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.schemas.agent_catalog import AgentChatIn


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


def test_agent_chat_in_accepts_skill_field():
    """schema 必须接收前端传来的 skill，不能被静默丢弃。"""
    body = AgentChatIn(message="重写简历", skill="frontend-design")
    assert body.skill == "frontend-design"


async def _fake_catalog_prompt(session, agent_id):
    return "", ""


async def _fake_empty_list(session, agent_id):
    return []


@pytest.mark.asyncio
async def test_chat_injects_skill_body_for_direct_answer(db_session, monkeypatch):
    """agent 自己处理时，prompt 含技能正文（覆盖 CLI adapter 绕过的断点）。"""
    from app.services import agent_chat_service, agent_adapter_service

    captured: dict = {}

    async def fake_run(prompt, mode, **kwargs):
        captured["prompt"] = prompt
        return "回答完毕", None, {"tool_calls": []}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)
    # 强制走 CLI adapter 路径：即便 CLI 分支绕过 capability_prompt，
    # 预先注入到 prompt 的技能正文依然生效。
    async def fake_resolve(session, agent_id):
        return "fake-cli", {}
    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(
        message="介绍一下设计原则", skill="frontend-design",
        mode="dry_run", group_id="skill-test",
    )
    out = await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="skill-1"
    )
    assert out.reply == "回答完毕"
    assert "frontend-design" in captured["prompt"]
    assert "Design Thinking" in captured["prompt"]
    assert "必须严格遵循" in captured["prompt"]


@pytest.mark.asyncio
async def test_chat_grill_me_injects_real_protocol(db_session, monkeypatch):
    """选中 grill-me 时，直达回答的 prompt 必须是真实访谈协议，不是无效别名。

    回归点：grill-me/SKILL.md 只有 "Call the Skill tool with grilling"，
    PraisonAI 无此工具，原样注入会让访谈技能静默失效（表现为普通闲聊回答）。
    """
    from app.services import agent_chat_service, agent_adapter_service

    captured: dict = {}

    async def fake_run(prompt, mode, **kwargs):
        captured["prompt"] = prompt
        return "回答完毕", None, {"tool_calls": []}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(
        message="管家小程序，帮忙把需求聊透", skill="grill-me",
        mode="dry_run", group_id="grill-test",
    )
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="skill-grill-1"
    )
    assert "Call the Skill tool" not in captured["prompt"]
    assert "design tree" in captured["prompt"].lower()
    assert "frontier" in captured["prompt"].lower()
    # 关键回归：必须切到访谈模式 prompt，不能残留普通聊天「禁止编号追问」的禁令，
    # 否则协议被压制、技能仍静默失效。
    assert "grill-me 访谈协议" in captured["prompt"]
    assert "严格禁止输出任何编号式的追问" not in captured["prompt"]
    assert "TOPIC_BRIEF" in captured["prompt"]
    # 状态包：首轮议题与轮次应注入，供模型按 design tree 推进。
    assert "访谈状态" in captured["prompt"]
    assert "第 1 轮" in captured["prompt"]


@pytest.mark.asyncio
async def test_chat_no_skill_no_injection(db_session, monkeypatch):
    from app.services import agent_chat_service, agent_adapter_service

    captured: dict = {}

    async def fake_run(prompt, mode, **kwargs):
        captured["prompt"] = prompt
        return "回答完毕", None, {"tool_calls": []}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}
    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(message="什么是微服务", mode="dry_run", group_id="skill-test-2")
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="skill-2"
    )
    assert "技能规则" not in captured["prompt"]


@pytest.mark.asyncio
async def test_chat_persists_tool_call_audit_details(db_session, monkeypatch):
    """PraisonAI 内捕的工具调用应逐条落库，并保留参数摘要/耗时/错误状态。"""
    from app.services import agent_chat_service, agent_adapter_service

    async def fake_run(prompt, mode, **kwargs):
        return "回答完毕", None, {
            "tool_calls": [{
                "id": "tc-praison-1",
                "name": "web_search",
                "arguments": {"query": "mission praisonai"},
                "duration_ms": 12,
                "ok": True,
                "error": "",
            }]
        }

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(message="搜一下", mode="live", group_id="tool-audit")
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="tool-audit-1"
    )

    row = (await db_session.execute(text(
        "SELECT after_json FROM audit_log "
        "WHERE action='agent_tool_call' AND request_id='tool-audit-1' "
        "ORDER BY id DESC LIMIT 1"
    ))).scalar_one()
    data = json.loads(row)
    assert data["tool_name"] == "web_search"
    assert data["invocation_id"] == "tc-praison-1"
    assert data["arguments"]["query"] == "mission praisonai"
    assert data["duration_ms"] == 12
    assert data["status"] == "succeeded"


@pytest.mark.asyncio
async def test_chat_persists_process_logs(db_session, monkeypatch):
    """PraisonAI Hooks 捕获的过程日志应落到 event_action_log。"""
    from app.services import agent_chat_service, agent_adapter_service

    async def fake_run(prompt, mode, **kwargs):
        return "回答完毕", None, {
            "process_logs": [
                {"event": "after_llm", "model": "gpt-4o-mini", "tokens": 12},
                {"event": "before_tool", "tool_name": "start_workflow"},
            ]
        }

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(message="处理任务", mode="live", group_id="process-log")
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="process-log-1"
    )

    rows = (await db_session.execute(text(
        "SELECT after_json FROM audit_log "
        "WHERE action='agent_process' AND request_id='process-log-1' ORDER BY id"
    ))).scalars().all()
    details = [json.loads(row) for row in rows]
    assert [d["event"] for d in details] == ["after_llm", "before_tool"]
    assert details[0]["model"] == "gpt-4o-mini"
    assert details[1]["tool_name"] == "start_workflow"


@pytest.mark.asyncio
async def test_chat_respects_sdk_workflow_route(db_session, monkeypatch):
    """agent-first：agent 明确给出的合法 workflow_id 必须被尊重，服务端不再用关键词纠偏。"""
    from app.services import (
        agent_adapter_service, agent_chat_service, workflow_chat_service,
    )

    launched: dict = {}

    async def fake_run(prompt, mode, **kwargs):
        return "已提交后台工作流", None, {
            "workflow_starts": [{
                "workflow_id": "code-delivery",
                "request": "根据附件简历把内容写入 resume.html",
            }]
        }

    async def fake_resolve(session, agent_id):
        return "", {}

    async def fake_launch(session, *, workflow_id, request, **kwargs):
        launched.update({"workflow_id": workflow_id, "request": request})
        return {"run_id": "route-run-1"}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)
    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)
    monkeypatch.setattr(workflow_chat_service, "launch", fake_launch)

    body = AgentChatIn(
        message="根据附件简历把内容写入 resume.html",
        mode="live", group_id="route-test",
    )
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="route-1"
    )

    assert launched["workflow_id"] == "code-delivery"


@pytest.mark.asyncio
async def test_chat_passes_file_attachment_into_workflow(db_session, monkeypatch):
    """前端上传的文件必须落盘并把路径注入 prompt 与工作流输入。"""
    from app.services import (
        agent_adapter_service, agent_chat_service, attachment_service,
        workflow_chat_service,
    )

    captured: dict = {}

    async def fake_run(prompt, mode, **kwargs):
        captured["prompt"] = prompt
        return "已提交", None, {
            "workflow_starts": [{
                "workflow_id": "default", "request": "根据附件写 resume.html"
            }]
        }

    async def fake_resolve(session, agent_id):
        return "", {}

    def fake_save_file(data_url, filename=""):
        captured["data_url"] = data_url
        return "/workspace/.mission-attachments/cv.docx"

    def fake_extract_text(path):
        captured["extract_path"] = path
        return "林海舟 数据仓库 实时数仓 数据治理"

    async def fake_launch(session, *, workflow_id, request, attachments=None, **kwargs):
        captured["attachments"] = attachments
        return {"run_id": "attach-run-1"}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)
    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)
    monkeypatch.setattr(attachment_service, "save_file", fake_save_file)
    monkeypatch.setattr(attachment_service, "extract_text", fake_extract_text)
    monkeypatch.setattr(workflow_chat_service, "launch", fake_launch)

    body = AgentChatIn(
        message="根据附件写 resume.html",
        mode="live", group_id="attach-test",
        file={
            "name": "简历.docx", "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": 123, "url": "data:application/docx;base64,aGVsbG8=",
        },
    )
    await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="attach-1"
    )

    assert captured["data_url"] == "data:application/docx;base64,aGVsbG8="
    assert "/workspace/.mission-attachments/cv.docx" in captured["prompt"]
    assert "林海舟 数据仓库 实时数仓 数据治理" in captured["prompt"]
    assert "禁止编造其它履历" in captured["prompt"]
    assert captured["attachments"]["file"]["name"] == "简历.docx"
    assert captured["attachments"]["file"]["text"] == "林海舟 数据仓库 实时数仓 数据治理"
    assert captured["attachments"]["file"]["path"] == "/workspace/.mission-attachments/cv.docx"


@pytest.mark.asyncio
async def test_no_fallback_dispatch_when_agent_declines(db_session, monkeypatch):
    """agent-first：agent 看过附件后没起工作流，服务端不再用 _task_fallback 抢派发。

    历史 bug：模型只回文本时服务端正则兜底也会新建 start，违背 agent 判定。
    附件正文仍要进入 prompt 供 agent 自己作答，但不能凭空产生工作流。
    """
    from app.services import (
        agent_adapter_service, agent_chat_service, attachment_service,
        workflow_chat_service,
    )

    captured: dict = {}
    launched = []

    async def fake_run(prompt, mode, **kwargs):
        captured["prompt"] = prompt
        # agent 看过原始内容后判定不需要工作流：只回文本，没有 workflow_starts。
        return "我来帮你写", None, {"workflow_starts": []}

    async def fake_resolve(session, agent_id):
        return "", {}

    def fake_save_file(data_url, filename=""):
        return "/workspace/.mission-attachments/cv.docx"

    def fake_extract_text(path):
        return "林海舟 阿里集团 实时数仓 数据仓库"

    async def fake_launch(session, *, workflow_id, request, attachments=None, **kwargs):
        launched.append({"workflow_id": workflow_id, "attachments": attachments})
        return {"run_id": "should-not-happen"}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)
    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)
    monkeypatch.setattr(attachment_service, "save_file", fake_save_file)
    monkeypatch.setattr(attachment_service, "extract_text", fake_extract_text)
    monkeypatch.setattr(workflow_chat_service, "launch", fake_launch)

    body = AgentChatIn(
        message="根据附件简历把内容写入 resume.html",
        mode="live", group_id="attach-fallback-test",
        file={
            "name": "林海舟.docx", "type": "application/docx",
            "size": 123, "url": "data:application/docx;base64,aGVsbG8=",
        },
    )
    out = await agent_chat_service.chat(
        db_session, body, actor_ref="tester", request_id="attach-fallback-1"
    )

    assert out.workflow_starts == []
    assert launched == [], "agent 没起工作流时服务端不得兜底派发"
    assert "林海舟 阿里集团 实时数仓 数据仓库" in captured["prompt"]


def test_extract_text_reads_docx_textboxes(tmp_path):
    import zipfile

    from app.services.attachment_service import extract_text

    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    paragraph = (
        f'<w:p><w:r><w:txbxContent><w:p><w:r><w:t>林海舟</w:t></w:r></w:p>'
        f'</w:txbxContent></w:r></w:p>'
    )
    xml = (
        f'<w:document xmlns:w="{ns}"><w:body>'
        f'{paragraph}{paragraph}'
        f'</w:body></w:document>'
    )
    path = tmp_path / "textbox.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)

    text = extract_text(str(path))
    assert text.count("林海舟") == 1


def test_extract_text_from_docx(tmp_path):
    from docx import Document

    from app.services.attachment_service import extract_text

    doc = Document()
    doc.add_paragraph("林海舟")
    doc.add_heading("自我评价")
    doc.add_paragraph("多年数据仓库与实时数仓经验")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "杭州海康威视"
    table.cell(0, 1).text = "数字化部"
    path = tmp_path / "cv.docx"
    doc.save(path)

    extracted = extract_text(str(path))
    assert "林海舟" in extracted
    assert "数据仓库" in extracted
    assert "杭州海康威视" in extracted
    assert "数字化部" in extracted


def test_plain_chat_prompt_forbids_parroting_user_message():
    """普通聊天 prompt 必须明确禁止复述/改写用户消息与注入的附件说明。

    否则 LLM 会把「我需要…技能…把…写入…写完告诉我」当作回复，
    在历史重载后表现为用户消息被改写。
    """
    from agent.runtime.chat_agent import build_plain_chat_prompt

    prompt = build_plain_chat_prompt(
        "根据附件简历，利用 frontend-design 技能把内容写入 resume.html",
        model_name="glm-4",
    )
    assert "严禁复述" in prompt or "不要复述" in prompt
    assert "附件" in prompt
    assert "作答依据" in prompt
    # 用户消息本身仍在，作为作答依据注入。
    assert "frontend-design" in prompt


def test_mission_instructions_forbid_restating_request():
    """MissionAgent 指令必须禁止以「我需要…调用…技能…」措辞复述用户请求。"""
    from agent.agent_factory import _MISSION_INSTRUCTIONS

    assert "不复述用户请求" in _MISSION_INSTRUCTIONS
    assert "我需要" in _MISSION_INSTRUCTIONS


def test_mission_instructions_cover_five_questions():
    """MissionAgent 与工作流技能说明均须回答「动手前 5 个问题」。"""
    from pathlib import Path
    from agent.agent_factory import _MISSION_INSTRUCTIONS

    skill = (Path(__file__).resolve().parents[1] / "agent" / "skills" / "workflow" / "SKILL.md").read_text(encoding="utf-8")
    for text in (_MISSION_INSTRUCTIONS, skill):
        assert "动手前先回答 5 个问题" in text
        assert "目标是什么" in text
        assert "用户给什么输入" in text
        assert "最终交付什么输出" in text
        assert "哪些决策可自主做" in text
        assert "做到什么程度算成功" in text


def test_tool_hint_forbids_workflow_mechanism_talk():
    """工具提示不得诱导模型转述工作流调度机制（卡片回推/专家团等）。"""
    from agent.runtime.chat_agent import build_plain_chat_prompt
    prompt = build_plain_chat_prompt("hi")
    # tool_hint 在 run() 里拼接，这里校验禁令文本存在于工具提示常量构造中。
    from agent.runtime import chat_agent
    import inspect
    src = inspect.getsource(chat_agent.run)
    assert "不要向用户描述、转述或据此作出承诺" in src


@pytest.mark.asyncio
async def test_grill_interview_continues_across_turns(db_session, monkeypatch):
    """首轮带 grill-me 触发访谈后，下一轮「是的」没带 skill 也延续访谈 prompt。"""
    from app.services import agent_chat_service, agent_adapter_service
    from app.services import task_state_service

    key = task_state_service.chat_key("", "grill-session")
    await db_session.execute(text(
        "DELETE FROM audit_log WHERE target_type='task_state' AND target_id=:k"
    ), {"k": key})
    await db_session.commit()

    prompts = []
    round_no = {"n": 0}

    async def fake_run(prompt, mode, **kwargs):
        prompts.append(prompt)
        round_no["n"] += 1
        # 首轮返回一个带 Q 标题的追问，验证被记入"已问过"并在次轮状态包里出现。
        reply = "❓ **Q1** - **目标平台**: 做微信小程序吗？\n➡️ 是，先做微信小程序。" if round_no["n"] == 1 else "访谈回复"
        return reply, None, {"tool_calls": []}

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    # 首轮：显式选中 grill-me
    body1 = AgentChatIn(
        message="帮我聊透管家小程序需求", skill="grill-me",
        mode="dry_run", session_id="grill-session",
    )
    await agent_chat_service.chat(db_session, body1, actor_ref="tester", request_id="grill-1")
    assert "grill-me 访谈协议" in prompts[0]
    assert "访谈状态" in prompts[0]

    state = await task_state_service.load(db_session, key)
    assert state.get("active_task") == "grill_interview"
    assert "目标平台" in (state.get("grill") or {}).get("asked", [])  # 已问问题被记录

    # 次轮：用户只回「是的」，未带 skill —— 应延续访谈模式，且状态包带上轮已问问题
    body2 = AgentChatIn(message="是的", mode="dry_run", session_id="grill-session")
    await agent_chat_service.chat(db_session, body2, actor_ref="tester", request_id="grill-2")
    assert "grill-me 访谈协议" in prompts[1]
    assert "严格禁止输出任何编号式的追问" not in prompts[1]
    assert "目标平台" in prompts[1]  # 状态包注入了已问过的问题，避免重复问
    assert "第 2 轮" in prompts[1]  # 轮次推进


@pytest.mark.asyncio
async def test_grill_interview_ends_on_ready_brief(db_session, monkeypatch):
    """模型输出 ready 的 TOPIC_BRIEF 后，访谈状态应清除、回复给出确认收尾。"""
    from app.services import agent_chat_service, agent_adapter_service
    from app.services import task_state_service
    from app.schemas.chat import TopicBrief

    key = task_state_service.chat_key("", "grill-finish")
    await db_session.execute(text(
        "DELETE FROM audit_log WHERE target_type='task_state' AND target_id=:k"
    ), {"k": key})
    await db_session.commit()

    captured = {}

    async def fake_run(prompt, mode, **kwargs):
        captured["allow_brief"] = kwargs.get("allow_brief")
        return (
            "需求要点如下...",
            TopicBrief(readiness=True, topic="管家小程序", goals=["账单管理"], open_questions=[]),
            {"tool_calls": []},
        )

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    body = AgentChatIn(
        message="可以", skill="grill-me", mode="dry_run", session_id="grill-finish",
    )
    out = await agent_chat_service.chat(db_session, body, actor_ref="tester", request_id="grill-finish-1")
    assert captured["allow_brief"] is True
    assert "请确认" in out.reply  # 收尾提示存在

    state = await task_state_service.load(db_session, key)
    assert state.get("active_task") != "grill_interview"  # 访谈已结束


@pytest.mark.asyncio
async def test_grill_user_exit_clears_state_and_next_question_is_normal(db_session, monkeypatch):
    """用户主动说「退出访谈」后状态清除，下一轮普通问题不再走访谈 prompt（避免答非所问）。"""
    from app.services import agent_chat_service, agent_adapter_service
    from app.services import task_state_service

    sid = "grill-user-exit"
    key = task_state_service.chat_key("", sid)
    await db_session.execute(text(
        "DELETE FROM audit_log WHERE target_type='task_state' AND target_id=:k"
    ), {"k": key})
    await db_session.commit()

    prompts = []
    round_no = {"n": 0}

    async def fake_run(prompt, mode, **kwargs):
        prompts.append(prompt)
        round_no["n"] += 1
        if round_no["n"] == 1:
            return ("❓ **Q1** - **目标平台**: 做小程序吗？", None, {"tool_calls": []})
        if round_no["n"] == 2:
            # 用户表达退出：模型给结语并输出内部退出标记。
            return ("好的，已退出访谈 <<GRILL_EXIT>>", None, {"tool_calls": []})
        return ("这是普通回答", None, {"tool_calls": []})

    monkeypatch.setattr(agent_chat_service.chat_agent, "run", fake_run)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_prompt", _fake_catalog_prompt)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_capabilities", _fake_empty_list)
    monkeypatch.setattr(agent_chat_service, "agent_catalog_skills", _fake_empty_list)

    async def fake_resolve(session, agent_id):
        return "", {}

    monkeypatch.setattr(agent_adapter_service, "resolve", fake_resolve)

    # 第 1 轮：进入访谈
    await agent_chat_service.chat(db_session, AgentChatIn(
        message="帮我聊透需求", skill="grill-me", mode="dry_run", session_id=sid,
    ), actor_ref="tester", request_id="ge-1")
    assert (await task_state_service.load(db_session, key)).get("active_task") == "grill_interview"

    # 第 2 轮：用户主动退出（命中退出词 + 模型标记），状态应清除，标记不暴露给用户。
    out2 = await agent_chat_service.chat(db_session, AgentChatIn(
        message="退出访谈", mode="dry_run", session_id=sid,
    ), actor_ref="tester", request_id="ge-2")
    assert "<<GRILL_EXIT>>" not in out2.reply
    state = await task_state_service.load(db_session, key)
    assert state.get("active_task") != "grill_interview"

    # 第 3 轮：普通问题「你有哪些技能？」不应再走访谈 prompt，也不应带访谈状态包。
    await agent_chat_service.chat(db_session, AgentChatIn(
        message="你有哪些技能？", mode="dry_run", session_id=sid,
    ), actor_ref="tester", request_id="ge-3")
    assert "grill-me 访谈协议" not in prompts[2]
    assert "访谈状态" not in prompts[2]
