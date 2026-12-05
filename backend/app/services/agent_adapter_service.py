"""Agent 后端适配器的运行时配置（零新增表：事实源 = audit_log append-only 快照）。

优先级：内置 preset ← settings.AGENT_ADAPTERS ← 快照覆盖；
agent → adapter 绑定同理（settings.AGENT_ADAPTER_BINDINGS ← 快照绑定）。
未配置绑定时全部走原 SDK 调用链，零行为变化。
"""
from __future__ import annotations

import re
from typing import Any

import settings
from agent.adapters import registry
from agent.runtime.contracts import AgentRunError, RunMode
from app.core.errors import ValidationError
from app.repositories import chat_repo

SNAPSHOT_KIND = "agent_adapter"
_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


async def _state(session) -> tuple[dict[str, dict], dict[str, str]]:
    row = await chat_repo.latest_catalog_snapshot(session, SNAPSHOT_KIND)
    data = chat_repo.payload(row) if row is not None else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    config = items[0] if items and isinstance(items[0], dict) else {}
    adapters = config.get("adapters")
    bindings = config.get("bindings")
    return (
        adapters if isinstance(adapters, dict) else {},
        bindings if isinstance(bindings, dict) else {},
    )


async def _save(
    session, adapters: dict[str, dict], bindings: dict[str, str],
    *, actor_ref: str = "", request_id: str = "",
) -> None:
    await chat_repo.insert_catalog_snapshot(
        session, SNAPSHOT_KIND,
        [{"adapters": adapters, "bindings": bindings}],
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()


def _settings_adapters() -> dict:
    raw = getattr(settings, "agent_adapters", None)
    return raw if isinstance(raw, dict) else {}


def _settings_bindings() -> dict:
    raw = getattr(settings, "agent_adapter_bindings", None)
    return raw if isinstance(raw, dict) else {}


def _config(name: str, overrides: dict) -> dict[str, Any]:
    return registry.merge(name, _settings_adapters().get(name), overrides.get(name))


async def list_view(session) -> dict[str, Any]:
    overrides, bindings = await _state(session)
    env = _settings_adapters()
    names = sorted(set(registry.names()) | set(env) | set(overrides))
    items: list[dict[str, Any]] = []
    for name in names:
        cfg = _config(name, overrides)
        items.append({
            "name": name,
            "kind": str(cfg.get("kind") or "command"),
            "enabled": bool(cfg.get("enabled", True)),
            "program": str(cfg.get("program") or ""),
            "command": str(cfg.get("command") or ""),
            "resume": str(cfg.get("resume") or ""),
            "timeout_s": int(cfg.get("timeout_s") or 600),
            "cwd": str(cfg.get("cwd") or ""),
            "access": str(cfg.get("access") or "read"),
            "link": str(cfg.get("link") or ""),
            "builtin": name in registry.names(),
            "configured": name in env or name in overrides,
            "source": "override" if name in overrides else ("settings" if name in env else "builtin"),
            "check": registry.check(name, cfg) or "",
        })
    return {
        "adapters": items,
        "bindings": {**_settings_bindings(), **bindings},
    }


async def save_adapter(session, body, *, actor_ref: str = "", request_id: str = "") -> dict:
    name = str(body.name or "").strip()
    if not _NAME_RE.fullmatch(name):
        raise ValidationError("adapter 名称仅允许字母、数字、下划线与连字符（1-40 字）")
    cfg = body.model_dump(exclude={"actor_ref", "request_id"})
    cfg["name"] = name
    try:
        registry.build(registry.merge(name, cfg))
    except AgentRunError as exc:
        raise ValidationError(str(exc)) from exc
    adapters, bindings = await _state(session)
    adapters[name] = {k: v for k, v in cfg.items() if k != "name"}
    await _save(session, adapters, bindings, actor_ref=actor_ref, request_id=request_id)
    view = await list_view(session)
    return next((item for item in view["adapters"] if item["name"] == name), {})


async def delete_adapter(
    session, name: str, *, actor_ref: str = "", request_id: str = ""
) -> bool:
    adapters, bindings = await _state(session)
    if name not in adapters:
        return False
    adapters.pop(name)
    for agent_id, bound in list(bindings.items()):
        if bound == name:
            bindings.pop(agent_id)
    await _save(session, adapters, bindings, actor_ref=actor_ref, request_id=request_id)
    return True


async def bind(
    session, agent_id: str, adapter_id: str, *,
    actor_ref: str = "", request_id: str = "",
) -> dict[str, str]:
    adapter_id = str(adapter_id or "").strip()
    if adapter_id and not registry.is_sdk(adapter_id):
        known = {
            str(item["name"]): bool(item["enabled"])
            for item in (await list_view(session))["adapters"]
        }
        if adapter_id not in known:
            raise ValidationError(f"未知 agent adapter: {adapter_id}")
        if not known[adapter_id]:
            raise ValidationError(f"agent adapter 已停用: {adapter_id}")
    adapters, bindings = await _state(session)
    key = str(agent_id or "default").strip() or "default"
    if adapter_id and not registry.is_sdk(adapter_id):
        bindings[key] = adapter_id
    else:
        bindings.pop(key, None)
    await _save(session, adapters, bindings, actor_ref=actor_ref, request_id=request_id)
    return {**_settings_bindings(), **bindings}


async def resolve(session, agent_id: str) -> tuple[str, dict[str, Any]]:
    """返回 (adapter 名, 合并配置)；未绑定 / SDK / 停用时返回 ("", {})。"""
    overrides, bindings = await _state(session)
    env_bindings = _settings_bindings()
    name = (
        bindings.get(agent_id) or env_bindings.get(agent_id)
        or bindings.get("default") or env_bindings.get("default") or ""
    )
    if registry.is_sdk(name):
        return "", {}
    cfg = _config(name, overrides)
    if not cfg.get("enabled", True):
        return "", {}
    return name, cfg


async def preview(
    session, name: str, prompt: str, *, mode: str = "dry_run",
    session_id: str = "",
) -> dict[str, Any]:
    overrides, _ = await _state(session)
    cfg = _config(name, overrides)
    reply, usage, receipt = registry.run(
        name, prompt, mode=mode, session_id=session_id, config=cfg,
    )
    return {
        "name": name, "mode": mode,
        "command": registry.preview_command(name, prompt, session_id=session_id, config=cfg),
        "reply": reply, "receipt": receipt, "usage": usage,
    }


def invoke_sync(
    name: str, prompt: str, *, mode: RunMode = RunMode.LIVE,
    session_id: str = "", config: dict[str, Any] | None = None,
) -> tuple[str, dict, dict]:
    """同步执行入口，供 LLMService 放进线程池；配置由调用方（已 resolve）传入。"""
    return registry.run(
        name, prompt, mode=mode.value if isinstance(mode, RunMode) else str(mode),
        session_id=session_id, config=config,
    )
