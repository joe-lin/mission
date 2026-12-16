"""B10 · agent 包根：Agent / LLM 相关脚本统一落在 backend/agent/ 下再细分。

目录分层（Joe 2026-11-14 指令；2026-12-16 更新 Agent 工厂口径）：
    agent/llm/        LLM 服务，由 agent/llm/factory.py 衍生
    agent/runtime/    真实 Agent 执行，统一由 agent/agent_factory.py 衍生
                      （factory / build_agent / async_run / run_chat_team_async 等；
                       旧 agent/agent_factory.py 仅遗留讨论演示脚本使用，不再是生产入口）
    agent/roles/      统一角色资产注册表（议事/职能/投资角色）
    agent/tools/      既有工具（含真实副作用，B10 默认不挂载）

sys.path 引导的必要性：既有 agent_factory.py 写的是 `from llm.factory import ...`、
llm/factory.py 写的是 `from settings import ...`，二者分别要求 agent/ 与 backend/
已在 sys.path。从 backend/ 启动服务时通常成立，但 pytest / 其它 cwd 下不成立；
这里在包首次导入时一次性补齐，避免每个衍生模块各写一段路径补丁。

不在包顶层 import 任何 llm/ 或 praisonaiagents 重依赖：只装 .[v2] 的环境不装
rag 依赖组，顶层 import 会让 app.main 启动失败。重依赖一律在 live 路径里延迟加载。
"""
from __future__ import annotations

import sys
from pathlib import Path

_AGENT_DIR = Path(__file__).resolve().parent
_BACKEND_ROOT = _AGENT_DIR.parent

for _p in (str(_AGENT_DIR), str(_BACKEND_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
