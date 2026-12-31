"""智能体目录与 AI 团队目录的传输契约（零新增表，事实源=roles registry + audit_log）。

- 内置智能体来自 roles/registry.py（真实可对话），自定义智能体存 audit_log。
- 预设团队来自 registry 的角色组合，自定义团队（选成员）存 audit_log。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.chat import ChatFile


class AgentOut(BaseModel):
    id: str
    name: str                       # 显示名（agent_name 或自定义名）
    description: str = ""           # 一句话职责
    category: str = "other"         # deliberation | flow | research | moderator | custom
    category_label: str = ""
    avatar: str = ""                # emoji/字首，无外链
    builtin: bool = True
    role_code: str = ""
    prompt: str = ""                # 当前生效的人设/系统提示词（含用户覆盖）
    tools: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    configured: bool = False        # 是否保存过用户覆盖配置


class AgentListOut(BaseModel):
    agents: list[AgentOut] = Field(default_factory=list)
    categories: list[dict] = Field(default_factory=list)
    total: int = 0


class CustomAgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=200)
    prompt: str = Field(min_length=1, max_length=4000)
    category: str = Field(default="custom", max_length=32)
    avatar: str = Field(default="🤖", max_length=4)
    tools: list[str] = Field(default_factory=list, max_length=16)
    skills: list[str] = Field(default_factory=list, max_length=16)
    actor_ref: str = ""
    request_id: str = ""


class AgentConfigIn(BaseModel):
    """智能体运行配置覆盖（内置与自定义都支持；事实源仍是 audit_log 快照）。"""
    prompt: str = Field(min_length=1, max_length=4000)
    tools: list[str] = Field(default_factory=list, max_length=16)
    skills: list[str] = Field(default_factory=list, max_length=16)
    actor_ref: str = ""
    request_id: str = ""


class CapabilityManifest(BaseModel):
    """阶段 2：工具/技能的可审计声明（零新增表，内置常量即事实源）。"""
    name: str = Field(min_length=1, max_length=80)
    kind: str = Field(pattern="^(tool|skill)$")
    version: str = Field(default="1.0", max_length=32)
    description: str = Field(default="", max_length=200)
    icon: str = Field(default="", max_length=16)
    permissions: list[str] = Field(default_factory=list, max_length=16)
    enabled: bool = True
    executor_binding: str = Field(default="", max_length=200)
    timeout_s: int = Field(default=30, ge=1, le=600)
    retry: int = Field(default=0, ge=0, le=3)
    sha256: str = Field(default="", max_length=128)
    risk_level: str = "low"
    approval_required: bool = False
    # 声明是否来自 frontmatter/代码显式声明；缺失时 enforce 阶段 fail-closed。
    permissions_declared: bool = True
    # 受控源码/技能目录，用于运行期 sha256 比对（防落盘篡改）。
    source_path: str = ""

    @field_validator("risk_level")
    @classmethod
    def _risk_level(cls, v: str) -> str:
        if v not in ("low", "medium", "high", "critical"):
            raise ValueError("risk_level 必须是 low / medium / high / critical")
        return v


class TeamMemberOut(BaseModel):
    agent_id: str
    name: str
    role_code: str = ""
    avatar: str = ""


class TeamOut(BaseModel):
    id: str
    name: str
    description: str = ""
    category: str = "general"
    category_label: str = ""
    members: list[TeamMemberOut] = Field(default_factory=list)
    builtin: bool = True
    tags: list[str] = Field(default_factory=list)
    created_at: str = ""
    leader_agent_id: str = ""


class TeamListOut(BaseModel):
    teams: list[TeamOut] = Field(default_factory=list)
    categories: list[dict] = Field(default_factory=list)
    total: int = 0


class CustomTeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=200)
    category: str = Field(default="custom", max_length=32)
    member_ids: list[str] = Field(default_factory=list, max_length=16)
    leader_agent_id: str = Field(default="", max_length=64)
    tags: list[str] = Field(default_factory=list, max_length=8)
    avatar: str = Field(default="👥", max_length=4)
    actor_ref: str = ""
    request_id: str = ""


class TeamConfigIn(BaseModel):
    """专家团编辑：名称/描述/分类/成员/负责人/标签。内置团走覆盖快照，自定义团原地更新。"""
    name: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=200)
    category: str = Field(default="custom", max_length=32)
    member_ids: list[str] = Field(default_factory=list, max_length=16)
    leader_agent_id: str = Field(default="", max_length=64)
    tags: list[str] = Field(default_factory=list, max_length=8)
    actor_ref: str = ""
    request_id: str = ""


class AgentChatIn(BaseModel):
    """群聊里 @某 agent 的单轮问答（无状态：window 由前端随请求带上）。"""
    message: str = Field(min_length=1)
    agent_id: str = ""              # 空=Mission；非空=指定人设
    window: list[dict] = Field(default_factory=list)   # [{role,text}]，最多后端截断 12 条
    mode: Literal["live", "dry_run"] = "live"
    group_id: str = ""              # 群聊标记；写审计时带上供前端隔离
    session_id: str = ""            # 单聊会话隔离：不同 ai_session 的消息互不串台
    # 当轮 slash 指定的技能（如 /frontend-design）：前端解析后显式传入，
    # 与 message 文本里的技能意图合并，供意图识别结构化地交给执行节点。
    skill: str = Field(default="", max_length=120)
    # 附件（data URL 存审计载荷，零新增表/列）；LLM 侧只看到"已附图/已附文件"标记。
    image: Optional[str] = Field(default=None, max_length=4_000_000)
    file: Optional[ChatFile] = Field(default=None)
    actor_ref: str = ""
    request_id: str = ""
    # 未登录时用前端持久化 client_id 派生稳定的链路埋点 actor_ref，
    # 使案例分析列表（按 client_id 查询）能回读本次聊天的链路。
    client_id: str = Field(default="", max_length=128)
    # 入站来源标记：钉钉 assist 路由传 "dingtalk"，避免出站同步钩子重复回帖。
    source: str = Field(default="", max_length=32)
    source_conversation_id: str = Field(default="", max_length=128)
    source_user_name: str = Field(default="", max_length=128)


class AgentChatOut(BaseModel):
    reply: str
    agent_id: str = ""
    agent_name: str = ""
    token_usage: dict = Field(default_factory=dict)
    workflow_starts: list[dict] = Field(default_factory=list)
    # 阶段一新增可选字段：统一意图摘要（旧字段不动，前端可忽略）。
    intent: dict = Field(default_factory=dict)
    # 绑定会话的出站同步结果（未绑定为空 dict）；不含 webhook 明文。
    dingtalk_delivery: dict = Field(default_factory=dict)


class AgentChatMessageOut(BaseModel):
    """审计行还原出的单条聊天消息；role 归一便于前端复用渲染。"""
    role: Literal["user", "assistant"]
    text: str = ""
    at: str = ""
    agent_id: str = ""
    agent_name: str = ""        # assistant 侧显示名（user 侧为空）
    image: Optional[str] = None
    file: Optional[dict] = None
    workflow_card: Optional[dict] = None   # 工作流进度/终态/审批卡片
    approval_card: Optional[dict] = None   # 工具调用人工审批卡片
    source: str = ""                       # 入站来源（如 dingtalk）
    source_conversation_id: str = ""
    source_user_name: str = ""


class AgentChatHistoryOut(BaseModel):
    group_id: str
    messages: list[AgentChatMessageOut] = Field(default_factory=list)
    total: int = 0
