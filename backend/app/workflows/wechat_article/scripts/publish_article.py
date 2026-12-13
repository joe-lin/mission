"""加字排版：复用 wechat-publisher-maxpro 技能完成排版 + 上传 + 存草稿/群发。

输入（stdin JSON）：article 节点输出（文案 Markdown）+ cover 节点输出（封面路径）
+ 运行参数（author / publish_mode）。输出（stdout JSON）：title / mode / result。

内部流程：落盘 → WeDraft render 排版 → Mermaid 渲染 → 复用封面 → 上传图片
→ 微信兼容化 → publish.py 存草稿/群发。title 取文案一级标题。
"""
from __future__ import annotations

import os

from _common import emit, extract_title, read_input, upstream_json


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("text", "content", "article", "output"):
            if isinstance(value.get(key), str):
                return value[key]
    return str(value or "")


def main() -> None:
    data = read_input()
    article_obj = upstream_json(data, "article", {})
    cover_obj = upstream_json(data, "cover", {})

    article_text = _as_text(article_obj) or str(data.get("article") or "")
    title = extract_title(article_text, fallback=str(data.get("direction") or "未命名选题"))

    cover_path = ""
    if isinstance(cover_obj, dict):
        cover_path = str(cover_obj.get("cover_path") or "")

    mode = str(data.get("publish_mode") or "draft").strip()
    if mode not in ("draft", "publish"):
        mode = "draft"
    author = str(data.get("author") or "").strip()
    digest = ""
    if isinstance(article_obj, dict):
        digest = str(article_obj.get("digest") or "")

    env = dict(os.environ)
    # 显式设置便于技能子进程读取凭证（始终来自环境变量，不落库）。
    if author:
        env.setdefault("WECHAT_AUTHOR", author)

    from agent.tools.wechat_publisher import publish_wechat_oa

    body_images = [
        p.strip() for p in str(data.get("body_images") or "").split(",") if p.strip()
    ]
    result = publish_wechat_oa(
        title=title,
        content=article_text,
        author=author,
        digest=digest,
        mode=mode,
        cover_path=cover_path,
        body_images=body_images,
    )
    # 发布失败以 ❌ 字符串返回（不抛异常），必须转成非零退出，
    # 否则引擎只按退出码判成功，会把失败节点标成 succeeded。
    if str(result).lstrip().startswith("❌"):
        raise RuntimeError(f"公众号发布失败：{result}")
    emit({"title": title, "mode": mode, "cover_path": cover_path, "result": result})


if __name__ == "__main__":
    main()
