"""发布头条：复用文案与封面，调用项目内 toutiao-publisher-maxpro 技能发布图文。

输入（stdin JSON）：article 节点输出（Markdown 文案）+ cover 节点输出（封面路径）
+ 运行参数（toutiao_headless / toutiao_allow_duplicate / toutiao_draft /）。
输出（stdout JSON）：title / url / result；失败以 ❌ 开头（引擎会判节点 failed）。

登录态复用 workbuddy 已扫码的 profile（TOUTIAO_PROFILE_DIR 可覆盖），不入库。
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


def _as_bool(value, default: bool) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "y", "on")


def main() -> None:
    data = read_input()
    article_obj = upstream_json(data, "article", {})
    cover_obj = upstream_json(data, "cover", {})
    article_text = _as_text(article_obj) or str(data.get("article") or "")
    title = extract_title(article_text, fallback=str(data.get("direction") or "未命名选题"))

    cover_path = ""
    if isinstance(cover_obj, dict):
        cover_path = str(cover_obj.get("cover_path") or "")
    if not cover_path or not os.path.isfile(cover_path):
        raise RuntimeError("头条发布缺少有效封面路径（依赖「出封面」节点产物）")

    from agent.tools import toutiao_publisher as tp

    # mermaid 图：头条拒绝外链图、需本地 PNG；正文无 mermaid 块则不传。
    mermaid_pngs = [
        p.strip() for p in str(data.get("toutiao_mermaid_pngs") or "").split(",") if p.strip()
    ]
    result = tp.publish_to_toutiao(
        title=title,
        content=article_text,
        cover_path=cover_path,
        headless=_as_bool(data.get("toutiao_headless"), True),
        allow_duplicate=_as_bool(data.get("toutiao_allow_duplicate"), False),
        draft=_as_bool(data.get("toutiao_draft"), False),
        mermaid_pngs=mermaid_pngs or None,
    )
    if str(result).lstrip().startswith("❌"):
        raise RuntimeError(f"头条发布失败：{result}")
    emit({"title": title, "cover_path": cover_path, "result": result})


if __name__ == "__main__":
    main()
