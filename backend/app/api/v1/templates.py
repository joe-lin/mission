"""B06 · D1 只读议题模板接口。仅 GET，无任何写入端点、无副作用。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import get_session
from app.core.errors import NotFoundError
from app.core.responses import success
from app.services import template_service

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("")
async def list_templates(session: AsyncSession = Depends(get_session)):
    data = await template_service.list_templates(session)
    return success([d.model_dump() for d in data])


@router.get("/{code}")
async def get_template(code: str, session: AsyncSession = Depends(get_session)):
    row = await template_service.get_template(session, code)
    if row is None:
        raise NotFoundError(f"模板 {code} 不存在或未启用")
    return success(row.model_dump())
