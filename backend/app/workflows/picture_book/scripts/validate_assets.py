"""绘本工作流：校验插画产物，拦截占位图与缺图。"""
from __future__ import annotations

from pathlib import Path

from _common import emit, is_placeholder_image, preload, read_input, upstream_json


def main() -> None:
    data = read_input()
    _, _, state, _ = preload()

    images = upstream_json(data, "illustrate", {}) or {}
    session_dir = str(data.get("session_dir") or images.get("session_dir") or "")
    if not session_dir:
        raise RuntimeError("缺少 session_dir")

    session = state.get_session(session_dir)
    if not session:
        raise RuntimeError(f"StoryCraft 会话不存在: {session_dir}")

    root = state.resolve_output_dir() / session_dir
    scenes = session.get("scenes") or []
    if not scenes:
        raise RuntimeError("会话中没有场景，无法校验产物")

    manifest = []
    for index, scene in enumerate(scenes, 1):
        path_value = str(scene.get("image_path") or "")
        if not path_value:
            raise RuntimeError(f"场景 {index} 缺少插画")
        if is_placeholder_image(path_value):
            raise RuntimeError(f"场景 {index} 使用了占位图，已阻断")

        path = Path(path_value)
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            raise RuntimeError(f"场景 {index} 插画文件不存在: {path}")
        if path.stat().st_size < 1024:
            raise RuntimeError(f"场景 {index} 插画文件异常小: {path}")

        manifest.append({
            "index": index,
            "path": str(path),
            "size": path.stat().st_size,
        })

    emit({
        "session_dir": session_dir,
        "scene_count": len(manifest),
        "all_valid": True,
        "asset_manifest": manifest,
    })


if __name__ == "__main__":
    main()
