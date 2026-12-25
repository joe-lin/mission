"""归属与可见性授权（§3.3 / §7.0 Blocker 4、7）。

- 新写入不允许空 owner_ref：由 audit_repo.insert_audit 从 actor_ref/Principal 派生；
- visibility 默认 private；普通用户仅可把**本人**资源标为**自己所属团队** team-visible；
- 跨团队共享、改他人资源可见性需要 config:global；
- 存量无法归因行标 legacy:unowned，灰度期 LEGACY_EMPTY_VISIBILITY=shared 允许
  本人按 request_id / (group_id, session_id) 会话链路捞回；收口 admin_only 后关闭。
"""
from __future__ import annotations

from app.core.principal import Principal, PrincipalScopeError, require_scopes

VALID_VISIBILITY = frozenset({"private", "team-visible"})
LEGACY_UNOWNED = "legacy:unowned"


def legacy_empty_visibility() -> str:
    import settings
    return str(getattr(settings, "legacy_empty_visibility", "shared") or "shared").strip().lower()


def owner_ref_for(principal: Principal | None, actor_ref: str = "") -> str:
    """新写入归属：Principal 优先（代操作取被代理人），否则回退 actor_ref。"""
    if principal is not None:
        return principal.owner_ref or principal.actor_ref
    return str(actor_ref or "").strip() or LEGACY_UNOWNED


def validate_visibility_write(
    principal: Principal, *, target_owner_ref: str,
    target_team_id: str = "", visibility: str = "private",
) -> None:
    """visibility 写入授权；不合法即 fail-closed。"""
    vis = str(visibility or "private").strip().lower()
    if vis not in VALID_VISIBILITY:
        raise PrincipalScopeError(f"非法 visibility: {visibility}")
    is_admin = "config:global" in principal.scopes
    if is_admin:
        return
    if str(target_owner_ref or "") != principal.owner_ref:
        raise PrincipalScopeError("无权修改他人资源的归属或可见性")
    if vis == "private":
        return
    # team-visible：仅可标本人资源为自己所属团队
    if not (principal.org_id and principal.team_id and str(target_team_id or "") == principal.team_id):
        raise PrincipalScopeError("仅可把本人资源标为本人所属团队 team-visible")
