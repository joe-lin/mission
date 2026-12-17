"""事件分流规则仓库（落库，替代环境变量 EVENT_ROUTES）。"""
from __future__ import annotations

import json

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope as actor_scope
from models.event_route_rule import EventRouteRule


def _scope(actor_ref: str | None = None) -> str:
    return actor_scope.resolve_actor_ref(actor_ref)


def _scoped(stmt, actor_ref: str):
    if not actor_ref:
        return stmt
    return stmt.where(or_(
        EventRouteRule.actor_ref == actor_ref,
        EventRouteRule.actor_ref == "",
        EventRouteRule.actor_ref.is_(None),
    ))


async def match(
    session: AsyncSession, *, source: str, event_type: str,
    actor_ref: str | None = None,
) -> EventRouteRule | None:
    """按 (enabled, source, priority) 取第一条命中规则；types_json 为 [] 表示匹配全部类型。"""
    stmt = _scoped(
        select(EventRouteRule)
        .where(EventRouteRule.enabled == 1, EventRouteRule.source == source),
        _scope(actor_ref),
    )
    rows = (await session.execute(
        stmt.order_by(EventRouteRule.priority, EventRouteRule.id)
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
    actor_ref: str | None = None,
) -> list[EventRouteRule]:
    stmt = _scoped(select(EventRouteRule), _scope(actor_ref))
    if enabled_only:
        stmt = stmt.where(EventRouteRule.enabled == 1)
    stmt = stmt.order_by(EventRouteRule.priority, EventRouteRule.id)
    return list((await session.execute(stmt)).scalars().all())


async def upsert_rule(
    session: AsyncSession, *, source: str, types: list[str], priority: int,
    target_agent_id: str, target_mode: str = "live", target_group_id: str = "",
    enabled: int = 1, rule_id: int | None = None,
    actor_ref: str | None = None,
) -> EventRouteRule:
    actor = _scope(actor_ref)
    row = None
    if rule_id:
        row = (await session.execute(
            _scoped(select(EventRouteRule).where(EventRouteRule.id == rule_id), actor)
        )).scalars().first()
    if row is None:
        row = EventRouteRule(source=source, actor_ref=actor or None)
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
