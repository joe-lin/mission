"""统一角色资产层（第一梯队 #2，方案 B）。

把散落在 `mission_flow.py`（5 步职能）与 `deliberation.py`（议事专家）的角色定义
收敛到一处：每个角色有稳定 id，登记人设文本、显示名、模型与输出规则。
5 步流程与圆桌议事都从这里按名引用，实现「换模型 / 调人设不动引擎代码」。

设计边界（对齐 arch.md「基线/实例分层」与 append-only 红线）：
- 本模块是**纯配置 + 纯函数**，无 DB / 无 IO 副作用（人设文本内嵌或由 settings 路径读取）；
- 不新增表、不改 guard、不改任何编排状态机；
- 角色 id 稳定，显示名（agent_name / role_code）作为元数据，调用方按需取用；
- `role_prompt()` 支持 per-step 覆盖——5 步的 JSON 输出契约是任务级指令，
  议事的人设是角色级文本，两者都从本模块出口，消除「两套角色各写一份」的漂移。
"""
from .registry import (
    ROLES,
    DELIBERATION_ROLES,
    DELIBERATION_RULES,
    DELIBERATION_STANCE_BIAS,
    FLOW_STEPS,
    MODERATOR,
    RoleSpec,
    get_role,
    role_prompt,
    role_agent_name,
    role_code,
    role_model,
)

__all__ = [
    "ROLES",
    "DELIBERATION_ROLES",
    "DELIBERATION_RULES",
    "DELIBERATION_STANCE_BIAS",
    "FLOW_STEPS",
    "MODERATOR",
    "RoleSpec",
    "get_role",
    "role_prompt",
    "role_agent_name",
    "role_code",
    "role_model",
]
