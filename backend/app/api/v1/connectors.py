"""连接器 API：内置连接器目录 + 自定义 MCP server 配置。

内置连接器只做只读展示（凭据仍由 .env 管理，禁止经 API 落库）；
自定义 MCP 支持增删改（append-only app_config，配置脱敏回显）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.responses import success
from app.services import connector_service
from dependencies import get_session

router = APIRouter(prefix="/connectors", tags=["connectors"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


class McpServerIn(BaseModel):
    transport: str = "stdio"            # stdio | http
    enabled: bool = True
    description: str = ""
    config: dict = Field(default_factory=dict)  # {command,args,env,cwd,url,headers,...}
    model_config = {"extra": "forbid"}


@router.get("")
async def list_connectors(session: AsyncSession = Depends(get_session)):
    out = await connector_service.list_connectors(session)
    return success(out)


@router.put("/mcp/{name}")
async def save_mcp_server(
    name: str, body: McpServerIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    out = await connector_service.save_custom_mcp(
        session, name, body.model_dump(), actor_ref=actor_ref, request_id=request_id,
    )
    await connector_service.refresh_mcp_manager(session)
    return success(out)


@router.delete("/mcp/{name}")
async def delete_mcp_server(
    name: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    ok = await connector_service.delete_custom_mcp(
        session, name, actor_ref=actor_ref, request_id=request_id,
    )
    await connector_service.refresh_mcp_manager(session)
    return success({"deleted": ok})


@router.post("/mcp/{name}/test")
async def test_mcp_server(
    name: str, session: AsyncSession = Depends(get_session),
):
    """真实连接探测：连一次 MCP server 并列出工具（不写库，失败给出可读原因）。"""
    out = await connector_service.test_mcp(session, name)
    return success(out)
