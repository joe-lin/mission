"""基于 Logto 组织角色的管理员判定（跨 API 复用）。

登录回调时把 organization_roles claim 里的角色名写入会话用户的 roles/is_admin；
本模块统一提供 is_admin(request)，供工作流、智能体等需要管理员豁免的端点复用。
AUTH_ENABLED=false 时无用户上下文，保守返回 False。
"""
from __future__ import annotations

from typing import Any

from fastapi import Request


def _normalize_role(value: Any) -> str:
    """把角色值归一为角色名，兼容 '<org_id>:<role_name>' 冒号拼接格式。

    本租户实际下发 ["g2cj13pq3uof:admin"]（org id 与角色名冒号拼接），
    也有纯角色名 "admin"、文档格式 dict 等。统一取冒号后最后一段。
    """
    if not isinstance(value, str):
        return str(value) if value is not None else ""
    s = value.strip()
    if ":" in s:
        return s.rsplit(":", 1)[-1].strip()
    return s


def extract_role_names(raw: Any) -> list[str]:
    """从 Logto organization_roles / roles claim 提取角色名，兼容多种格式。

    实际观测到的格式：
      - ["<org_id>:admin"]                            （本租户下发：冒号拼接）
      - [{"org_id": "admin"}]                         （键是组织 ID，值是角色名）
      - [{"organization_id": "org", "role_name": "admin"}]  （Logto 文档格式）
      - ["admin"] / [{"role_name": "admin"}]          （纯角色名）
    """
    names: list[str] = []
    for item in (raw or []):
        if isinstance(item, str):
            names.append(_normalize_role(item))
        elif isinstance(item, dict):
            # 文档格式：显式 role_name 字段。
            explicit = item.get("role_name") or ""
            if explicit:
                names.append(_normalize_role(explicit))
                continue
            # 观测格式：{org_id: role_name}（值可能为字符串或字符串列表）。
            for value in item.values():
                if isinstance(value, str) and value:
                    names.append(_normalize_role(value))
                elif isinstance(value, (list, tuple)):
                    names.extend(_normalize_role(v) for v in value if v)
        else:
            name = getattr(item, "role_name", "") or ""
            if name:
                names.append(_normalize_role(name))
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


def require_config_scope(request: Request) -> None:
    """P1 统一管理员判定：认证态只认 Principal.scopes 中的 config:global。

    缺项或缺少 Principal 均 fail-closed（403）；AUTH_ENABLED=false /
    MISSION_POLICY_STARTUP_CHECK=false 时回退旧组织角色判定以支持本地开发。
    """
    import settings
    from app.core.errors import AppError
    from app.core.principal import PrincipalScopeError, principal_scope, require_scopes

    principal = getattr(request.state, "principal", None) or principal_scope.current()
    if settings.AUTH_ENABLED and settings.mission_policy_startup_check:
        if principal is None:
            raise AppError(
                code=40300, message="缺少已验证 Principal，拒绝 config:global 操作",
                http_status=403,
            )
        try:
            require_scopes(principal, "config:global")
        except PrincipalScopeError as exc:
            raise AppError(code=40300, message=str(exc), http_status=403) from exc
        return
    if not is_admin(request):
        raise AppError(code=40300, message="需要 config:global 权限", http_status=403)
