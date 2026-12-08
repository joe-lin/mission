"""结构回执解析。

Agent 在最后一条回复里可附 ```agent-autoloop 代码块，字段按白名单收敛：
ask / notice / resolve / later / events。解析失败只忽略该块，正文照常返回，
绝不因为格式问题中断一轮对话。mission 的 outbox / event inbox 消费这些字段
属于第二阶段；MVP 只做解析并把结果放进 usage["agent_receipt"] 供审计。
"""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```agent-autoloop\s*(.*?)```", re.DOTALL)

ALLOWED_FIELDS = ("ask", "notice", "resolve", "later", "events", "approval_request")


def parse_receipt(text: str) -> tuple[str, dict[str, Any] | None]:
    """返回 (去掉回执块的正文, 白名单回执)；无块或非法块时回执为 None。"""
    raw = text or ""
    match = _FENCE.search(raw)
    if not match:
        return raw.strip(), None
    cleaned = (raw[:match.start()] + raw[match.end():]).strip()
    try:
        data = json.loads(match.group(1).strip())
    except (ValueError, TypeError):
        return cleaned, None
    if not isinstance(data, dict):
        return cleaned, None
    receipt = {key: data[key] for key in ALLOWED_FIELDS if key in data}
    return cleaned, receipt or None


_TEXT_KEYS = ("result", "text", "output", "content")


def _normalize_usage(raw: Any) -> dict[str, Any]:
    """把 CLI 的 input_tokens/output_tokens 收敛为 mission 的三个规范字段。"""
    if not isinstance(raw, dict):
        return {}
    prompt = raw.get("prompt_tokens", raw.get("input_tokens"))
    completion = raw.get("completion_tokens", raw.get("output_tokens"))
    total = raw.get("total_tokens")
    if prompt is None and completion is None and total is None:
        return {}
    prompt, completion = int(prompt or 0), int(completion or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": int(total) if total is not None else prompt + completion,
    }


def parse_cli_json(stdout: str) -> tuple[str, dict[str, Any] | None, dict[str, Any]] | None:
    """解析 `--output-format json` 的单次结果；非 JSON 输出返回 None 走文本回执块。

    字段名以 CodeBuddy `--output-format json` 的实际返回为准做容错：正文依次尝试
    result/text/output/content，会话 id 尝试 session_id/sessionId。白名单回执仍按
    ALLOWED_FIELDS 收敛，避免 CLI 多返回的字段污染审计。
    """
    raw = (stdout or "").strip()
    if not raw or raw[0] not in "{[":
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    text = ""
    for key in _TEXT_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            text = value.strip()
            break
    session = str(data.get("session_id") or data.get("sessionId") or "")
    receipt = {key: data[key] for key in ALLOWED_FIELDS if key in data}
    return text, receipt or None, {
        "session": session, "usage": _normalize_usage(data.get("usage")),
    }
