"""审批参数规范化（backend/policy/approval_args_canonical.yaml 单一事实源）。

规则（docs/permission-control-plan.md §4.3）：
- 参与 hash = 语义关键参数白名单；剔除 = 易变字段黑名单；两者冲突以白名单为准；
- 未命中白名单的实体默认全部字段参与 hash（fail-closed）；
- 键排序 + compact JSON + canonical_version 前缀，保证不同实现算出同一 bound hash；
- 高风险工具展示白名单字段明文（仅脱敏凭证值），低风险展示摘要。
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from app.core import policy

_SENSITIVE_KEY = re.compile(r"(key|token|secret|password|authorization|cookie)", re.I)
_SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]{8,}|ghp_[A-Za-z0-9]{8,})", re.I
)


def redact_payload(value: Any) -> Any:
    """写库/审批展示共用脱敏：凭证键置 <redacted>，值中 token 模式遮蔽。"""
    if isinstance(value, dict):
        return {
            str(k): "<redacted>" if _SENSITIVE_KEY.search(str(k)) else redact_payload(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_payload(v) for v in value]
    if isinstance(value, str):
        return _SECRET_VALUE.sub("<redacted>", value)
    return value


@dataclass(frozen=True)
class CanonicalArgs:
    canonical_version: int
    canonical_json: str
    bound_hash: str
    covered_fields: list[str]
    ignored_fields: list[str]
    display_args: dict[str, str]
    is_high_risk: bool


def _match_allowlist(rules: dict, action: str, resource: str) -> list[str] | None:
    allow = rules.get("semantic_field_allowlist") or {}
    for key in (f"{action}/{resource}", f"{action}/*"):
        if key in allow:
            return [str(k) for k in allow[key]]
    return None


def canonicalize_args(
    action: str, resource: str, args: dict | None, *, owner_ref: str = "",
    risk_level: str = "low", rules: dict | None = None,
) -> CanonicalArgs:
    rules = rules or policy.load_canonical_rules()
    version = int(rules.get("canonical_version") or 1)
    denylist = {str(k) for k in (rules.get("volatile_field_denylist") or [])}
    raw = redact_payload(dict(args or {}))
    allow = _match_allowlist(rules, action, resource)
    if allow is None:
        allow_set = set(raw.keys())
        ignored = sorted(denylist & allow_set)
        covered = sorted(allow_set - set(ignored))
    else:
        allow_set = set(allow)
        covered = sorted(allow_set & set(raw.keys()))
        ignored = sorted((denylist - allow_set) & set(raw.keys()))
    canonical = {k: raw[k] for k in covered}
    canonical_json = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    digest = hashlib.sha256(
        f"{version}:{action}:{resource}:{owner_ref}:{canonical_json}".encode("utf-8")
    ).hexdigest()
    display = {k: _short(str(canonical[k])) for k in covered}
    return CanonicalArgs(
        canonical_version=version,
        canonical_json=canonical_json,
        bound_hash=f"{version}:{digest[:20]}",
        covered_fields=covered,
        ignored_fields=ignored,
        display_args=display,
        is_high_risk=str(risk_level or "").lower() == "high",
    )


def _short(text: str, limit: int = 300) -> str:
    return text if len(text) <= limit else text[:limit] + "…"


def context_id_for(
    action: str, resource: str, args: dict | None, *, owner_ref: str = "", risk_level: str = "low",
) -> str:
    """审批 bound context：规范化后的 hash（含 canonical_version 与 owner_ref）。"""
    return canonicalize_args(
        action, resource, args, owner_ref=owner_ref, risk_level=risk_level
    ).bound_hash
