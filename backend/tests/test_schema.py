"""event-centric 表结构与字典种子测试。"""
import pytest


@pytest.mark.asyncio
async def test_tables_and_dictionary_seeded(migrated_engine):
    from sqlalchemy import inspect, text

    def _table_names(sync_conn):
        return set(inspect(sync_conn).get_table_names())

    async with migrated_engine.connect() as conn:
        # 方言无关：SQLite 用 sqlite_master，PostgreSQL 用 information_schema。
        tables = await conn.run_sync(_table_names)
        expected = {"event", "event_action_log", "event_approval",
                    "event_route_rule", "registry_item", "audit_log"}
        assert expected <= tables

        actions = [r[0] for r in (await conn.execute(text(
            "SELECT code FROM registry_item WHERE kind='event_action' ORDER BY sort_order"
        ))).fetchall()]
        assert "ingest" in actions and "dispatch" in actions and "approval_decision" in actions

        # 议题表已全部移除
        legacy = {"mission", "discussion_item", "plan_item", "task_runtime", "gate_approval"}
        assert not (legacy & tables)


@pytest.mark.asyncio
async def test_event_id_is_globally_unique(migrated_engine):
    from models import AsyncSessionFactory
    from app.repositories import event_repo

    async with AsyncSessionFactory() as s:
        first = await event_repo.append_event(
            s, event_id="unique-check", source="webhook", type="x",
        )
        await s.commit()
        first_id = first.id
    async with AsyncSessionFactory() as s:
        duplicate = await event_repo.append_event(
            s, event_id="unique-check", source="webhook", type="y",
        )
        assert duplicate.id == first_id  # 幂等：返回同一行，不新建
