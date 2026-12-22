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
# 路径口径统一到 settings.paths.attachments_dir（仍以 cwd 为基准，可用
# MISSION_ATTACHMENTS_DIR 覆盖），不再在本模块自建 Path.cwd() 规则。
from settings.paths import attachments_dir as _attachments_dir
_DIR = Path(_attachments_dir())
_DATA_URL = re.compile(r"^data:(image/[A-Za-z0-9.+-]+);base64,(.*)$", re.DOTALL)
_FILE_URL = re.compile(r"^data:([^;,]+);base64,(.*)$", re.DOTALL)
_SAFE_EXT = re.compile(r"^\.[A-Za-z0-9]{1,10}$")
_BLOCKED_EXT = {".exe", ".bat", ".cmd", ".sh", ".msi", ".app", ".dmg"}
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


def save_file(data_url: str, filename: str = "") -> str:
    """把通用文件 data URL 写成临时文件，返回绝对路径；供工作流长期读取。

    文件不随单轮聊天结束删除，由 cleanup_expired() 按 TTL 兜底清理；
    审计仍保留原始 data URL，零新增表。
    """
    match = _FILE_URL.match(str(data_url or "").strip())
    if not match:
        raise AgentRunError("文件附件格式无效（需要 data URL）")
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AgentRunError("文件数据解码失败") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise AgentRunError("文件大小超出 4MB 上限")
    name = Path(str(filename or "upload")).name
    ext = Path(name).suffix.lower()
    if not _SAFE_EXT.match(ext):
        ext = _EXT.get(match.group(1).lower(), "")
    if ext in _BLOCKED_EXT:
        raise AgentRunError(f"不支持的文件类型：{ext}")
    cleanup_expired()
    path = _directory() / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(raw)
    return str(path.resolve())


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W_P = f"{{{_W_NS}}}p"
_W_T = f"{{{_W_NS}}}t"
_W_TAB = f"{{{_W_NS}}}tab"
_W_BR = f"{{{_W_NS}}}br"
_W_CR = f"{{{_W_NS}}}cr"


def _paragraph_xml_text(paragraph) -> str:
    """读取一个 w:p 的文本，但跳过嵌套 w:p，避免文本框内容被重复计算。"""
    out: list[str] = []

    def walk(node) -> None:
        for child in node:
            tag = child.tag
            if tag == _W_P and child is not paragraph:
                continue
            if tag == _W_T:
                out.append(child.text or "")
            elif tag == _W_TAB:
                out.append("\t")
            elif tag in (_W_BR, _W_CR):
                out.append("\n")
            else:
                walk(child)

    walk(paragraph)
    return "".join(out).strip()


def _docx_xml_text(path: Path, limit: int) -> str:
    """直接从 OOXML 抽取所有 w:t，能覆盖文本框/形状/表格里的正文。"""
    import zipfile
    from xml.etree import ElementTree

    lines: list[str] = []
    with zipfile.ZipFile(path) as archive:
        names = ["word/document.xml"]
        names += sorted(
            n for n in archive.namelist()
            if n.startswith("word/") and (
                n.startswith("word/header") or n.startswith("word/footer")
                or n.startswith("word/footnotes") or n.startswith("word/endnotes")
            ) and n.endswith(".xml")
        )
        for name in names:
            try:
                root = ElementTree.fromstring(archive.read(name))
            except Exception:  # noqa: BLE001 - 单个 XML 损坏不影响其它部分
                continue
            seen: set[str] = set()
            for paragraph in root.iter(_W_P):
                text = _paragraph_xml_text(paragraph)
                # WPS/Word 的 AlternateContent 常把同一文本框写两份，去重避免 prompt 膨胀。
                if text and text not in seen:
                    seen.add(text)
                    lines.append(text)
    return "\n".join(lines)[:limit]


def extract_text(path: str, *, limit: int = 50000) -> str:
    """从已落盘附件提取纯文本；当前支持 docx / 纯文本。

    工作流 agent 节点不挂文件读取工具，因此必须在服务端先把 docx 正文抽出来，
    再随 prompt 下推，否则模型只能看到文件名并编造内容。
    """
    if not path:
        return ""
    file = Path(path)
    suffix = file.suffix.lower()
    try:
        if suffix == ".docx":
            text = _docx_xml_text(file, limit)
            if text:
                return text
            # 兜底：少数文档用 python-docx 能读到普通段落但 XML 抽取失败。
            from docx import Document

            doc = Document(file)
            parts: list[str] = []
            for block in doc.iter_inner_content():
                if hasattr(block, "text"):
                    value = str(block.text or "").strip()
                    if value:
                        parts.append(value)
                elif hasattr(block, "rows"):
                    for row in block.rows:
                        cells = [str(cell.text or "").strip() for cell in row.cells]
                        if any(cells):
                            parts.append(" | ".join(cells))
            return "\n".join(parts)[:limit]
        if suffix in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".htm"}:
            return file.read_text(encoding="utf-8", errors="ignore")[:limit]
    except Exception:  # noqa: BLE001 - 提取失败降级为空，由 prompt 明确提示
        return ""
    return ""


def remove(path: str) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass
