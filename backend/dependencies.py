"""FastAPI 依赖注入：每请求一个 AsyncSession，禁止跨请求复用（B02）。"""
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from models import AsyncSessionFactory


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        yield session
