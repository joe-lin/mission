"""记忆写入工具：让 Agent 在运行中把长期有用信息写回全局记忆。

设计要点（与文章「Agent 自主读写记忆」对应，但保持我们的 append-only 事实源）：
- 工具本身是**同步**的（chat_agent.run 的 execute_tool_fn 是同步回调），不在这里开 DB 事务；
- 只把「写入意图」追加到 contextvars 隔离的缓冲区，返回确认文本；
- 由 async 调用方（chat_service）在拿到 usage 后用 AsyncSession 真正落库，
  这样既不破坏同步工具链，也保证写入与审计在同一事务语义内。
- dry_run 下 invoke_with_tools 统一拦截，不会触发；guard 通过 manifest 权限控制。
"""
from __future__ import annotations

import contextvars
import json
import uuid
from typing import Any

from app.core.logging import get_logger

logger = get_logger()

TOOL_NAME = "memory_write"
VALID_LAYERS = ("identity", "preference", "fact", "episode")

# 每个 asyncio 任务隔离的写入缓冲；run 结束时 drain。
_pending: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "memory_write_pending", default=None
)


def start_capture() -> contextvars.Token:
    """开始收集本次运行的记忆写入意图，返回 token 供 reset。"""
    return _pending.set([])


def drain_capture(token: contextvars.Token | None = None) -> list[dict]:
    """取出并清空本次运行的写入意图（幂等：重复调用返回空）。"""
    items = list(_pending.get() or [])
    _pending.set([])
    if token is not None:
        try:
            _pending.reset(token)
        except (ValueError, RuntimeError):
            pass
    return items


def remember(
    layer: str,
    text: str,
    *,
    id: str = "",
    tags: list[str] | None = None,
    supersedes: str = "",
) -> str:
    """把长期有用的信息写入全局记忆（跨议题、跨会话持续生效）。

    Args:
        layer: 记忆层级——identity(身份)/preference(用户偏好或纠正)/fact(已确认决策)/episode(近期事件)。
        text: 要长期记住的内容，一句话说清。
        id: 可选稳定标识；同 id 再次写入会覆盖旧条目（用于纠正过时信息）。
        tags: 可选标签，便于后续检索。
        supersedes: 被本条替代的旧条目 id（纠正时填写）。

    Returns:
        写入确认文本。
    """
    layer = str(layer or "").strip()
    text = str(text or "").strip()
    if layer not in VALID_LAYERS:
        return f"记忆写入失败：layer 必须是 {'/'.join(VALID_LAYERS)} 之一。"
    if not text:
        return "记忆写入失败：内容为空。"
    if len(text) > 2000:
        text = text[:2000]

    # MemoryEntry.id 要求 min_length=1；模型调用 memory_write 时 id 是可选的，
    # 未传时生成稳定唯一 id，否则落库会被 pydantic 拒绝（prompt 里模型往往不传 id）。
    entry_id = str(id or "").strip() or f"mem-{uuid.uuid4().hex[:12]}"
    entry = {
        "id": entry_id,
        "layer": layer,
        "text": text,
        "tags": [str(t) for t in (tags or [])][:8],
        "supersedes": str(supersedes or "").strip(),
    }
    buf = _pending.get()
    if buf is None:
        return "记忆写入未开启捕获：本次运行未启用记忆写入。"
    buf.append(entry)
    logger.info("memory_write captured: %s", json.dumps(entry, ensure_ascii=False))
    return f"已记录到记忆（{layer}）：{text[:60]}"


MEMORY_WRITE_TOOL = remember


def dispatch_memory_tool(function_name: str, arguments: dict | None = None, **_: Any) -> str:
    """execute_tool_fn 回调：路由到 remember；未知工具名返回提示。"""
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "remember", "write_memory", "memory_write_tool"):
        return remember(
            layer=str(args.get("layer") or ""),
            text=str(args.get("text") or ""),
            id=str(args.get("id") or ""),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
            supersedes=str(args.get("supersedes") or ""),
        )
    return f"未知工具：{name}"
