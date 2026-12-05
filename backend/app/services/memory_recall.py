"""分层记忆与相关性召回（阶段一最小试点；零新增表、零新增依赖）。

分层信息写在 global_memory 配置行的 after_json.entries 里，物理仍只有
audit_log 一张 append-only 表。召回为纯 Python 实现：字符 bigram Jaccard
+ 层级权重 + 时间衰减 + 字符预算，不引入向量库。

向后兼容：没有 entries 的老快照按原 text 原样返回；空记忆返回空串，
保证旧 prompt 逐字不变。
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from app.schemas.memory import LAYER_LABELS, LAYER_WEIGHT, HALF_LIFE_DAYS, MAX_MEMORY_CHARS

IDENTITY_CHARS = 600


def _bigrams(text: str) -> set[str]:
    clean = re.sub(r"\s+", "", text or "")
    if len(clean) < 2:
        return {clean} if clean else set()
    return {clean[i:i + 2] for i in range(len(clean) - 1)}


def _parse_at(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def normalize_entries(raw) -> list[dict]:
    """规范化并过滤非法条目，容忍脏数据。"""
    out: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        layer = str(item.get("layer") or "")
        text = str(item.get("text") or "").strip()
        if layer not in LAYER_WEIGHT or not text:
            continue
        entry = {
            "id": str(item.get("id") or f"{layer}-{len(out) + 1}"),
            "layer": layer,
            "text": text,
            "tags": [str(t) for t in item.get("tags", [])]
            if isinstance(item.get("tags"), list) else [],
            "at": str(item.get("at") or ""),
        }
        if item.get("supersedes"):
            entry["supersedes"] = str(item["supersedes"])
        out.append(entry)
    return out


def score_entry(entry: dict, query: str, now: datetime | None = None) -> float:
    """字符 bigram Jaccard × 层级权重 × 时间衰减；无 query 时为 0。"""
    q = _bigrams(query)
    if not q:
        return 0.0
    b = _bigrams(entry["text"] + "".join(entry.get("tags") or []))
    if not b:
        return 0.0
    overlap = len(q & b) / len(q | b)
    half_life = HALF_LIFE_DAYS.get(entry["layer"])
    at = _parse_at(entry.get("at"))
    decay = 1.0
    if half_life and at:
        now = now or datetime.now(timezone.utc)
        age_days = max(0.0, (now - at).total_seconds() / 86400)
        decay = math.exp(-age_days / half_life)
    return LAYER_WEIGHT.get(entry["layer"], 0.5) * overlap * decay


def flatten(entries) -> str:
    """把分层条目投影为兼容纯文本（供老客户端 GET 展示）。"""
    lines = [
        f"[{LAYER_LABELS[e['layer']]}] {e['text']}"
        for e in normalize_entries(entries)
    ]
    return "\n".join(lines)[:MAX_MEMORY_CHARS]


def build_block(entries, query: str = "", *, max_chars: int = MAX_MEMORY_CHARS,
                now: datetime | None = None) -> str:
    """按相关性召回分层条目，返回受字符预算约束的纯文本块。

    identity 层无条件入选并有独立上限；其余层按 score 降序填充。
    """
    items = normalize_entries(entries)
    if not items:
        return ""
    now = now or datetime.now(timezone.utc)
    ranked: list[tuple[float, dict]] = []
    for entry in items:
        if entry["layer"] == "identity":
            ranked.append((float("inf"), entry))
        else:
            score = score_entry(entry, query, now)
            if score > 0:
                ranked.append((score, entry))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))

    lines: list[str] = []
    used = 0
    for _, entry in ranked:
        text = entry["text"][:IDENTITY_CHARS] if entry["layer"] == "identity" else entry["text"]
        line = f"[{LAYER_LABELS[entry['layer']]}] {text}"
        cost = len(line) + (1 if lines else 0)
        if used + cost > max_chars:
            continue
        lines.append(line)
        used += cost
    return "\n".join(lines)
