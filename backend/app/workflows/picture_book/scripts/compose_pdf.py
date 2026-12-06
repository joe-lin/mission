"""绘本工作流：导出双语 PDF 并回写会话状态。"""
from __future__ import annotations

from pathlib import Path

from _common import emit, preload, read_input, require, upstream_json


def main() -> None:
    data = read_input()
    _, _, state, _ = preload()

    assets = upstream_json(data, "assets", {}) or {}
    params = upstream_json(data, "book-inputs", {}) or {}
    session_dir = str(data.get("session_dir") or assets.get("session_dir") or "")
    if not session_dir:
        session_dir = str(require(data, "session_dir"))

    session = state.get_session(session_dir)
    if not session:
        raise RuntimeError(f"StoryCraft 会话不存在: {session_dir}")

    scenes = session.get("scenes") or []
    if not any(scene.get("image_path") for scene in scenes):
        raise RuntimeError("请先生成插画再导出 PDF")

    title = str(params.get("title") or data.get("title") or session.get("title") or session.get("character") or "我的绘本")
    author = str(params.get("author") or data.get("author") or session.get("author") or "Mission")

    target_dir = state.resolve_output_dir() / session_dir
    from storycraft.core.pdf_generator import PDFGenerator

    pdf_path = PDFGenerator(str(target_dir)).generate(scenes, title, author)
    path = Path(pdf_path)
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError(f"PDF 产物异常: {pdf_path}")

    state.upsert_session(session_dir, {"title": title, "author": author})

    emit({
        "session_dir": session_dir,
        "title": title,
        "author": author,
        "pdf_path": str(path),
        "pdf_file_name": path.name,
        "size_bytes": path.stat().st_size,
        "download_url": state.pdf_url(session_dir, str(path)),
    })


if __name__ == "__main__":
    main()
