"""§7.1 P0 ⑦ 回归门禁：runtime_ops 制品/时间线/outbox 归属校验。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import runtime_ops
from app.core.errors import AppError, NotFoundError
from app.core.principal import Principal, principal_scope
from app.repositories import chat_repo
from app.services import outbox_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log"))
        await s.commit()
        yield s


def _principal(actor: str, admin: bool = False) -> Principal:
    return Principal(
        kind="user", id=actor.split(":", 1)[-1], actor_ref=actor,
        scopes=frozenset({"config:global"}) if admin else frozenset(),
    )


def _request(principal: Principal | None):
    return SimpleNamespace(state=SimpleNamespace(principal=principal), headers={})


@pytest.mark.asyncio
async def test_artifact_reads_are_owner_scoped(db_session, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    a = _principal("user:a")
    b = _principal("user:b")
    admin = _principal("user:admin", admin=True)

    token = principal_scope.bind(a)
    try:
        await chat_repo.save_artifact(
            db_session, artifact_id="art-1", run_id="run-1", node_id="n1",
            name="report.md", content="secret", actor_ref="user:a",
        )
    finally:
        principal_scope.reset(token)

    assert (await runtime_ops.get_artifact("art-1", _request(a), db_session))["data"]["content"] == "secret"
    with pytest.raises(NotFoundError):
        await runtime_ops.get_artifact("art-1", _request(b), db_session)
    assert (await runtime_ops.get_artifact("art-1", _request(admin), db_session))["data"]["content"] == "secret"

    assert len((await runtime_ops.list_artifacts(_request(a), "", db_session))["data"]["artifacts"]) == 1
    assert (await runtime_ops.list_artifacts(_request(b), "", db_session))["data"]["artifacts"] == []
    assert len((await runtime_ops.list_artifacts(_request(admin), "", db_session))["data"]["artifacts"]) == 1


@pytest.mark.asyncio
async def test_outbox_cancel_and_config_write_require_owner_or_admin(db_session, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    a = _principal("user:a")
    b = _principal("user:b")
    admin = _principal("user:admin", admin=True)

    await outbox_service.enqueue(
        db_session, topic="workflow_advance", task_id="task-owner-a", run_id="run-1",
        payload_data={"workflow_id": "default", "run_id": "run-1"},
        actor_ref="user:a", request_id="req-1",
    )
    with pytest.raises(NotFoundError):
        await runtime_ops.cancel_outbox_task("task-owner-a", _request(b), db_session)
    out = await runtime_ops.cancel_outbox_task("task-owner-a", _request(a), db_session)
    assert out["data"]["cancelled"] is True

    body = runtime_ops.DingtalkAllowlistIn(user_ids=["u1"], chat_ids=[], allow_all=False)
    with pytest.raises(AppError) as exc:
        await runtime_ops.put_dingtalk_allowlist(body, _request(a), db_session)
    assert exc.value.http_status == 403
    assert (await runtime_ops.put_dingtalk_allowlist(body, _request(admin), db_session))["data"]["user_ids"] == ["u1"]


@pytest.mark.asyncio
async def test_timeline_owner_isolation(db_session, monkeypatch):
    import settings
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    a = _principal("user:a")
    b = _principal("user:b")
    from app.repositories import audit_repo
    token = principal_scope.bind(a)
    try:
        await audit_repo.insert_audit(db_session, {
            "action": "workflow_run_state", "target_type": "workflow_run",
            "target_id": "run-2", "occurred_at": "2026-12-25 00:00:00",
            "after_json": "{}", "actor_ref": "user:a",
        })
        await db_session.commit()
    finally:
        principal_scope.reset(token)
    with pytest.raises(NotFoundError):
        await runtime_ops.get_run_timeline("run-2", _request(b), session=db_session)
    assert len((await runtime_ops.get_run_timeline("run-2", _request(a), session=db_session))["data"]["steps"]) == 1
