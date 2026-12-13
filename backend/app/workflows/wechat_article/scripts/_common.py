"""公众号发布工作流桥接脚本公共工具（stdin JSON → stdout JSON）。"""
from __future__ import annotations

import json
import re
import sys
from typing import Any


def read_input() -> dict[str, Any]:
    raw = sys.stdin.read() or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"stdin 不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("stdin JSON 必须是对象")
    return data


def emit(data: dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False))


def upstream_json(data: dict[str, Any], key: str, default: Any = None) -> Any:
    """读取上游节点输出；Mission 把节点输出作为字符串传入。"""
    value = data.get(key, default)
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def extract_title(text: str, fallback: str = "未命名选题") -> str:
    """从文案 Markdown 里取一级标题；无标题则取首个非空行。"""
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            if title:
                return title
    for line in (text or "").splitlines():
        stripped = line.strip().lstrip("#*-> ").strip()
        if stripped:
            return stripped[:80]
    return fallback
