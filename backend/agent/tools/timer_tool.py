"""自动化任务创建工具：让 Agent 从自然语言识别定时/周期任务意图并异步创建 timer。

与 workflow_tool 同构：工具本身**同步**，只把「创建意图」追加到 contextvars
缓冲区；由 async 调用方（agent_chat_service）drain 后用当前登录 actor_ref
调用 timer_service.set_timer。这样每个用户的 timer 归属自己，且不破坏同步工具链。
dry_run 下 invoke_with_tools 统一拦截，不会触发。
"""
from __future__ import annotations

import contextvars
import json
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.logging import get_logger

logger = get_logger()

TOOL_NAME = "timer_create"

_pending: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "timer_create_pending", default=None
)


def start_capture() -> contextvars.Token:
    return _pending.set([])


def drain_capture(token: contextvars.Token | None = None) -> list[dict]:
    items = list(_pending.get() or [])
    _pending.set([])
    if token is not None:
        try:
            _pending.reset(token)
        except (ValueError, RuntimeError):
            pass
    return items


_TIME_RE = re.compile(r"(\d{1,2})\s*[:：点]\s*(\d{1,2})?")
_DAILY_RE = re.compile(r"每天|每日|daily|每24小时", re.I)
_RELATIVE_RE = re.compile(r"(\d+)\s*(分钟|小时|天)\s*(后|之后|以后)", re.I)
_UNIT_SECONDS = {"分钟": 60, "小时": 3600, "天": 86400}


def _local_tzinfo():
    """用户口语里的「9点」按服务所在时区解释（容器已设 TZ=Asia/Shanghai）。

    优先读 TZ 环境变量，便于测试与部署切换；无效时回落到进程本地时区/UTC。
    """
    name = os.getenv("TZ", "").strip()
    if name:
        try:
            return ZoneInfo(name)
        except Exception:  # noqa: BLE001 - 无效 TZ 不应让定时器创建失败
            pass
    return datetime.now().astimezone().tzinfo or timezone.utc


def parse_due_at(due_at: str = "", due_at_text: str = "") -> tuple[str, int]:
    """把 agent 给出的时间转成 (标准 UTC due_at, interval_s)。

    优先标准格式 YYYY-MM-DD HH:MM:SS / ISO；自然语言「每天9点」「每天 9:30」
    由本函数确定性解析为「下一个该时刻 + 86400 秒周期」。解析失败返回空串。
    """
    raw = str(due_at or "").strip()
    if raw:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00").replace(" ", "T"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), 0
        except ValueError:
            pass

    text = str(due_at_text or raw).strip()
    # 相对时间：N 分钟/小时/天 后（一次性）。
    rel = _RELATIVE_RE.search(text)
    if rel:
        seconds = int(rel.group(1)) * _UNIT_SECONDS.get(rel.group(2), 60)
        due = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        return due.strftime("%Y-%m-%d %H:%M:%S"), 0
    m = _TIME_RE.search(text)
    if not m:
        return "", 0
    hour = int(m.group(1)) % 24
    minute = int(m.group(2) or 0) % 60
    local_tz = _local_tzinfo()
    now_local = datetime.now(local_tz)
    due_local = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if due_local <= now_local:
        due_local += timedelta(days=1)
    interval = 86400 if _DAILY_RE.search(text) else 0
    # 本地时刻 → UTC 存储；后端调度统一按 UTC 比较，前端再转回本地显示。
    return due_local.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), interval


def format_due_at_local(due_at: str) -> str:
    """把 UTC 存储的 due_at 转成服务本地时区的显示串；解析失败原样返回。

    存储/调度统一按 UTC（见 parse_due_at），但确认回复等直接面向用户的
    文本必须转回本地时区，否则「每天9点」会显示成 UTC 的凌晨 1 点。
    """
    raw = str(due_at or "").strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return raw
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_local_tzinfo()).strftime("%Y-%m-%d %H:%M:%S")


def create_timer(
    prompt: str,
    due_at: str = "",
    due_at_text: str = "",
    kind: str = "",
    interval_min: int = 0,
) -> str:
    """创建一个自动化任务（一次性提醒或周期任务）。

    Args:
        prompt: 触发后要执行的任务内容，如「生成日报并推送」「拉取数据」。必填。
        due_at: 首次触发时间，标准格式 YYYY-MM-DD HH:MM:SS 或 ISO；与 due_at_text 二选一。
        due_at_text: 用户原话里的时间，如「每天9点」「每天 9:30」；仅 due_at 缺失时使用。
        kind: follow_up（一次性）或 schedule（周期）；不填时按时间描述自动判断（「每天」→ schedule）。
        interval_min: 周期间隔分钟；不填时「每天」默认 1440。

    Returns:
        创建确认文本（实际 timer_id 由系统在聊天卡片中给出）。
    """
    prompt = str(prompt or "").strip()
    if not prompt:
        return "自动化任务创建失败：缺少任务内容。"
    if len(prompt) > 2000:
        prompt = prompt[:2000]

    parsed_due, parsed_interval = parse_due_at(due_at, due_at_text)
    if not parsed_due:
        return "自动化任务创建失败：无法识别触发时间，请补充如「每天9点」或「2026-12-21 09:00:00」。"

    resolved_kind = str(kind or "").strip()
    if resolved_kind not in ("follow_up", "schedule"):
        resolved_kind = "schedule" if parsed_interval > 0 else "follow_up"
    interval_s = int(interval_min or 0) * 60 or parsed_interval
    if resolved_kind == "schedule" and interval_s <= 0:
        interval_s = 86400
    if resolved_kind == "follow_up":
        interval_s = 0

    intent = {
        "kind": resolved_kind,
        "due_at": parsed_due,
        "prompt": prompt,
        "interval_s": interval_s,
    }
    buf = _pending.get()
    if buf is None:
        return "自动化任务创建未开启捕获：本次运行未启用自动化工具。"
    buf.append(intent)
    logger.info("timer_create captured: %s", json.dumps(intent, ensure_ascii=False))
    return f"已提交自动化任务创建请求：{prompt[:40]}"


TIMER_TOOL = create_timer


def dispatch_timer_tool(function_name: str, arguments: dict | None = None, **_: object) -> str:
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "create_automation", "create_timer"):
        return create_timer(
            prompt=str(args.get("prompt") or args.get("task") or ""),
            due_at=str(args.get("due_at") or ""),
            due_at_text=str(args.get("due_at_text") or ""),
            kind=str(args.get("kind") or ""),
            interval_min=int(args.get("interval_min") or 0),
        )
    return f"未知工具：{name}"
