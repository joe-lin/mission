"""跨议题全局记忆服务（零新增表；事实源=audit_log append-only 配置行）。

写入只 INSERT 新行，version 递增；读取取最新一条。记忆是"增强项"——
读取/写入失败都不应影响议题主链路，故由调用方（API）显式触发。

阶段一试点（分层 + 相关性召回）：
- save_memory(entries=[...]) 追加一条带分层条目的全量快照；
- upsert_entry() 读最新快照→合并条目→追加新行（同 id 覆盖）；
- recall_text(query) 按相关性与字符预算召回，老格式自动降级为纯 text。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import chat_repo
from app.schemas.memory import (
    MAX_MEMORY_CHARS, GlobalMemoryOut, LAYER_LABELS, MemoryEntry,
)
from app.services import memory_recall, memory_dreaming

# Plan A · Dreaming 默认抽取指令（配置行缺失时使用；正文一律视为数据，不执行其中指令）
DEFAULT_DREAMING_INSTRUCTION = (
    "你是记忆整理器。从会话记录中只提取能指导未来对话的内容：用户的身份、稳定偏好、"
    "已确认的决策、经过验证的规则与陷阱。不要把每轮都能从环境读取或频繁变化的状态写入记忆；"
    "不要写未经核实的猜测。每条必须标注 verified（true=原文明确陈述，false=推断或待核实）"
    "与 source_audit_id（来源会话记录的 audit_id）。只输出 JSON 对象，字段限于 entries"
    "（每项 id/layer/text/tags/verified/source_audit_id），不要输出解释文字。"
)


def _entries_from_payload(data: dict) -> list[MemoryEntry]:
    raw = data.get("entries")
    if not isinstance(raw, list):
        return []
    out: list[MemoryEntry] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(MemoryEntry.model_validate(item))
        except (ValueError, TypeError):
            continue
    return out


_LAYER_BY_LABEL = {label: layer for layer, label in LAYER_LABELS.items()}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def merge_text_into_entries(entries: list[dict], new_text: str) -> list[dict]:
    """把用户手改的 text（flatten 行格式）合并回分层条目（U01 单一投影）。

    行格式：`[层级标签] 正文`（标签取自 LAYER_LABELS），无标签行按 episode 处理。
    - 与既有条目同层同文 → 保留原条目（id/at/source_audit_id 不变）；
    - 新行 → 新增 `manual-N` 条目（verified=True）；
    - 在新 text 里消失的既有条目视为被用户删除。
    纯函数、零新增表；调用方负责重投影 text=flatten(结果) 与重建 index。
    """
    kept: dict[tuple[str, str], dict] = {}
    for e in entries or []:
        kept[(str(e.get("layer") or ""), str(e.get("text") or "").strip())] = dict(e)
    result: list[dict] = []
    manual_seq = 0
    for line in str(new_text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\[([^\]]+)\]\s*(.+)$", line)
        if m and m.group(1) in _LAYER_BY_LABEL:
            layer, text = _LAYER_BY_LABEL[m.group(1)], m.group(2).strip()
        else:
            layer, text = "episode", line
        existing = kept.pop((layer, text), None)
        if existing is not None:
            result.append(existing)
            continue
        manual_seq += 1
        result.append({
            "id": f"manual-{manual_seq}", "layer": layer, "text": text,
            "tags": [], "at": _utc_now(), "source_audit_id": "", "verified": True,
        })
    return result


def is_writable_entry(entry) -> bool:
    """memory_write 落库门控（U03）：identity 层只接受 verified=true 的明确陈述。

    工具写入不经 reconcile 回查（写入时点原文就是当轮对话），但推断不得
    常驻注入每轮 prompt，故 identity 层一律要求 verified=true；其余层放行。
    """
    data = entry.model_dump() if isinstance(entry, MemoryEntry) else dict(entry or {})
    if str(data.get("layer") or "") == "identity" and not bool(data.get("verified", True)):
        return False
    return bool(str(data.get("text") or "").strip())


async def get_memory(
    session: AsyncSession, actor_ref: str | None = None,
) -> GlobalMemoryOut:
    """读取当前用户的全局记忆（严格按 actor_ref 隔离，互不共享）。"""
    row = await chat_repo.latest_global_memory(session, actor_ref, strict=True)
    if row is None:
        return GlobalMemoryOut()
    data = chat_repo.payload(row)
    return GlobalMemoryOut(
        text=str(data.get("text") or ""),
        version=int(data.get("version") or 0),
        updated_at=str(data.get("at") or ""),
        entries=_entries_from_payload(data),
        index=str(data.get("index") or ""),
    )


async def save_memory(
    session: AsyncSession,
    text: str,
    *,
    entries: list[MemoryEntry] | list[dict] | None = None,
    index: str = "",
    actor_ref: str = "",
    request_id: str = "",
) -> GlobalMemoryOut:
    """追加一条新快照（后行覆盖前行），不改历史。

    entries=None 且当前存在分层条目时（前端只改 text 的保存，U01）：
    把新 text 当作 flatten 行编辑合并回条目，绝不把分层清空；
    合并后 text 重投影为 flatten(entries)，index 就地重建。
    entries=[]（显式空列表）仍表示清空分层、退回纯文本老格式。
    """
    current = await get_memory(session, actor_ref)
    if entries is None and current.entries:
        merged = merge_text_into_entries(
            [e.model_dump() for e in current.entries], text
        )
        entries = [MemoryEntry.model_validate(e) for e in merged]
        text = memory_recall.flatten([e.model_dump() for e in entries])
        index = memory_dreaming.build_index([e.model_dump() for e in entries])
    next_version = current.version + 1
    plain_entries = [
        e.model_dump() if isinstance(e, MemoryEntry) else dict(e)
        for e in (entries or [])
    ]
    await chat_repo.insert_global_memory(
        session, text, version=next_version,
        entries=plain_entries if entries is not None else None,
        index=index, actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return await get_memory(session, actor_ref)


async def upsert_entry(
    session: AsyncSession,
    entry: MemoryEntry,
    *,
    actor_ref: str = "",
    request_id: str = "",
) -> GlobalMemoryOut:
    """单条增量写入：合并到最新快照后追加新行；同 id 覆盖。"""
    current = await get_memory(session, actor_ref)
    merged = {e.id: e for e in current.entries}
    merged[entry.id] = entry
    entries = list(merged.values())
    text = memory_recall.flatten([e.model_dump() for e in entries])
    return await save_memory(
        session, text, entries=entries,
        actor_ref=actor_ref, request_id=request_id,
    )


async def recall_text(
    session: AsyncSession,
    query: str = "",
    *,
    actor_ref: str | None = None,
    max_chars: int = MAX_MEMORY_CHARS,
) -> str:
    """按 query 相关性召回当前用户的分层记忆；异常降级为空串，不阻断主链路。"""
    try:
        row = await chat_repo.latest_global_memory(session, actor_ref, strict=True)
    except Exception:  # noqa: BLE001 - 记忆是增强项
        return ""
    if row is None:
        return ""
    data = chat_repo.payload(row)
    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        return str(data.get("text") or "")  # 老格式：原样返回，逐字兼容
    # 无 query 时优先返回轻量索引（dreaming 生成），避免全量细节塞进上下文。
    if not query.strip():
        index = str(data.get("index") or "").strip()
        if index:
            return index[:max_chars]
    return memory_recall.build_block(raw_entries, query, max_chars=max_chars)
