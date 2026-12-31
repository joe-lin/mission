"""通道注册表：数据驱动启用 + 代码注册扩展。

- 内置适配器：local_event（默认）/ webhook / dingtalk（群机器人，含加签与降级）；
- 配置驱动：settings.notification_channels 决定启用哪些通道及其参数；
- 扩展：register_channel(adapter) 可在启动期注入自定义适配器。
- 内核 event_worker 只依赖本模块与 base 契约，不 import 具体适配器实现。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import settings
from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult

logger = logging.getLogger("mission.channels.registry")

_registry: dict[str, ChannelAdapter] = {}


def register_channel(adapter: ChannelAdapter) -> None:
    """注册/替换一个通道适配器（同名覆盖，便于测试注入与运行时替换）。"""
    if not getattr(adapter, "name", ""):
        raise ValueError("channel adapter requires a name")
    _registry[adapter.name] = adapter


def get(name: str) -> ChannelAdapter | None:
    return _registry.get(name)


def names() -> list[str]:
    return sorted(_registry)


def _load_builtins() -> None:
    # 延迟 import：webhook / dingtalk 适配器含网络能力，仅在注册表初始化时加载。
    from app.channels.local_event import channel as local_event
    from app.channels.webhook import channel as webhook
    from app.channels.dingtalk import channel as dingtalk
    register_channel(local_event)
    register_channel(webhook)
    register_channel(dingtalk)


def configured() -> list[tuple[str, dict[str, Any]]]:
    """返回启用中的 (通道名, 参数)；配置为空时回落到默认站内事件通道。"""
    raw = getattr(settings, "notification_channels", None)
    if isinstance(raw, dict) and raw:
        out: list[tuple[str, dict[str, Any]]] = []
        for name, opts in raw.items():
            if not isinstance(opts, dict) or not opts.get("enabled", True):
                continue
            # enabled 是开关而非适配器参数，下发时不重复传递
            passthrough = {k: v for k, v in opts.items() if k != "enabled"}
            out.append((str(name), passthrough))
        if out:
            return out
    return [("local_event", {})]


async def _audit_delivery(
    *, name: str, message: ChannelMessage, result: DeliveryResult,
    session: AsyncSession | None, actor_ref: str, request_id: str,
    context_id: str = "", approval_id: str = "",
) -> None:
    """每次外发落 outbound_delivery 审计：通道、目标、正文 hash、审批票据、结果。"""
    import hashlib
    import json

    from app.core.logging import utc_stamp
    from app.core.security_audit import record_security_audit

    body = str(getattr(message, "text", "") or "")
    body_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
    detail = {
        "channel": name,
        "target": str(getattr(message, "session_id", "") or getattr(message, "event_id", "") or ""),
        "title": str(getattr(message, "title", "") or ""),
        "body_sha256": body_hash,
        "context_id": context_id,
        "approval_id": approval_id,
        "delivered": bool(result.delivered),
        "error": result.error or "",
        "signed_at": utc_stamp(),
    }
    target_id = f"{name}:{body_hash[:12]}"
    if session is not None:
        try:
            from app.repositories import audit_repo
            await audit_repo.insert_audit(session, {
                "event_id": getattr(message, "event_id", None) or None,
                "action": "outbound_delivery",
                "target_type": "outbound",
                "target_id": target_id,
                "occurred_at": utc_stamp(),
                "before_json": "{}",
                "after_json": json.dumps(detail, ensure_ascii=False),
                "actor_ref": actor_ref or "",
                "request_id": request_id or "",
            })
            await session.flush()
            return
        except Exception:  # noqa: BLE001 - 审计失败回落独立会话或忽略
            pass
    await record_security_audit(
        action="outbound_delivery", target_type="outbound",
        target_id=target_id, detail=detail,
        actor_ref=actor_ref, request_id=request_id,
        event_id=getattr(message, "event_id", None) or None,
    )


async def deliver(
    message: ChannelMessage,
    *,
    channel: str = "",
    targets: list[tuple[str, dict[str, Any]]] | None = None,
    approval_exempt: bool = False,
    session: AsyncSession | None = None,
    actor_ref: str = "",
    request_id: str = "",
) -> list[DeliveryResult]:
    """按配置分发通知；targets 可指定用户级渠道，channel 指定时只投递该通道。

    approval_exempt 仅用于系统向已登录本人发起的「决策确认小卡」：
    这类消息不是业务外发，不以 OutboundPolicy 的 always 正文审批为前提（否则死锁），
    但仍是用户显式绑定渠道 + 一次性签名确认 + 全量 outbound_delivery 审计。
    """
    if not _registry:
        _load_builtins()
    targets = list(targets) if targets is not None else configured()
    if channel:
        targets = [(n, o) for n, o in targets if n == channel]
        if not targets and channel == "local_event":
            # 系统完成通知固定可落站内事件箱，不依赖 NOTIFICATION_CHANNELS 是否启用它；
            # 外部通道（dingtalk / webhook 等）仍须经过下方 OutboundPolicy 审批门禁。
            targets = [("local_event", {})]
    results: list[DeliveryResult] = []
    for name, opts in targets:
        adapter = _registry.get(name)
        if adapter is None:
            results.append(DeliveryResult(name, False, error="unknown_channel"))
            continue
        # P2 ①：外发通道必须先过 OutboundPolicy（正文绑定审批 + scope 校验）
        context_id = ""
        approval_id = ""
        if name != "local_event" and not approval_exempt:
            from app.core.outbound_policy import authorize as authorize_outbound, check as check_outbound
            from app.core.principal import principal_scope

            principal = principal_scope.current()
            if session is None:
                verdict = check_outbound(name, message, principal=principal, approval_granted=False)
            else:
                verdict = await authorize_outbound(
                    session, name, message, actor_ref=actor_ref,
                    request_id=request_id, principal=principal,
                )
            context_id, approval_id = verdict.context_id, verdict.approval_id
            if not verdict.allowed:
                denied = DeliveryResult(
                    name, False,
                    detail={"reason": verdict.reason, "risk": verdict.risk, "context_id": verdict.context_id},
                    error="outbound_policy_denied",
                )
                results.append(denied)
                await _audit_delivery(
                    name=name, message=message, result=denied, session=session,
                    actor_ref=actor_ref, request_id=request_id,
                    context_id=context_id, approval_id=approval_id,
                )
                continue
        try:
            result = await adapter.send(
                message, options=opts, session=session,
                actor_ref=actor_ref, request_id=request_id,
            )
        except Exception as exc:  # noqa: BLE001 - 单通道失败不影响其他通道
            logger.warning("channel %s failed: %s", name, exc)
            result = DeliveryResult(name, False, error=f"{type(exc).__name__}: {exc}")
        results.append(result)
        await _audit_delivery(
            name=name, message=message, result=result, session=session,
            actor_ref=actor_ref, request_id=request_id,
            context_id=context_id, approval_id=approval_id,
        )
    return results
