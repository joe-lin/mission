"""B08 · 执行推进出入参。"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class ExecutionAuth(BaseModel):
    """D4 执行授权票据；scope=execution 一次性、有 TTL（见 guard.EXECUTION_GRANT_TTL_S）。"""
    actor_ref: str
    approval_ref: str
    mode: str = "live"


class AdvanceRequest(BaseModel):
    execution_auth: Optional[ExecutionAuth] = None


class ExecutionAuthorizeRequest(BaseModel):
    tasks: list[str] = []
    actor_ref: str = ""
    request_id: str = ""


class ExecutionRevokeRequest(BaseModel):
    approval_ref: str
    actor_ref: str = ""
    request_id: str = ""
    reason: str = ""


class AdvanceResult(BaseModel):
    mission: dict
    advanced: bool
    reason: Optional[str] = None
    step_no: Optional[int] = None
    events: list[dict] = []
    audit: Optional[dict] = None
    real: list[dict] = []  # D4 真实执行增量：code/status/progress/draft（A1 不持久化）
    # 服务端权威 runtime 快照（前端拿返回直接刷新，无需再 reconcile）：
    # [{code, plan_item_id, status, progress, note, out_count, version}, ...]
    task_runtimes: list[dict] = []


class PlanItemInput(BaseModel):
    """前端确认时回传的计划项（Stage 03 编辑后的最终形态）。

    字段与 plan_item 列一一对应；枚举值须落在表 CHECK 约束内（type/level/
    agent/fail_strategy），非法值由服务端规范化，不直接拒绝整单确认。"""

    code: str = ""
    title: str = ""
    type: str = "research"
    deps: list[str] = []
    dod: str = ""
    level: str = "read"
    agent: str = "research"
    fail_strategy: str = "重试"
    is_parallel: int = 1


class PlanConfirmRequest(BaseModel):
    """Gate 1 计划确认派发：前端把启用项 code 交给后端落 task_runtime 初始行。

    只传 code（业务标识），不传 status/progress——初始态由服务端定为 queued，
    避免客户端伪造执行进度。

    items：可选。传入时服务端按该列表 upsert plan_item（新增/更新字段/删除
    不再出现的种子项），实现「计划按议题动态生成」——确认时落库的就是用户
    在 Stage 03 看到的最终计划。不传则保持旧行为（只按 codes 建 runtime）。"""

    codes: list[str] = []
    items: list[PlanItemInput] = []
    actor_ref: str = ""
    request_id: str = ""


class PlanGenerateRequest(BaseModel):
    """按议题 + 议事共识生成计划项草稿（不落库）。

    mode=dry_run 走不出网的规则草拟；mode=live 需一次性票据（approval_ref），
    经 runner → guard 唯一闸门调用 LLM。"""

    mode: str = "dry_run"
    approval_ref: str = ""
    actor_ref: str = ""
    request_id: str = ""


class PlanGenerateResult(BaseModel):
    mission_id: int
    mode: str = "dry_run"
    source: str = "rule"   # llm | rule
    tasks: list[dict] = []


class PlanConfirmResult(BaseModel):
    mission_id: int
    confirmed: list[str] = []   # 成功落库/已存在（幂等）的 code
    skipped: list[str] = []     # 不存在或 is_on=0 的 code（BR-02 不参与）
    task_runtimes: list[dict] = []
    audit: Optional[dict] = None
    plan_items: list[dict] = []  # 落库后的计划项快照（items 模式返回）
