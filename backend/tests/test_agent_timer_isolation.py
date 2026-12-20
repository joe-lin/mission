"""Agent 创建的自动化任务按用户隔离：各用户只看/管自己的 timer。"""
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services import timer_service


@pytest.fixture
async def db_session(migrated_engine):
    Session = async_sessionmaker(migrated_engine, expire_on_commit=False)
    async with Session() as s:
        await s.execute(text(
            "DELETE FROM audit_log WHERE target_type='timer' "
            "AND target_id LIKE 'agent-iso-%'"
        ))
        await s.commit()
        yield s


@pytest.mark.asyncio
async def test_list_timers_filters_by_actor(db_session):
    await timer_service.set_timer(
        db_session, timer_id="agent-iso-a", kind="follow_up",
        due_at="2099-01-01 09:00:00", prompt="A 的任务", actor_ref="user:A",
    )
    await timer_service.set_timer(
        db_session, timer_id="agent-iso-b", kind="follow_up",
        due_at="2099-01-01 09:00:00", prompt="B 的任务", actor_ref="user:B",
    )
    await db_session.commit()

    a = await timer_service.list_timers(db_session, actor_ref="user:A")
    b = await timer_service.list_timers(db_session, actor_ref="user:B")
    all_timers = await timer_service.list_timers(db_session)  # worker 视角

    assert {t["timer_id"] for t in a} == {"agent-iso-a"}
    assert {t["timer_id"] for t in b} == {"agent-iso-b"}
    assert {"agent-iso-a", "agent-iso-b"} <= {t["timer_id"] for t in all_timers}
    assert a[0]["created_by"] == "user:A"


@pytest.mark.asyncio
async def test_cancel_timer_requires_owner(db_session):
    await timer_service.set_timer(
        db_session, timer_id="agent-iso-own", kind="follow_up",
        due_at="2099-01-01 09:00:00", prompt="A 的任务", actor_ref="user:A",
    )
    await db_session.commit()

    with pytest.raises(ValueError, match="只能取消自己创建"):
        await timer_service.cancel_timer(
            db_session, timer_id="agent-iso-own", actor_ref="user:B",
        )
    # 创建者本人可取消。
    out = await timer_service.cancel_timer(
        db_session, timer_id="agent-iso-own", actor_ref="user:A",
    )
    assert out["status"] == "cancelled"
