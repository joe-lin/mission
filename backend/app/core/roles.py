"""基于 Logto 组织角色的管理员判定（跨 API 复用）。

登录回调时把 organization_roles claim 里的角色名写入会话用户的 roles/is_admin；
本模块统一提供 is_admin(request)，供工作流、智能体等需要管理员豁免的端点复用。
AUTH_ENABLED=false 时无用户上下文，保守返回 False。
"""
from __future__ import annotations

from typing import Any

from fastapi import Request


def extract_role_names(raw: Any) -> list[str]:
    """从 Logto organization_roles claim 提取角色名，兼容多种 SDK/租户格式。

    实际观测到的格式：
      - [{"org_id": "admin"}]                        （本租户下发：键是组织 ID，值是角色名）
      - [{"organization_id": "org", "role_name": "admin"}]  （Logto 文档格式）
      - ["admin"]                                     （纯角色名字符串）
      - [{"role_name": "admin"}]                      （无组织 ID 的 dict）
    """
    names: list[str] = []
    for item in (raw or []):
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            # 文档格式：显式 role_name 字段。
            explicit = item.get("role_name") or ""
            if explicit:
                names.append(str(explicit))
                continue
            # 观测格式：{org_id: role_name}（值可能为字符串或字符串列表）。
            for value in item.values():
                if isinstance(value, str) and value:
                    names.append(value)
                elif isinstance(value, (list, tuple)):
                    names.extend(str(v) for v in value if v)
        else:
            name = getattr(item, "role_name", "") or ""
            if name:
                names.append(str(name))
    return names


def is_admin(request: Request) -> bool:
    """判断当前请求用户是否拥有 Logto admin 组织角色。

    优先读 request.state.user（get_current_user 注入）；兜底读会话快照，兼容
    老快照未刷新 is_admin 字段的场景。
    """
    user = getattr(request.state, "user", None)
    if not isinstance(user, dict):
        try:
            from app.core.auth_session import session_from_request
            user = (session_from_request(request) or {}).get("user")
        except Exception:  # noqa: BLE001 - 会话不可用时保守视为非管理员
            user = None
    if not isinstance(user, dict):
        return False
    if user.get("is_admin") is True:
        return True
    # 兼容老会话/未刷新 is_admin：直接从 organization_roles claim 判定。
    # 这样即使会话是旧代码写入的（roles=[]、is_admin=false），只要 claim 含 admin 仍生效。
    return "admin" in extract_role_names(user.get("organization_roles"))
