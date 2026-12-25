"""§7.0 Blocker 1/5/8：策略文件、scope 交集校验与 live 总闸启动校验。"""
from __future__ import annotations

import copy
import json

import pytest

from app.core import policy


def test_policy_files_parse_and_validate():
    perms = policy.load_permissions()
    canonical = policy.load_canonical_rules()
    assert perms["scope_schema_version"] == 1
    import settings
    assert perms["logto_resource_indicator"] == settings.LOGTO_RESOURCE_INDICATOR
    assert perms["default_effect"] == "deny"
    assert "roles" not in perms
    assert len(perms["scopes"]) == 11
    assert perms["on_behalf_of"]["default"] == "deny"
    assert perms["on_behalf_of"]["require_act_claim"] is True
    assert canonical["canonical_version"] >= 1
    assert "tool:call/run_shell" in canonical["semantic_field_allowlist"]
    policy.validate_scope_schema(perms)


def test_scope_intersection_mismatch_fails_closed():
    perms = policy.load_permissions()
    declared = set(perms["scopes"])
    policy.validate_scope_schema(perms, remote_scopes=set(declared))
    with pytest.raises(policy.PolicySchemaError, match="仅 Logto"):
        policy.validate_scope_schema(perms, remote_scopes=declared | {"extra:scope"})
    with pytest.raises(policy.PolicySchemaError, match="仅 yaml"):
        policy.validate_scope_schema(perms, remote_scopes=declared - {"tool:call"})


def test_illegal_scope_reference_and_roles_section_rejected():
    perms = policy.load_permissions()
    bad = copy.deepcopy(perms)
    bad["resources"]["tools"]["web_search"]["scopes"] = ["nonexistent:scope"]
    with pytest.raises(policy.PolicySchemaError, match="未登记 scope"):
        policy.validate_scope_schema(bad)
    bad = copy.deepcopy(perms)
    bad["roles"] = {"admin": ["config:global"]}
    with pytest.raises(policy.PolicySchemaError, match="不得定义 roles"):
        policy.validate_scope_schema(bad)


def test_live_gate_startup_validation():
    perms = policy.load_permissions()
    rules = json.loads(policy.RULES_FILE.read_text(encoding="utf-8"))
    assert rules["defaults"]["mode"] == "live"
    assert policy.validate_live_gate(perms, rules, live_enabled=False, enforce=False) == "dry_run"
    with pytest.raises(policy.PolicySchemaError, match="AGENT_LIVE_ENABLED=false"):
        policy.validate_live_gate(perms, rules, live_enabled=False, enforce=True)
    assert policy.validate_live_gate(perms, rules, live_enabled=True, enforce=True) == "live"


def test_startup_validate_fails_when_logto_fetch_enabled_without_m2m(monkeypatch):
    import settings

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "mission_policy_startup_check", True)
    monkeypatch.setattr(settings, "LOGTO_M2M_APP_ID", "")
    monkeypatch.setattr(settings, "LOGTO_M2M_APP_SECRET", "")
    with pytest.raises(policy.PolicySchemaError, match="无法验证 Logto scope 清单"):
        policy.startup_validate(settings_module=settings)


def test_startup_validate_passes_local_policy():
    import settings

    assert policy.startup_validate(settings_module=settings)["scope_schema_version"] == 1


def test_app_import_runs_policy_gate():
    from fastapi.testclient import TestClient  # noqa: F401 - 确保依赖可用
    from app.main import app

    assert app.title == "Mission v2 API"
