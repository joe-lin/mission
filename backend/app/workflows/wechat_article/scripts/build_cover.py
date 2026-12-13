"""出封面：调用 wechat-publisher-maxpro 技能的 generate_cover.py 生成封面 PNG。

输入（stdin JSON）：上游 article 节点输出（Markdown 文案）+ 运行参数。
输出（stdout JSON）：title / subtitle / cover_path；cover_path 供下游上传使用。

封面文案对齐 Laya 技术分享的既有风格：
  大字 = <主体> 技术分享（由一级标题前缀归一化），副标题 = 标题冒号后的价值点。
  例：《Laya 技术分享：不生成文本，还能边用边学》→ 大字「Laya 技术分享」+ 小字「不生成文本，还能边用边学」。
可用 cover_title / cover_subtitle 运行参数显式覆盖。
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from _common import emit, extract_title, read_input, upstream_json


def split_cover_text(article_title: str) -> tuple[str, str]:
    """把文章标题拆成 (封面大字, 封面副标题)，规则同 Laya 技术分享封面。"""
    raw = (article_title or "").strip()
    # 按中/英文冒号切分：前段是主体，后段是价值点副标题
    parts = re.split(r"[：:]", raw, maxsplit=1)
    head = parts[0].strip()
    tail = parts[1].strip() if len(parts) > 1 else ""

    # 主体归一化：去掉「拆解/解析/详解」等修饰词，补上「技术分享」
    subject = re.sub(r"\s*(?:拆解|解析|详解|介绍)$", "", head).strip() or head
    if subject.endswith("技术分享"):
        title = subject
    else:
        title = f"{subject} 技术分享"

    # 副标题：去掉可能残留的「拆解：」前缀
    subtitle = re.sub(r"^(?:拆解|解析|详解)\s*[:：]?\s*", "", tail).strip()
    return title, subtitle


def _skill_paths():
    """复用 wechat_publisher 的路径解析（技能根目录与 workbuddy python）。"""
    from agent.tools import wechat_publisher as wp
    return wp.SKILL_ROOT, wp.PY


def main() -> None:
    data = read_input()
    article_obj = upstream_json(data, "article", {})
    article = article_obj.get("text") if isinstance(article_obj, dict) else article_obj
    article_text = str(article or data.get("article") or "")
    article_title = extract_title(article_text, fallback=str(data.get("direction") or "未命名选题"))
    cover_title, cover_subtitle = split_cover_text(article_title)

    # 显式运行参数优先
    title = str(data.get("cover_title") or "").strip() or cover_title
    subtitle = str(data.get("cover_subtitle") or "").strip() or cover_subtitle

    skill_root, py = _skill_paths()
    out_dir = Path(tempfile.gettempdir()) / "mission-wechat-cover"
    out_dir.mkdir(parents=True, exist_ok=True)
    cover_path = out_dir / "cover.png"

    cmd = [str(py), str(skill_root / "scripts" / "generate_cover.py"),
           "--title", title, "--out", str(cover_path)]
    if subtitle:
        cmd += ["--subtitle", subtitle[:60]]
    tag = str(data.get("style") or "").strip()
    if tag:
        cmd += ["--tag", tag[:20]]

    env = dict(os.environ)
    proc = subprocess.run(cmd, cwd=str(skill_root), capture_output=True, text=True,
                          env=env, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"封面生成失败: {(proc.stderr or proc.stdout)[-500:]}")
    if not cover_path.is_file():
        raise RuntimeError(f"封面生成未产出文件: {cover_path}")

    emit({
        "title": title,
        "subtitle": subtitle,
        "article_title": article_title,
        "cover_path": str(cover_path),
        "note": proc.stdout.strip()[-200:],
    })


if __name__ == "__main__":
    main()
