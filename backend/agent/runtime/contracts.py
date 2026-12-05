"""B10 · D4 真实 Agent 执行 / LLM 服务的领域契约（纯标准库，不依赖 rag 依赖组）。

范围与非目标（依据 A-PLAN.md 9.2 B10 / 10.2 四类副作用签字稿）：
- 在：LLM 推理（外部 API 调用）+ 只读 Agent 执行；执行前授权校验、审计、结果作废/重跑。
- 不在：发布 / 通知类真实副作用（不挂 wechat_publisher / web_search）；
        不新增数据库表（11 张表固定，alembic check 零漂移）；不建用户体系。
- 默认 dry_run，不产生任何真实外部调用；live 需服务端总闸 + 逐项显式授权。

「授权不连带」是硬约束：gate_done=1 只代表发布类动作已授权，不能自动继承为
LLM 推理（外部 API 调用）的授权；LLM scope 必须由调用方显式给出。
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def new_run_id() -> str:
    return "run-" + uuid.uuid4().hex[:16]


class RunMode(str, Enum):
    DRY_RUN = "dry_run"
    LIVE = "live"


class SideEffect(str, Enum):
    """10.2 四类真实副作用，授权须逐项显式给，不连带。

    `deliberation` 是 D4 ① A（Joe 2026-11-15 签字）新增的**议事专用授权 scope**：
    它不是新的真实副作用类别，而是 Stage 02（Gate 2 之前）合法替代 Gate 2 基线
    的授权标记。真实出域仍由 `LLM` 标记，逐角色授权必须同时显式给出两者。
    """

    LLM = "llm"             # 外部 API 调用：LLM 推理
    PUBLISH = "publish"     # 对外发布（Gate 2）
    NOTIFY = "notify"       # 邮件 / IM / Webhook
    WRITE_DB = "write_db"   # 内部副作用，不进 Gate 2
    AGENT_CALL = "agent_call"  # 通用 agent 调用（event 驱动，替代旧议事/执行专用 scope）


ALL_SCOPES = tuple(s.value for s in SideEffect)


class RunStatus(str, Enum):
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    VOIDED = "voided"


class AgentRunError(RuntimeError):
    """B10 可预期执行错误；错误文案不得包含 API key / 密钥。"""


class AgentRateLimitError(AgentRunError):
    """CLI Agent 报告用量 / 频率受限（如 CodeBuddy 429）。

    这类错误不是服务端故障，不能回落成「服务器内部错误」：limited_until 是
    CLI 给出的重置时间，可直接展示给用户，指导其稍后重试或切换模型。
    """
    def __init__(self, message: str, *, limited_until: str = "") -> None:
        super().__init__(message)
        self.limited_until = limited_until


@dataclass
class Authorization:
    """一次真实副作用的显式授权凭证。

    actor_ref：会话级匿名标识（不建 users 表，签字稿 ③ 口径）。
    approval_ref：外部授权记录引用；B10 不新增表，用它把授权决策与运行关联。
    scopes：本次允许的真实副作用类别，逐项显式列出。
    """

    actor_ref: str
    approval_ref: str
    scopes: frozenset[str] = field(default_factory=frozenset)
    # 阶段 1：原子占用键。同一个 run/round 内复用同一票据不重复占用；
    # 不同 run/round 即使拿到同一 ref，也只能有一个成功写入 claimed 审计行。
    claim_key: str = ""

    def __post_init__(self) -> None:
        self.actor_ref = (self.actor_ref or "").strip()
        self.approval_ref = (self.approval_ref or "").strip()
        self.claim_key = (self.claim_key or "").strip()
        self.scopes = frozenset(self.scopes or ())
        invalid = set(self.scopes) - set(ALL_SCOPES)
        if invalid:
            raise AgentRunError(f"未知授权 scope: {sorted(invalid)}")

    def allows(self, effect: SideEffect) -> bool:
        return effect.value in self.scopes


@dataclass
class RunSpec:
    event_id: str
    prompt: str
    agent_name: str = "productor"
    mode: RunMode = RunMode.DRY_RUN
    authorization: Authorization | None = None
    request_id: str = ""
    run_id: str = field(default_factory=new_run_id)
    created_at: str = field(default_factory=_now)
    # CLI Agent 后端（可选）：为空仍走 LLMService 的 SDK 调用链，审计口径不变。
    adapter_id: str = ""
    adapter_config: dict = field(default_factory=dict)
    session_id: str = ""

    def __post_init__(self) -> None:
        self.mode = RunMode(self.mode)
        if not (self.prompt or "").strip():
            raise AgentRunError("prompt 不能为空")
        if self.mode is RunMode.LIVE and self.authorization is None:
            raise AgentRunError("live 模式必须携带逐项显式授权")

    @property
    def is_live(self) -> bool:
        return self.mode is RunMode.LIVE


@dataclass
class RunOutcome:
    run_id: str
    event_id: str
    mode: str
    status: str
    agent_name: str
    model: str
    answer: str
    # #6 成本采集：底层返回的 token 计数；无用量时为 {}（不等于「零消耗」）。
    token_usage: dict = field(default_factory=dict)
    side_effects: list[str] = field(default_factory=list)
    reason: str = ""
    audit_id: int | None = None
    request_id: str = ""
    actor_ref: str = ""
    created_at: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return asdict(self)

    def audit_summary(self) -> dict:
        """写入 audit_log 的调用摘要：只记目标与结果规模，不记 prompt 全文、不记 API key。"""
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "status": self.status,
            "agent_name": self.agent_name,
            "model": self.model,
            "side_effects": list(self.side_effects),
            "answer_chars": len(self.answer or ""),
            # 只记实际采集到的用量；未采集时不写该键，避免下游把空当 0。
            **({"token_usage": self.token_usage} if self.token_usage else {}),
            "reason": self.reason,
            "request_id": self.request_id,
            "actor_ref": self.actor_ref,
        }
