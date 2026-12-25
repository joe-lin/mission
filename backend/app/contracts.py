"""可替换组件契约与 provider 注入。

目标：Memory / Permissions 的调用方不直接绑定具体实现；替换实现只需
在启动期/测试期 set_*_provider()，无需逐个改 import 与调用点。

设计取舍：
- 保持现有函数式 API（`memory_service.*` / `guard.*`）完全兼容；
- provider 默认是现有实现，零行为变化；
- 内核核心（workflow 状态机 / 审计投影）不使用 provider，保持确定性。
"""
from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession


class MemoryProvider(Protocol):
    async def get_memory(self, session: AsyncSession, **kwargs) -> Any: ...

    async def save_memory(self, session: AsyncSession, text: str, **kwargs) -> Any: ...

    async def upsert_entry(self, session: AsyncSession, entry: Any, **kwargs) -> Any: ...

    async def recall_text(self, session: AsyncSession, query: str, **kwargs) -> str: ...


class PermissionProvider(Protocol):
    async def check(self, session: AsyncSession, spec: Any) -> Any: ...

    def check_capability(
        self, manifest: Any, declared_names: list[str], *, mode: str = "live",
        principal: Any = None, policy: Any = None, approval_granted: bool | None = None,
    ) -> Any: ...


_memory_provider: MemoryProvider | None = None
_permission_provider: PermissionProvider | None = None


def set_memory_provider(provider: MemoryProvider | None) -> None:
    global _memory_provider
    _memory_provider = provider


def get_memory_provider() -> MemoryProvider:
    if _memory_provider is None:
        from app.services import memory_service
        return memory_service
    return _memory_provider


def set_permission_provider(provider: PermissionProvider | None) -> None:
    global _permission_provider
    _permission_provider = provider


def get_permission_provider() -> PermissionProvider:
    if _permission_provider is None:
        # 原指向 agent.runtime.guard，但该模块已删除（B10 契约漂移），
        # 工具调用会抛 ImportError。默认改用 manifest 级权限 provider。
        from app.services.permission_provider import provider
        return provider
    return _permission_provider
