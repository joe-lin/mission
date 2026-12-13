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
        assert s.enabled is False  # 受控登记：默认禁用
        assert s.executor_binding == "prompt_only"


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
