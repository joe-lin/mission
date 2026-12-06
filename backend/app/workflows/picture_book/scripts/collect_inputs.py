"""绘本工作流：收集并规范化节点内定义的运行参数。"""
from __future__ import annotations

from _common import emit, read_input


def main() -> None:
    data = read_input()
    idea = str(data.get("idea") or "").strip()
    character = str(data.get("character") or "").strip()
    num_scenes = int(data.get("num_scenes") or 4)
    if not idea:
        raise RuntimeError("缺少故事创意 idea")
    if not character:
        raise RuntimeError("缺少主角名字 character")
    if not 1 <= num_scenes <= 30:
        raise RuntimeError("num_scenes 必须在 1~30 之间")

    emit({
        "idea": idea,
        "character": character,
        "num_scenes": num_scenes,
        "image_service": str(data.get("image_service") or "tongyi").strip(),
        "image_size": str(data.get("image_size") or "1104x1472").strip(),
        "style": str(data.get("style") or "卡通").strip(),
        "title": str(data.get("title") or character).strip(),
        "author": str(data.get("author") or "Mission").strip(),
    })


if __name__ == "__main__":
    main()
