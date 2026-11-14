"""议题模板数据访问（B06）。只读，无任何写入入口。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.topic_template import TopicTemplate


async def list_enabled(session: AsyncSession) -> list[TopicTemplate]:
    stmt = (
        select(TopicTemplate)
        .where(TopicTemplate.is_enabled == 1)
        .order_by(TopicTemplate.id)
    )
    res = await session.execute(stmt)
    return list(res.scalars().all())


async def get_by_code(session: AsyncSession, code: str) -> TopicTemplate | None:
    stmt = select(TopicTemplate).where(TopicTemplate.code == code)
    res = await session.execute(stmt)
    return res.scalars().first()
