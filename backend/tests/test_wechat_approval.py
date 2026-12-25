"""§9 / §7.1 P1 ③：公众号发布 live 必审批、tool/skill 别名 resolver 与审批正文绑定。"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import pytest

from agent.runtime import tool_registry
from app.core import approval_args, policy
from app.services import approval_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text("DELETE FROM audit_log WHERE target_type = 'tool_approval'"))
        await s.commit()
        yield s


def test_wechat_publisher_policy_and_resolver_are_single_source():
    from app.workflows import WECHAT_ARTICLE_ID, wechat_article_workflow

    entities = (policy.load_permissions().get("resources") or {}).get("approvable_entities") or {}
    spec = entities["wechat-publisher"]
    assert spec["callable"] == "publish_wechat_article"
    assert spec["guard_alias"] == "wechat_publisher"

    for alias in ("wechat-publisher", "publish_wechat_article", "wechat_publisher"):
        m = tool_registry.resolve_approvable(alias)
        assert m is not None and m.name == "wechat-publisher"
        assert m.approval_required is True and m.risk_level == "high"

    tool_spec = (policy.load_permissions().get("resources") or {}).get("tools")["wechat-publisher"]
    assert tool_spec["approval"] == "always" and "outbound:send" in tool_spec["scopes"]

    # 高风险外发前必须经 publish-gate 人工确认节点
    wf = wechat_article_workflow()
    assert WECHAT_ARTICLE_ID
    gate = next(n for n in wf.nodes if n.kind == "human_gate")
    assert gate.id == "publish-gate"
    assert any(e.source == "publish-gate" or e.target == "publish-gate" for e in wf.edges)


@pytest.mark.asyncio
async def test_live_publish_requires_approval_then_bound_authorization(db_session):
    args = {"title": "市场周报", "content": "# 正文", "mode": "draft", "timestamp": "t0"}
    req = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher", args=args,
        risk_level="high", actor_ref="user:owner", request_id="req-wechat-1",
    )
    assert req["approved"] is False and req["approval_id"]
    assert await approval_service.bound_authorization(
        db_session, ctx={"execution_approval_ref": req["approval_id"]},
        scopes={"llm"},
    ) is None

    context_id = approval_args.context_id_for(
        "tool:call", "wechat-publisher", args, owner_ref="user:owner", risk_level="high"
    )
    assert req["context_id"] == context_id

    # 规范参数中的易变字段不改变审批上下文
    same_args = {**args, "timestamp": "t1"}
    assert approval_args.context_id_for(
        "tool:call", "wechat-publisher", same_args, owner_ref="user:owner", risk_level="high"
    ) == context_id
    # 语义字段（标题）变化必须重新审批
    assert approval_args.context_id_for(
        "tool:call", "wechat-publisher", {**args, "title": "另一篇"},
        owner_ref="user:owner", risk_level="high",
    ) != context_id

    await approval_service.resolve(
        db_session, approval_id=req["approval_id"], decision="approve",
        scope="once", actor_ref="user:admin", request_id="req-wechat-1",
    )
    authz = await approval_service.bound_authorization(
        db_session, ctx={"execution_approval_ref": req["approval_id"]},
        scopes={"llm"},
    )
    assert authz is not None
    assert "llm" in {str(s) for s in authz.scopes}

    # once 在真实调用（check_or_request）时原子消费，第二次调用必须重新审批
    first_use = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher", args=args,
        risk_level="high", actor_ref="user:owner", request_id="req-wechat-2",
    )
    assert first_use["approved"] is True
    replay = await approval_service.check_or_request(
        db_session, tool_name="wechat-publisher", args=args,
        risk_level="high", actor_ref="user:owner", request_id="req-wechat-3",
    )
    assert replay["approved"] is False
