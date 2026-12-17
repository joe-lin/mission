"""用户自定义 Skill：存 app_config 快照（catalog_snapshot/custom_skill），按 actor_ref 隔离。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import chat_repo


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def list_custom(session: AsyncSession) -> list[dict]:
    """读取当前用户作用域下的自定义 Skill（由 chat_repo 按 actor_ref 过滤）。"""
    row = await chat_repo.latest_catalog_snapshot(session, "custom_skill")
    if row is None:
        return []
    items = (chat_repo.payload(row).get("items") or [])
    return [dict(i) for i in items if isinstance(i, dict)]


async def save_custom(
    session: AsyncSession, payload: dict, *, actor_ref: str, request_id: str = "",
) -> dict:
    name = str(payload.get("name") or "").strip()
    items = [i for i in await list_custom(session) if str(i.get("name") or "") != name]
    item = {
        "name": name,
        "description": str(payload.get("description") or "").strip(),
        "body": str(payload.get("body") or "").strip(),
        "enabled": bool(payload.get("enabled", True)),
        "updated_at": _now(),
    }
    items.append(item)
    await chat_repo.insert_catalog_snapshot(
        session, "custom_skill", items, actor_ref=actor_ref, request_id=request_id,
    )
    return item


async def delete_custom(
    session: AsyncSession, name: str, *, actor_ref: str, request_id: str = "",
) -> bool:
    target = str(name or "").strip()
    items = await list_custom(session)
    kept = [i for i in items if str(i.get("name") or "") != target]
    if len(kept) == len(items):
        return False
    await chat_repo.insert_catalog_snapshot(
        session, "custom_skill", kept, actor_ref=actor_ref, request_id=request_id,
    )
    return True
