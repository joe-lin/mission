"""工具能力门禁的默认 provider（同步、无 DB，B10 契约漂移修复）。

背景：`app.contracts.get_permission_provider()` 原默认指向 `agent.runtime.guard`，
但该模块在 B10 收口时删除，`agent/runtime/__init__.py` 也不再 re-export guard，
导致所有工具调用（memory_write / web_search / stock_data）在
`check_capability` 处抛 `ImportError: cannot import name 'guard'`，
表现为 Agent 报「记忆工具导入错误」。

本 provider 只做 manifest 级校验（存在 / 启用 / 已声明），与 guard 的副作用闸门
职责解耦：真正的副作用授权由 event_approval 审批门禁负责，这里不重复实现。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CapabilityVerdict:
    allowed: bool
    reason: str = ""


class ToolPermissionProvider:
    def check_capability(self, manifest, declared_names: list[str], *, mode: str = "live") -> CapabilityVerdict:
        if manifest is None:
            return CapabilityVerdict(False, "工具未登记（manifest 不存在）")
        if getattr(manifest, "enabled", True) is False:
            return CapabilityVerdict(False, f"工具 {manifest.name} 已禁用")
        declared = {str(n) for n in (declared_names or [])}
        name = str(getattr(manifest, "name", ""))
        if name not in declared:
            return CapabilityVerdict(False, f"工具 {name} 未在 agent 能力列表中声明")
        return CapabilityVerdict(True, "")


provider = ToolPermissionProvider()
