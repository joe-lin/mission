"""副作用任务的 git worktree 隔离（零新增表：路径与 diff 存事件时间线 detail）。

设计边界：
- 只在规则显式声明 `isolate: true` 时为副作用任务创建隔离工作区；
- worktree 建在系统临时目录下，不污染源仓库；执行完收集 diff 后清理；
- 所有 git 操作用 subprocess + 绝对路径，失败时降级（返回 error 文本，不抛异常），
  绝不因为隔离失败而阻断主流程；
- 没有仓库/没有 git 的环境自动跳过（返回 enabled=False）。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

_MAX_DIFF_CHARS = 200_000
_GIT_TIMEOUT_S = 20


def _git(args: list[str], cwd: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True,
            timeout=_GIT_TIMEOUT_S, check=False,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, f"{type(exc).__name__}: {exc}"


def is_git_repo(cwd: str) -> bool:
    if not cwd or not Path(cwd).is_dir():
        return False
    code, _ = _git(["rev-parse", "--is-inside-work-tree"], cwd)
    return code == 0


def create(source_cwd: str, *, isolate: bool = False) -> dict[str, Any]:
    """创建隔离 worktree；返回 {enabled, cwd, path, error}。"""
    if not isolate or not is_git_repo(source_cwd):
        return {"enabled": False, "cwd": source_cwd, "path": ""}
    root = Path(tempfile.gettempdir()) / f"mission-wt-{uuid.uuid4().hex[:12]}"
    code, out = _git(["worktree", "add", "--detach", str(root)], source_cwd)
    if code != 0:
        return {"enabled": False, "cwd": source_cwd, "path": "", "error": out.strip()[:500]}
    return {"enabled": True, "cwd": str(root), "path": str(root), "source_cwd": source_cwd}


def collect(worktree: dict[str, Any]) -> dict[str, Any]:
    """收集 worktree 的 diff / status / 文件清单；失败返回 error 不抛异常。"""
    path = str(worktree.get("path") or "")
    if not worktree.get("enabled") or not path or not Path(path).is_dir():
        return {"enabled": False, "diff": "", "status": "", "files": []}
    _, diff = _git(["diff", "--binary", "--stat"], path)
    _, patch = _git(["diff", "--binary"], path)
    _, status = _git(["status", "--porcelain"], path)
    files = [line[3:] for line in status.splitlines() if len(line) > 3][:200]
    return {
        "enabled": True,
        "diff": patch[:_MAX_DIFF_CHARS],
        "diff_stat": diff[:5000],
        "status": status[:5000],
        "files": files,
        "path": path,
    }


def cleanup(worktree: dict[str, Any]) -> None:
    """移除 worktree；失败则退回直接删目录，幂等。"""
    path = str(worktree.get("path") or "")
    if not path:
        return
    source = str(worktree.get("source_cwd") or "")
    if source and is_git_repo(source):
        _git(["worktree", "remove", "--force", path], source)
    if Path(path).exists():
        shutil.rmtree(path, ignore_errors=True)
