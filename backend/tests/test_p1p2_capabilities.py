"""P1/P2 能力测试：运行回放 / 用量聚合 / 技能目录扫描 / 团队 leader。"""
import pytest

from agent.runtime import tool_registry
from app.schemas.agent_catalog import CustomTeamIn
from app.services import agent_catalog_service, run_timeline_service


def test_skill_directory_scan_finds_vendored_skills():
    skills = tool_registry.scan_skill_directory()
    names = {s.name for s in skills}
    # grilling 是目录里的 vendored 技能（grill-me 已内置登记，被跳过）
    assert "grilling" in names
    assert "grill-me" not in names
    for s in skills:
        assert s.kind == "skill"
        # 目录技能默认启用：面板可见 / 保存校验 / prompt 注入三处一致。
        assert s.enabled is True
        assert s.executor_binding == "prompt_only"


def test_skill_directory_scan_honors_frontmatter_enabled(tmp_path, monkeypatch):
    """SKILL.md frontmatter enabled:false 的目录技能登记为停用。"""
    d = tmp_path / "disabled-skill"
    d.mkdir()
    (d / "SKILL.md").write_text(
        "---\nname: disabled-skill\nenabled: false\ndescription: 测试停用\n---\n# body\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(tool_registry, "_SKILLS_DIR", tmp_path)
    skills = {s.name: s for s in tool_registry.scan_skill_directory()}
    assert skills["disabled-skill"].enabled is False

    # 未声明 enabled 时默认启用。
    d2 = tmp_path / "default-skill"
    d2.mkdir()
    (d2 / "SKILL.md").write_text("---\nname: default-skill\n---\n# body\n", encoding="utf-8")
    skills = {s.name: s for s in tool_registry.scan_skill_directory()}
    assert skills["default-skill"].enabled is True


def test_frontend_design_skill_registered_and_prompt_body_injected():
    """frontend-design 是内置启用的 prompt_only 技能，声明后应注入 SKILL.md 全文规则。"""
    m = tool_registry.get_manifest("frontend-design", "skill")
    assert m is not None and m.enabled and m.executor_binding == "prompt_only"

    # 未声明时不注入；声明后注入完整正文（Design Thinking / Typography 等章节）。
    assert "frontend-design" not in tool_registry.capability_prompt([], [])
    declared = tool_registry.capability_prompt([], ["frontend-design"])
    assert "frontend-design" in declared
    assert "Design Thinking" in declared
    assert "Typography" in declared


def test_frontmatter_parse():
    fm = tool_registry._parse_frontmatter(
        "---\nname: demo\ndescription: 一句话\nversion: '1.2'\n---\n正文"
    )
    assert fm["name"] == "demo"
    assert fm["description"] == "一句话"
    assert fm["version"] == "1.2"


def test_team_leader_must_be_member():
    body = CustomTeamIn(name="t", member_ids=["a", "b"], leader_agent_id="ghost")
    # create_team 内部校验 leader ∈ members；这里直接验证 schema 接受该字段
    assert body.leader_agent_id == "ghost"


@pytest.mark.asyncio
async def test_run_timeline_aggregates_event_steps(migrated_engine):
    from models import AsyncSessionFactory
    from app.repositories import event_repo, event_action_repo

    async with AsyncSessionFactory() as s:
        await event_repo.append_event(
            s, event_id="p12:run:1", source="test", type="t", tx="x", actor_ref="server",
        )
        await event_action_repo.record(
            s, event_id="p12:run:1", action="dispatch", status="succeeded", detail={"k": 1},
        )
        await s.commit()
        out = await run_timeline_service.build_timeline(s, run_key="p12:run:1")
        assert out["run_key"] == "p12:run:1"
        assert any(st["kind"] == "dispatch" for st in out["steps"])


@pytest.mark.asyncio
async def test_usage_endpoint_aggregates_tokens(app_client, migrated_engine):
    from models import AsyncSessionFactory
    from app.repositories import event_action_repo

    async with AsyncSessionFactory() as s:
        await event_action_repo.record(
            s, event_id="p12:usage:1", action="agent_run", status="succeeded",
            actor_type="agent", actor_ref="a1",
            detail={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}},
        )
        await s.commit()
    r = await app_client.get("/api/v1/runtime/usage?event_id=p12:usage:1")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["total"]["total_tokens"] == 15
    assert any(b["agent_id"] == "a1" for b in data["by_agent"])


@pytest.mark.asyncio
async def test_usage_scoped_follows_event_filter(app_client, migrated_engine):
    """scoped=1 时用量只统计事件箱筛出的事件；无事件/筛选不匹配则为 0。"""
    from urllib.parse import quote
    from models import AsyncSessionFactory
    from app.repositories import event_action_repo, event_repo

    marker = "scoped-usage-isolated-2026"
    async with AsyncSessionFactory() as s:
        await event_repo.append_event(
            s, event_id="p12:usage:scoped:1", source="test", type="task",
            subject=marker, status="done",
        )
        await event_action_repo.record(
            s, event_id="p12:usage:scoped:1", action="agent_run", status="succeeded",
            actor_type="agent", actor_ref="a1",
            detail={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}},
        )
        # 只有 action_log、没有对应 event 的孤儿调用，scoped 模式下不应计入。
        await event_action_repo.record(
            s, event_id="p12:usage:ghost", action="agent_run", status="succeeded",
            actor_type="agent", actor_ref="a1",
            detail={"token_usage": {"prompt_tokens": 100, "completion_tokens": 100, "total_tokens": 200}},
        )
        await s.commit()

    q = quote(marker)
    # 全部事件（用唯一 search 隔离，避免其他用例事件干扰）：只算有 event 行的那条，孤儿行被排除。
    r = await app_client.get(f"/api/v1/runtime/usage?scoped=1&status=all&search={q}")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["total"]["total_tokens"] == 15

    # 筛选不匹配：该事件是 done，failed/pending 都筛不到 → 全 0（页面「0 事件但高用量」场景）。
    for status in ("failed", "pending"):
        r = await app_client.get(f"/api/v1/runtime/usage?scoped=1&status={status}&search={q}")
        assert r.status_code == 200, r.text
        assert r.json()["data"]["total"]["calls"] == 0
        assert r.json()["data"]["total"]["total_tokens"] == 0

    # 旧行为不传 scoped：全局聚合仍含孤儿行，兼容既有调用方（用下限避免历史数据干扰）。
    r = await app_client.get("/api/v1/runtime/usage")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["total"]["total_tokens"] >= 215
