"""diff 审查：把 worktree 收集到的 diff 应用回源仓库或丢弃（零新增表）。

审计写入 event_action_log(action='diff_review')，作为行内反馈重跑的锚点：
- adopt：git apply 到源仓库 cwd（规则声明的目录），失败返回错误不中断；
- discard：只记审计，不触碰工作区；
- 两者都可由前端「反馈重跑」继续追加追问。
"""
from __future__ import annotations

import subprocess
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import event_action_repo


def apply_patch(source_cwd: str, patch: str) -> dict[str, Any]:
    """把 diff 应用回源仓库；返回 {ok, error}。"""
    if not source_cwd or not patch:
        return {"ok": False, "error": "缺少源目录或 diff 内容"}
    try:
        proc = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", "-"],
            cwd=source_cwd, input=patch, capture_output=True, text=True,
            timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout or "git apply failed").strip()[:1000]}
    return {"ok": True, "error": ""}


async def review(
    session: AsyncSession, *, event_id: str, decision: str, patch: str = "",
    source_cwd: str = "", actor_ref: str = "", reason: str = "",
    request_id: str = "",
) -> dict[str, Any]:
    """记录采纳/丢弃决策；adopt 时尝试应用 patch。"""
    decision = str(decision or "").strip().lower()
    if decision not in ("adopt", "discard"):
        return {"ok": False, "error": "decision 必须是 adopt 或 discard"}
    result = {"ok": True, "error": ""}
    if decision == "adopt":
        result = apply_patch(source_cwd, patch)
    await event_action_repo.record(
        session, event_id=event_id,
        action="diff_review", actor_type="human", actor_ref=actor_ref or "user",
        status="succeeded" if result["ok"] else "failed",
        detail={
            "decision": decision, "reason": str(reason or "")[:1000],
            "applied": bool(result["ok"]), "error": result["error"],
        },
        request_id=request_id,
    )
    await session.commit()
    return result
