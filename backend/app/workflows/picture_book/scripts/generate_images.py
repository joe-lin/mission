"""绘本工作流：翻译、生成绘画提示词并批量生成插画。"""
from __future__ import annotations

from _common import (
    emit, is_placeholder_image, preload, read_input, require, upstream_json,
)


def main() -> None:
    data = read_input()
    _, services, state, config = preload()

    story = upstream_json(data, "story", {}) or {}
    params = upstream_json(data, "book-inputs", {}) or {}
    session_dir = str(data.get("session_dir") or story.get("session_dir") or "")
    if not session_dir:
        session_dir = str(require(data, "session_dir"))

    session = state.get_session(session_dir)
    if not session:
        raise RuntimeError(f"StoryCraft 会话不存在: {session_dir}")

    scenes = session.get("scenes") or []
    if not scenes:
        raise RuntimeError("会话中没有可生成插画的场景")

    character_description = str(session.get("character_description") or "")
    text_gen = services.make_text_generator()

    if any(not scene.get("text_en") for scene in scenes):
        translations = text_gen.translate_scenes_batch(scenes)
        if len(translations) != len(scenes):
            raise RuntimeError("英文翻译数量与场景数量不一致")
        for scene, translation in zip(scenes, translations):
            scene["text_en"] = translation

    if any(not scene.get("image_prompt") for scene in scenes):
        prompts = text_gen.generate_image_prompts_batch(scenes, character_description)
        if len(prompts) != len(scenes):
            raise RuntimeError("绘画提示词数量与场景数量不一致")
        for scene, prompt in zip(scenes, prompts):
            scene["image_prompt"] = prompt

    if any(not str(scene.get("image_prompt") or "").strip() for scene in scenes):
        raise RuntimeError("绘画提示词存在空值，已阻断生图")

    service = str(params.get("image_service") or data.get("image_service") or config.IMAGE_SERVICE or "tongyi")
    image_size = str(params.get("image_size") or data.get("image_size") or config.IMAGE_SIZE or "1104x1472")
    style = str(params.get("style") or data.get("style") or "卡通")

    image_gen = services.make_image_generator(
        style=style,
        service=service,
        image_size=image_size,
        session_dir=session_dir,
        character_description=character_description,
    )
    prompts = [str(scene.get("image_prompt") or "") for scene in scenes]
    image_paths = image_gen.generate_batch(prompts, character_description)
    if len(image_paths) != len(scenes):
        raise RuntimeError("生成图片数量与场景数量不一致")

    for scene, path in zip(scenes, image_paths):
        if is_placeholder_image(path):
            raise RuntimeError(f"检测到占位图，不视为成功: {path}")
        scene["image_path"] = path

    state.upsert_session(session_dir, {
        "image_service": service,
        "image_size": image_size,
        "image_style": style,
        "scenes": scenes,
    })

    emit({
        "session_dir": session_dir,
        "image_service": service,
        "image_size": image_size,
        "style": style,
        "scenes": [{
            "index": i,
            "text": scene.get("text", ""),
            "text_en": scene.get("text_en", ""),
            "image_prompt": scene.get("image_prompt", ""),
            "image_path": scene.get("image_path", ""),
        } for i, scene in enumerate(scenes, 1)],
    })


if __name__ == "__main__":
    main()
