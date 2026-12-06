"""业务逻辑装配层

把 ``storycraft.core`` 里的生成器拼成「故事 → 翻译 → 提示词 → 插画 → PDF」
流水线，供 routers 直接调用。保持与 ``src/app.py``（Streamlit 版）一致的行为，
但拆成可复用的函数，避免大段的脚本式代码。
"""

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from storycraft.api.image_generator import ImageGenerator
from storycraft.api.text_generator import TextGenerator
from storycraft.config import (
    API_ENDPOINT,
    API_KEY,
    DEFAULT_IMAGE_STYLE,
    DEFAULT_SCENES,
    MAX_SCENES,
    MIN_SCENES,
    TEXT_MODEL,
)
from storycraft.api_server import state

# 尺寸选项：与 Streamlit 版保持一致
IMAGE_SIZES: Dict[str, List[Dict[str, str]]] = {
    "tongyi": [
        {"label": "1104x1472 (3:4 竖版，推荐)", "value": "1104x1472"},
        {"label": "1280x1280 (1:1 正方形)", "value": "1280x1280"},
        {"label": "960x1280 (3:4 竖版)", "value": "960x1280"},
        {"label": "1472x1104 (4:3 横版)", "value": "1472x1104"},
        {"label": "960x1696 (9:16 竖版长)", "value": "960x1696"},
    ],
    "doubao": [
        {"label": "1920x2560 (3:4 竖版，推荐)", "value": "1920x2560"},
        {"label": "2048x2730 (3:4 竖版，高清)", "value": "2048x2730"},
        {"label": "2048x2048 (1:1 正方形)", "value": "2048x2048"},
        {"label": "2560x1920 (4:3 横版)", "value": "2560x1920"},
        {"label": "2048x1536 (4:3 横版小)", "value": "2048x1536"},
    ],
}

SERVICE_LABELS = {"doubao": "豆包", "tongyi": "通义千问"}


def safe_character(name: str) -> str:
    """把主角名清洗成安全的目录名（中文字符保留，与 Streamlit 版一致）。"""
    return re.sub(r"[^\w\-]", "", name, flags=re.UNICODE) or "story"


def create_session_dir(character: str) -> str:
    """创建形如 ``20261001_112930_Sophia`` 的会话目录。"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir = f"{timestamp}_{safe_character(character)}"
    path = state.resolve_output_dir() / session_dir
    path.mkdir(parents=True, exist_ok=True)
    return session_dir


def write_story_draft(
    session_dir: str,
    idea: str,
    character: str,
    character_description: str,
    scenes: List[Dict[str, Any]],
) -> str:
    """写入与 Streamlit 版格式一致的 ``story_draft.txt``。"""
    target = state.resolve_output_dir() / session_dir
    target.mkdir(parents=True, exist_ok=True)
    story_file = target / "story_draft.txt"

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "=" * 60,
        "Kindle 儿童绘本故事记录",
        "=" * 60,
        "",
        "📝 故事信息",
        "-" * 60,
        f"故事创意：{idea}",
        f"主角名字：{character}",
        f"场景数量：{len(scenes)}",
        f"生成时间：{now}",
        "",
        "👤 角色描述",
        "-" * 60,
        character_description,
        "",
        "📖 故事场景",
        "-" * 60,
    ]
    for idx, scene in enumerate(scenes, 1):
        lines += ["", f"【场景 {idx}】", scene.get("text", ""), "-" * 40]
    lines += ["", "=" * 60, "文件结束", "=" * 60, ""]

    story_file.write_text("\n".join(lines), encoding="utf-8")
    return str(story_file)


def make_text_generator() -> TextGenerator:
    if not API_KEY:
        raise RuntimeError("请先配置 API_KEY（在 .env 文件中）")
    return TextGenerator(API_KEY, API_ENDPOINT, TEXT_MODEL)


def make_image_generator(
    style: str = DEFAULT_IMAGE_STYLE,
    service: str = "doubao",
    image_size: str = "1104x1472",
    session_dir: Optional[str] = None,
    character_description: str = "",
) -> ImageGenerator:
    gen = ImageGenerator(
        API_KEY,
        str(state.resolve_output_dir()),
        style=style,
        service=service,
        session_dir=session_dir or "",
        image_size=image_size,
    )
    if character_description:
        gen.character_description = character_description
    return gen


def normalize_scene(scene: Dict[str, Any], index: int, session_dir: str) -> Dict[str, Any]:
    """把内存里的场景对象转成前端可直接渲染的结构。"""
    img_path = scene.get("image_path") or ""
    return {
        "index": index,
        "text": scene.get("text", ""),
        "text_en": scene.get("text_en", ""),
        "image_prompt": scene.get("image_prompt", ""),
        "image_url": state.image_url(session_dir, img_path) if img_path else "",
        "has_image": bool(img_path),
    }


def public_story(session_dir: str) -> Dict[str, Any]:
    """把 session 快照转成完整的前端视图模型。"""
    data = state.get_session(session_dir) or {}
    scenes = data.get("scenes", []) or []
    return {
        "session_dir": session_dir,
        "idea": data.get("idea", ""),
        "character": data.get("character", ""),
        "character_description": data.get("character_description", ""),
        "num_scenes": len(scenes),
        "image_service": data.get("image_service", ""),
        "image_size": data.get("image_size", ""),
        "image_style": data.get("image_style", ""),
        "author": data.get("author", ""),
        "title": data.get("title", ""),
        "scenes": [normalize_scene(s, i, session_dir) for i, s in enumerate(scenes, 1)],
        "updated_at": data.get("updated_at", 0.0),
    }
