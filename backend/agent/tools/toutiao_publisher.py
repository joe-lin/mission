"""今日头条发布技能（toutiao-publisher-maxpro）的 Python 适配器。

技能脚本已随项目安装到 agent/skills/toutiao-publisher-maxpro/scripts/，
但登录态（toutiao_profile，200MB+ 且含凭证）不入库：默认复用 workbuddy 已扫码的
profile 目录，可用 TOUTIAO_PROFILE_DIR 覆盖。

依赖 playwright / markdown 由带这些包的 Python 解释器提供：
  TOUTIAO_PY         指定解释器（推荐 workbuddy 的 python env）
  否则用当前 sys.executable（若已装依赖）。

所有子进程 cwd=技能 scripts 目录，脚本会据此找 profile、写诊断文件。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills" / "toutiao-publisher-maxpro"
SCRIPTS_DIR = SKILL_DIR / "scripts"
PUBLISH_SCRIPT = SCRIPTS_DIR / "publish_to_toutiao.py"
URL_SCRIPT = SCRIPTS_DIR / "get_article_url.py"

# mermaid 渲染复用 wechat-publisher-maxpro 技能（已验证的本地渲染链路）。
WECHAT_SKILL_ROOT = Path(os.environ.get(
    "WECHAT_SKILL_ROOT",
    "/Users/joe/.workbuddy/skills/wechat-publisher-maxpro",
)).expanduser()
RENDER_MERMAID_SCRIPT = WECHAT_SKILL_ROOT / "scripts" / "render_mermaid.py"
_MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*\n.*?```", re.DOTALL)

# 已扫码登录态放在 workbuddy 原技能目录，不随项目复制；外置可覆盖。
DEFAULT_PROFILE_DIR = (
    Path.home() / ".workbuddy/skills/toutiao-publisher-maxpro/scripts/toutiao_profile"
)


def _python() -> str:
    override = os.environ.get("TOUTIAO_PY")
    if override:
        return override
    # 优先用已装 playwright/markdown 的 workbuddy python；否则回退当前解释器。
    candidate = Path.home() / ".workbuddy/binaries/python/envs/default/bin/python"
    if candidate.is_file():
        return str(candidate)
    return sys.executable


def _base_env() -> dict:
    env = dict(os.environ)
    profile = os.environ.get("TOUTIAO_PROFILE_DIR") or str(DEFAULT_PROFILE_DIR)
    env.setdefault("TOUTIAO_PROFILE_DIR", profile)
    return env


def _run(args: list[str], step: str, timeout_s: int = 180) -> str:
    try:
        proc = subprocess.run(
            [_python(), *[str(a) for a in args]],
            cwd=str(SCRIPTS_DIR), env=_base_env(),
            capture_output=True, text=True, timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return f"❌ [{step}] 超时（{timeout_s}s）"
    except Exception as exc:  # noqa: BLE001
        return f"❌ [{step}] {type(exc).__name__}: {exc}"
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    combined = f"{out}\n{err}".strip()
    if proc.returncode != 0:
        return f"❌ [{step}] 退出码 {proc.returncode}：{combined[-800:]}"
    return combined


def _mermaid_render_python() -> str:
    """渲染 mermaid 需 playwright，用 wechat 技能约定的解释器（可覆盖）。"""
    return os.environ.get("WECHAT_PY") or _python()


def _resolve_mermaid(
    body: str, mermaid_pngs: list[str],
) -> tuple[str, list[str], Path | None]:
    """处理正文里的 mermaid 块，返回 (正文, 最终 png 列表, 临时目录待清理)。

    - 正文无 mermaid：原样返回；
    - 调用方已传 png：原样返回；
    - 有 mermaid 但没传 png：尝试本地渲染成 PNG；渲染失败则把 ```mermaid
      降级为 ```text 代码块，保证头条守卫不拦截、正文不残留占位文本。
    """
    if not _MERMAID_BLOCK_RE.search(body):
        return body, list(mermaid_pngs), None
    if mermaid_pngs:
        return body, list(mermaid_pngs), None

    tmp_dir = Path(tempfile.mkdtemp(prefix="toutiao-mermaid-"))
    if not RENDER_MERMAID_SCRIPT.is_file():
        return _downgrade_mermaid(body), [], tmp_dir
    try:
        md_path = tmp_dir / "diagrams.md"
        md_path.write_text(body, encoding="utf-8")
        out_dir = tmp_dir / "png"
        proc = subprocess.run(
            [_mermaid_render_python(), str(RENDER_MERMAID_SCRIPT),
             "--md", str(md_path), "--out", str(out_dir)],
            cwd=str(WECHAT_SKILL_ROOT), capture_output=True, text=True, timeout=180,
        )
        pngs = sorted(str(p) for p in out_dir.glob("mermaid_*.png")) if proc.returncode == 0 else []
    except Exception:  # noqa: BLE001 - 渲染不可用即降级
        pngs = []
    if pngs:
        return body, pngs, tmp_dir
    return _downgrade_mermaid(body), [], tmp_dir


def _downgrade_mermaid(body: str) -> str:
    """```mermaid → ```text：保留图源码供读者阅读，避免头条守卫拦截。"""
    return _MERMAID_BLOCK_RE.sub(
        lambda m: m.group(0).replace("```mermaid", "```text", 1), body
    )


def publish_to_toutiao(
    title: str,
    content: str,
    cover_path: str = "",
    *,
    headless: bool = True,
    allow_duplicate: bool = False,
    mermaid_pngs: list[str] | None = None,
    draft: bool = False,
    content_file: str = "",
) -> str:
    """把文章发布到今日头条（图文）。返回发布结果摘要。

    title: 文章标题；content: Markdown/HTML 正文，或 content_file 提供文件路径。
    cover_path: 封面图本地路径（头条封面必填）。
    headless: 复用已扫码登录态时无头发布，默认 True。
    allow_duplicate: 跳过发布前查重，默认 False（防重复）。
    mermaid_pngs: mermaid 图路径列表；不传时若正文含 ```mermaid 块会自动本地
                  渲染成 PNG，渲染失败则降级为文本代码块（不会发布占位文本）。
    draft: 只存草稿不发布。
    """
    title = str(title or "").strip()
    if not title:
        return "❌ 头条发布失败：缺少标题"
    body = str(content or "")
    if not body.strip() and not content_file:
        return "❌ 头条发布失败：正文为空"
    # content_file 情形先读出正文，才能检测并渲染其中的 mermaid 块
    if content_file and Path(content_file).is_file():
        body = Path(content_file).read_text(encoding="utf-8")

    # 含 mermaid 且未传 PNG 时自动本地渲染；失败降级为文本代码块，避免发布被守卫拦截。
    body, mermaid_pngs, mermaid_tmp = _resolve_mermaid(body, list(mermaid_pngs or []))

    # 正文落盘为 .md，避免命令行长度限制与转义问题
    fd, target_path = tempfile.mkstemp(suffix=".md", prefix="toutiao-article-")
    os.close(fd)
    Path(target_path).write_text(body, encoding="utf-8")

    args = [PUBLISH_SCRIPT, "--title", title, "--content-file", str(target_path)]
    if cover_path and Path(cover_path).is_file():
        args += ["--cover", str(cover_path)]
    if headless:
        args += ["--headless"]
    if allow_duplicate:
        args += ["--allow-duplicate"]
    if draft:
        args += ["--draft"]
    if mermaid_pngs:
        args += ["--mermaid-pngs", ",".join(str(p) for p in mermaid_pngs)]

    try:
        result = _run(args, "发布头条", timeout_s=240)
        url = ""
        if not result.startswith("❌"):
            url = get_article_url(title, headless=headless)
        suffix = f"\n公开链接：{url}" if url else ""
        return f"{result}{suffix}"
    finally:
        for p in (target_path,):
            try:
                Path(p).unlink(missing_ok=True)
            except OSError:
                pass
        if mermaid_tmp:
            shutil.rmtree(mermaid_tmp, ignore_errors=True)


def get_article_url(title: str, *, headless: bool = True, include_reviewing: bool = False) -> str:
    """发布后按标题取公开 /item/ 链接；审核中可能取不到，返回空串。"""
    args = [URL_SCRIPT, "--title", str(title or "")]
    if headless:
        args += ["--headless"]
    if include_reviewing:
        args += ["--include-reviewing"]
    result = _run(args, "取头条链接", timeout_s=120)
    if result.startswith("❌"):
        return ""
    for line in result.splitlines():
        if "https://www.toutiao.com/item/" in line:
            return line[line.index("https://www.toutiao.com/item/"):].strip().split()[0]
    return ""


TOUTIAO_PUBLISH_TOOL = publish_to_toutiao
