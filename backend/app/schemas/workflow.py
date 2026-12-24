"""通用工作流契约（零新增表：audit_log 投影）。

节点类型复用 flow_spec 的 agent/script/human_gate，坐标与边信息供画布渲染；
执行语义（depends_on / on_failure / retry / 打回）在 engine 层实现。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_KINDS = ("agent", "agent_flow", "script", "human_gate", "echo")
ACTIVE_STATUSES = ("running", "waiting")
TERMINAL_STATUSES = ("succeeded", "failed", "cancelled", "rejected")

# 阶段 1：显式运行态迁移表。terminal 只允许失败后人工重跑回到 running；
# succeeded/cancelled/rejected 不可被引擎再次翻转，防止重复 run 污染终态。
RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    "running": frozenset({"running", "waiting", "succeeded", "failed", "cancelled", "rejected"}),
    "waiting": frozenset({"running", "waiting", "succeeded", "failed", "cancelled", "rejected"}),
    "failed": frozenset({"running", "failed"}),
    "succeeded": frozenset(),
    "cancelled": frozenset(),
    "rejected": frozenset(),
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class WorkflowNode(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    name: str = Field(default="", max_length=200)
    kind: str = "agent"
    ref: str = ""
    position: dict[str, float] = Field(default_factory=lambda: {"x": 0, "y": 0})
    depends_on: list[str] = Field(default_factory=list)
    retry: int = Field(default=0, ge=0, le=5)
    carry_over: bool = False
    # 受控 script 节点执行参数；旧节点不填，沿用 meta.template 的模板替换行为。
    script_language: str = "python"
    script: str = Field(default="", max_length=200000)
    script_path: str = Field(default="", max_length=500)
    timeout_s: int = Field(default=30, ge=1, le=300)
    cwd: str = Field(default="", max_length=500)
    env_allowlist: list[str] = Field(default_factory=list, max_length=32)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in ALLOWED_KINDS:
            raise ValueError(f"不支持的节点类型: {v}")
        return v

    @field_validator("script_language")
    @classmethod
    def _script_language(cls, v: str) -> str:
        if v not in ("python", "shell"):
            raise ValueError(f"不支持的脚本语言: {v}")
        return v

    @model_validator(mode="after")
    def _script_path(self):
        value = self.script_path.strip()
        if value and (Path(value).is_absolute() or ".." in Path(value).parts):
            raise ValueError("script_path 必须是相对 backend 根目录且不含 .. 的路径")
        return self


class WorkflowEdge(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    source: str
    target: str
    when: str = "success"
    label: str = ""


class WorkflowDefinition(BaseModel):
    version: int = 1
    name: str = Field(default="", max_length=200)
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate(self):
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("节点 id 重复")
        edge_ids = [e.id for e in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("边 id 重复")
        id_set = set(ids)
        for n in self.nodes:
            for dep in n.depends_on:
                if dep not in id_set:
                    raise ValueError(f"depends_on 指向未知节点: {dep}")
        for e in self.edges:
            if e.source not in id_set or e.target not in id_set:
                raise ValueError(f"边的端点不在节点集合内: {e.id}")
        return self


class WorkflowSaveIn(BaseModel):
    name: str = Field(default="", max_length=200)
    definition: WorkflowDefinition


class WorkflowRenameIn(BaseModel):
    """只改工作流名称，不改节点定义（仍以新版本快照落库）。"""
    name: str = Field(min_length=1, max_length=200)


class WorkflowCloneIn(BaseModel):
    """从现有工作流（可指定版本）复制为新工作流。"""
    name: str = Field(default="", max_length=200)
    version: int | None = None


class WorkflowOut(BaseModel):
    workflow_id: str
    name: str
    version: int = 1
    definition: WorkflowDefinition
    updated_at: str = ""
    is_builtin: bool = False


class WorkflowRunIn(BaseModel):
    workflow_id: str
    event_id: str = ""
    # 状态延续：本次 run 归属的会话；用户回复时按 session_id 恢复同一会话下的 run。
    session_id: str = ""
    workflow_version: int | None = None
    mode: str = "dry_run"
    input: dict[str, Any] = Field(default_factory=dict)
    actor_ref: str = ""
    # 真实 agent 节点（meta.use_llm=true）在 live 下需要的 guard 票据。
    approval_ref: str = ""
    execution_approval_ref: str = ""
    idempotency_key: str = Field(default="", max_length=120)
    # Run 化：True 时 HTTP 只登记 run + outbox，立即返回 running；由 Worker 异步推进。
    # 默认 False 保持既有同步语义（前后端与既有测试零改动）。
    background: bool = False

    @field_validator("mode")
    @classmethod
    def _mode(cls, v: str) -> str:
        if v not in ("dry_run", "live"):
            raise ValueError("mode 必须是 dry_run 或 live")
        return v


class WorkflowNodeState(BaseModel):
    node_id: str
    status: str = "pending"
    inputs: dict[str, Any] = Field(default_factory=dict)  # 节点入参快照（脱敏/截断）
    output: str = ""
    error: str = ""
    attempts: int = 0
    artifact_id: str = ""  # 阶段 3：非空输出对应可引用制品


class WorkflowRunState(BaseModel):
    run_id: str
    workflow_id: str
    event_id: str = ""
    # 状态延续：run 所属的持久会话；同一 session 可跨多次 run（审批挂起→回复续跑）。
    # 旧 run 无此字段（空串），路由层按"空串=不过滤"兼容，逐字不破坏回放。
    session_id: str = ""
    workflow_version: int | None = None  # 实例绑定的定义版本，旧 run 为 None
    status: str = "running"
    mode: str = "dry_run"
    approval_ref: str = ""
    execution_approval_ref: str = ""
    trace_id: str = ""  # 阶段 3：request_id/trace 贯通到 run 快照
    prompt_refs: list[str] = Field(default_factory=list)  # 本轮加载的 prompt_ref@version
    # 启动参数快照：worker 分次推进 / 审批续跑时复用，避免 symbol 等初始输入丢失。
    inputs: dict[str, Any] = Field(default_factory=dict)
    # 启动时的定义快照：运行实例页据此展示"当时的脚本配置"，不受后续 DB 快照漂移影响。
    definition_snapshot: dict[str, Any] = Field(default_factory=dict)
    node_states: list[WorkflowNodeState] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)
    approved: list[str] = Field(default_factory=list)
    rejected: list[str] = Field(default_factory=list)
    # 人工审核反馈：key 为 human_gate / 目标节点 id；reject 时保存原因，
    # 带原因重跑时由 agent 节点读取并写入 prompt。
    approval_feedback: dict[str, str] = Field(default_factory=dict)
    approval_retries: dict[str, int] = Field(default_factory=dict)
    history: list[dict[str, Any]] = Field(default_factory=list)

    def transition(
        self, status: str, *, reason: str = "",
        actor_ref: str = "", request_id: str = "",
    ) -> bool:
        """唯一运行状态迁移入口；同态为 no-op，非法迁移抛 ValueError。"""
        current = self.status
        if current == status:
            return False
        node_rerun_from_terminal = (
            current in TERMINAL_STATUSES and status == "running"
            and reason.startswith("node_rerun")
        )
        if status not in RUN_TRANSITIONS.get(current, frozenset()) and not node_rerun_from_terminal:
            raise ValueError(f"非法运行态迁移: {current} -> {status}")
        self.status = status
        self.history.append({
            "at": _now(), "from": current, "to": status,
            "reason": reason, "actor_ref": actor_ref, "request_id": request_id,
        })
        return True


class WorkflowContinueIn(BaseModel):
    """继续/重跑时可刷新 guard 票据（失败常见原因是票据过期或已被占用）。"""
    approval_ref: str = ""
    execution_approval_ref: str = ""


class WorkflowNodeRerunIn(BaseModel):
    """节点级重跑：可同时刷新 guard 票据（live 重跑常需要新票）。"""
    approval_ref: str = ""
    execution_approval_ref: str = ""
    # only_node=True 时只重置当前节点，下游节点保留原状态与产出。
    only_node: bool = False
    # background=True：同步重置节点状态并提交，实际 LLM 推进交给 Worker，
    # 避免 live 下整轮真实调用把 HTTP 卡住（前端表现为「点了没反应」）。
    background: bool = False


class WorkflowApproveIn(BaseModel):
    run_id: str
    node_id: str
    decision: str = "approve"
    reason: str = Field(default="", max_length=1000)
    scope: str = "once"
    modified_args: dict[str, Any] | None = None
    idempotency_key: str = Field(default="", max_length=120)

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
