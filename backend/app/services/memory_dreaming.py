"""记忆整理（dreaming）：后台回顾 + 合并重复 + 淘汰过时 + 生成索引。

与文章「dreaming」对应，但保持零新增表：输入/输出都是 global_memory 快照的
entries 数组，由 Worker 走 memory_service.save_memory 追加新版本（append-only）。

规则（保守，宁可少改）：
- 合并：同 layer + 高相似（bigram Jaccard >= 0.8）的条目合并为一条，保留最新 at；
- 淘汰：episode 超 30 天、fact 超 180 天（非 identity/preference）标记 retired；
- 索引：为每个条目生成一行轻量摘要（layer/id/前 40 字），供召回前加载；
- 不改变 identity 层，不删除任何历史（只在新快照里 filtered）。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from app.schemas.memory import LAYER_LABELS, LAYER_WEIGHT

RETIRE_DAYS = {"episode": 30, "fact": 180, "preference": 730, "identity": None}
MAX_INDEX_LINES = 80
# identity 层只接受原文明确陈述（verified=true），推断不得常驻注入上下文。
VERIFIED_ONLY_LAYERS = ("identity",)


def _bigrams(text: str) -> set[str]:
    clean = re.sub(r"\s+", "", (text or "").lower())
    return {clean[i:i + 2] for i in range(len(clean) - 1)} if len(clean) >= 2 else ({clean} if clean else set())


def _similarity(a: dict, b: dict) -> float:
    x, y = _bigrams(a.get("text", "")), _bigrams(b.get("text", ""))
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


def _parse_at(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00").replace(" ", "T"))
    except (ValueError, TypeError):
        return None
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc)


def build_index(entries: list[dict]) -> str:
    """轻量记忆索引：每条目一行，供召回前加载，避免把全文塞进上下文。"""
    lines = []
    for e in entries[:MAX_INDEX_LINES]:
        layer = str(e.get("layer") or "")
        eid = str(e.get("id") or "")
        text = str(e.get("text") or "").replace("\n", " ").strip()
        lines.append(f"{LAYER_LABELS.get(layer, layer)}#{eid}: {text[:40]}")
    return "\n".join(lines)


def dream(entries: list[dict], *, now: datetime | None = None) -> dict:
    """整理条目：返回 {entries, index, merged, retired}。

    不修改入参；identity 层原样保留；同层高相似条目合并。
    """
    now = now or datetime.now(timezone.utc)
    result: list[dict] = []
    merged = 0
    retired = 0

    for raw in entries:
        e = dict(raw)
        layer = str(e.get("layer") or "")
        if layer not in LAYER_WEIGHT:
            continue

        # 淘汰过期条目（identity 永远保留）
        limit = RETIRE_DAYS.get(layer)
        at = _parse_at(e.get("at"))
        if limit and at:
            age = (now - at).total_seconds() / 86400
            if age > limit:
                retired += 1
                continue

        # 同层高相似合并（保留文本更长的，at 取较新）
        duplicate = None
        for i, existing in enumerate(result):
            if existing.get("layer") != layer:
                continue
            if _similarity(existing, e) >= 0.8:
                duplicate = i
                break
        if duplicate is not None:
            existing = result[duplicate]
            if len(str(e.get("text", ""))) > len(str(existing.get("text", ""))):
                existing["text"] = e["text"]
            if str(e.get("at") or "") > str(existing.get("at") or ""):
                existing["at"] = e.get("at") or existing.get("at")
            existing["tags"] = list(dict.fromkeys(
                list(existing.get("tags") or []) + list(e.get("tags") or [])
            ))
            if e.get("supersedes"):
                existing["supersedes"] = e["supersedes"]
            merged += 1
            continue

        result.append(e)

    return {
        "entries": result,
        "index": build_index(result),
        "merged": merged,
        "retired": retired,
    }


def reconcile(
    candidates: list[dict], source_rows: list[dict], existing: list[dict]
) -> dict:
    """Plan A 纠错：回查 L1 原文，过滤无依据的记忆并标记被替代条目。

    规则（保守，宁可少写）：
    - identity 层只接受 verified=true 的候选，推断不进注入上下文；
    - verified=false 的候选必须与 source_audit_id 对应的原文有字符 bigram 交集，
      否则丢弃（无依据的猜测不入库）；
    - 候选与同层既有条目高相似（>=0.8）但文本不同，视为更新：置 supersedes
      指向旧条目 id，并移除旧条目（append-only 快照里只体现为新版）；
    - 候选文本与原文矛盾的粗判：原文包含明确否定词而候选肯定，则丢弃。
    """
    by_audit = {int(r["audit_id"]): r for r in source_rows}
    existing_map = {str(e.get("id") or ""): dict(e) for e in existing}
    result: list[dict] = []
    dropped = 0
    corrected = 0

    for raw in candidates:
        e = dict(raw)
        layer = str(e.get("layer") or "")
        text = str(e.get("text") or "").strip()
        if not text or layer not in LAYER_WEIGHT:
            dropped += 1
            continue
        if layer in VERIFIED_ONLY_LAYERS and not bool(e.get("verified", True)):
            dropped += 1
            continue

        source_raw = str(e.get("source_audit_id") or "")
        try:
            source_id = int(source_raw)
        except (ValueError, TypeError):
            dropped += 1
            continue
        source = by_audit.get(source_id)
        if source is None:
            dropped += 1
            continue

        if not bool(e.get("verified", True)):
            # 推断条目须与原文有字面交集，杜绝凭空生成。
            overlap = _bigrams(text) & _bigrams(source.get("text") or "")
            if not overlap:
                dropped += 1
                continue
            # 原文出现明确否定而候选写成肯定：粗判矛盾，丢弃。
            negative = any(w in str(source.get("text") or "") for w in ("不是", "不要", "别", "never", "not "))
            if negative and not any(w in text for w in ("不是", "不要", "别", "never", "not ")):
                dropped += 1
                continue

        e["at"] = e.get("at") or str(source.get("at") or "")
        e["source_audit_id"] = source_raw
        e.setdefault("verified", True)

        # 同层高相似但文本不同 → 更新并标记 supersedes。
        superseded = ""
        for old in list(existing_map.values()):
            if old.get("layer") != layer:
                continue
            if str(old.get("id") or "") == str(e.get("id") or ""):
                continue
            if _similarity(old, e) >= 0.8 and str(old.get("text") or "") != text:
                superseded = str(old.get("id") or "")
                break
        if superseded:
            e["supersedes"] = superseded
            existing_map.pop(superseded, None)
            corrected += 1

        result.append(e)

    return {"entries": result, "dropped": dropped, "corrected": corrected}
