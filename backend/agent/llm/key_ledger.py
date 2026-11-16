"""④ C · API key 轻量轮换台账（2026-11-15 Joe 拍板，见 brief-b10-authentication.md §2 ④ / §6.4）。

边界（严格遵守）：
- env 注入不变、密钥仍只从 settings 读；**本模块绝不读取 / 返回 / 记录密钥值**。
- 启动期 key 存在性校验 `check_key_presence()`：只回布尔（configured），不回值；非致命，
  真机缺关键 key 仅登记告警，不阻断服务启动（毒丸式 fail-fast 归 ① C 的 AGENT_RUN_TOKEN）。
- 轮换台账 append-only（JSONL），只记「轮换日期 / 逻辑角色 / 操作者 / 说明 / request_id」白名单
  字段；写入前以密钥字面量反查，命中即拒写，杜绝把 key 误记进台账。
- 落点：`data/key_rotation_ledger.jsonl`（已被 .gitignore 忽略），可由 KEY_ROTATION_LEDGER_PATH
  覆盖为绝对路径。最终口径按 B13 §7 A7（2026-11-15）：留存随 §1 = 1 年、纳入备份范围
  （由 `scripts/backup_mission_db.py` 拷入快照），这里保留可配置默认落点。

本模块不新增表 / 列、不落 SQLite，`alembic check` 零漂移。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import settings as app_settings

# 逻辑角色名（非真实 key 名，避免台账暴露供应商 / 账号线索）。
_KEY_ROLES = ("chat", "praison", "embedding", "rerank")


def _ledger_path() -> Path:
    """台账落点：环境变量可覆盖为绝对路径；默认 backend/data/ 下（被 git 忽略）。"""
    raw = os.getenv("KEY_ROTATION_LEDGER_PATH", "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else app_settings.backend_dir / p
    return app_settings.backend_dir / app_settings.data_path / "key_rotation_ledger.jsonl"


def ledger_path() -> Path:
    """公开落点查询（供备份脚本纳入快照）；仍只回路径，不读 / 不回任何密钥值。"""
    return _ledger_path()


def check_key_presence() -> dict:
    """启动期 key 存在性校验：只回布尔，**绝不回密钥值**。

    `all_configured` 表示三类会出域的模型 key（chat / praison / embedding）是否齐全；
    rerank 走 SiliconFlow 同一 embedding key 体系，单独列出便于核对。
    """
    presence = {
        "chat": bool(app_settings.chat_api_key),
        "praison": bool(app_settings.praison_api_key),
        "embedding": bool(app_settings.embedding_api_key),
        "rerank": bool(app_settings.embedding_api_key),
    }
    return {
        "keys": presence,
        "all_configured": all(presence[k] for k in ("chat", "praison", "embedding")),
        # 只声明"已核对"，不写哪个缺、不写值；明细由各布尔自行表达。
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }


def _secret_literals() -> tuple[str, ...]:
    return tuple(
        v for v in (
            app_settings.chat_api_key,
            app_settings.praison_api_key,
            app_settings.embedding_api_key,
            app_settings.agent_run_token,
        ) if v and len(v) >= 6
    )


def _contains_secret(text: str) -> bool:
    low = text.lower()
    for secret in _secret_literals():
        if secret.lower() in low:
            return True
    # 常见 key 形态兜底：sk- / tvly- 开头的长串（防止换了 key 值后旧字面量未被纳入）。
    import re
    return bool(re.search(r"\b(sk|tvly|Bearer)-[A-Za-z0-9_\-]{16,}", text, re.IGNORECASE))


class LedgerWriteError(ValueError):
    """台账写入被拒（字段越界 / 疑似密钥值）。"""


_ALLOWED_FIELDS = frozenset({"key_role", "actor_ref", "note", "request_id"})


def append_rotation(
    *,
    key_role: str,
    actor_ref: str = "",
    note: str = "",
    request_id: str = "",
    occurred_at: str | None = None,
) -> dict:
    """追加一条轮换登记（只 INSERT，不改写历史行）。

    白名单字段；任何字段值若命中密钥字面量或疑似 key 形态，整条拒写（fail-closed）。
    `key_role` 必须是逻辑角色名（chat/praison/embedding/rerank），不接受真实 key 名。
    """
    if key_role not in _KEY_ROLES:
        raise LedgerWriteError(f"key_role 必须是逻辑角色名 {_KEY_ROLES}，收到: {key_role!r}")
    record = {
        "key_role": key_role,
        "actor_ref": actor_ref[:128],
        "note": note[:300],
        "request_id": request_id[:128],
        "occurred_at": occurred_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
    for field, value in record.items():
        if field == "occurred_at":
            continue
        if _contains_secret(str(value)):
            raise LedgerWriteError(f"字段 {field} 疑似含密钥，已拒写（台账不记密钥值）")

    path = _ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return dict(record)


def read_ledger(limit: int = 50) -> list[dict]:
    """只读回看台账（条目本身已是白名单脱敏字段）。文件不存在返回空列表。"""
    path = _ledger_path()
    if not path.exists():
        return []
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                rows.append({k: obj.get(k, "") for k in (*_ALLOWED_FIELDS, "occurred_at")})
    return rows[-max(1, limit):]


def ledger_info() -> dict:
    """登记信息：落点是否存在（不暴露绝对路径中的敏感段）、条目数、写入约束。"""
    path = _ledger_path()
    count = len(read_ledger(limit=10_000))
    return {
        "exists": path.exists(),
        "entries": count,
        "append_only": True,
        "records": "轮换日期 + 逻辑角色 + 操作者 + 说明 + request_id；不记密钥值",
        "retention": "随 §1 = 1 年；纳入备份范围（B13 §7 A7，2026-11-15）",
    }
