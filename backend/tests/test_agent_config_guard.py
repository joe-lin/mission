"""智能体配置与运行后端写操作仅管理员可用。"""
import pytest

from app.core import roles as roles_module


from agent.roles.registry import ROLES
BUILTIN_AGENT_ID = next(iter(ROLES))  # 真实内置 agent（如 product_expert）


@pytest.mark.asyncio
async def test_save_agent_config_rejected_for_non_admin(app_client):
    r = await app_client.put(f"/api/v1/agents/{BUILTIN_AGENT_ID}/config", json={
        "prompt": "被普通用户篡改的人设", "tools": [], "skills": [],
    })
    assert r.status_code != 200
    assert "智能体配置仅管理员可操作" in r.text


@pytest.mark.asyncio
async def test_admin_can_save_agent_config(app_client, monkeypatch):
    # 函数内 from app.core.roles import is_admin，打桩公共模块即可。
    monkeypatch.setattr(roles_module, "is_admin", lambda _request: True)
    r = await app_client.put(f"/api/v1/agents/{BUILTIN_AGENT_ID}/config", json={
        "prompt": "管理员人设", "tools": [], "skills": [],
    })
    assert r.status_code == 200, r.text
    assert r.json()["data"]["prompt"] == "管理员人设"


@pytest.mark.asyncio
async def test_adapter_writes_rejected_for_non_admin(app_client):
    body = {
        "name": "codebuddy", "kind": "command", "program": "codebuddy",
        "args": [], "timeout_s": 60, "enabled": True,
    }
    assert (await app_client.post("/api/v1/agent-adapters", json=body)).status_code != 200
    assert (await app_client.put("/api/v1/agent-adapters/codebuddy", json=body)).status_code != 200
    assert (await app_client.delete("/api/v1/agent-adapters/codebuddy")).status_code != 200
    assert (await app_client.put("/api/v1/agent-adapters/bindings/a1", json={
        "adapter_id": "codebuddy",
    })).status_code != 200


@pytest.mark.asyncio
async def test_admin_can_bind_adapter(app_client, monkeypatch):
    monkeypatch.setattr(roles_module, "is_admin", lambda _request: True)
    r = await app_client.put("/api/v1/agent-adapters/bindings/a1", json={
        "adapter_id": "sdk",
    })
    assert r.status_code == 200, r.text


def test_is_admin_from_both_paths():
    class _State:
        def __init__(self, user):
            self.user = user

    class _Req:
        def __init__(self, user):
            self.state = _State(user)

    assert roles_module.is_admin(_Req({"is_admin": True})) is True
    assert roles_module.is_admin(_Req({
        "organization_roles": [{"role_name": "admin"}]
    })) is True
    # 本租户实际下发：{<org_id>: <role_name>}，旧会话 is_admin=false 也能兜底判定。
    assert roles_module.is_admin(_Req({
        "is_admin": False,
        "organization_roles": [{"g2c13pq3uof": "admin"}],
    })) is True
    # 实际下发：<org_id>:<role_name> 冒号拼接字符串。
    assert roles_module.is_admin(_Req({
        "is_admin": False,
        "roles": ["g2cj13pq3uof:admin"],
        "organization_roles": ["g2cj13pq3uof:admin"],
    })) is True
    assert roles_module.is_admin(_Req({
        "organization_roles": [{"role_name": "user"}]
    })) is False
