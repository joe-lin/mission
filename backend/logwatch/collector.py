"""日志行识别、fingerprint、脱敏（纯函数，便于单测）。"""
from __future__ import annotations

import hashlib
import re
from typing import Any

DEFAULT_ERROR_RE = re.compile(
    r"\b(ERROR|FATAL|PANIC|CRITICAL|Exception|Traceback)\b", re.IGNORECASE
)
# journald PRIORITY: 0=emerg 1=alert 2=crit 3=err
ERROR_PRIORITIES = {"0", "1", "2", "3"}


def is_error_line(line: str, *, priority: str = "", pattern: re.Pattern | None = None) -> bool:
    if str(priority or "").strip() in ERROR_PRIORITIES:
        return True
    return bool((pattern or DEFAULT_ERROR_RE).search(line or ""))


def load_alert_rules() -> list[dict]:
    from app.core.audit_archive import load_alert_rules as _load
    return _load()


def security_matches(line: str, *, rules: list[dict] | None = None) -> list[dict]:
    """按 backend/logwatch/alert_rules.yaml 识别安全告警（即使日志无 ERROR 关键字）。"""
    from app.core.audit_archive import match_alert_rules

    return match_alert_rules(line, rules=rules)


def fingerprint(service: str, line: str, error_code: str = "") -> str:
    """同服务 + 归一化错误首行 + 错误码 作为聚合键。

    时间戳、十六进制 id、数字 会按占位符折叠，避免每次报错生成新 fingerprint。
    """
    head = re.sub(r"\s+", " ", (line or "").strip())[:300]
    head = re.sub(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?", "<time>", head)
    head = re.sub(r"\b[0-9a-f]{8,}\b", "<hex>", head, flags=re.IGNORECASE)
    head = re.sub(r"\b\d+\b", "<n>", head)
    raw = f"{service}|{head}|{error_code or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


_SECRET_PATTERNS: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE), "Bearer <redacted>"),
    (re.compile(r"(?i)\b(api[_-]?key|token|password|passwd|secret|authorization)\b\s*[:=]\s*(?!<redacted>|Bearer\b)\S+"), r"\1=<redacted>"),
    (re.compile(r"\b1[3-9]\d{9}\b"), "<phone>"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.\w+\b"), "<email>"),
)


def redact(text: str, *, max_chars: int = 4096) -> str:
    out = str(text or "")
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out[:max_chars]


def build_event(
    *, service: str, line: str, fp: str, count: int,
    first_seen: str, last_seen: str, severity: str = "error",
    priority: str = "", host: str = "",
) -> dict[str, Any]:
    subject = f"{host}/{service}" if host else service
    return {
        "event_id": f"linuxlog-{service}-{fp[:12]}",
        "type": "linux.log.error",
        "subject": subject,
        "summary": f"{service} 错误 x{count}: {redact(line, max_chars=120)[:120]}",
        "detail": redact(line),
        "fingerprint": fp,
        "count": count,
        "first_seen": first_seen,
        "last_seen": last_seen,
        "severity": severity,
        "priority": priority,
    }
