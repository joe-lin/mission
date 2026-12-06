"""绘本工作流：校验 StoryCraft 仓库与生成配置。"""
from __future__ import annotations

from _common import emit, preload, read_input, upstream_json


def main() -> None:
    data = read_input()
    params = upstream_json(data, "book-inputs", {}) or {}
    repo, services, state, config = preload()
    output_dir = state.resolve_output_dir()
    output_dir.mkdir(parents=True, exist_ok=True)

    image_service = str(params.get("image_service") or data.get("image_service") or config.IMAGE_SERVICE or "tongyi")
    image_size = str(params.get("image_size") or data.get("image_size") or config.IMAGE_SIZE or "1104x1472")
    api_configured = bool(config.API_KEY)

    emit({
        "repo": str(repo),
        "output_dir": str(output_dir),
        "text_model": config.TEXT_MODEL,
        "image_service": image_service,
        "image_size": image_size,
        "api_configured": api_configured,
        "services": sorted(services.SERVICE_LABELS),
    })


if __name__ == "__main__":
    main()
