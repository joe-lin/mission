"""请求级用户作用域（ContextVar）。

业务路由在 AUTH_ENABLED=true 时由中间件写入当前登录用户的 actor_ref；
仓储层读取时用它做资源隔离。未登录/免鉴权时为空字符串，保持旧的全局行为。
"""
from __future__ import annotations

from contextvars import ContextVar

_current_actor_ref: ContextVar[str] = ContextVar("mission_actor_ref", default="")


def set_actor_ref(actor_ref: str):
    return _current_actor_ref.set(str(actor_ref or "").strip())


def reset_actor_ref(token) -> None:
    _current_actor_ref.reset(token)


def resolve_actor_ref(explicit: str | None = None) -> str:
    """显式参数优先；未传时回退到请求上下文。"""
    if explicit is not None:
        return str(explicit or "").strip()
    return str(_current_actor_ref.get() or "").strip()
