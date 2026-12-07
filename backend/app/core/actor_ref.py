"""② A（Joe 2026-11-15 签字）· 请求级匿名标识，统一由服务端签发。

消歧以 `arch.md:451` ③ 为准：会话级匿名标识 + 服务端签发，`actor_ref` 仅作占位，
不建 `users` / `auth_*` 表。生命周期定为**请求级**：同一请求派生同一值，
跨请求不关联；请求体 / 请求头的自报值一律不采信。

B09 `POST /gates` 与 B10 `POST /agent-runs` 共用本函数，避免两处签发口径分叉。
"""
from __future__ import annotations

import hashlib
import uuid

from fastapi import Request


def server_actor_ref(request: Request) -> str:
    """登录用户用 Logto sub 派生的 actor_ref；未登录仍是请求级匿名标识。"""
    user = getattr(request.state, "user", None)
    if user and user.get("actor_ref"):
        return user["actor_ref"]
    rid = getattr(request.state, "request_id", "") or uuid.uuid4().hex
    return "anon-" + hashlib.sha256(rid.encode()).hexdigest()[:12]
