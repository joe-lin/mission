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
    async def check(self, session, spec) -> CapabilityVerdict:
        """RunSpec 级副作用门禁（runner.run 调用）。

        dry_run 直接放行；live 要求逐项显式授权里含 LLM scope（真实调用外部模型）。
        actor_ref/approval_ref 由 RunSpec 构造与审批链路保证，这里不重复校验。
        """
        is_live = getattr(spec, "is_live", None)
        if callable(is_live):
            live = bool(is_live())
        else:
            # is_live 是 property（bool），mode 为 RunMode 枚举需取 .value
            mode = getattr(spec, "mode", "")
            live = bool(is_live) if isinstance(is_live, bool) else str(getattr(mode, "value", mode)) == "live"
        if not live:
            return CapabilityVerdict(True, "")
        auth = getattr(spec, "authorization", None)
        if auth is None:
            return CapabilityVerdict(False, "live 运行缺少显式授权")
        scopes = {
            str(getattr(s, "value", s)) for s in (getattr(auth, "scopes", None) or set())
        }
        if "llm" not in scopes:
            return CapabilityVerdict(False, "live 运行未授予 llm 副作用权限")
        claim_key = str(getattr(auth, "claim_key", "") or "")
        if claim_key and hasattr(session, "execute"):
            from sqlalchemy import select
            from models.audit_log import AuditLog
            from app.repositories import audit_repo

            claimed = (await session.execute(
                select(AuditLog.id).where(
                    AuditLog.action == "agent_approval_claim",
                    AuditLog.target_type == "agent_run",
                    AuditLog.target_id == claim_key,
                ).limit(1)
            )).first()
            if claimed is not None:
                return CapabilityVerdict(False, "绑定审批票据的 claim_key 已被占用（防重放）")
            import json
            from datetime import datetime, timezone
            await audit_repo.insert_audit(session, {
                "event_id": str(getattr(spec, "event_id", "") or None),
                "action": "agent_approval_claim",
                "target_type": "agent_run",
                "target_id": claim_key,
                "occurred_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "before_json": "{}",
                "after_json": json.dumps({
                    "approval_ref": str(getattr(auth, "approval_ref", "") or ""),
                    "actor_ref": str(getattr(auth, "actor_ref", "") or ""),
                }, ensure_ascii=False),
                "actor_ref": str(getattr(auth, "actor_ref", "") or ""),
                "request_id": str(getattr(spec, "request_id", "") or ""),
            })
            await session.commit()
        return CapabilityVerdict(True, "")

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
