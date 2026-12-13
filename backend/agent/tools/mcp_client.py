"""MCP 运行时 client（stdio / http）— 把连接器配置里的 MCP server 变成可调用工具。

设计要点（参考 openworker 的 MCPManager，按 Mission 的 guard 模型简化）：
- 每个 server 的连接在一个专用 asyncio task 里建立并保持，关闭也在同一 task，
  因为 mcp SDK 的 anyio cancel scope 要求 enter/exit 在同一 task。
- lazy 连接：首次调用才连，连接池按 server name 缓存，避免每次工具调用都起进程。
- 密钥解析：配置里只允许 ${ENV_VAR}，读时从 os.environ 解析，绝不落库/回显。
- 同步桥接：Mission 的 dispatcher 是同步函数，用 run_coroutine_threadsafe 回到主 loop。

未安装 mcp SDK 时 import 失败，connector_service 用 _NullMcpManager 降级，
不影响其余功能。
"""
from __future__ import annotations

import asyncio
import os
import re
import tempfile
from contextlib import AsyncExitStack
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

# OpenAI function name 规则：[A-Za-z0-9_-]{1,64}
_NAME_BAD = re.compile(r"[^A-Za-z0-9_-]")
_MAX_NAME = 64


def tool_name(server: str, tool: str) -> str:
    """生成稳定的 MCP 工具名：mcp__<server>__<tool>，超长截断。"""
    base = f"mcp__{_NAME_BAD.sub('_', server)}__{_NAME_BAD.sub('_', tool)}"
    return base[:_MAX_NAME]


def resolve_env(value: Any) -> Any:
    """递归把 ${VAR} 替换为进程环境变量；未设置则保留占位符。"""
    if isinstance(value, str):
        return _REF.sub(lambda m: os.environ.get(m.group(1)) or m.group(0), value)
    if isinstance(value, dict):
        return {k: resolve_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_env(v) for v in value]
    return value


class _Conn:
    def __init__(self, session: ClientSession, tools: list[Any]) -> None:
        self.session = session
        self.tools = tools
        self.shutdown = asyncio.Event()


class MCPManager:
    """管理 MCP server 连接池；配置由调用方从 connector_service 原始配置传入。"""

    def __init__(self) -> None:
        self._conns: dict[str, _Conn] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._configs: dict[str, dict] = {}
        self._stderr: dict[str, str] = {}
        self._lock = asyncio.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def register(self, configs: dict[str, dict]) -> None:
        """注册/更新 MCP server 配置（脱敏前原始值），并剔除已删除的 server。"""
        self._configs = {
            name: item for name, item in configs.items()
            if item.get("enabled", True)
        }
        for name in list(self._conns):
            if name not in self._configs:
                self.close(name)

    def is_connected(self, name: str) -> bool:
        return name in self._conns

    def server_configs(self) -> dict[str, dict]:
        return dict(self._configs)

    async def ensure(self, name: str) -> _Conn:
        async with self._lock:
            if name in self._conns:
                return self._conns[name]
            cfg = self._configs.get(name)
            if cfg is None:
                raise RuntimeError(f"MCP server 未注册或已禁用: {name}")
            ready: asyncio.Future = asyncio.get_running_loop().create_future()
            self._tasks[name] = asyncio.create_task(self._serve(name, cfg, ready))
            conn = await ready
            self._conns[name] = conn
            return conn

    async def list_tools(self, name: str) -> list[dict]:
        conn = await self.ensure(name)
        out = []
        for t in conn.tools:
            out.append({
                "name": getattr(t, "name", ""),
                "description": getattr(t, "description", "") or "",
                "inputSchema": getattr(t, "inputSchema", None) or {
                    "type": "object", "properties": {},
                },
            })
        return out

    async def call_tool(self, name: str, tool: str, arguments: dict | None) -> str:
        conn = await self.ensure(name)
        result = await conn.session.call_tool(tool, resolve_env(arguments or {}))
        texts = []
        for block in getattr(result, "content", None) or []:
            text = getattr(block, "text", None)
            texts.append(text if text is not None else f"[{getattr(block, 'type', 'content')}]")
        body = "\n".join(texts)
        if getattr(result, "isError", False):
            return f"MCP 工具错误: {body or 'unknown'}"
        return body

    def call_tool_sync(self, name: str, tool: str, arguments: dict | None, timeout: float = 60.0) -> str:
        """同步桥接：供 Mission 的同步 dispatcher 调用。"""
        loop = self._loop or asyncio.get_event_loop()
        future = asyncio.run_coroutine_threadsafe(
            self.call_tool(name, tool, arguments), loop
        )
        return future.result(timeout)

    def list_tools_sync(self, name: str, timeout: float = 20.0) -> list[dict]:
        """同步列出 server 的工具；连接失败返回空列表（fail-closed，不暴露详情给模型）。"""
        loop = self._loop or asyncio.get_event_loop()
        try:
            future = asyncio.run_coroutine_threadsafe(self.list_tools(name), loop)
            tools = future.result(timeout)
        except Exception:  # noqa: BLE001 - MCP server 不可用时优雅跳过
            return []
        return [{**t, "server": name, "tool": t["name"], "name": tool_name(name, t["name"])} for t in tools]

    def close(self, name: str) -> None:
        conn = self._conns.pop(name, None)
        if conn is not None:
            conn.shutdown.set()
        task = self._tasks.pop(name, None)
        if task is not None and not task.done():
            task.cancel()

    async def aclose(self) -> None:
        for name in list(self._conns):
            self.close(name)

    # -- per-server lifecycle ---------------------------------------------------
    async def _serve(self, name: str, cfg: dict, ready: asyncio.Future) -> None:
        errfile = None
        try:
            async with AsyncExitStack() as stack:
                transport = str(cfg.get("transport") or "stdio").lower()
                raw = resolve_env(cfg.get("config") or {})
                if transport == "http":
                    url = str(raw.get("url") or "")
                    if not url:
                        raise ValueError(f"MCP server '{name}' 是 http 但未配置 url")
                    read, write, *_ = await stack.enter_async_context(
                        streamable_http_client(url)
                    )
                else:
                    command = str(raw.get("command") or "")
                    if not command:
                        raise ValueError(f"MCP server '{name}' 是 stdio 但未配置 command")
                    params = StdioServerParameters(
                        command=command,
                        args=[str(a) for a in (raw.get("args") or [])],
                        env={str(k): str(v) for k, v in (raw.get("env") or {}).items()} or None,
                        cwd=str(raw.get("cwd")) if raw.get("cwd") else None,
                    )
                    errfile = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
                    read, write = await stack.enter_async_context(
                        stdio_client(params, errlog=errfile)
                    )
                session = await stack.enter_async_context(ClientSession(read, write))
                await session.initialize()
                listed = await session.list_tools()
                conn = _Conn(session, list(listed.tools))
                self._stderr.pop(name, None)
                if not ready.done():
                    ready.set_result(conn)
                await conn.shutdown.wait()
        except Exception as exc:  # noqa: BLE001 - 连接失败传给调用方，不炸全局
            if errfile is not None:
                try:
                    errfile.seek(0)
                    self._stderr[name] = errfile.read()[-1500:]
                except OSError:
                    pass
            if not ready.done():
                ready.set_exception(exc)
        finally:
            if errfile is not None:
                try:
                    errfile.close()
                except OSError:
                    pass
            self._conns.pop(name, None)
            self._tasks.pop(name, None)


_manager: Optional[MCPManager] = None


def get_mcp_manager() -> MCPManager:
    global _manager
    if _manager is None:
        _manager = MCPManager()
    return _manager


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    """在应用启动时把主 loop 记下来，供同步桥接使用。"""
    get_mcp_manager()._loop = loop
