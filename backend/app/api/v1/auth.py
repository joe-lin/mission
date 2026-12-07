"""Logto BFF 路由：登录 / 回调 / 登出 / 当前用户。

仅在 AUTH_ENABLED=true 时由 main.py 挂载；token 存服务端会话，浏览器只有签名 sid Cookie。
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.core.auth_session import (
    clear_session, delete_cookie, session_from_request, set_cookie, sid_from_request,
)
from app.core.responses import success
from settings import (
    LOGTO_APP_ID, LOGTO_APP_SECRET, LOGTO_BASE_URL, LOGTO_ENDPOINT,
    LOGTO_POST_LOGOUT_REDIRECT_URI, LOGTO_RESOURCE_INDICATOR,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["认证"])

_CALLBACK_PATH = "/api/v1/auth/callback"


class _SessionStorage:
    """将 SDK 的同步 Storage 接口接到服务端会话字典。"""

    def __init__(self, sid: str) -> None:
        from app.core.auth_session import _SESSIONS
        self._data = _SESSIONS.setdefault(
            sid, {"exp": 0, "user": None, "logto": {}}
        ).setdefault("logto", {})

    def get(self, key) -> str | None:
        return self._data.get(str(key))

    def set(self, key, value) -> None:
        if value is None:
            self._data.pop(str(key), None)
        else:
            self._data[str(key)] = value

    def delete(self, key) -> None:
        self._data.pop(str(key), None)


def _client(sid: str):
    # 延迟导入：AUTH_ENABLED=false 的环境无需安装 logto SDK。
    from logto import LogtoClient, LogtoConfig

    config = LogtoConfig(
        endpoint=LOGTO_ENDPOINT,
        appId=LOGTO_APP_ID,
        appSecret=LOGTO_APP_SECRET,
        resources=[LOGTO_RESOURCE_INDICATOR] if LOGTO_RESOURCE_INDICATOR else [],
    )
    return LogtoClient(config, storage=_SessionStorage(sid))


def _claims_to_user(claims: Any, access_token: str | None = None) -> dict:
    sub = getattr(claims, "sub", "") or ""
    return {
        "sub": sub,
        "actor_ref": f"user:{sub}" if sub else "",
        "name": getattr(claims, "name", "") or "",
        "username": getattr(claims, "username", "") or "",
        "email": getattr(claims, "email", "") or "",
        "picture": getattr(claims, "picture", "") or "",
        "organizations": list(getattr(claims, "organizations", []) or []),
        "organization_roles": list(getattr(claims, "organization_roles", []) or []),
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
            from app.core.auth_session import _SESSIONS
            _SESSIONS.pop(sid, None)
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
        session = session_from_request(request) or {}
        session["user"] = _claims_to_user(claims, access_token)
        response = RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)
        set_cookie(response, sid)
        return response
    except Exception:
        logger.exception("[auth] callback failed")
        clear_session(request)
        response = RedirectResponse(LOGTO_POST_LOGOUT_REDIRECT_URI, status_code=302)
        delete_cookie(response)
        return response


@router.get("/sign-out")
async def sign_out(request: Request):
    sid = sid_from_request(request)
    try:
        url = await _client(sid or "anonymous").signOut(LOGTO_POST_LOGOUT_REDIRECT_URI)
    except Exception:
        logger.exception("[auth] sign_out failed")
        url = LOGTO_POST_LOGOUT_REDIRECT_URI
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
    })
