"""绘本工作流桥接脚本的公共工具。

StoryCraft 所需能力已迁移到 Mission 项目内（app/workflows/picture_book/storycraft），
脚本不再依赖外部仓库。输入从 stdin JSON 读取，输出以 JSON 写 stdout。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

VENDOR_ROOT = Path(__file__).resolve().parents[1]


def read_input() -> dict[str, Any]:
    raw = sys.stdin.read() or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"stdin 不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("stdin JSON 必须是对象")
    return data


def emit(data: dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False))


def upstream_json(data: dict[str, Any], key: str, default: Any = None) -> Any:
    """读取上游节点输出；Mission 会把节点输出作为字符串传入。"""
    value = data.get(key, default)
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def preload() -> tuple[Path, Any, Any, Any]:
    """导入 Mission 内置的 StoryCraft 模块，返回 (root, services, state, config)。"""
    root = VENDOR_ROOT.resolve()
    vendor = str(root)
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    try:
        from storycraft import config  # type: ignore[import-not-found]
        from storycraft.api_server import services, state  # type: ignore[import-not-found]
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            f"绘本工作流依赖缺失: {exc.name}；请在 Mission 运行环境中安装 "
            f"backend/app/workflows/picture_book/requirements.txt 中的依赖后重试"
        ) from exc

    return root, services, state, config


def require(data: dict[str, Any], key: str, default: Any = None) -> Any:
    value = data.get(key, default)
    if value is None or value == "":
        raise RuntimeError(f"缺少必填输入: {key}")
    return value


def is_placeholder_image(path: str) -> bool:
    name = Path(path or "").name.lower()
    return "_placeholder" in name or "placeholder" in name


def scene_text(scene: dict[str, Any]) -> str:
    return str(scene.get("text") or "").strip()
