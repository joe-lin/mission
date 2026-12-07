"""Logto BFF 会话：签名 Cookie 只存 sid，token 留在服务端进程内。

不新增表；AUTH_ENABLED=false 时所有函数都不产生副作用。
多 worker 部署需把 _SESSIONS 换成 Redis（见 docs/logto-auth-integration.md）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from typing import Any

from settings import (
    AUTH_COOKIE_NAME, AUTH_SESSION_SECRET, AUTH_SESSION_TTL,
)

_SESSIONS: dict[str, dict[str, Any]] = {}


def _sign(sid: str) -> str:
    digest = hmac.new(AUTH_SESSION_SECRET.encode(), sid.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def issue_sid() -> str:
    sid = secrets.token_urlsafe(24)
    _SESSIONS[sid] = {"exp": time.time() + AUTH_SESSION_TTL, "user": None}
    return sid


def cookie_value(sid: str) -> str:
    return f"{sid}.{_sign(sid)}"


def set_cookie(response, sid: str) -> None:
    response.set_cookie(
        AUTH_COOKIE_NAME, cookie_value(sid), max_age=AUTH_SESSION_TTL,
        httponly=True, samesite="lax", secure=False, path="/",
    )


def delete_cookie(response) -> None:
    response.delete_cookie(AUTH_COOKIE_NAME, path="/")


def session_from_request(request) -> dict[str, Any] | None:
    raw = request.cookies.get(AUTH_COOKIE_NAME, "")
    sid, _, sig = raw.partition(".")
    if not sid or not hmac.compare_digest(sig, _sign(sid)):
        return None
    session = _SESSIONS.get(sid)
    if session is None:
        return None
    if session.get("exp", 0) < time.time():
        _SESSIONS.pop(sid, None)
        return None
    return session


def sid_from_request(request) -> str:
    raw = request.cookies.get(AUTH_COOKIE_NAME, "")
    sid, _, sig = raw.partition(".")
    if not sid or not hmac.compare_digest(sig, _sign(sid)):
        return ""
    return sid if sid in _SESSIONS else ""


def clear_session(request) -> None:
    sid = sid_from_request(request)
    if sid:
        _SESSIONS.pop(sid, None)
