"""GitHub 回写：把 Agent 结果贴回触发的 issue/PR 评论（零新增依赖）。

边界：
- token 来自 settings.github_token；未配置时静默跳过（返回 skipped），不阻断主流程；
- API URL 白名单：仅 api.github.com 下的 /repos/{owner}/{repo}/issues/{n}/comments；
- 正文只来自服务端 Agent 结果，不拼接外部用户输入。
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

import settings

_API_ROOT = "https://api.github.com"
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
_MAX_BODY = 6000


def _comment_url(repo: str, number: Any) -> str:
    parts = str(repo or "").split("/")
    if len(parts) != 2 or not all(_SAFE_SEGMENT.match(p) for p in parts):
        return ""
    try:
        n = int(number)
    except (ValueError, TypeError):
        return ""
    if n <= 0:
        return ""
    return f"{_API_ROOT}/repos/{parts[0]}/{parts[1]}/issues/{n}/comments"


def post_comment(*, repo: str, number: Any, body: str) -> dict[str, Any]:
    """回写评论；返回 {ok, skipped, error, url}。"""
    token = str(getattr(settings, "github_token", "") or "")
    if not token:
        return {"ok": False, "skipped": True, "error": "GITHUB_TOKEN 未配置", "url": ""}
    url = _comment_url(repo, number)
    if not url:
        return {"ok": False, "skipped": True, "error": "repo/number 非法", "url": ""}
    text = str(body or "").strip()[:_MAX_BODY]
    if not text:
        return {"ok": False, "skipped": True, "error": "回写内容为空", "url": ""}
    req = urllib.request.Request(
        url,
        data=json.dumps({"body": text}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "mission-bot",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
        return {
            "ok": True, "skipped": False, "error": "",
            "url": str(payload.get("html_url") or url),
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        return {"ok": False, "skipped": False, "error": f"HTTP {exc.code}: {detail}", "url": url}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"ok": False, "skipped": False, "error": f"{type(exc).__name__}: {exc}", "url": url}


async def reply_to_event(session, event_id: str, text: str) -> dict[str, Any]:
    """从事件审计里取 repo/number/link 并回写；失败记录审计但不抛。"""
    from app.repositories import audit_repo, event_action_repo, event_repo
    from models import AuditLog
    from sqlalchemy import select

    row = await event_repo.get_event(session, event_id)
    if row is None:
        return {"ok": False, "skipped": True, "error": "event not found", "url": ""}

    # repo/number 存于 ingest 审计 detail；取最近一条含 github extra 的记录。
    stmt = (
        select(AuditLog)
        .where(AuditLog.event_id == event_id)
        .order_by(AuditLog.id.desc())
        .limit(50)
    )
    repo, number = "", ""
    for audit in (await session.execute(stmt)).scalars().all():
        data = audit_repo.chat_message_payload(audit)
        extra = data.get("extra") or {}
        if isinstance(extra, dict) and extra.get("source") == "github":
            repo = str(extra.get("repo") or "")
            number = extra.get("number") or ""
            break
    if not repo:
        # 回退：从 subject "owner/repo PR #12" 解析
        m = re.match(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\s+(?:PR|Issue)\s+#(\d+)", str(row.subject or ""))
        if m:
            repo, number = m.group(1), m.group(2)

    out = post_comment(repo=repo, number=number, body=text)
    await event_action_repo.record(
        session, event_id=event_id, action="github_reply",
        actor_type="agent", actor_ref="github_reply_service",
        status="succeeded" if out["ok"] else "skipped" if out["skipped"] else "failed",
        detail={"url": out["url"], "error": out["error"], "repo": repo, "number": str(number)},
    )
    return out
