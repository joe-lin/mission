"""rules.json 扩展加载器（DB 规则做匹配，rules.json 只提供扩展字段）。

内核确定性：同一份 rules.json + 同一事件，匹配结果恒定。文件热加载（按 mtime），
不联网、不写死 Agent 产品名。
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger("mission.rule_extensions")

_RULES_PATH = Path(__file__).resolve().parents[2] / "rules.json"
_lock = threading.Lock()
_cache: dict[str, Any] = {"mtime": -1.0, "data": {}}


def _load() -> dict:
    try:
        mtime = _RULES_PATH.stat().st_mtime
    except OSError:
        return {"version": 0, "defaults": {}, "rules": []}
    if _cache["mtime"] == mtime:
        return _cache["data"]
    with _lock:
        if _cache["mtime"] == mtime:
            return _cache["data"]
        try:
            data = json.loads(_RULES_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("rules.json 顶层必须是对象")
        except Exception as exc:  # noqa: BLE001
            logger.warning("rules.json 加载失败，使用空扩展: %s", exc)
            data = {"version": 0, "defaults": {}, "rules": []}
        _cache["mtime"] = mtime
        _cache["data"] = data
        return data


def config() -> dict:
    """返回完整配置快照（含 version/defaults/rules）。"""
    d = _load()
    return {
        "version": int(d.get("version") or 0),
        "defaults": dict(d.get("defaults") or {}),
        "rules": [dict(r) for r in (d.get("rules") or []) if isinstance(r, dict)],
    }


def match(source: str, event_type: str) -> dict:
    """按 source + type 找第一条匹配的扩展（types 为空表示匹配所有）。"""
    d = config()
    for rule in d["rules"]:
        if str(rule.get("source") or "") != source:
            continue
        types = rule.get("types") or []
        if types and event_type not in types:
            continue
        return rule
    return {}


def defaults() -> dict:
    return dict(config().get("defaults") or {})


def compute_dedupe_key(row, ext: dict) -> str:
    """按规则生成的合并键；无规则时返回空串（不合并）。"""
    key_tpl = str((ext.get("dedupe") or {}).get("key") or "")
    if not key_tpl:
        return ""
    payload: dict = {}
    if getattr(row, "payload_json", None):
        try:
            parsed = json.loads(row.payload_json)
            if isinstance(parsed, dict):
                payload = parsed
        except (ValueError, TypeError):
            pass
    event_type = str(row.type or "")
    kind = event_type.split(".", 1)[0] if "." in event_type else event_type
    tokens = {
        "source": row.source or "",
        "type": event_type,
        "kind": kind,
        "subject": row.subject or "",
        "repo": str(payload.get("repo") or ""),
        "issue_number": str(payload.get("number") or ""),
        "fingerprint": str(payload.get("fingerprint") or ""),
        "severity": str(payload.get("severity") or ""),
    }
    key = key_tpl
    for k, v in tokens.items():
        key = key.replace("{" + k + "}", v)
    return key if "{" not in key else ""
