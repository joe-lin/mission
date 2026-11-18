"""Mission Control · 5 步 Agent 编排 HTTP 薄层。

端点：
- POST /missions/{id}/flow    跑完 5 步（默认 dry_run；live 需有效议事票据 + 总闸）
- GET  /missions/{id}/flow   从 append-only 审计读回最近一轮产物（刷新复原）

授权：复用 D4 议事专用票据（先调 `POST /missions/{id}/deliberation/authorize`），
`approval_ref` 由前端透传；业务层 `mission_flow.run()` 每一步都构造 RunSpec 经
`runner.run()` → `guard.check()` 唯一闸门，不另起旁路、不新增 scope。
产物只写 `audit_log.after_json`（不新增表、不污染演示事实源）。

控制器只做校验与转发，业务规则全在 `agent/runtime/mission_flow.py`。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from agent.runtime import mission_flow
from agent.runtime.contracts import AgentRunError
from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.repositories import mission_repo
from dependencies import get_session

router = APIRouter(prefix="/missions", tags=["mission_flow"])


class FlowRunIn(BaseModel):
    # 票据由 /deliberation/authorize 签发；不新增授权端点、不新增票据类型。
    approval_ref: str = ""
    # Step 4 真派发的执行专用票据，由 /execution-authorize 签发（live 必填）。
    execution_approval_ref: str = ""
    mode: str = "dry_run"          # dry_run | live
    topic: str = ""               # 可选覆盖议题文本（默认取 mission.topic）
    resume: bool = False          # 断点续跑（需配合 flow_id）
    flow_id: str = ""             # 续跑目标轮次（空则取最近一轮未完成）
    restart_from: int = 0         # 单阶段重跑：作废第 N 步及后续，从第 N 步重跑（配合 resume）
    retry_tasks: list[str] = []   # 任务级失败重跑：只重派发这些子任务（配合 resume，截断到 Step 4）
    rollback_reason: str = ""     # 退回原因：只写审计，不进 LLM prompt（配合 restart_from）

    def normalized_mode(self) -> str:
        if self.mode not in ("dry_run", "live"):
            raise ValidationError("mode 只能是 dry_run 或 live")
        return self.mode


class FlowStepOut(BaseModel):
    step_no: int
    name: str
    artifact: dict = Field(default_factory=dict)
    run_ids: list[str] = Field(default_factory=list)
    at: str = ""


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


async def _ensure_mission(session: AsyncSession, mission_id: int) -> None:
    if await mission_repo.get(session, mission_id) is None:
        raise NotFoundError(f"mission {mission_id} 不存在")


@router.post("/{mission_id}/flow")
async def run_flow(
    mission_id: int,
    body: FlowRunIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _ensure_mission(session, mission_id)
    try:
        out = await mission_flow.run(
            session,
            mission_id,
            approval_ref=body.approval_ref,
            execution_approval_ref=body.execution_approval_ref,
            mode=body.normalized_mode(),
            actor_ref=server_actor_ref(request),
            request_id=_request_id(request),
            user_input=body.topic,
            resume=body.resume,
            flow_id=body.flow_id,
            restart_from=body.restart_from,
            retry_tasks=body.retry_tasks,
            rollback_reason=body.rollback_reason,
        )
    except (AgentRunError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc
    return success(out)


@router.get("/{mission_id}/flow")
async def get_flow(
    mission_id: int, session: AsyncSession = Depends(get_session)
):
    await _ensure_mission(session, mission_id)
    try:
        return success(await mission_flow.read(session, mission_id))
    except AgentRunError as exc:
        raise NotFoundError(str(exc)) from exc
