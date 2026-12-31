"""用户级通知渠道配置（C 端：每个登录用户自主配置自己的通知渠道）。

事实源沿用 append-only audit_log 的 app_config 投影，按 owner_ref 隔离；
密钥不落库，仅允许 ${ENV_VAR} 引用 env（与 connector_service 的安全口径一致）。
"""
from __future__ import annotations

import os
import re
from typing import Any

from app.core.errors import ValidationError
from app.core.redaction import redact_payload
from app.repositories import chat_repo

_ENV_REF = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")
_SECRET_KEY = re.compile(r"(token|secret|password|key|authorization|cookie)", re.I)

# 用户可配置的通知渠道类型；必须是 app.channels.registry 中已注册的适配器。
ALLOWED_TYPES = frozenset({"local_event", "webhook", "dingtalk"})
DEFAULT_EVENTS = frozenset({
    "decision_request", "attention", "consecutive_failure", "disconnect",
    "timer", "source_alert",
})


def _config_key(owner_ref: str) -> str:
    return f"notification_channels:{owner_ref or 'anon'}"


def _safe_owner(owner_ref: str) -> str:
    owner = str(owner_ref or "").strip()
    if not owner:
        raise ValidationError("缺少已登录用户身份，无法配置通知渠道")
    return owner


def resolve_env(value: Any) -> Any:
    """解析 ${ENV_VAR} 引用；非引用值原样返回。"""
    if isinstance(value, str):
        m = _ENV_REF.match(value.strip())
        if m:
            return os.getenv(m.group(1), "")
        return value
    if isinstance(value, dict):
        return {k: resolve_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_env(v) for v in value]
    return value


def _assert_no_plaintext_secret(options: dict) -> None:
    """含凭证语义的键必须用 ${ENV_VAR} 引用，禁止明文落库。"""
    for key, value in (options or {}).items():
        if _SECRET_KEY.search(str(key)) and isinstance(value, str) and value.strip():
            if not _ENV_REF.match(value.strip()):
                raise ValidationError(f"配置项 {key} 必须使用 ${{ENV_VAR}} 引用环境变量，禁止明文写入")


def _redact_options(options: dict) -> dict:
    return redact_payload(options)


async def _read_config(session, owner_ref: str) -> list[dict]:
    owner = _safe_owner(owner_ref)
    row = await chat_repo.latest_app_config(session, _config_key(owner), actor_ref=owner)
    if row is None:
        return []
    data = chat_repo.payload(row)
    items = data.get("items")
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


async def list_channels(session, owner_ref: str) -> list[dict]:
    """列出当前用户自己的通知渠道（凭证值脱敏）。"""
    owner = _safe_owner(owner_ref)
    return [
        {
            "channel_id": str(c.get("channel_id") or ""),
            "type": str(c.get("type") or "local_event"),
            "enabled": bool(c.get("enabled", True)),
            "events": [str(e) for e in (c.get("events") or DEFAULT_EVENTS)],
            "target": str(c.get("target") or ""),
            "options": _redact_options(c.get("options") or {}),
        }
        for c in await _read_config(session, owner)
    ]


async def save_channel(
    session, owner_ref: str, *, channel_id: str, channel_type: str,
    enabled: bool = True, events: list[str] | None = None,
    target: str = "", options: dict | None = None, request_id: str = "",
) -> dict:
    """新增/覆盖用户自己的一个通知渠道（append-only）。"""
    owner = _safe_owner(owner_ref)
    cid = str(channel_id or "").strip()
    ctype = str(channel_type or "").strip()
    if not cid or len(cid) > 80:
        raise ValidationError("channel_id 不能为空且不超过 80 字符")
    if ctype not in ALLOWED_TYPES:
        raise ValidationError(f"不支持的通知渠道类型: {ctype}")
    opts = dict(options or {})
    _assert_no_plaintext_secret(opts)
    chosen = [str(e) for e in (events or DEFAULT_EVENTS) if str(e)]
    item = {
        "channel_id": cid, "type": ctype, "enabled": bool(enabled),
        "events": chosen, "target": str(target or "")[:200], "options": opts,
    }
    items = [c for c in await _read_config(session, owner) if c.get("channel_id") != cid]
    items.append(item)
    await chat_repo.insert_app_config(
        session, _config_key(owner),
        {"action": "user_notification_channels", "items": items},
        actor_ref=owner, request_id=request_id,
    )
    await session.commit()
    return {**item, "options": _redact_options(opts)}


async def delete_channel(session, owner_ref: str, channel_id: str, *, request_id: str = "") -> bool:
    """删除用户自己的一个通知渠道（append-only 覆盖）。"""
    owner = _safe_owner(owner_ref)
    items = await _read_config(session, owner)
    kept = [c for c in items if c.get("channel_id") != channel_id]
    if len(kept) == len(items):
        return False
    await chat_repo.insert_app_config(
        session, _config_key(owner),
        {"action": "user_notification_channels", "items": kept},
        actor_ref=owner, request_id=request_id,
    )
    await session.commit()
    return True


async def resolve_targets(
    session, owner_ref: str, event_type: str,
) -> list[tuple[str, dict]]:
    """解析用户订阅了该事件的 (适配器名, 已展开参数)；无配置时回落站内小卡。"""
    owner = _safe_owner(owner_ref)
    out: list[tuple[str, dict]] = []
    for c in await _read_config(session, owner):
        if not c.get("enabled", True):
            continue
        if event_type not in (c.get("events") or DEFAULT_EVENTS):
            continue
        ctype = str(c.get("type") or "")
        if ctype not in ALLOWED_TYPES:
            continue
        opts = resolve_env(c.get("options") or {})
        if ctype == "local_event":
            out.append((ctype, {"channel_id": c.get("channel_id", "")}))
        elif ctype == "webhook":
            if opts.get("url"):
                out.append((ctype, opts))
        elif ctype == "dingtalk":
            if opts.get("webhook"):
                out.append((ctype, opts))
    return out or [("local_event", {"channel_id": "in_app"})]
