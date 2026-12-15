"""default 工作流 · 产物落盘纯逻辑。

把上游 agent 节点产出的 Markdown 代码块，按 request 中明确指定的文件名写入
工作目录。设计约束：

- 只认 request 里显式出现的文件名，不替用户编造路径；
- 文件名只取 basename，拒绝绝对路径与 ``..`` 穿越，且限定在工作目录内；
- 扩展名走白名单，避免把任意文本写成可执行脚本；
- **按目标文件扩展名匹配代码块语言**，不能把更长的 Python 生成脚本写进
  ``resume.html``；HTML 只接受 html/xml 围栏或裸 HTML，其它语言一律跳过；
- 落盘失败一律返回 skipped 原因，交由 feedback 节点如实汇报，不伪造成功。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

# 注意：不能用 \b 作为扩展名后的边界。\b 是 Unicode 词边界，中文「的」也算词字符，
# 「写入resume.html的内容」里 html 与「的」之间不是边界，会导致文件名提取失败。
# 改为「后接非 ASCII 字母数字、或标点/结尾」——既允许紧跟中文，又避免误匹配 resume.htmlx。
_FILE_RE = re.compile(
    r"([A-Za-z0-9_.-]+\.(?:html?|css|jsx?|tsx?|vue|py|md|json|ya?ml|txt|sh|sql|csv|xml|svg))"
    r"(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)
_CODE_BLOCK_RE = re.compile(r"```([A-Za-z0-9_+-]*)\s*\n(.*?)```", re.DOTALL)
_BARE_HTML_RE = re.compile(r"^\s*(?:<!doctype\s+html|<html[\s>])", re.IGNORECASE)
_LANG_BY_EXT = {
    ".html": "html", ".htm": "html", ".css": "css",
    ".js": "javascript", ".jsx": "jsx", ".ts": "typescript", ".tsx": "tsx",
    ".vue": "vue", ".py": "python", ".md": "markdown",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml",
    ".txt": "text", ".sh": "bash", ".sql": "sql",
    ".csv": "csv", ".xml": "xml", ".svg": "svg",
}
_LANG_ALIASES = {
    "htm": "html", "html5": "html", "xml": "html", "svg": "html",
    "py": "python", "python3": "python",
    "js": "javascript", "javascript": "javascript",
    "ts": "typescript", "typescript": "typescript",
    "md": "markdown", "yml": "yaml", "shell": "bash", "sh": "bash",
}


def pick_filename(request: str) -> str:
    """从用户请求里提取明确的目标文件名；没有就返回空串。"""
    match = _FILE_RE.search(str(request or ""))
    return match.group(1) if match else ""


def _normalize_language(raw: str) -> str:
    value = str(raw or "").strip().lower()
    return _LANG_ALIASES.get(value, value)


def pick_code(source: str, filename: str = "") -> tuple[str, str]:
    """按目标扩展名挑代码块；HTML 绝不接受 Python 等生成脚本。"""
    text = str(source or "")
    expected = _LANG_BY_EXT.get(Path(str(filename or "")).suffix.lower(), "")
    blocks = [m for m in _CODE_BLOCK_RE.finditer(text) if m.group(2).strip()]

    if expected == "html":
        candidates = [
            m for m in blocks
            if _normalize_language(m.group(1)) == "html"
            or _BARE_HTML_RE.search(m.group(2).strip())
        ]
        if candidates:
            best = max(candidates, key=lambda m: len(m.group(2)))
            return "html", best.group(2).strip()
        if _BARE_HTML_RE.search(text):
            return "html", text.strip()
        return "", ""

    if expected:
        candidates = [
            m for m in blocks
            if _normalize_language(m.group(1)) == expected
            or (not m.group(1).strip() and expected == "text")
        ]
        if candidates:
            best = max(candidates, key=lambda m: len(m.group(2)))
            return expected, best.group(2).strip()
        return "", ""

    if blocks:
        best = max(blocks, key=lambda m: len(m.group(2)))
        return best.group(1), best.group(2).strip()
    if _BARE_HTML_RE.search(text):
        return "html", text.strip()
    return "", ""


def materialize(inputs: dict, base_dir: Path) -> dict:
    """把上游产物落盘到 base_dir；返回可核验的结果摘要。"""
    inputs = inputs or {}
    request = str(inputs.get("request") or "")
    source = str(inputs.get("execute") or "")
    if not source:
        for key in ("execute", "intent_execute", "intent", "feedback"):
            candidate = str(inputs.get(key) or "")
            if "```" in candidate or _BARE_HTML_RE.search(candidate):
                source = candidate
                break

    filename = pick_filename(request)
    if not filename:
        return {"status": "skipped", "reason": "request 未指定明确的目标文件名，未执行落盘"}
    path = Path(filename)
    if path.is_absolute() or path.name != filename or ".." in path.parts:
        return {"status": "skipped", "reason": f"目标文件名不安全，拒绝落盘: {filename}"}

    language, code = pick_code(source, filename)
    if not code:
        return {"status": "skipped", "reason": "上游产物未找到可落盘的代码块，未创建文件"}

    base = Path(base_dir).resolve()
    target = (base / filename).resolve()
    if target.parent != base:
        return {"status": "skipped", "reason": "路径越出工作目录，拒绝落盘"}

    target.write_text(code, encoding="utf-8")
    data = code.encode("utf-8")
    return {
        "status": "written",
        "path": str(target),
        "filename": filename,
        "language": language,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
