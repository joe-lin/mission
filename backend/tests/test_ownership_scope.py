"""§7.0 Blocker 4/7 回归门禁：归属列、三段式隔离、legacy:unowned 灰度与写入授权。"""
from __future__ import annotations

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.ownership import LEGACY_UNOWNED, legacy_empty_visibility, validate_visibility_write
from app.core.principal import Principal, PrincipalScopeError, principal_scope
from app.repositories import audit_repo, chat_repo
from models.audit_log import AuditLog


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log"))
        await s.commit()
        yield s


def _principal(*, actor="user:u1", org="org-1", team="team-1", admin=False):
    return Principal(
        kind="user", id=actor.split(":", 1)[-1], actor_ref=actor,
        scopes=frozenset({"config:global"}) if admin else frozenset(),
        org_id=org, team_id=team,
    )


@pytest.mark.asyncio
async def test_migration_columns_and_backfill(migrated_engine):
    async with migrated_engine.connect() as conn:
        cols = {r[1] for r in (await conn.execute(text("PRAGMA table_info(audit_log)"))).all()}
        idx = {r[1] for r in (await conn.execute(text("PRAGMA index_list(audit_log)"))).all()}
    assert {"owner_ref", "org_id", "team_id", "visibility"} <= cols
    assert "ix_audit_log_owner_team_visibility" in idx
    assert "ix_audit_log_team_visibility_occurred" in idx


@pytest.mark.asyncio
async def test_insert_audit_derives_owner_from_principal(db_session):
    p = _principal(actor="user:u1", org="org-1", team="team-1")
    token = principal_scope.bind(p)
    try:
        row = await audit_repo.insert_audit(db_session, {
            "action": "chat_turn", "target_type": "group_chat", "target_id": "g1",
            "occurred_at": "2026-12-25 00:00:00", "after_json": "{}",
            "actor_ref": "user:u1", "request_id": "req-1",
        })
        await db_session.commit()
        assert row.owner_ref == "user:u1"
        assert row.org_id == "org-1" and row.team_id == "team-1"
        assert row.visibility == "private"
    finally:
        principal_scope.reset(token)

    # 无归属系统行标 legacy:unowned
    row2 = await audit_repo.insert_audit(db_session, {
        "action": "system", "target_type": "sys", "occurred_at": "2026-12-25 00:00:00",
    })
    await db_session.commit()
    assert row2.owner_ref == LEGACY_UNOWNED and row2.visibility == "private"


@pytest.mark.asyncio
async def test_scoped_stmt_three_part_and_legacy_gray_release(db_session, monkeypatch):
    import settings

    async def _row(**kw):
        data = {
            "action": "chat_turn", "target_type": "group_chat",
            "occurred_at": "2026-12-25 00:00:00", "after_json": "{}",
            "visibility": "private",
        }
        data.update(kw)
        r = await audit_repo.insert_audit(db_session, data)
        await db_session.commit()
        return r

    me = _principal(actor="user:u1", org="org-1", team="team-1")
    teammate = _principal(actor="user:u2", org="org-1", team="team-1")
    other_team = _principal(actor="user:u3", org="org-1", team="team-2")

    own = await _row(actor_ref="user:u1", owner_ref="user:u1", request_id="req-a")
    team_visible = await _row(
        actor_ref="user:u2", owner_ref="user:u2", org_id="org-1", team_id="team-1",
        visibility="team-visible",
    )
    other_team_row = await _row(
        actor_ref="user:u3", owner_ref="user:u3", org_id="org-1", team_id="team-2",
        visibility="team-visible",
    )
    legacy = await _row(actor_ref="", owner_ref=LEGACY_UNOWNED, request_id="req-a")

    async def fetch(principal, *, request_id="", session_id=""):
        stmt = chat_repo._scoped_stmt(
            select(AuditLog.id), principal.actor_ref,
            principal=principal, request_id=request_id, session_id=session_id,
        )
        return {r[0] for r in (await db_session.execute(stmt)).all()}

    assert own.id in await fetch(me)
    assert team_visible.id in await fetch(teammate)
    assert other_team_row.id not in await fetch(me)
    assert team_visible.id not in await fetch(other_team)

    # admin 全量
    assert {own.id, team_visible.id, other_team_row.id, legacy.id} <= await fetch(_principal(admin=True))

    # legacy:unowned 灰度：shared 时按 request_id 命中链路可捞回；admin_only 关闭
    monkeypatch.setattr(settings, "legacy_empty_visibility", "shared")
    assert legacy_empty_visibility() == "shared"
    assert legacy.id in await fetch(me, request_id="req-a")
    assert legacy.id not in await fetch(me, request_id="req-other")
    monkeypatch.setattr(settings, "legacy_empty_visibility", "admin_only")
    assert legacy.id not in await fetch(me, request_id="req-a")


def test_visibility_write_authorization():
    me = _principal(actor="user:u1", org="org-1", team="team-1")
    admin = _principal(actor="user:admin", admin=True)
    # 本人 + 本团队可标 team-visible
    validate_visibility_write(me, target_owner_ref="user:u1", target_team_id="team-1",
                              visibility="team-visible")
    # 不能改他人资源
    with pytest.raises(PrincipalScopeError, match="他人资源"):
        validate_visibility_write(me, target_owner_ref="user:u2", target_team_id="team-1",
                                  visibility="team-visible")
    # 不能跨团队共享
    with pytest.raises(PrincipalScopeError, match="本人所属团队"):
        validate_visibility_write(me, target_owner_ref="user:u1", target_team_id="team-2",
                                  visibility="team-visible")
    # 非法可见性
    with pytest.raises(PrincipalScopeError, match="非法 visibility"):
        validate_visibility_write(me, target_owner_ref="user:u1", visibility="public")
    # admin 可跨团队/改他人
    validate_visibility_write(admin, target_owner_ref="user:u2", target_team_id="team-2",
                              visibility="team-visible")
