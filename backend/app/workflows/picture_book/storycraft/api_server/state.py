"""会话（Session）状态存储

对应 Streamlit 里的 ``st.session_state``。

设计要点
--------
* 内存字典作为热缓存，保证同一会话内的快速读写（与 Streamlit 行为一致）。
* 同时把会话快照落盘到 ``<OUTPUT_DIR>/<session_dir>/session.json``，
  这样 FastAPI 进程重启后前端依然能通过「绘本库」页恢复历史作品。
* 场景里的 ``image_path`` 是服务端绝对路径，对外一律转成
  ``/api/files/image?...`` 形式的 URL，避免把服务器文件系统暴露给前端。
"""

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from storycraft.config import OUTPUT_DIR, WEB_BASE_URL

SESSION_FILE = "session.json"

_lock = threading.RLock()
_cache: Dict[str, Dict[str, Any]] = {}


def output_root() -> Path:
    return Path(OUTPUT_DIR)


def resolve_output_dir() -> Path:
    """输出目录固定落在 Mission 的 picture_book/output 下，与 cwd 无关。"""
    root = Path(OUTPUT_DIR)
    if root.is_absolute():
        path = root
    else:
        path = Path(__file__).resolve().parents[2] / root
    path.mkdir(parents=True, exist_ok=True)
    return path


def _session_dir_path(session_dir: str) -> Path:
    base = resolve_output_dir()
    path = base / session_dir
    # 安全校验：禁止 ../ 越权读取
    if base not in path.parents and path.parent != base:
        raise ValueError("非法的会话目录")
    return path


_SCENE_IMG_RE = re.compile(r"^scene_(\d+)\.(png|jpe?g)$", re.IGNORECASE)
_SEPARATOR_RE = re.compile(r"^[─\-—=]{10,}$")


def _list_scene_images(path: Path) -> List[str]:
    """返回每个场景一张主图（优先 .png，忽略 _compressed 副本），按场景序号排序。

    老作品目录里同时有 ``scene_1.png`` 和 ``scene_1_compressed.jpg``，
    如果都算进来会把「5 个场景」错报成「10 个场景」。
    """
    best: Dict[int, str] = {}
    others: List[str] = []
    if not path.is_dir():
        return []
    for p in path.iterdir():
        if not p.is_file() or p.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            continue
        m = _SCENE_IMG_RE.match(p.name)
        if m:
            idx = int(m.group(1))
            cur = best.get(idx)
            if cur is None or (p.suffix.lower() == ".png" and not cur.lower().endswith(".png")):
                best[idx] = p.name
        elif "compressed" not in p.name.lower():
            others.append(p.name)
    if best:
        return [best[i] for i in sorted(best)]
    return sorted(others)


def _parse_story_draft(path: Path) -> Dict[str, Any]:
    """解析老版 ``story_draft.txt``（Streamlit 版写入的格式）。

    返回 ``{idea, character, character_description, scenes:[{text}]}``；
    文件缺失或无法解析时返回空 dict。
    """
    text = ""
    for name in ("story_draft.txt", "story.txt"):
        f = path / name
        if f.exists():
            try:
                text = f.read_text(encoding="utf-8")
                break
            except OSError:
                continue
    if not text:
        return {}

    lines = text.splitlines()
    idea = character = ""
    cd_lines: List[str] = []
    in_cd = False
    for line in lines:
        s = line.strip()
        if s.startswith("故事创意："):
            idea = s.split("：", 1)[1].strip()
        elif s.startswith("主角名字："):
            character = s.split("：", 1)[1].strip()
        if "角色描述" in s:
            in_cd = True
            continue
        if "故事场景" in s:
            in_cd = False
            continue
        if in_cd and s and not _SEPARATOR_RE.match(s):
            cd_lines.append(s)
    character_description = "\n".join(cd_lines).strip()

    # 场景：按「【场景 N】」切分，取到分隔线/结尾为止
    scenes: List[Dict[str, Any]] = []
    parts = re.split(r"【场景\s*(\d+)】", text)
    for i in range(1, len(parts), 2):
        body = parts[i + 1] if i + 1 < len(parts) else ""
        body_lines: List[str] = []
        for ln in body.splitlines():
            s = ln.strip()
            if _SEPARATOR_RE.match(s) or s.startswith("文件结束"):
                break
            body_lines.append(ln)
        scenes.append({"text": "\n".join(body_lines).strip()})

    return {
        "idea": idea,
        "character": character,
        "character_description": character_description,
        "scenes": scenes,
    }


def _load_legacy_session(session_dir: str) -> Optional[Dict[str, Any]]:
    """为缺少 ``session.json`` 的老作品目录重建一份会话快照。

    早期 Streamlit 版只写 ``story_draft.txt`` 和 ``scene_N.png``，没有 session.json，
    导致它们在绘本库里可见、点进去却 404。这里从目录内容尽量还原，使历史作品可继续编辑。
    """
    path = _session_dir_path(session_dir)
    if not path.is_dir():
        return None

    parsed = _parse_story_draft(path)
    scene_images = _list_scene_images(path)
    texts = parsed.get("scenes", [])

    scenes: List[Dict[str, Any]] = []
    for i, img in enumerate(scene_images, 1):
        scene: Dict[str, Any] = {"image_path": str(path / img)}
        if i - 1 < len(texts):
            scene["text"] = texts[i - 1].get("text", "")
        scenes.append(scene)
    if not scenes and texts:
        scenes = [{"text": t.get("text", "")} for t in texts]
    if not scenes:
        return None

    return {
        "session_dir": session_dir,
        "idea": parsed.get("idea", ""),
        "character": parsed.get("character", ""),
        "character_description": parsed.get("character_description", ""),
        "scenes": scenes,
        "legacy": True,
    }


def get_session(session_dir: str) -> Optional[Dict[str, Any]]:
    with _lock:
        if session_dir in _cache:
            return _cache[session_dir]
        path = _session_dir_path(session_dir) / SESSION_FILE
        if not path.exists():
            # 老作品没有 session.json：从 story_draft.txt + 场景图重建
            legacy = _load_legacy_session(session_dir)
            if legacy:
                _cache[session_dir] = legacy
            return legacy
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            legacy = _load_legacy_session(session_dir)
            if legacy:
                _cache[session_dir] = legacy
            return legacy
        _cache[session_dir] = data
        return data


def upsert_session(session_dir: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """写入（整覆盖）会话状态，并返回落盘后的快照。"""
    with _lock:
        merged = dict(_cache.get(session_dir, {}))
        merged.update(data)
        merged["session_dir"] = session_dir
        merged.setdefault("updated_at", time.time())
        _cache[session_dir] = merged

        path = _session_dir_path(session_dir)
        path.mkdir(parents=True, exist_ok=True)
        try:
            (path / SESSION_FILE).write_text(
                json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            # 落盘失败不影响主流程（与 Streamlit 仅内存态的行为等价）
            pass
        return merged


def drop_session(session_dir: str) -> None:
    with _lock:
        _cache.pop(session_dir, None)


def list_sessions(limit: int = 100) -> List[Dict[str, Any]]:
    """列出 output 目录下所有历史会话（供「绘本库」页使用）。"""
    base = resolve_output_dir()
    items: List[Dict[str, Any]] = []
    if not base.exists():
        return items

    for child in sorted(base.iterdir(), reverse=True):
        if not child.is_dir():
            continue
        meta = _read_session_meta(child)
        if not meta:
            continue
        items.append(meta)
        if len(items) >= limit:
            break
    return items


def _read_session_meta(path: Path) -> Optional[Dict[str, Any]]:
    info_file = path / SESSION_FILE
    scenes: List[Dict[str, Any]] = []
    character = ""
    idea = ""
    author = ""
    title = ""

    if info_file.exists():
        try:
            data = json.loads(info_file.read_text(encoding="utf-8"))
            scenes = data.get("scenes", []) or []
            character = data.get("character", "") or ""
            idea = data.get("idea", "") or ""
            author = data.get("author", "") or ""
            title = data.get("title", "") or ""
        except (json.JSONDecodeError, OSError):
            pass
    else:
        # 老作品没有 session.json：从 story_draft.txt 补出创意/主角，避免卡片显示「未命名」
        parsed = _parse_story_draft(path)
        idea = parsed.get("idea", "")
        character = parsed.get("character", "")
        scenes = parsed.get("scenes", [])

    images = _list_scene_images(path)
    if not images:
        # 没有图片也没有 session.json 的目录不是有效作品，跳过
        if not info_file.exists():
            return None

    pdfs = sorted(p.name for p in path.glob("*.pdf"))
    stat = path.stat()
    return {
        "session_dir": path.name,
        "idea": idea,
        "character": character,
        "title": title,
        "author": author,
        "scene_count": len(scenes) or len(images),
        "image_count": len(images),
        # 封面：取每个场景的主图（忽略 _compressed 副本），供前端绘本库卡片直接渲染
        "cover": images[0] if images else "",
        "has_pdf": bool(pdfs),
        "pdf_name": pdfs[-1] if pdfs else "",
        "updated_at": stat.st_mtime,
    }


def to_relative(session_dir: str, abs_path: Optional[str]) -> str:
    """把绝对路径转成可拼接的文件名（仅取 basename，避免路径穿越）。"""
    if not abs_path:
        return ""
    return Path(abs_path).name


def _resource_url(session_dir: str, abs_path: Optional[str], endpoint: str) -> str:
    """拼出可直接塞进 ``<image src>`` 的资源地址。

    ``WEB_BASE_URL`` 为空时返回相对路径（同域部署 / 反向代理场景）；
    设置了绝对地址时返回完整 URL（前后端分离、前端走 CDN 的场景）。
    """
    name = to_relative(session_dir, abs_path)
    if not name:
        return ""
    from urllib.parse import quote

    query = f"session={quote(session_dir)}&file={quote(name)}"
    if WEB_BASE_URL:
        return f"{WEB_BASE_URL}/api/files/{endpoint}?{query}"
    return f"/api/files/{endpoint}?{query}"


def image_url(session_dir: str, abs_path: Optional[str]) -> str:
    return _resource_url(session_dir, abs_path, "image")


def pdf_url(session_dir: str, abs_path: Optional[str]) -> str:
    return _resource_url(session_dir, abs_path, "pdf")
