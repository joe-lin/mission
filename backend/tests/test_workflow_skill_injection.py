"""工作流技能意图识别与注入测试。

回归点：用户明确写「利用技能/frontend-design」时，意图应被结构化识别，
并在工作流 agent 节点执行时把 SKILL.md 正文真正注入 prompt，而不是只靠
模型在自由文本里自行发挥。
"""
import pytest

from agent.runtime import tool_registry


def test_detect_requested_skills_from_natural_language():
    assert tool_registry.detect_requested_skills(
        "利用技能/frontend-design 请重新写resume.html，并把结果反馈给我"
    ) == ["frontend-design"]
    assert tool_registry.detect_requested_skills("用 frontend-design 技能做个页面") == ["frontend-design"]
    assert tool_registry.detect_requested_skills("/frontend-design 重写简历") == ["frontend-design"]
    # 大小写不敏感
    assert tool_registry.detect_requested_skills("使用 FRONTEND-DESIGN") == ["frontend-design"]


def test_detect_requested_skills_ignores_unknown_and_empty():
    assert tool_registry.detect_requested_skills("帮我写个脚本") == []
    assert tool_registry.detect_requested_skills("") == []
    # 模型臆造的技能名不应被当成意图
    assert tool_registry.detect_requested_skills("请用 design-master-9000 技能") == []


def test_prompt_only_skill_prompt_includes_skill_body():
    block = tool_registry.prompt_only_skill_prompt(["frontend-design"])
    assert "frontend-design" in block
    assert "Design Thinking" in block
    assert "Typography" in block
    assert "必须严格遵循" in block


def test_prompt_only_skill_prompt_excludes_side_effect_skills():
    # wechat-publisher 有外部副作用，不能因文本注入被诱导执行
    assert "wechat-publisher" not in tool_registry.prompt_only_skill_prompt(["wechat-publisher"])
    assert tool_registry.prompt_only_skill_prompt(["wechat-publisher"]) == ""


def test_grill_me_injects_real_protocol_not_alias():
    """grill-me 的 SKILL.md 只是入口别名，必须解析为 grilling 访谈协议全文。

    回归点：PraisonAI 无 Skill 工具，原样注入 "Call the Skill tool" 等于没注入，
    用户选中 grill-me 后模型会当作普通闲聊回答，访谈技能静默失效。
    """
    block = tool_registry.prompt_only_skill_prompt(["grill-me"])
    assert "grill-me" in block
    assert "必须严格遵循" in block
    assert "Call the Skill tool" not in block          # 不能是无效别名
    assert "design tree" in block.lower()              # 必须是真实访谈协议
    assert "frontier" in block.lower()
    assert "**Q1**" in block                            # 协议含逐轮追问格式


def test_grill_chat_prompt_is_interview_mode():
    """访谈模式 prompt 必须是访谈口径，不能带普通聊天的禁编号追问约束。"""
    from agent.runtime.chat_agent import build_grill_chat_prompt

    prompt = build_grill_chat_prompt(
        "管家小程序，帮我聊透需求",
        [{"role": "user", "text": "上一轮"}],
    )
    assert "grill-me 访谈模式" in prompt
    assert "严格禁止输出任何编号式的追问" not in prompt
    assert "普通聊天模式" not in prompt
    assert "frontier" in prompt.lower()
    assert "TOPIC_BRIEF" in prompt
    assert "管家小程序" in prompt


@pytest.mark.asyncio
async def test_agent_node_injects_skill_body_into_prompt(monkeypatch):
    """端到端：_real_agent_handler 收到 skills inputs 时，prompt 含技能正文。"""
    from agent.runtime import workflow_engine
    from agent.runtime.contracts import RunOutcome, RunStatus

    captured: dict = {}

    class FakeRunner:
        async def run(self, session, spec):
            captured["prompt"] = spec.prompt
            return RunOutcome(
                run_id="r1", event_id="wf-r1", mode="dry_run",
                status=RunStatus.COMPLETED.value,
                agent_name="agent", model="fake", answer="done",
                token_usage={}, reason="",
            )

    from agent.runtime import runner as runner_module
    monkeypatch.setattr(runner_module, "runner", FakeRunner())

    ctx = {
        "session": object(),
        "mode": "dry_run",
        "run_id": "r1",
        "emit": lambda evt: None,
    }
    meta = {
        "id": "execute",
        "_ctx": ctx,
        "prompt": "生成页面",
    }
    inputs = {
        "request": "利用技能/frontend-design 重写 resume.html",
        "skills": ["frontend-design"],
    }
    output, error = await workflow_engine._real_agent_handler(inputs, meta)
    assert error == ""
    assert output == "done"
    assert "frontend-design" in captured["prompt"]
    assert "Design Thinking" in captured["prompt"]
    assert "必须严格遵循" in captured["prompt"]


@pytest.mark.asyncio
async def test_agent_node_without_skills_has_no_skill_block(monkeypatch):
    from agent.runtime import workflow_engine
    from agent.runtime.contracts import RunOutcome, RunStatus

    captured: dict = {}

    class FakeRunner:
        async def run(self, session, spec):
            captured["prompt"] = spec.prompt
            return RunOutcome(
                run_id="r1", event_id="wf-r1", mode="dry_run",
                status=RunStatus.COMPLETED.value,
                agent_name="agent", model="fake", answer="done",
                token_usage={}, reason="",
            )

    from agent.runtime import runner as runner_module
    monkeypatch.setattr(runner_module, "runner", FakeRunner())
    ctx = {"session": object(), "mode": "dry_run", "run_id": "r1", "emit": lambda evt: None}
    meta = {"id": "execute", "_ctx": ctx, "prompt": "写个脚本"}
    await workflow_engine._real_agent_handler({"request": "写个脚本"}, meta)
    assert "技能规则" not in captured["prompt"]


@pytest.mark.asyncio
async def test_launch_persists_skills_into_run_inputs(migrated_engine, monkeypatch):
    """launch 把技能意图持久化进 run.inputs，worker 推进时能读到。"""
    import settings
    from models import AsyncSessionFactory
    from app.services import workflow_chat_service

    monkeypatch.setattr(settings, "event_worker_enabled", False)
    async with AsyncSessionFactory() as s:
        out = await workflow_chat_service.launch(
            s, workflow_id="default",
            request="利用技能/frontend-design 重写 resume.html",
            skills=["frontend-design"], mode="dry_run",
        )
        state = await workflow_chat_service.get_run_state(s, out["run_id"])
        assert state is not None
        assert state.inputs.get("skills") == ["frontend-design"]
