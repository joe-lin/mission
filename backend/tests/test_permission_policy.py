"""§7.1 P1 ② / ⑥ 回归门禁：permissions.yaml 策略执行器、manifest 真执行与 MCP 逐工具白名单。"""
from __future__ import annotations

import pytest

from agent.runtime import tool_registry
from agent.runtime.chat_agent import _mcp_allowed_specs
from app.core import policy
from app.core.principal import Principal
from app.services.permission_provider import provider


def _principal(*scopes: str) -> Principal:
    return Principal(
        kind="user", id="u1", actor_ref="user:u1",
        roles=frozenset(), scopes=frozenset(scopes),
        org_id="org-1", team_id="team-1", token_exp=0,
    )


def _cap(**kwargs):
    from app.schemas.agent_catalog import CapabilityManifest
    kwargs.setdefault("kind", "tool")
    return CapabilityManifest(**kwargs)


@pytest.fixture
def enforce_off(monkeypatch):
    monkeypatch.setattr(policy, "manifest_enforcement_enabled", lambda permissions=None: False)
    monkeypatch.setattr("settings.manifest_enforcement_enabled", False)
    monkeypatch.setattr("settings.agent_live_enabled", True)


@pytest.fixture
def enforce_on(monkeypatch):
    monkeypatch.setattr(policy, "manifest_enforcement_enabled", lambda permissions=None: True)
    monkeypatch.setattr("settings.manifest_enforcement_enabled", True)
    monkeypatch.setattr("settings.agent_live_enabled", True)


def _sealed(name: str):
    """取真实内置 manifest（带正确 sha256 与策略对齐字段）。"""
    return tool_registry.get_manifest(name, "tool")


def test_policy_matrix_transition_does_not_block_legacy(enforce_off):
    p = _principal("tool:call")
    ok = provider.check_capability(_sealed("web_search"), ["web_search"], mode="live", principal=p)
    assert ok.allowed is True

    # 过渡期只做 enabled + declared 判定，缺 principal / scope 不新增阻断
    assert provider.check_capability(_sealed("web_search"), ["web_search"], mode="live").allowed is True
    assert provider.check_capability(_sealed("web_search"), [], mode="live", principal=p).allowed is False
    assert provider.check_capability(None, ["web_search"], mode="live", principal=p).allowed is False

    # dry_run 下高风险审批工具同样只做声明校验
    assert provider.check_capability(
        tool_registry.get_manifest("wechat-publisher", "skill"),
        ["wechat-publisher"], mode="dry_run", principal=p,
    ).allowed is True


def test_enforce_scopes_and_principal_fail_closed(enforce_on):
    assert provider.check_capability(_sealed("web_search"), ["web_search"], mode="live").allowed is False
    assert provider.check_capability(
        _sealed("web_search"), ["web_search"], mode="live", principal=_principal()
    ).allowed is False
    assert provider.check_capability(
        _sealed("web_search"), ["web_search"], mode="live", principal=_principal("tool:call")
    ).allowed is True

    # 高风险资源需要 outbound:send
    wechat = tool_registry.get_manifest("wechat-publisher", "skill")
    verdict = provider.check_capability(
        wechat, ["wechat-publisher"], mode="live",
        principal=_principal("tool:call", "outbound:send"), approval_granted=True,
    )
    assert verdict.allowed is True
    assert provider.check_capability(
        wechat, ["wechat-publisher"], mode="live",
        principal=_principal("tool:call", "outbound:send"), approval_granted=False,
    ).allowed is False


def test_enforce_manifest_permissions_sha256_risk_and_approval_fail_closed(enforce_on, tmp_path):
    p = _principal("tool:call", "outbound:send")
    # permissions 未声明
    m = _cap(name="web_search", permissions=[], permissions_declared=False,
             sha256=_sealed("web_search").sha256, source_path=_sealed("web_search").source_path)
    assert "permissions" in provider.check_capability(m, ["web_search"], mode="live", principal=p).reason

    # sha256 缺失或篡改
    m = _cap(name="web_search", permissions=["network_read"], sha256="", source_path=_sealed("web_search").source_path)
    assert "sha256" in provider.check_capability(m, ["web_search"], mode="live", principal=p).reason
    m = _cap(name="web_search", permissions=["network_read"], sha256="0" * 64,
             source_path=_sealed("web_search").source_path)
    assert "sha256" in provider.check_capability(m, ["web_search"], mode="live", principal=p).reason

    # risk_level 与策略不一致（策略 low，manifest 写 high）
    m = _cap(name="web_search", permissions=["network_read"], risk_level="high",
             sha256=_sealed("web_search").sha256, source_path=_sealed("web_search").source_path)
    assert "risk_level" in provider.check_capability(m, ["web_search"], mode="live", principal=p).reason

    # approval_required 与策略不一致：web_search 策略 approval=none，manifest 写 True
    m = _cap(name="web_search", permissions=["network_read"], approval_required=True,
             sha256=_sealed("web_search").sha256, source_path=_sealed("web_search").source_path)
    assert "approval_required" in provider.check_capability(m, ["web_search"], mode="live", principal=p).reason

    # 未登记在 permissions.yaml 的 manifest（default_effect: deny）
    m = _cap(name="unregistered_tool", permissions=["network_read"])
    assert "permissions.yaml" in provider.check_capability(m, ["unregistered_tool"], mode="live", principal=p).reason


def test_skill_directory_scan_frontmatter_and_sha256(tmp_path, monkeypatch):
    d = tmp_path / "demo-skill"
    d.mkdir()
    (d / "SKILL.md").write_text(
        "---\nname: demo-skill\npermissions: [network_write]\n"
        "risk_level: high\napproval_required: true\nexecutor_binding: prompt_only\n---\nbody\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(tool_registry, "_SKILLS_DIR", tmp_path)
    m = tool_registry.scan_skill_directory()[0]
    assert m.permissions == ["network_write"]
    assert m.permissions_declared is True
    assert m.risk_level == "high" and m.approval_required is True
    assert len(m.sha256) == 64
    assert tool_registry.verify_manifest_sha256(m) is True

    (d / "SKILL.md").write_text("---\nname: demo-skill\n---\ntampered\n", encoding="utf-8")
    assert tool_registry.verify_manifest_sha256(m) is False


def test_live_gate_denies_effective_live_when_server_disabled(monkeypatch, enforce_on):
    monkeypatch.setattr("settings.agent_live_enabled", False)
    wechat = tool_registry.get_manifest("wechat-publisher", "skill")
    verdict = provider.check_capability(
        wechat, ["wechat-publisher"], mode="live", principal=_principal("tool:call", "outbound:send"),
        approval_granted=True,
    )
    assert verdict.allowed is True  # effective_mode 收敛为 dry_run，放行前不会出域


def test_mcp_per_tool_whitelist_cuts_server_wildcard_when_enforced():
    specs = [
        {"name": "mcp__fs__read_file", "tool": "read_file", "server": "fs"},
        {"name": "mcp__fs__delete_file", "tool": "delete_file", "server": "fs"},
    ]
    # enforce 开启：mcp:fs 整包声明不再挂载任何工具
    assert _mcp_allowed_specs(["mcp:fs"], "fs", specs, enforce=True) == []
    # 逐工具声明仅挂载指定工具
    allowed = _mcp_allowed_specs(["mcp:fs", "mcp:fs/read_file"], "fs", specs, enforce=True)
    assert [s["tool"] for s in allowed] == ["read_file"]
    # 生成名声明同样生效
    allowed = _mcp_allowed_specs(["mcp__fs__delete_file"], "fs", specs, enforce=True)
    assert [s["tool"] for s in allowed] == ["delete_file"]
    # 过渡期保留 server 级声明整包挂载
    assert len(_mcp_allowed_specs(["mcp:fs"], "fs", specs, enforce=False)) == 2
