"""§2 fail-closed 红线 1 / §7.0 Blocker 3、6 回归门禁。

覆盖：Principal capture、on_behalf_of 默认禁与 M2M 双保险、
principal_invalidation 共享存储与 invalidate > bff_sid > token_exp 优先级。
"""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.principal import (
    Principal, PrincipalMissingError, PrincipalScopeError,
    principal_from_session, principal_scope, require_scopes,
)
from app.core.principal_invalidation import (
    PrincipalInvalidationStoreError, check_principal_freshness,
    enforce_principal_freshness, invalidate, is_invalidated,
)


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type='principal_invalidation'"))
        await s.commit()
        yield s


def test_capture_fails_closed_without_principal():
    with pytest.raises(PrincipalMissingError):
        principal_scope.capture()


def test_principal_from_session_reads_only_server_side_identity():
    session = {
        "user": {
            "sub": "u-123", "actor_ref": "user:u-123",
            "roles": ["admin"], "scopes": ["config:global", "approval:decide"],
            "org_id": "org-1", "team_id": "team-2",
            "token_exp": 9999999999,
        },
        "session_ordinal": 3,
    }
    p = principal_from_session(session, sid="sid-abc")
    assert p is not None
    assert p.actor_ref == "user:u-123" and p.owner_ref == "user:u-123"
    assert p.bff_sid == "sid-abc" and p.session_ordinal == 3
    assert p.has_scope("config:global") and p.org_id == "org-1" and p.team_id == "team-2"
    token = principal_scope.bind(p)
    try:
        assert principal_scope.capture() == p
        require_scopes(principal_scope.capture(), "config:global")
        with pytest.raises(PrincipalScopeError, match="缺少 scope"):
            require_scopes(principal_scope.capture(), "approval:grant_always")
    finally:
        principal_scope.reset(token)


def test_on_behalf_of_default_deny_and_owner_ref():
    # 无 act claim 时不存在代操作
    p = principal_from_session({"user": {"sub": "u-1", "actor_ref": "user:u-1"}})
    assert p and p.on_behalf_of == "" and p.owner_ref == "user:u-1"

    # 有 act claim 但白名单为空 → 默认拒绝
    with pytest.raises(PrincipalScopeError, match="默认禁止 on_behalf_of"):
        principal_from_session({"user": {
            "sub": "svc-1", "kind": "svc", "actor_ref": "svc:cli",
            "act": {"sub": "u-9"}, "scopes": ["tool:call"],
        }})


def test_m2m_forbidden_scopes_clipped_twice():
    p = principal_from_session({"user": {
        "sub": "m2m-1", "kind": "svc", "actor_ref": "svc:m2m-1",
        "scopes": ["tool:call", "approval:grant_always", "config:global",
                   "approval:revoke", "script:net_whitelist"],
    }})
    assert p is not None
    assert p.scopes == frozenset({"tool:call"})
    # 即便构造出带敏感 scope 的 svc Principal，校验仍拒绝
    bad = Principal(kind="svc", id="m2m-1", actor_ref="svc:m2m-1",
                    scopes=frozenset({"config:global"}))
    with pytest.raises(PrincipalScopeError, match="M2M 身份不得持有敏感 scope"):
        from app.core.principal import validate_on_behalf_of
        validate_on_behalf_of(bad)


def test_principal_freshness_priority():
    p = Principal(
        kind="user", id="u-1", actor_ref="user:u-1",
        bff_sid="sid-1", session_ordinal=2, token_exp=9999999999,
    )
    check_principal_freshness(p, request_sid="sid-1", now=1)
    with pytest.raises(PrincipalScopeError, match="BFF sid 已失效"):
        check_principal_freshness(p, request_sid="sid-other", now=1)
    expired = Principal(kind="user", id="u-1", actor_ref="user:u-1", token_exp=100)
    with pytest.raises(PrincipalScopeError, match="令牌已过期"):
        check_principal_freshness(expired, now=200)
    with pytest.raises(PrincipalScopeError, match="缺少已验证 Principal"):
        check_principal_freshness(None)


@pytest.mark.asyncio
async def test_invalidation_shared_store_and_fail_closed(db_session, monkeypatch):
    p = Principal(
        kind="user", id="u-1", actor_ref="user:u-1",
        bff_sid="sid-1", session_ordinal=2, token_exp=9999999999,
    )
    assert await is_invalidated(db_session, principal=p) is False
    await invalidate(db_session, principal=p, reason="admin_revoke", actor_ref="admin")
    assert await is_invalidated(db_session, principal=p) is True

    # 同 principal 升 ordinal 后旧撤销票据不再命中（新登录有效）
    p_new = Principal(kind="user", id="u-1", actor_ref="user:u-1", session_ordinal=3)
    assert await is_invalidated(db_session, principal=p_new) is False

    # 存储不可用必须 fail-closed
    class BrokenSession:
        async def execute(self, *args, **kwargs):
            raise RuntimeError("db down")

    with pytest.raises(PrincipalInvalidationStoreError, match="fail-closed"):
        await is_invalidated(BrokenSession(), principal=p)


@pytest.mark.asyncio
async def test_enforce_principal_freshness_invalidated(db_session, monkeypatch):
    import settings
    from types import SimpleNamespace

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "principal_invalidation_enabled", True)
    monkeypatch.setattr("app.core.auth_session.sid_from_request", lambda req: "")

    p = Principal(kind="user", id="u-1", actor_ref="user:u-1",
                  bff_sid="sid-1", session_ordinal=5, token_exp=9999999999)
    request = SimpleNamespace(state=SimpleNamespace(principal=p))
    assert await enforce_principal_freshness(request) == p

    # 写入撤销后同一 Principal 立即被拒
    class _FakeFactory:
        async def __aenter__(self):
            return db_session
        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr("models.AsyncSessionFactory", _FakeFactory)
    await invalidate(db_session, principal=p, reason="revoke")
    with pytest.raises(PrincipalScopeError, match="已被撤销"):
        await enforce_principal_freshness(request)


def test_require_config_scope_replaces_is_admin_in_auth_mode(monkeypatch):
    import settings
    from types import SimpleNamespace
    from app.core.errors import AppError
    from app.core.roles import require_config_scope

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "mission_policy_startup_check", True)
    no_principal = SimpleNamespace(state=SimpleNamespace(principal=None))
    with pytest.raises(AppError) as exc:
        require_config_scope(no_principal)
    assert exc.value.http_status == 403

    normal = SimpleNamespace(state=SimpleNamespace(principal=_p_user()))
    with pytest.raises(AppError, match="config:global"):
        require_config_scope(normal)

    admin = SimpleNamespace(state=SimpleNamespace(principal=_p_admin()))
    require_config_scope(admin)


def _p_user():
    return Principal(kind="user", id="u1", actor_ref="user:u1", scopes=frozenset())


def _p_admin():
    return Principal(kind="user", id="a1", actor_ref="user:a1", scopes=frozenset({"config:global"}))
