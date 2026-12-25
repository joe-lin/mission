"""工具调用人工审批 API（零新增表，决策落 audit_log）。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.actor_ref import server_actor_ref
from app.core.errors import NotFoundError, ValidationError
from app.core.responses import success
from app.services import approval_service
from dependencies import get_session

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ToolApprovalDecisionIn(BaseModel):
    decision: str = "approve"
    reason: str = Field(default="", max_length=1000)
    scope: str = "once"

    @field_validator("decision")
    @classmethod
    def _decision(cls, v: str) -> str:
        if v not in ("approve", "reject"):
            raise ValueError("decision 必须是 approve 或 reject")
        return v

    @field_validator("scope")
    @classmethod
    def _scope(cls, v: str) -> str:
        if v not in ("once", "session", "always"):
            raise ValueError("scope 必须是 once / session / always")
        return v


def _ctx(request: Request) -> tuple[str, str]:
    # 身份只由服务端会话派生，绝不采信客户端自报的 X-Actor-Ref。
    actor = server_actor_ref(request)
    req_id = str(request.headers.get("X-Request-ID") or "").strip() or uuid.uuid4().hex[:16]
    return actor, req_id


@router.post("/{approval_id}/decision")
async def decide_tool_approval(
    approval_id: str, body: ToolApprovalDecisionIn, request: Request,
    session: AsyncSession = Depends(get_session),
):
    actor_ref, request_id = _ctx(request)
    from app.core.principal_invalidation import enforce_principal_freshness
    try:
        await enforce_principal_freshness(request)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"code": 40300, "message": str(exc)})
    try:
        result = await approval_service.resolve(
            session, approval_id=approval_id, decision=body.decision,
            reason=body.reason, scope=body.scope,
            actor_ref=actor_ref, request_id=request_id,
        )
    except LookupError as exc:
        raise NotFoundError(str(exc)) from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return success(result)
