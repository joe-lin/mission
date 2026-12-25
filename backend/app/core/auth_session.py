"""Logto BFF 会话：签名 Cookie 只存 sid，token 留在服务端共享存储。

多 worker 一致性：会话以 append-only 快照存 audit_log（target_type='auth_session'，
action='session_set'，after_json=整个 session dict），最新一条即当前状态。
不新增表、不新增依赖；同步 engine 复用 settings.SYNC_DB_URI（SQLite/PG 均可）。
AUTH_ENABLED=false 时所有函数都不产生副作用。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session as SyncSession, sessionmaker

from settings import (
    AUTH_COOKIE_NAME, AUTH_SESSION_SECRET, AUTH_SESSION_TTL, SYNC_DB_URI,
)

_TARGET_TYPE = "auth_session"
_ACTION = "session_set"

# 复用同步 engine（pool_pre_ping 防长连接失效；SQLite 用 NullPool 避免跨线程共享连接）。
_engine_kwargs: dict[str, Any] = {"pool_pre_ping": True, "future": True}
if SYNC_DB_URI.startswith("sqlite"):
    from sqlalchemy.pool import NullPool
    _engine_kwargs["poolclass"] = NullPool

_engine = create_engine(SYNC_DB_URI, **_engine_kwargs)
_SyncSession = sessionmaker(bind=_engine, expire_on_commit=False)


def _sign(sid: str) -> str:
    digest = hmac.new(AUTH_SESSION_SECRET.encode(), sid.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def _load(sid: str) -> dict[str, Any] | None:
    """读取 sid 最新会话快照。表不存在（未迁移）时返回 None，不崩。"""
    try:
        with _SyncSession() as s:
            row = s.execute(
                text(
                    "SELECT after_json FROM audit_log "
                    "WHERE target_type = :tt AND action = :ac AND target_id = :tid "
                    "ORDER BY id DESC LIMIT 1"
                ),
                {"tt": _TARGET_TYPE, "ac": _ACTION, "tid": sid},
            ).first()
            if row is None:
                return None
            raw = row[0]
            data = json.loads(raw) if isinstance(raw, str) else (raw or {})
            return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001 - 表缺失/DB 不可用时降级为无会话
        return None


def _save(sid: str, session: dict[str, Any]) -> None:
    """写入一条会话快照（append-only，后行覆盖前行）。

    注意：SDK Storage 需从本快照读回 Logto token，故此处不做脱敏；
    token 明文落 audit_log 属 P2「部署层凭据隔离」待办，不可误脱敏导致登录失效。
    """
    try:
        from app.core.audit_hash import compute_row_hash, latest_row_hash_sync

        with _SyncSession() as s:
            at = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
            after = json.dumps(session, ensure_ascii=False, default=str)
            prev = latest_row_hash_sync(s.connection())
            fields = {
                "version": 1, "event_id": None, "action": _ACTION, "target_type": _TARGET_TYPE,
                "occurred_at": at, "target_id": sid, "before_json": None, "after_json": after,
                "actor_ref": None, "request_id": None, "owner_ref": None,
                "org_id": None, "team_id": None, "visibility": "private",
            }
            s.execute(
                text(
                    "INSERT INTO audit_log "
                    "(version, event_id, action, target_type, occurred_at, target_id, after_json, "
                    "actor_ref, request_id, prev_hash, row_hash) "
                    "VALUES (1, NULL, :action, :tt, :at, :tid, :after, NULL, NULL, :prev, :hash)"
                ),
                {
                    "action": _ACTION, "tt": _TARGET_TYPE, "tid": sid,
                    "at": at, "after": after,
                    "prev": prev, "hash": compute_row_hash(fields, prev),
                },
            )
            s.commit()
    except Exception:  # noqa: BLE001 - 会话写失败不抛出，避免把认证错误变成 500
        pass


def issue_sid() -> str:
    sid = secrets.token_urlsafe(24)
    _save(sid, {"exp": time.time() + AUTH_SESSION_TTL, "user": None})
    return sid


def get_or_create(sid: str) -> dict[str, Any]:
    """供 Logto Storage 使用：取会话 dict，不存在则建一条。"""
    data = _load(sid)
    if data is None:
        data = {"exp": 0, "user": None, "logto": {}}
    return data


def save(sid: str, data: dict[str, Any]) -> None:
    """供 Logto Storage 的 set/delete 回写整块会话。"""
    _save(sid, data)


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
    # 请求级缓存：中间件 actor_scope 与 get_current_user 都会调用本函数，
    # 缓存后同一请求只查一次会话快照（SQLite NullPool 每次查库都要建连）。
    # 用 getattr 取 state：部分测试用轻量伪 Request，没有 state 属性，此时不缓存。
    cache_key = "_auth_session_cache"
    state = getattr(request, "state", None)
    if state is not None and hasattr(state, cache_key):
        return getattr(state, cache_key)

    result: dict[str, Any] | None = None
    raw = (getattr(request, "cookies", None) or {}).get(AUTH_COOKIE_NAME, "")
    sid, _, sig = raw.partition(".")
    if sid and hmac.compare_digest(sig, _sign(sid)):
        session = _load(sid)
        if session is not None and session.get("exp", 0) >= time.time():
            result = session
        elif session is not None:  # 过期会话清理
            clear_session_by_sid(sid)

    if state is not None:
        setattr(state, cache_key, result)
    return result


def sid_from_request(request) -> str:
    raw = (getattr(request, "cookies", None) or {}).get(AUTH_COOKIE_NAME, "")
    sid, _, sig = raw.partition(".")
    if not sid or not hmac.compare_digest(sig, _sign(sid)):
        return ""
    return sid if _load(sid) is not None else ""


def clear_session(request) -> None:
    sid = sid_from_request(request)
    if sid:
        clear_session_by_sid(sid)


def clear_session_by_sid(sid: str) -> None:
    """清除会话：写一条 exp=0 的终态快照（append-only，不删历史）。"""
    _save(sid, {"exp": 0, "user": None})
