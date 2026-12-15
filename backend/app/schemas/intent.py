"""统一意图契约（阶段一：路由 + 槽位 + 置信度 + 风险，一处收敛）。

零新增表：该契约只作为内存传输对象；落库时序列化进 audit_log 的 after_json
（`action=intent_trace`），或随 `AgentChatOut.intent` 可选字段回传。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Slot(BaseModel):
    """单个槽位：值 + 是否必填 + 填充状态 + 来源。"""
    name: str
    value: Any = None
    required: bool = False
    status: Literal["filled", "missing", "inferred", "ambiguous"] = "missing"
    source: Literal["user", "context", "attachment", "inferred"] = "user"


class SubIntent(BaseModel):
    """多意图中的子意图：优先级与依赖（与工作流 DAG 的依赖是两层概念）。"""
    name: str
    priority: int = 1
    depends_on: list[str] = Field(default_factory=list)


class IntentDefinition(BaseModel):
    """意图目录条目：稳定 name + domain/action + 工作流映射 + 槽位/风险策略。"""
    name: str
    description: str = ""
    domain: str = "general"
    action: str = "answer"
    target_workflow: str = ""
    required_slots: list[str] = Field(default_factory=list)
    optional_slots: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    confirmation_required: bool = False
    risk_level: str = "low"
    examples: list[str] = Field(default_factory=list)

    @field_validator("risk_level")
    @classmethod
    def _risk(cls, v: str) -> str:
        return v if v in ("low", "medium", "high", "critical") else "low"


class IntentEnvelope(BaseModel):
    """统一意图结果：路由决策 + 槽位包 + 置信度 + 风险策略。"""
    domain: str = "general"
    action: str = "answer"
    intent_name: str = "unknown"
    confidence: float = 0.0
    target_workflow: str = ""        # 空=不派发；与 _pick_workflow_id 返回值同域
    slots: dict[str, Slot] = Field(default_factory=dict)
    missing_slots: list[str] = Field(default_factory=list)
    need_clarification: bool = False
    clarification: str = ""
    risk_level: str = "low"
    confirmation_required: bool = False
    allowed_tools: list[str] = Field(default_factory=list)
    sub_intents: list[SubIntent] = Field(default_factory=list)
    reason: str = ""

    @field_validator("confidence")
    @classmethod
    def _clamp(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))

    @field_validator("risk_level")
    @classmethod
    def _risk(cls, v: str) -> str:
        return v if v in ("low", "medium", "high", "critical") else "low"

    def filled_slots(self) -> dict[str, Any]:
        """只取已填充的槽位值，供兼容桥接与审计摘要使用。"""
        return {
            name: slot.value for name, slot in self.slots.items()
            if slot.status in ("filled", "inferred") and slot.value not in (None, "")
        }
