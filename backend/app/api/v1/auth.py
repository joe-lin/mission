"""Logto BFF 路由：登录 / 回调 / 登出 / 当前用户。

仅在 AUTH_ENABLED=true 时由 main.py 挂载；token 存服务端会话，浏览器只有签名 sid Cookie。
"""
from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.core.auth_session import (
    clear_session, delete_cookie, session_from_request, set_cookie, sid_from_request,
)
from app.core.responses import success
from settings import (
    AUTH_ENABLED, AUTH_REFRESH_ROTATION_ENABLED, AUTH_SESSION_TTL,
    LOGTO_ACCOUNT_PASSWORD_URL, LOGTO_APP_ID, LOGTO_APP_SECRET,
    LOGTO_BASE_URL, LOGTO_ENDPOINT, LOGTO_FORGOT_PASSWORD_URL,
    LOGTO_POST_LOGOUT_REDIRECT_URI, LOGTO_RESOURCE_INDICATOR,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["认证"])

_CALLBACK_PATH = "/api/v1/auth/callback"


class _SessionStorage:
    """把 SDK 的同步 Storage 接口接到共享会话存储（audit_log 投影）。

    每次 set/delete 都回写整块会话快照；get 读的是构造时快照——SDK 在一次
    sign-in/callback 流程里对同一 storage 实例连续读写，构造时加载一次足够。
    """

    def __init__(self, sid: str) -> None:
        from app.core import auth_session
        self._sid = sid
        self._root = auth_session.get_or_create(sid)
        self._data = self._root.setdefault("logto", {})

    def _flush(self) -> None:
        from app.core import auth_session
        auth_session.save(self._sid, self._root)

    def get(self, key) -> str | None:
        return self._data.get(str(key))

    def set(self, key, value) -> None:
        if value is None:
            self._data.pop(str(key), None)
        else:
            self._data[str(key)] = value
        self._flush()

    def delete(self, key) -> None:
        self._data.pop(str(key), None)
        self._flush()


# 组织角色管控依赖 ID token 下发 organization_roles claim；Logto 要求登录时
# 显式申请这两个 URN scope，否则 claim 不会出现（空角色 → admin 判定失效）。
_ORG_SCOPES = [
    "urn:logto:scope:organizations",
    "urn:logto:scope:organization_roles",
]


def _requested_scopes() -> list[str]:
    """构造授权请求 scope：组织 URN scopes + permissions.yaml 声明的 API Resource scopes。

    Logto 在授权码换取令牌时按请求 scope 与用户角色权限求交集，并固化进 refresh token；
    后续 SDK 用 refresh_token 换取 API Resource access token 时，只会在 refreshToken.scopes
    与用户组织角色资源 scopes 的交集中签发。若初始授权请求未声明 API Resource scopes，
    即使 Logto 组织角色绑定正确，access token 的 scope claim 也恒为空（fail-closed）。
    """
    from app.core.policy import load_permissions

    try:
        declared = sorted(str(k) for k in (load_permissions().get("scopes") or {}))
    except Exception:  # noqa: BLE001 - 策略文件不可读时不申请 API scopes，保持空集合
        logger.exception("[auth] load_permissions scopes failed")
        declared = []
    return list(_ORG_SCOPES) + declared


def _client(sid: str):
    # 延迟导入：AUTH_ENABLED=false 的环境无需安装 logto SDK。
    from logto import LogtoClient, LogtoConfig

    config = LogtoConfig(
        endpoint=LOGTO_ENDPOINT,
        appId=LOGTO_APP_ID,
        appSecret=LOGTO_APP_SECRET,
        resources=[LOGTO_RESOURCE_INDICATOR] if LOGTO_RESOURCE_INDICATOR else [],
        scopes=_requested_scopes(),
    )
    return LogtoClient(config, storage=_SessionStorage(sid))


def _role_names(claims: Any) -> list[str]:
    """从 Logto organization_roles claim 提取角色名（格式兼容见 core.roles）。"""
    from app.core.roles import extract_role_names
    return extract_role_names(getattr(claims, "organization_roles", []) or [])


async def _access_token_scope_text(client: Any, resource: str) -> str:
    """从 Logto API Resource 的 access token claims 读取 scope。

    Logto Python SDK 的 IdTokenClaims 不含 API Resource scope；组织角色权限
    只下发在 `resource=LOGTO_RESOURCE_INDICATOR` 的 access token `scope` claim。
    取不到时返回空串，由应用层权限门禁 fail-closed。
    """
    getter = getattr(client, "getAccessTokenClaims", None)
    if getter is None:
        return ""
    try:
        scope_text = str(getattr(await getter(resource), "scope", "") or "")
        logger.info("[auth] access_token_scope resource=%s scope=%s", resource, scope_text)
        return scope_text
    except Exception as exc:  # noqa: BLE001 - 取不到 scope 不降级放行，保持空集合
        logger.warning("[auth] access_token_scope failed resource=%s error=%s", resource, type(exc).__name__)
        return ""


def _claims_to_user(
    claims: Any, access_token: str | None = None, access_scope_text: str = "",
) -> dict:
    sub = getattr(claims, "sub", "") or ""
    role_names = _role_names(claims)
    organizations = list(getattr(claims, "organizations", []) or [])
    scope_text = str(access_scope_text or getattr(claims, "scope", "") or "")
    scopes = [s for s in scope_text.split() if s]
    return {
        "sub": sub,
        "actor_ref": f"user:{sub}" if sub else "",
        "name": getattr(claims, "name", "") or "",
        "username": getattr(claims, "username", "") or "",
        "email": getattr(claims, "email", "") or "",
        "picture": getattr(claims, "picture", "") or "",
        "organizations": organizations,
        "organization_roles": list(getattr(claims, "organization_roles", []) or []),
        "roles": role_names,
        "scopes": scopes,
        "org_id": str(organizations[0]) if organizations else "",
        "team_id": str(getattr(claims, "team_id", "") or ""),
        "token_exp": int(getattr(claims, "exp", 0) or 0),
        "act": getattr(claims, "act", None),
        "is_admin": "admin" in role_names,
        "has_api_token": bool(access_token),
    }


@router.get("/sign-in")
async def sign_in():
    sid = ""
    try:
        from app.core.auth_session import issue_sid
        sid = issue_sid()
        url = await _client(sid).signIn(LOGTO_BASE_URL + _CALLBACK_PATH)
        response = RedirectResponse(url, status_code=302)
        set_cookie(response, sid)
        return response
    except Exception:
        if sid:
            from app.core.auth_session import clear_session_by_sid
            clear_session_by_sid(sid)
        logger.exception("[auth] sign_in failed")
        return RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)


@router.get("/callback")
async def callback(request: Request):
    sid = sid_from_request(request)
    if not sid:
        return RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)
    try:
        client = _client(sid)
        await client.handleSignInCallback(str(request.url))
        claims = client.getIdTokenClaims()
        access_token = await client.getAccessToken(LOGTO_RESOURCE_INDICATOR)
        access_scope_text = await _access_token_scope_text(client, LOGTO_RESOURCE_INDICATOR)
        from app.core import auth_session
        session = session_from_request(request) or {}
        # SDK 的 _SessionStorage 持有最新 logto（含 accessTokenMap）；合并回会话，
        # 避免用登录前旧字典覆盖掉刚刷新的 token 缓存。
        storage = getattr(client, "_storage", None)
        if storage is not None:
            session["logto"] = getattr(storage, "_data", None) or session.get("logto") or {}
        session["user"] = _claims_to_user(claims, access_token, access_scope_text)
        # BFF 在登录/刷新/角色变更时单调递增 session_ordinal，供即时撤销判定
        session["session_ordinal"] = int(session.get("session_ordinal") or 0) + 1
        auth_session.save(sid, session)  # 回写共享会话，确保多 worker 都能读到登录态
        response = RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)
        set_cookie(response, sid)
        return response
    except Exception:
        logger.exception("[auth] callback failed")
        clear_session(request)
        response = RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)
        delete_cookie(response)
        return response


@router.post("/refresh")
async def refresh(request: Request):
    """短 TTL + refresh rotation：刷新令牌并单调递增 session_ordinal，旧 Principal 即时撤销。"""
    sid = sid_from_request(request)
    if not sid:
        return JSONResponse(status_code=401, content={"code": 40100, "message": "会话不存在或已过期"})
    try:
        client = _client(sid)
        access_token = await client.getAccessToken(LOGTO_RESOURCE_INDICATOR)
        claims = client.getIdTokenClaims()
    except Exception:
        logger.exception("[auth] refresh failed")
        clear_session(request)
        response = JSONResponse(status_code=401, content={"code": 40100, "message": "刷新失败，请重新登录"})
        delete_cookie(response)
        return response

    old_principal = getattr(request.state, "principal", None)
    if AUTH_REFRESH_ROTATION_ENABLED:
        try:
            from models import AsyncSessionFactory
            from app.core.principal_invalidation import invalidate

            async with AsyncSessionFactory() as s:
                await invalidate(
                    s, principal=old_principal or sid, reason="refresh_rotation",
                    actor_ref=getattr(old_principal, "actor_ref", "") or "",
                )
        except Exception:
            # 撤销存储不可用时不放行旧 Principal（后续敏感操作 principal_invalidation 会 fail-closed）。
            logger.exception("[auth] refresh rotate invalidation failed")

    from app.core import auth_session
    session = session_from_request(request) or {}
    storage = getattr(client, "_storage", None)
    if storage is not None:
        session["logto"] = getattr(storage, "_data", None) or session.get("logto") or {}
    ordinal = int(session.get("session_ordinal") or 0) + 1
    access_scope_text = await _access_token_scope_text(client, LOGTO_RESOURCE_INDICATOR)
    session["user"] = _claims_to_user(claims, access_token, access_scope_text)
    session["session_ordinal"] = ordinal
    session["exp"] = time.time() + AUTH_SESSION_TTL
    auth_session.save(sid, session)
    # 清理请求级会话缓存，使当前请求后续读取使用轮换后的快照
    if hasattr(request.state, "_auth_session_cache"):
        setattr(request.state, "_auth_session_cache", session)
    response = JSONResponse(success({"authenticated": True, "session_ordinal": ordinal}))
    set_cookie(response, sid)
    return response


async def _invalidate_current_principal(request: Request) -> None:
    """显式撤销当前 Principal（共享存储，多副本立即生效）。"""
    principal = getattr(request.state, "principal", None)
    if principal is None:
        return
    try:
        from models import AsyncSessionFactory
        from app.core.principal_invalidation import invalidate
        async with AsyncSessionFactory() as s:
            await invalidate(s, principal=principal, reason="sign_out", actor_ref=principal.actor_ref)
    except Exception:
        logger.exception("[auth] principal invalidate failed")


@router.get("/sign-out")
async def sign_out(request: Request):
    sid = sid_from_request(request)
    try:
        url = await _client(sid or "anonymous").signOut(LOGTO_POST_LOGOUT_REDIRECT_URI)
    except Exception:
        logger.exception("[auth] sign_out failed")
        url = LOGTO_POST_LOGOUT_REDIRECT_URI
    await _invalidate_current_principal(request)
    clear_session(request)
    response = RedirectResponse(url, status_code=302)
    delete_cookie(response)
    return response


@router.get("/switch-account")
async def switch_account(request: Request):
    """切换账户：撤销当前会话并结束 Logto SSO 会话，回跳后直接进入登录页。

    与 sign_out 的差异仅在最终回跳：post_logout 回调到 /auth/sign-in，
    形成「登出 → 登录页」闭环，无需落地后再手动点登录。Logto 控制台
    需把 <站点>/api/v1/auth/sign-in 加入应用的「登出后重定向 URI」；
    未配置时 Logto 会拒绝该回跳，走 fallback 仍落到登录页（此时 SSO
    会话可能未注销，Logto 侧或需二次确认账户）。
    """
    sid = sid_from_request(request)
    sign_in_url = LOGTO_BASE_URL + "/api/v1/auth/sign-in"
    try:
        url = await _client(sid or "anonymous").signOut(sign_in_url)
    except Exception:
        logger.exception("[auth] switch_account signOut failed")
        url = sign_in_url
    await _invalidate_current_principal(request)
    clear_session(request)
    response = RedirectResponse(url, status_code=302)
    delete_cookie(response)
    return response


@router.get("/me")
async def me(request: Request):
    session = session_from_request(request) or {}
    user = session.get("user")
    return success({
        "authenticated": bool(user),
        "user": user,
        "auth_enabled": AUTH_ENABLED,
        # Logto 托管页面：登录后改密码 / 忘记密码重置。前端据此渲染入口，
        # 不硬编码 Logto 域名；未开启认证时返回空串，前端自动隐藏。
        "account_password_url": LOGTO_ACCOUNT_PASSWORD_URL if AUTH_ENABLED else "",
        "forgot_password_url": LOGTO_FORGOT_PASSWORD_URL if AUTH_ENABLED else "",
    })
