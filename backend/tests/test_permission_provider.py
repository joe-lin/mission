"""PermissionProvider 契约完整性：check + check_capability 两个入口。"""
import pytest

from agent.runtime.contracts import (
    Authorization, RunMode, RunSpec, SideEffect,
)
from app.services.permission_provider import provider


def _spec(*, mode: RunMode, scopes=()):
    return RunSpec(
        event_id="evt-1", prompt="hi", agent_name="tester", mode=mode,
        authorization=Authorization(
            actor_ref="tester", approval_ref="req-1",
            scopes=frozenset(scopes),
        ) if mode == RunMode.LIVE else None,
    )


@pytest.mark.asyncio
async def test_check_dry_run_allowed():
    out = await provider.check(None, _spec(mode=RunMode.DRY_RUN))
    assert out.allowed is True


@pytest.mark.asyncio
async def test_check_live_requires_llm_scope():
    out = await provider.check(None, _spec(mode=RunMode.LIVE, scopes=[SideEffect.AGENT_CALL]))
    assert out.allowed is False and "llm" in out.reason

    out = await provider.check(None, _spec(
        mode=RunMode.LIVE, scopes=[SideEffect.AGENT_CALL, SideEffect.LLM]
    ))
    assert out.allowed is True


def test_check_capability_still_works():
    from agent.runtime.tool_registry import get_manifest

    m = get_manifest("start_workflow", "tool")
    assert provider.check_capability(m, ["start_workflow"]).allowed is True
    assert provider.check_capability(m, []).allowed is False
