"""绘本工作流：生成中文故事并创建 StoryCraft 会话目录。"""
from __future__ import annotations

from _common import emit, preload, read_input, scene_text, upstream_json


def main() -> None:
    data = read_input()
    params = upstream_json(data, "book-inputs", {}) or {}
    _, services, state, _ = preload()

    idea = str(params.get("idea") or data.get("idea") or "").strip()
    character = str(params.get("character") or data.get("character") or "").strip()
    if not idea or not character:
        raise RuntimeError("缺少故事创意或主角名字，请检查「绘本参数」节点")
    num_scenes = int(params.get("num_scenes") or data.get("num_scenes") or 6)
    if not 1 <= num_scenes <= 30:
        raise RuntimeError("num_scenes 必须在 1~30 之间")

    generator = services.make_text_generator()
    story = generator.generate_story(idea, character, num_scenes, chinese_only=True)
    scenes = story.get("scenes") or []
    if len(scenes) != num_scenes:
        raise RuntimeError(f"故事场景数量异常: 期望 {num_scenes}，实际 {len(scenes)}")
    if any(not scene_text(scene) for scene in scenes):
        raise RuntimeError("故事生成返回空场景，已阻断以避免占位内容进入绘本")

    for scene in scenes:
        for key in ("text_en", "image_prompt", "image_path"):
            scene.pop(key, None)

    character_description = str(story.get("character_description") or "")
    session_dir = services.create_session_dir(character)
    draft_path = services.write_story_draft(
        session_dir, idea, character, character_description, scenes
    )
    state.upsert_session(session_dir, {
        "idea": idea,
        "character": character,
        "num_scenes": len(scenes),
        "character_description": character_description,
        "scenes": scenes,
    })

    emit({
        "session_dir": session_dir,
        "idea": idea,
        "character": character,
        "character_description": character_description,
        "num_scenes": len(scenes),
        "story_draft": draft_path,
        "scenes": [{"index": i, "text": scene_text(s)} for i, s in enumerate(scenes, 1)],
    })


if __name__ == "__main__":
    main()
