"""聊天附件的临时落盘：仅用于把图片真实交给 CLI Agent 读取。

SDK 链路仍保持原行为（只把附件标记写进 prompt，不送 data URL）；
绑定 CLI 后端时把图片写入 0700 临时目录，再把本地路径注入 prompt，
让 CodeBuddy 用自己的 Read/Bash 工具处理。审计仍保存 data URL，
临时文件在轮次结束后删除，并按 TTL 兜底清理残留。
"""
from __future__ import annotations

import base64
import binascii
import re
import time
import uuid
from pathlib import Path

from agent.runtime.contracts import AgentRunError

MAX_IMAGE_BYTES = 4 * 1024 * 1024
TTL_S = 24 * 3600
# 落在后端进程工作目录内：CodeBuddy 默认只能访问 cwd 及其子目录，
# 放 /tmp 会被判为越界访问并触发权限审批（headless 下无法确认）。
_DIR = Path.cwd() / ".mission-attachments"
_DATA_URL = re.compile(r"^data:(image/[A-Za-z0-9.+-]+);base64,(.*)$", re.DOTALL)
_EXT = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg",
    "image/gif": ".gif", "image/webp": ".webp",
}


def _directory() -> Path:
    _DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    return _DIR


def directory() -> str:
    """返回附件目录绝对路径，供 CLI `--add-dir` 显式授权。"""
    return str(_directory().resolve())


def cleanup_expired() -> int:
    """清理超过 TTL 的残留文件，返回删除数量。"""
    now = time.time()
    removed = 0
    for path in _directory().iterdir():
        try:
            if path.is_file() and now - path.stat().st_mtime > TTL_S:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def save_image(data_url: str) -> str:
    """把 data URL 写成临时文件，返回绝对路径；非法/超限输入抛 AgentRunError。"""
    match = _DATA_URL.match(str(data_url or "").strip())
    if not match:
        raise AgentRunError("图片附件格式无效（需要 data URL）")
    mime = match.group(1).lower()
    ext = _EXT.get(mime)
    if not ext:
        raise AgentRunError(f"不支持的图片格式：{mime}")
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AgentRunError("图片数据解码失败") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise AgentRunError("图片大小超出 4MB 上限")
    cleanup_expired()
    path = _directory() / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(raw)
    return str(path.resolve())


def remove(path: str) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass
