"""FastAPI 依赖注入：每请求一个 AsyncSession + 可选 Logto 用户（B02）。"""
from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_session import session_from_request
from app.core.errors import AppError
from models import AsyncSessionFactory
from settings import AUTH_ENABLED


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        yield session


async def get_current_user(request: Request) -> dict | None:
    """AUTH_ENABLED=false 时返回 None（完全兼容存量）；开启后校验 BFF 会话。"""
    if not AUTH_ENABLED:
        return None
    session = session_from_request(request)
    user = (session or {}).get("user")
    if not user:
        raise AppError(code=40100, message="未登录或会话已过期", http_status=401)
    request.state.user = user
    return user
