"""跨议题全局记忆契约（零新增表：audit_log 的 app_config 投影）。

记忆是 append-only 配置行的"最新一条覆盖"投影：
- GET 返回当前文本与版本（无记忆时 text=''、version=0）；
- PUT 追加一条新行（后行覆盖前行），不改历史。

阶段一试点：after_json 可选带 entries（分层条目），物理仍只有 audit_log 一张表。
老格式（只有 text）继续支持，保证现有前端与 prompt 行为逐字不变。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

MAX_MEMORY_CHARS = 4000

MEMORY_LAYERS = ("identity", "preference", "fact", "episode")
LAYER_LABELS = {
    "identity": "身份",
    "preference": "偏好",
    "fact": "决策",
    "episode": "近期",
}
LAYER_WEIGHT = {
    "identity": 1.0,
    "preference": 0.9,
    "fact": 0.8,
    "episode": 0.6,
}
HALF_LIFE_DAYS = {
    "identity": None,   # 不过期，始终注入
    "preference": 180,
    "fact": 90,
    "episode": 14,
}


class MemoryEntry(BaseModel):
    """单条分层记忆；id 为幂等键（同 id 覆盖），supersedes 指向被替代条目。

    source_audit_id / verified 为 Plan A 的可追溯字段：前者指向 L1 会话记录，
    后者区分「原文明确陈述」与「推断待核实」。默认值保证老格式逐字兼容。
    """
    id: str = Field(default="", min_length=1, max_length=120)
    layer: str
    text: str = Field(default="", min_length=1, max_length=2000)
    tags: list[str] = Field(default_factory=list)
    at: str = ""
    supersedes: str = ""
    source_audit_id: str = ""
    verified: bool = True


class GlobalMemoryOut(BaseModel):
    text: str = ""
    version: int = 0
    updated_at: str = ""
    entries: list[MemoryEntry] = Field(default_factory=list)
    index: str = ""  # 记忆索引（dreaming 生成，召回前可先加载）


class GlobalMemoryIn(BaseModel):
    """老字段 text 保留；entries 为阶段一试点的分层写入入口（可选）。"""
    text: str = Field(default="", max_length=MAX_MEMORY_CHARS)
    entries: list[MemoryEntry] | None = None


class DreamingConfigIn(BaseModel):
    """Dreaming 指令配置；只接受 instruction 一个字段，未知字段 422。"""
    instruction: str = Field(default="", max_length=4000)

    model_config = {"extra": "forbid"}


class DreamingRunIn(BaseModel):
    """手动触发 Dreaming 参数；缺省时退化为旧版确定性整理，行为逐字不变。"""
    mode: str = "dry_run"
    since_id: int = 0
    force: bool = False
    limit: int = 200

    model_config = {"extra": "forbid"}
