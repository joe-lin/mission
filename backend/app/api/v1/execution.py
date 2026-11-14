"""B08 · 执行推进端点。

端点：
- POST /missions/{id}/advance  推进 1 步（服务端复刻 FR-13 / 三级失败 / STEP7 条件化）

控制器只解析请求、调服务、格式化响应，不承载业务规则。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.responses import success
from app.services import execution_service

router = APIRouter(prefix="/missions", tags=["execution"])


@router.post("/{mission_id}/advance")
async def advance_mission(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    out = await execution_service.advance(session, mission_id)
    return success(out.model_dump())
