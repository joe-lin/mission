"""写库统一脱敏层（§7.1 P1 ⑤）。

所有落 audit_log 的 before_json / after_json 都经本模块处理：
- 凭证键（api_key/token/secret/password/authorization/cookie/...）整值置 <redacted>；
- 正文中的 token 形态（sk-... / Bearer ... / ghp_...）就地遮蔽；
- 附件 data URL 的 base64 正文替换为 <base64_redacted>，保留 MIME 类型便于排障；
- 可选 max_str 截断超长聊天正文，防止整段附件/日志撑爆库。

单一事实源：approval_args.redact_payload 亦复用本模块（不传 max_str，保证
审批 bound hash 对长文本仍精确）。
"""
from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEY = re.compile(
    r"(api[_-]?key|secret|password|passwd|authorization|access[_-]?token|"
    r"refresh[_-]?token|cookie|private[_-]?key|credential|bearer)",
    re.I,
)
SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]{8,}|ghp_[A-Za-z0-9]{8,})",
    re.I,
)
DATA_URL = re.compile(
    r"(data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+;base64,)[A-Za-z0-9+/=\s]{24,}",
    re.I,
)
_CIRCULAR = object()


def redact_text(value: str, *, max_str: int = 0) -> str:
    text = DATA_URL.sub(r"\1<base64_redacted>", str(value))
    text = SECRET_VALUE.sub("<redacted>", text)
    if max_str and len(text) > max_str:
        return text[:max_str] + "…[truncated]"
    return text


def redact_payload(value: Any, *, max_depth: int = 8, max_str: int = 0, _seen: set[int] | None = None) -> Any:
    """递归脱敏；max_str>0 时同时截断超长字符串（写库路径使用）。"""
    if max_depth <= 0:
        return "[max_depth]"
    if isinstance(value, dict):
        seen = _seen or set()
        if id(value) in seen:
            return "[circular]"
        seen = seen | {id(value)}
        return {
            str(k): "<redacted>" if SENSITIVE_KEY.search(str(k)) else redact_payload(
                v, max_depth=max_depth - 1, max_str=max_str, _seen=seen
            )
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        seen = _seen or set()
        if id(value) in seen:
            return "[circular]"
        seen = seen | {id(value)}
        return [
            redact_payload(v, max_depth=max_depth - 1, max_str=max_str, _seen=seen)
            for v in value
        ]
    if isinstance(value, str):
        return redact_text(value, max_str=max_str)
    return value


def redact_json(raw: Any, *, max_depth: int = 8, max_str: int = 0) -> Any:
    """对已是 JSON 字符串或 dict 的 before_json/after_json 做统一脱敏，返回脱敏后的 JSON 字符串。"""
    import json

    if raw is None:
        return "{}"
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return redact_text(raw, max_str=max_str)
    else:
        data = raw
    return json.dumps(
        redact_payload(data, max_depth=max_depth, max_str=max_str),
        ensure_ascii=False, default=str,
    )
