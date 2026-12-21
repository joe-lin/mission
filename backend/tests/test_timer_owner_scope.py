"""定时器触发事件归属创建者（方案 B）：事件箱按 actor_ref 隔离时可见。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import scope
from app.repositories import event_repo
from app.services import timer_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_id IN ('timer-owner-a','timer-owner-b','timer-legacy')"
        ))
        await s.execute(text(
            "DELETE FROM event WHERE event_id LIKE 'timer:fire:timer-owner-a%' "
            "OR event_id LIKE 'timer:fire:timer-owner-b%' "
            "OR event_id LIKE 'timer:fire:timer-legacy%'"
        ))
        await s.commit()
        yield s


def test_due_at_format_normalization_is_idempotent():
    """标准格式与历史 ISO 串都归一到统一的 UTC 时间戳。"""
    assert timer_service._fmt("2026-12-19 14:32:00") == "2026-12-19 14:32:00"
    assert timer_service._fmt("2026-12-19T14:32:00.000Z") == "2026-12-19 14:32:00"
    assert timer_service._fmt("2026-12-19T22:32:00+08:00") == "2026-12-19 14:32:00"


@pytest.mark.asyncio
async def test_due_timer_event_is_owned_by_creator(db_session):
    """创建者 A 的 timer 触发后，事件归属 A；B 的事件箱看不到。"""
    await timer_service.set_timer(
        db_session, timer_id="timer-owner-a", kind="follow_up",
        due_at="2000-01-01T00:00:00Z", prompt="提醒 A", actor_ref="user:A",
    )
    await db_session.commit()

    out = await timer_service.dispatch_due_timers(db_session)
    assert out["due"] >= 1 and out["queued"] >= 1

    ev = await event_repo.get_event(
        db_session, "timer:fire:timer-owner-a:2000-01-01T00:00:00Z", actor_ref=""
    )
    assert ev is not None
    assert ev.actor_ref == "user:A"

    tok_a = scope.set_actor_ref("user:A")
    try:
        ids_a = {e.event_id for e in await event_repo.list_events(db_session, actor_ref=None)}
    finally:
        scope.reset_actor_ref(tok_a)
    tok_b = scope.set_actor_ref("user:B")
    try:
        ids_b = {e.event_id for e in await event_repo.list_events(db_session, actor_ref=None)}
    finally:
        scope.reset_actor_ref(tok_b)

    assert ev.event_id in ids_a
    assert ev.event_id not in ids_b


@pytest.mark.asyncio
async def test_due_timer_event_carries_prompt_to_agent(db_session):
    """timer 触发事件的 payload 带用户填写的任务，_build_prompt 优先用它。"""
    import json

    from app.services import event_worker

    await timer_service.set_timer(
        db_session, timer_id="timer-owner-prompt", kind="follow_up",
        due_at="2000-01-02T00:00:00Z", prompt="拉取数据并生成日报", actor_ref="user:A",
    )
    await db_session.commit()
    await timer_service.dispatch_due_timers(db_session)

    ev = await event_repo.get_event(
        db_session, "timer:fire:timer-owner-prompt:2000-01-02T00:00:00Z", actor_ref=""
    )
    assert ev is not None
    assert json.loads(ev.payload_json or "{}").get("timer_prompt") == "拉取数据并生成日报"

    prompt, _ = event_worker._build_prompt(
        ev, {}, {"instruction_task": "分析事件并给出处理建议"}
    )
    assert "拉取数据并生成日报" in prompt
    assert "分析事件并给出处理建议" not in prompt


@pytest.mark.asyncio
async def test_advance_due_at_keeps_creator(db_session):
    """周期推进只更新 next_due_at，不把归属改成 server。"""
    await timer_service.set_timer(
        db_session, timer_id="timer-owner-advance", kind="schedule",
        due_at="2000-01-03T00:00:00Z", prompt="周期任务",
        interval_s=86400, actor_ref="user:A",
    )
    await db_session.commit()
    await timer_service.advance_due_at(
        db_session, timer_id="timer-owner-advance", next_due_at="2000-01-04 00:00:00"
    )
    latest = await timer_service.latest_timer_set(db_session, "timer-owner-advance")
    assert latest["created_by"] == "user:A"
    assert latest["next_due_at"] == "2000-01-04 00:00:00"


@pytest.mark.asyncio
async def test_legacy_timer_without_owner_stays_globally_visible(db_session):
    """老 timer（无创建者）触发后归属空串，任何用户都能看到，保持兼容。"""
    await timer_service.set_timer(
        db_session, timer_id="timer-legacy", kind="follow_up",
        due_at="2000-01-01T00:00:00Z", prompt="系统提醒", actor_ref="",
    )
    await db_session.commit()

    await timer_service.dispatch_due_timers(db_session)
    ev = await event_repo.get_event(
        db_session, "timer:fire:timer-legacy:2000-01-01T00:00:00Z", actor_ref=""
    )
    assert ev is not None
    assert ev.actor_ref in ("", None)
