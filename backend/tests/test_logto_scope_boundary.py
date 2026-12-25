"""§9 / §7.1 P1 ①：Logto JWT/BFF claims 解析、scope 边界与 M2M 双保险。"""
from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import policy
from app.core.principal import (
    Principal, PrincipalScopeError, clip_scopes, principal_from_session,
    require_scopes, validate_on_behalf_of,
)
from app.core.principal_invalidation import (
    check_principal_freshness, invalidate, invalidation_key, is_invalidated,
)
from app.services import approval_service


def test_claims_to_principal_maps_scopes_org_team_exp_and_act():
    session = {
        "user": {
            "sub": "u-42", "actor_ref": "user:u-42",
            "scopes": ["tool:call", "outbound:send", "approval:grant_always"],
            "roles": ["admin"], "org_id": "org-1", "team_id": "team-9",
            "token_exp": 9999999999, "act": {"sub": "u-100"},
        },
        "session_ordinal": 7,
    }
    # RFC 8693 act 双身份在 on_behalf_of 默认 deny 下必须被拒（fail-closed）
    with pytest.raises(PrincipalScopeError, match="默认禁止 on_behalf_of"):
        principal_from_session(session, sid="sid-abc")

    session["user"].pop("act")
    p = principal_from_session(session, sid="sid-abc")
    assert p is not None
    assert p.actor_ref == "user:u-42"
    assert p.owner_ref == "user:u-42"
    assert p.has_scope("outbound:send") and p.has_scope("config:global") is False
    assert p.org_id == "org-1" and p.team_id == "team-9"
    assert p.bff_sid == "sid-abc" and p.session_ordinal == 7
    assert p.token_exp == 9999999999
    with pytest.raises(PrincipalScopeError, match="config:global"):
        require_scopes(p, "config:global")

    delegated = Principal(
        kind="user", id="u-42", actor_ref="user:u-42",
        scopes=frozenset({"tool:call"}), on_behalf_of="user:u-100",
    )
    assert delegated.owner_ref == "user:u-100"  # 归属取被代理人，不与 actor_ref 合并


def test_on_behalf_of_denied_by_default_and_m2m_forbidden_scopes_clipped():
    assert policy.load_permissions()["on_behalf_of"]["default"] == "deny"
    p = Principal(
        kind="user", id="u1", actor_ref="user:u1",
        scopes=frozenset({"tool:call"}), on_behalf_of="user:other",
    )
    with pytest.raises(PrincipalScopeError, match="默认禁止 on_behalf_of"):
        validate_on_behalf_of(p, tool_name="web_search")

    # svc 身份即使 Logto 侧误绑敏感 scope，应用层二次裁剪
    clipped = clip_scopes(
        ["tool:call", "config:global", "approval:grant_always", "approval:revoke", "script:net_whitelist"],
        kind="svc",
    )
    assert clipped == frozenset({"tool:call"})
    svc = Principal(kind="svc", id="cli", actor_ref="svc:cli", scopes=clipped)
    validate_on_behalf_of(svc)  # 裁剪后合规
    bad_svc = Principal(
        kind="svc", id="cli", actor_ref="svc:cli",
        scopes=frozenset({"config:global"}),
    )
    with pytest.raises(PrincipalScopeError, match="M2M 身份不得持有敏感 scope"):
        validate_on_behalf_of(bad_svc)


@pytest.mark.asyncio
async def test_invalidation_priority_and_ordinal_isolation(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    p = Principal(kind="user", id="u1", actor_ref="user:u1", scopes=frozenset(),
                  bff_sid="sid-1", session_ordinal=3, token_exp=int(time.time()) + 3600)
    assert invalidation_key(p) == "user:u1:3"
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type = 'principal_invalidation'"
        ))
        await s.commit()
        assert await is_invalidated(s, principal=p) is False
        await invalidate(s, principal=p, reason="role_change", actor_ref=p.actor_ref)
        assert await is_invalidated(s, principal=p) is True
        # 刷新后的新 ordinal 不受旧撤销影响
        fresh = Principal(
            kind="user", id="u1", actor_ref="user:u1", scopes=frozenset(),
            bff_sid="sid-2", session_ordinal=4, token_exp=int(time.time()) + 3600,
        )
        assert await is_invalidated(s, principal=fresh) is False
        check_principal_freshness(fresh, request_sid="sid-2")
        with pytest.raises(PrincipalScopeError, match="BFF sid 已失效"):
            check_principal_freshness(fresh, request_sid="sid-other")
        expired = Principal(
            kind="user", id="u1", actor_ref="user:u1", scopes=frozenset(),
            bff_sid="sid-2", session_ordinal=4, token_exp=int(time.time()) - 1,
        )
        with pytest.raises(PrincipalScopeError, match="访问令牌已过期"):
            check_principal_freshness(expired, request_sid="sid-2")


@pytest.mark.asyncio
async def test_always_revoke_dual_writes_logto_token(migrated_engine, monkeypatch):
    import settings
    from models import AsyncSessionFactory

    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    calls: list[str] = []
    real_revoke_logto_token = approval_service.revoke_logto_token
    monkeypatch.setattr(approval_service, "revoke_logto_token", lambda token: calls.append(token) or True)
    monkeypatch.setattr(settings, "LOGTO_ENDPOINT", "https://logto.test")
    monkeypatch.setattr(settings, "LOGTO_M2M_APP_ID", "m2m-id")
    monkeypatch.setattr(settings, "LOGTO_M2M_APP_SECRET", "m2m-secret")

    class _Resp:
        def __init__(self, body: bytes):
            self._body = body
        def read(self) -> bytes:
            return self._body
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None

    urls: list[str] = []
    def fake_urlopen(req, timeout=5):
        urls.append(req.full_url)
        return _Resp(json.dumps({"access_token": "m2m-token"}).encode())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert real_revoke_logto_token("2:boundhash") is True
    assert urls[0] == "https://logto.test/oidc/token"
    assert urls[1] == "https://logto.test/api/tokens/2%3Aboundhash/revoke"

    async with Session() as s:
        await approval_service.revoke_always(
            s, context_id="2:boundhash", actor_ref="user:admin",
        )
    assert calls == ["2:boundhash"]

    # 未配置 M2M 时双写跳过，不阻断应用侧撤销
    monkeypatch.setattr(settings, "LOGTO_M2M_APP_SECRET", "")
    assert real_revoke_logto_token("2:other") is False
