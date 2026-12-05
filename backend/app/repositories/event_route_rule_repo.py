"""事件分流规则仓库（落库，替代环境变量 EVENT_ROUTES）。"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.event_route_rule import EventRouteRule


async def match(
    session: AsyncSession, *, source: str, event_type: str,
) -> EventRouteRule | None:
    """按 (enabled, source, priority) 取第一条命中规则；types_json 为 [] 表示匹配全部类型。"""
    rows = (await session.execute(
        select(EventRouteRule)
        .where(EventRouteRule.enabled == 1, EventRouteRule.source == source)
        .order_by(EventRouteRule.priority, EventRouteRule.id)
    )).scalars().all()
    for row in rows:
        try:
            types = json.loads(row.types_json or "[]")
        except (ValueError, TypeError):
            types = []
        if not isinstance(types, list):
            continue
        if types and event_type not in [str(t) for t in types]:
            continue
        return row
    return None


async def list_rules(
    session: AsyncSession, *, enabled_only: bool = False,
) -> list[EventRouteRule]:
    stmt = select(EventRouteRule)
    if enabled_only:
        stmt = stmt.where(EventRouteRule.enabled == 1)
    stmt = stmt.order_by(EventRouteRule.priority, EventRouteRule.id)
    return list((await session.execute(stmt)).scalars().all())


async def upsert_rule(
    session: AsyncSession, *, source: str, types: list[str], priority: int,
    target_agent_id: str, target_mode: str = "live", target_group_id: str = "",
    enabled: int = 1, rule_id: int | None = None,
) -> EventRouteRule:
    row = None
    if rule_id:
        row = (await session.execute(
            select(EventRouteRule).where(EventRouteRule.id == rule_id)
        )).scalars().first()
    if row is None:
        row = EventRouteRule(source=source)
        session.add(row)
    row.source = source
    row.types_json = json.dumps(types, ensure_ascii=False)
    row.priority = int(priority)
    row.target_agent_id = target_agent_id
    row.target_mode = target_mode if target_mode in ("live", "dry_run") else "live"
    row.target_group_id = target_group_id
    row.enabled = 1 if enabled else 0
    await session.flush()
    return row
