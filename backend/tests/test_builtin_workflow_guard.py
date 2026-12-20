"""预置工作流改名/删除的角色管控：普通用户禁止，admin 放行。"""
import pytest

from app.api.v1 import workflow as workflow_api
from app.workflows import DEFAULT_ID, DEFAULT_TASK_ID


@pytest.mark.asyncio
async def test_rename_builtin_workflow_rejected_for_non_admin(app_client):
    r = await app_client.put(
        f"/api/v1/workflows/{DEFAULT_ID}/rename", json={"name": "改名试图"}
    )
    assert r.status_code != 200
    assert "预置工作流不可改名" in r.text


@pytest.mark.asyncio
async def test_delete_builtin_workflow_rejected_for_non_admin(app_client):
    r = await app_client.delete(f"/api/v1/workflows/{DEFAULT_TASK_ID}")
    assert r.status_code != 200
    assert "预置工作流不可删除" in r.text


@pytest.mark.asyncio
async def test_admin_can_rename_builtin_workflow(app_client, monkeypatch):
    monkeypatch.setattr(workflow_api, "_is_admin", lambda _request: True)
    r = await app_client.put(
        f"/api/v1/workflows/{DEFAULT_ID}/rename", json={"name": "管理员改名"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["name"] == "管理员改名"


@pytest.mark.asyncio
async def test_admin_can_delete_builtin_workflow(app_client, monkeypatch):
    monkeypatch.setattr(workflow_api, "_is_admin", lambda _request: True)
    r = await app_client.delete(f"/api/v1/workflows/{DEFAULT_TASK_ID}")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["deleted"] is True
    # 删除后列表补齐不再把该预置项加回来。
    r = await app_client.get("/api/v1/workflows")
    ids = [item["workflow_id"] for item in r.json()["data"]]
    assert DEFAULT_TASK_ID not in ids
    assert DEFAULT_ID in ids

    # 恢复：重新保存一条定义覆盖墓碑，避免污染后续用例（共用 session 级库）。
    from app.workflows import default_task_workflow
    r = await app_client.put(f"/api/v1/workflows/{DEFAULT_TASK_ID}", json={
        "name": default_task_workflow().name,
        "definition": default_task_workflow().model_dump(mode="json"),
    })
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_rename_custom_workflow_allowed(app_client):
    r = await app_client.put("/api/v1/workflows/wf-custom", json={
        "name": "自定义",
        "definition": {
            "version": 1, "name": "自定义", "nodes": [], "edges": [],
        },
    })
    assert r.status_code == 200, r.text
    r = await app_client.put(
        "/api/v1/workflows/wf-custom/rename", json={"name": "自定义改名"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["name"] == "自定义改名"
    assert r.json()["data"]["is_builtin"] is False


@pytest.mark.asyncio
async def test_builtin_flag_in_list_and_detail(app_client):
    r = await app_client.get("/api/v1/workflows")
    assert r.status_code == 200, r.text
    items = {item["workflow_id"]: item for item in r.json()["data"]}
    assert items[DEFAULT_ID]["is_builtin"] is True
    assert items[DEFAULT_TASK_ID]["is_builtin"] is True

    r = await app_client.get(f"/api/v1/workflows/{DEFAULT_ID}")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["is_builtin"] is True


def test_is_admin_from_state_user_and_legacy_claim():
    class _State:
        def __init__(self, user):
            self.user = user

    class _Req:
        def __init__(self, user):
            self.state = _State(user)

    assert workflow_api._is_admin(_Req({"is_admin": True})) is True
    assert workflow_api._is_admin(_Req({
        "organization_roles": [{"organization_id": "org1", "role_name": "admin"}]
    })) is True
    assert workflow_api._is_admin(_Req({
        "organization_roles": [{"organization_id": "org1", "role_name": "user"}]
    })) is False
    assert workflow_api._is_admin(_Req({})) is False
