"""§9：is_admin 调用点迁移到 require_config_scope / config:global 的行为等价门禁。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import settings
from app.core import ownership
from app.core.principal import Principal, PrincipalScopeError, require_scopes


def _principal(*scopes: str) -> Principal:
    return Principal(kind="user", id="u1", actor_ref="user:u1", scopes=frozenset(scopes))


def test_config_global_is_the_only_admin_authority():
    require_scopes(_principal("config:global"), "config:global")
    with pytest.raises(PrincipalScopeError):
        require_scopes(_principal("tool:call"), "config:global")
    # 归属写入授权同样只认 config:global 才能改他人/跨团队资源
    ownership.validate_visibility_write(
        _principal("config:global"), target_owner_ref="user:other",
        target_team_id="team-other", visibility="team-visible",
    )
    with pytest.raises(PrincipalScopeError):
        ownership.validate_visibility_write(
            _principal("approval:decide"), target_owner_ref="user:other",
            target_team_id="team-1", visibility="team-visible",
        )


def test_require_config_scope_rejects_legacy_is_admin_session(monkeypatch):
    from app.api.v1 import workflow as workflow_api

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "mission_policy_startup_check", True)
    # 旧会话快照里仍有 is_admin=True / roles=['admin']，但缺少 config:global scope
    legacy = Principal(kind="user", id="u1", actor_ref="user:u1",
                       roles=frozenset({"admin"}), scopes=frozenset())
    request = SimpleNamespace(state=SimpleNamespace(principal=legacy))
    assert workflow_api._is_admin(request) is False

    modern = SimpleNamespace(state=SimpleNamespace(principal=_principal("config:global")))
    assert workflow_api._is_admin(modern) is True


def test_roles_require_config_scope_fail_closed(monkeypatch):
    from app.core import roles as roles_mod
    from app.core.errors import AppError

    assert hasattr(roles_mod, "require_config_scope")
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "mission_policy_startup_check", True)

    ok = SimpleNamespace(state=SimpleNamespace(principal=_principal("config:global")))
    assert roles_mod.require_config_scope(ok) is None

    denied = SimpleNamespace(state=SimpleNamespace(principal=_principal("tool:call")))
    with pytest.raises(AppError) as exc:
        roles_mod.require_config_scope(denied)
    assert exc.value.http_status == 403

    missing = SimpleNamespace(state=SimpleNamespace(principal=None))
    with pytest.raises(AppError) as exc2:
        roles_mod.require_config_scope(missing)
    assert exc2.value.http_status == 403
