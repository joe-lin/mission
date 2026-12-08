"""审批闭环集成：Agent 请求 → pending 审批 + waiting → 批准 → pending 恢复 + access 提升。

走真实 run_once / 真实 API / 真实 DB；只 mock Agent CLI 的返回（无法连真实 LLM）。
"""
import json
import pytest

from app.services import event_worker
from models import AsyncSessionFactory
from app.repositories import event_repo, event_approval_repo


@pytest.mark.asyncio
async def test_approval_gate_full_cycle(app_client, monkeypatch):
    event_id = "linuxlog-approval-cycle"

    # 配规则：require_approval 声明允许 restart_service
    r = await app_client.put("/api/v1/event-inbox/rules", json={
        "source": "webhook", "types": ["linux.log.error"], "priority": 60,
        "target_agent_id": "senior_engineer", "target_mode": "live", "enabled": True,
    })
    assert r.status_code == 200, r.text

    # 让 rule_extensions 注入 require_approval（直接改规则文件太侵入，用 monkeypatch）
    monkeypatch.setattr(
        event_worker.rule_extensions, "match",
        lambda source, etype: {
            "id": "linux-log-error", "source": "webhook", "types": ["linux.log.error"],
            "route": {"cwd": "", "skills": [], "max_hops": 4,
                      "require_approval": ["restart_service"]},
        },
    )

    # Agent 首次返回 approval_request
    async def fake_run(prompt, mode, **kwargs):
        receipt = {
            "approval_request": {
                "action_type": "restart_service",
                "reason": "需要重启 nginx 以加载新 upstream",
                "requested_access": "full",
            }
        }
        text = "诊断完成：需重启 nginx。\n```agent-autoloop\n" + json.dumps(receipt) + "\n```"
        # 让 receipt 解析生效：usage 里带 agent_receipt
        return text, None, {"agent_receipt": receipt}

    from agent.runtime import chat_agent
    monkeypatch.setattr(chat_agent, "run", fake_run)

    # 入站事件
    r = await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": event_id, "type": "linux.log.error",
        "subject": "prod-01/nginx", "summary": "需要重启",
        "detail": "ERROR upstream changed",
    })
    assert r.status_code == 200, r.text

    # worker 处理：应挂起而非 done
    async with AsyncSessionFactory() as session:
        await event_worker.run_once(session, limit=20)
        await session.commit()

    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        assert row.status == "waiting"
        assert row.blocked_reason == "waiting_approval"
        approvals = await event_approval_repo.list_for_event(session, event_id)
        assert any(a.decision == "pending" and a.action_type == "restart_service"
                   for a in approvals)

    # 批准
    r = await app_client.post(f"/api/v1/event-inbox/{event_id}/approvals", json={
        "action_type": "restart_service", "decision": "approved",
        "approver_ref": "ops-lead", "reason": "已确认变更窗口",
    })
    assert r.status_code == 200, r.text

    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        assert row.status == "pending"  # 恢复，等待重跑
        payload = json.loads(row.payload_json or "{}")
        assert payload.get("approved_access") == "full"

    # gate 不应再重复挂起（pending 行已有 approved 终态行）
    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        ext = event_worker.rule_extensions.match("webhook", "linux.log.error")
        blocked = await event_worker._gate(session, row, ext, {})
        assert blocked is None

    # 清理终态，避免占用其它测试的 claim 配额
    async with AsyncSessionFactory() as session:
        await event_repo.set_status(session, event_id, "dropped")
        await session.commit()


@pytest.mark.asyncio
async def test_approval_reject_stays_terminal(app_client, monkeypatch):
    """拒绝后事件保持终态，不恢复 pending。"""
    event_id = "linuxlog-approval-reject"

    monkeypatch.setattr(
        event_worker.rule_extensions, "match",
        lambda source, etype: {
            "id": "linux-log-error", "route": {
                "require_approval": ["modify_config"],
            },
        },
    )

    async def fake_run(prompt, mode, **kwargs):
        receipt = {"approval_request": {
            "action_type": "modify_config", "requested_access": "edit",
        }}
        text = "需改配置。\n```agent-autoloop\n" + json.dumps(receipt) + "\n```"
        return text, None, {"agent_receipt": receipt}

    from agent.runtime import chat_agent
    monkeypatch.setattr(chat_agent, "run", fake_run)

    await app_client.post("/api/v1/sources/webhook/ingest", json={
        "event_id": event_id, "type": "linux.log.error", "subject": "prod-01/nginx",
    })
    async with AsyncSessionFactory() as session:
        await event_worker.run_once(session, limit=20)
        await session.commit()

    r = await app_client.post(f"/api/v1/event-inbox/{event_id}/approvals", json={
        "action_type": "modify_config", "decision": "rejected",
        "approver_ref": "ops-lead", "reason": "变更窗口外",
    })
    assert r.status_code == 200, r.text

    async with AsyncSessionFactory() as session:
        row = await event_repo.get_event(session, event_id)
        assert row.status == "waiting"  # 拒绝不改回 pending，保持挂起（人工可后续 drop）

    async with AsyncSessionFactory() as session:
        await event_repo.set_status(session, event_id, "dropped")
        await session.commit()
