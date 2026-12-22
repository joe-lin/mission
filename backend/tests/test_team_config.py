"""专家团编辑：内置团覆盖快照 / 自定义团原地更新 的契约测试。"""
import pytest

from app.schemas.agent_catalog import TeamConfigIn
from app.services import agent_catalog_service as svc


@pytest.mark.asyncio
async def test_builtin_team_override_roundtrip(app_client):
    """内置团编辑写 team_config 覆盖，list_teams 读回覆盖值，且保持 builtin=True。"""
    from models import AsyncSessionFactory
    from app.repositories import chat_repo
    from sqlalchemy import text

    team_id = "preset_execution"
    body = TeamConfigIn(
        name="5 步执行团（改名）", description="管理员改过的描述",
        category="flow", member_ids=["analyst", "qa_reviewer"],
        tags=["执行", "改"],
    )
    async with AsyncSessionFactory() as session:
        out = await svc.save_team_config(session, team_id, body)
        assert out is not None
        assert out.builtin is True
        assert out.name == "5 步执行团（改名）"

    async with AsyncSessionFactory() as session:
        teams = await svc.list_teams(session)
    t = next((x for x in teams.teams if x.id == team_id), None)
    assert t is not None and t.builtin is True
    assert t.name == "5 步执行团（改名）"
    assert t.description == "管理员改过的描述"
    assert [m.agent_id for m in t.members] == ["analyst", "qa_reviewer"]
    assert t.tags == ["执行", "改"]

    # 清理覆盖快照，恢复内置默认
    async with AsyncSessionFactory() as session:
        items = await svc._custom_items(session, "team_config")
        kept = [i for i in items if str(i.get("id") or "") != team_id]
        await chat_repo.insert_catalog_snapshot(session, "team_config", kept)
        await session.commit()


@pytest.mark.asyncio
async def test_custom_team_update_in_place(app_client):
    """自定义团编辑原地更新 custom_team，不改变 builtin=False。"""
    from models import AsyncSessionFactory
    from app.repositories import chat_repo
    from app.schemas.agent_catalog import CustomTeamIn
    from sqlalchemy import text

    actor = "test-team-owner"
    created = None
    async with AsyncSessionFactory() as session:
        created = await svc.create_team(session, CustomTeamIn(
            name="研发团", description="原描述",
            member_ids=["product_expert", "senior_engineer"],
            actor_ref=actor,
        ))
    assert created and not created.builtin

    body = TeamConfigIn(
        name="研发团（改）", description="新描述", category="custom",
        member_ids=["senior_engineer"], leader_agent_id="senior_engineer",
        tags=["研发"], actor_ref=actor,
    )
    async with AsyncSessionFactory() as session:
        out = await svc.save_team_config(session, created.id, body)
        assert out and out.name == "研发团（改）" and out.builtin is False

    async with AsyncSessionFactory() as session:
        teams = await svc.list_teams(session)
    t = next((x for x in teams.teams if x.id == created.id), None)
    assert t and t.name == "研发团（改）" and t.description == "新描述"
    assert [m.agent_id for m in t.members] == ["senior_engineer"]

    async with AsyncSessionFactory() as session:
        await svc.delete_custom(session, "custom_team", created.id)


def test_preset_team_ids():
    ids = svc._preset_team_ids()
    assert "preset_deliberation" in ids
    assert "preset_execution" in ids
    assert "preset_stock_investment" in ids
