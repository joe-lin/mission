"""连接器目录：聚合现有通道/事件源/钉钉 Stream 能力 + 自定义 MCP 配置。

设计（参考 openworker）：
- 内置连接器用声明式 descriptor（事实源在此，零新增表）；密钥只放 env，不落库。
- 状态分层：configured（凭据/开关已配置）与 live（运行时在线）分离，UI 用统一状态。
- 自定义 MCP 是 MD 风格配置（stdio/http），存 audit_log 的 app_config（append-only），
  密钥字段一律以 ${VAR} 引用 env，明文不入库、API 回传脱敏。
"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import settings as app_settings

from app.core.errors import ValidationError
from app.repositories import chat_repo

_MCP_CONFIG_KEY = "custom_mcp"
_SECRET_RE = re.compile(r"(token|secret|password|key|authorization)", re.I)
_PLACEHOLDER = "••••••（已隐藏，请用 ${ENV_VAR} 引用）"


@dataclass
class ConnectorDescriptor:
    name: str
    title: str
    icon: str
    blurb: str
    category: str = "内置"
    two_way: bool = False
    setup_hint: str = ""


# 内置连接器：把 mission 现有的通知通道 / 事件源 / 钉钉 Stream 映射为连接器目录。
# 状态由 _builtin_state() 按 settings + 运行时状态计算，配置仍走 .env（密钥禁止落库）。
_BUILTINS: list[ConnectorDescriptor] = [
    ConnectorDescriptor(
        name="dingtalk", title="DingTalk", icon="🐦",
        blurb="钉钉 Stream 企业机器人（双向收发消息、审批闸门）",
        two_way=True,
        setup_hint="在 .env 配置 DINGTALK_STREAM_ENABLED / DINGTALK_CLIENT_ID / DINGTALK_CLIENT_SECRET",
    ),
    ConnectorDescriptor(
        name="dingtalk_robot", title="DingTalk Robot", icon="📣",
        blurb="钉钉群机器人 webhook（单向通知：事件、工作流进度）",
        setup_hint="在 .env 的 NOTIFICATION_CHANNELS 中配置 dingtalk.webhook / secret",
    ),
    ConnectorDescriptor(
        name="github", title="GitHub", icon="🐙",
        blurb="GitHub Webhook 事件源（issues / PR）+ 处理结果回写评论",
        two_way=True,
        setup_hint="在 .env 的 EVENT_SOURCES 配置 github.secret / repos，并设置 GITHUB_TOKEN",
    ),
    ConnectorDescriptor(
        name="webhook", title="Webhook", icon="🌐",
        blurb="通用 Webhook：入站事件源 + 出站通知通道",
        setup_hint="在 .env 的 EVENT_SOURCES / NOTIFICATION_CHANNELS 配置 webhook.url / token",
    ),
    ConnectorDescriptor(
        name="local_event", title="Local Event", icon="📥",
        blurb="站内事件通道（零配置，默认启用）",
        setup_hint="无需配置，默认启用",
    ),
]


def _redact(value: Any) -> Any:
    """脱敏：含 secret/token/key 的配置值打码，${VAR} 引用保留。"""
    if isinstance(value, dict):
        return {
            k: (v if isinstance(v, str) and v.startswith("${") and v.endswith("}")
                else _PLACEHOLDER if isinstance(v, str) and v and _SECRET_RE.search(k)
                else _redact(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _assert_no_plaintext_secret(value: Any, path: str = "") -> None:
    """保存前拒绝明文密钥：敏感字段只能是 ${ENV_VAR} 引用，绝不落库。"""
    if isinstance(value, dict):
        for k, v in value.items():
            child = f"{path}.{k}" if path else str(k)
            _assert_no_plaintext_secret(v, child)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _assert_no_plaintext_secret(v, f"{path}[{i}]")
    elif isinstance(value, str) and value and _SECRET_RE.search(path):
        if not (value.startswith("${") and value.endswith("}")):
            raise ValidationError(
                f"配置项 {path} 是敏感字段，必须使用 ${{ENV_VAR}} 引用环境变量，禁止明文写入"
            )


async def _dingtalk_shared_state(session) -> dict:
    """读取 worker 写入 service_heartbeat 的钉钉状态（兼容旧 audit_log.app_config 行）。

    心跳超过 STATUS_STALE_S 未更新即视为失效（worker 崩溃/退出），
    避免 API 一直显示旧 connected 快照。读取异常时返回空 dict 让调用方回退本地状态。
    """
    try:
        from app.repositories import chat_repo, heartbeat_repo
        from app.services.dingtalk_stream import STATUS_STALE_S, STATUS_TARGET_ID

        data = await heartbeat_repo.latest_heartbeat(session, STATUS_TARGET_ID)
        if data is None:
            row = await chat_repo.latest_app_config(session, STATUS_TARGET_ID)
            data = chat_repo.payload(row) if row is not None else {}
        if not data:
            return {}
        published_at = float(data.get("published_at") or 0)
        if time.time() - published_at > STATUS_STALE_S:
            return {"state": "stale", "running": False, "last_error": "状态心跳已过期"}
        return data
    except Exception:  # noqa: BLE001 - 共享状态不可用时回退本进程单例
        return {}


async def _builtin_state(name: str, session=None) -> dict:
    """返回 {configured, live, status, detail}。configured=已配置，live=运行时在线。"""
    chans = getattr(app_settings, "notification_channels", {}) or {}
    sources = getattr(app_settings, "event_sources", {}) or {}
    configured = False
    detail = ""
    live = False

    if name == "dingtalk":
        configured = bool(app_settings.dingtalk_stream_enabled
                          and app_settings.dingtalk_client_id
                          and app_settings.dingtalk_client_secret)
        # 优先读 worker 发布的共享状态（跨进程）；无共享状态时回退本进程单例。
        st = await _dingtalk_shared_state(session) if session is not None else {}
        if not st:
            try:
                from app.services import dingtalk_stream
                st = dingtalk_stream.client.status or {}
            except Exception:
                st = {}
        live = bool(st.get("running") and st.get("state") == "connected")
        detail = str(st.get("state") or "")
        if st.get("last_error"):
            detail = f"{detail}: {st['last_error']}".strip(": ")
    elif name == "dingtalk_robot":
        cfg = chans.get("dingtalk") or {}
        configured = bool(cfg.get("enabled") and cfg.get("webhook"))
    elif name == "github":
        gc = sources.get("github") or {}
        configured = bool(gc.get("enabled") and gc.get("secret") and gc.get("repos"))
        detail = "回写已配置" if app_settings.github_token else "未配置回写 Token"
    elif name == "webhook":
        wc = sources.get("webhook") or {}
        cc = chans.get("webhook") or {}
        configured = bool(wc.get("enabled") or cc.get("enabled"))
    elif name == "local_event":
        configured = bool((chans.get("local_event") or {}).get("enabled", True))
        live = configured

    status = "online" if live else ("ready" if configured else "offline")
    return {
        "configured": configured, "live": live, "status": status,
        "detail": detail, "managed_by": "env",
    }


async def list_connectors(session) -> dict:
    """聚合内置连接器 + 自定义 MCP，返回分组所需的所有字段。"""
    builtins = []
    for d in _BUILTINS:
        row = asdict(d)
        row["kind"] = "builtin"
        row.update(await _builtin_state(d.name, session))
        builtins.append(row)

    mcp_rows = await list_custom_mcp(session)
    return {
        "builtins": builtins,
        "custom_mcp": mcp_rows,
        "total": len(builtins) + len(mcp_rows),
        "connected": len([b for b in builtins if b["configured"]])
                     + len([m for m in mcp_rows if m.get("enabled")]),
    }


async def _read_mcp_config(session) -> dict:
    row = await chat_repo.latest_app_config(session, _MCP_CONFIG_KEY)
    if row is None:
        return {}
    data = chat_repo.payload(row)
    items = data.get("items") or []
    return {str(i.get("name") or ""): i for i in items if isinstance(i, dict) and i.get("name")}


async def read_mcp_config_raw(session) -> dict:
    """供 MCP client 启动注册用：读取脱敏前的原始配置（含 ${ENV_VAR} 引用）。"""
    return await _read_mcp_config(session)


async def refresh_mcp_manager(session) -> None:
    """保存/删除后更新 MCP manager 的 server 配置。"""
    try:
        from agent.tools.mcp_client import get_mcp_manager
        get_mcp_manager().register(await _read_mcp_config(session))
    except ImportError:
        pass


async def test_mcp(session, name: str) -> dict:
    """真实连接探测：列出工具；失败返回可读原因（不含密钥）。"""
    cfg = await _read_mcp_config(session)
    item = cfg.get(name)
    if item is None:
        return {"ok": False, "name": name, "error": "MCP server 不存在"}
    try:
        from agent.tools.mcp_client import get_mcp_manager
        manager = get_mcp_manager()
        manager.register(cfg)
        await manager.close(name)
        tools = await manager.list_tools(name)
        return {
            "ok": True, "name": name,
            "tools": [{"name": t["name"], "description": t["description"]} for t in tools],
        }
    except ImportError:
        return {"ok": False, "name": name, "error": "MCP SDK 未安装（pip install 'mcp>=2'）"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "name": name, "error": f"{type(exc).__name__}: {exc}"}


async def list_custom_mcp(session) -> list[dict]:
    cfg = await _read_mcp_config(session)
    manager = _get_mcp_manager()
    out = []
    for name, item in cfg.items():
        row = dict(item)
        row["name"] = name
        row["config"] = _redact(item.get("config") or {})
        row["status"] = "ready" if item.get("enabled", True) else "offline"
        row["live"] = bool(item.get("enabled", True) and manager.is_connected(name))
        out.append(row)
    return out


def _get_mcp_manager():
    """延迟导入 MCP manager（mcp SDK 为可选依赖，未安装时不可用）。"""
    try:
        from agent.tools.mcp_client import get_mcp_manager
        return get_mcp_manager()
    except ImportError:
        return _NullMcpManager()


class _NullMcpManager:
    """MCP SDK 缺失时的空实现，保证连接器列表不崩。"""
    def is_connected(self, name: str) -> bool:
        return False
    async def test(self, item: dict) -> dict:
        return {"ok": False, "error": "MCP SDK 未安装（pip install 'mcp>=2'）"}


async def save_custom_mcp(session, name: str, body: dict, *, actor_ref: str = "", request_id: str = "") -> dict:
    """新增/覆盖一个自定义 MCP server（append-only 配置行）。"""
    _assert_no_plaintext_secret(body.get("config") or {})
    cfg = await _read_mcp_config(session)
    item = {
        "name": name,
        "transport": str(body.get("transport") or "stdio"),
        "enabled": bool(body.get("enabled", True)),
        "description": str(body.get("description") or ""),
        "config": body.get("config") or {},
    }
    cfg[name] = item
    await chat_repo.insert_app_config(
        session, _MCP_CONFIG_KEY,
        {"action": "custom_mcp", "items": list(cfg.values())},
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return {**item, "config": _redact(item["config"]), "status": "ready" if item["enabled"] else "offline", "live": False}


async def delete_custom_mcp(session, name: str, *, actor_ref: str = "", request_id: str = "") -> bool:
    cfg = await _read_mcp_config(session)
    if name not in cfg:
        return False
    cfg.pop(name, None)
    await chat_repo.insert_app_config(
        session, _MCP_CONFIG_KEY,
        {"action": "custom_mcp", "items": list(cfg.values())},
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return True
