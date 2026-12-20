"""跨议题全局记忆接口（GET/PUT，零新增表；写入为 append-only 审计配置行）。

供前端展示/编辑"长期偏好 / 术语 / 历史决策摘要"，主链路 chat/议事自动读取注入 prompt。
阶段一试点：PUT 可传 entries（分层条目）；不传时走老格式 text，逐字兼容。
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.responses import success
from app.schemas.memory import DreamingConfigIn, DreamingRunIn, GlobalMemoryIn
from app.contracts import get_memory_provider
from dependencies import get_session

router = APIRouter(prefix="/memory", tags=["memory"])


def _ctx(request: Request) -> tuple[str, str]:
    return server_actor_ref(request), request.headers.get("x-request-id", "")


def _dump(out):
    """entries/index 为空时不输出该字段，老客户端看到的响应逐字不变。"""
    exclude = set()
    if not out.entries:
        exclude.add("entries")
    if not out.index:
        exclude.add("index")
    return out.model_dump(exclude=exclude or None)


@router.get("/config")
async def get_dreaming_config(session: AsyncSession = Depends(get_session)):
    """读取当前 Dreaming 抽取指令（无配置行时返回内置默认值）。"""
    from app.repositories import chat_repo
    from app.services.memory_service import DEFAULT_DREAMING_INSTRUCTION

    return success({
        "instruction": await chat_repo.get_dreaming_instruction(
            session, DEFAULT_DREAMING_INSTRUCTION
        )
    })


@router.put("/config")
async def put_dreaming_config(
    body: DreamingConfigIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """覆盖 Dreaming 抽取指令（append-only 配置行，零新增表）。"""
    from app.repositories import chat_repo

    actor_ref, request_id = _ctx(request)
    await chat_repo.save_dreaming_instruction(
        session, body.instruction, actor_ref=actor_ref, request_id=request_id
    )
    return success({"instruction": body.instruction})


@router.get("")
async def get_memory(request: Request, session: AsyncSession = Depends(get_session)):
    actor_ref, _request_id = _ctx(request)
    out = await get_memory_provider().get_memory(session, actor_ref=actor_ref)
    return success(_dump(out))


@router.put("")
async def put_memory(
    body: GlobalMemoryIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    out = await get_memory_provider().save_memory(
        session, body.text, entries=body.entries,
        actor_ref=actor_ref, request_id=request_id,
    )
    return success(_dump(out))


@router.post("/dream")
async def dream_memory(
    request: Request,
    body: DreamingRunIn | None = Body(default=None),
    session: AsyncSession = Depends(get_session),
):
    """手动触发记忆整理；Worker 的 memory_dreaming topic 调用同一 handler。

    mode=live 时从 L1 会话记录增量抽取（LLM），dry_run 只做确定性整理。
    """
    from app.services import event_worker
    actor_ref, request_id = _ctx(request)
    data = body.model_dump() if body else {}
    result = await event_worker.memory_dreaming_handler(
        session, data, actor_ref=actor_ref, request_id=request_id,
    )
    return success(result)
