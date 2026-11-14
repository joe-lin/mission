"""议题模板业务逻辑（B06）。纯读，无副作用。"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import template_repo
from app.schemas.template import TopicTemplateOut


def _to_dict(row) -> dict:
    return {
        "id": row.id,
        "version": row.version,
        "code": row.code,
        "title": row.title,
        "topic": row.topic,
        "budget": row.budget,
        "deadline": row.deadline,
        "forbid": row.forbid,
        "roles": row.roles_json,  # 由 schema 解析为 JSON
        "is_enabled": row.is_enabled,
        "updated_at": row.updated_at,
    }


async def list_templates(session: AsyncSession) -> list[TopicTemplateOut]:
    rows = await template_repo.list_enabled(session)
    return [TopicTemplateOut.model_validate(_to_dict(r)) for r in rows]


async def get_template(session: AsyncSession, code: str) -> TopicTemplateOut | None:
    row = await template_repo.get_by_code(session, code)
    if row is None or row.is_enabled != 1:
        return None
    return TopicTemplateOut.model_validate(_to_dict(row))
