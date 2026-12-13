"""微信公众号一键发布pro（wechat-publisher-maxpro）的 praisonai 工具适配器。

praisonai 的 Agent 没有 shell/exec 工具，无法自己跑 node/playwright，
所以把技能的 6 步 CLI 流水线（WeDraft 排版 → 渲染 Mermaid → 生成封面 →
上传图片 → 微信兼容化 → publish.py 发布）整条包进一个 Python 函数，
作为 praisonai 的 callable 工具挂上去，Agent 通过 tool-calling 触发。

技能路径（默认，可用环境变量覆盖）：
  WECHAT_SKILL_ROOT  技能根目录
  WECHAT_NODE        workbuddy 的 node 二进制（WeDraft 用）
  WECHAT_WEDRAFT     WeDraft CLI 入口 cli.mjs
  WECHAT_PY          workbuddy 的 python 环境（脚本依赖 PIL/playwright）

凭证（技能自带逻辑，不在此处处理）：
  环境变量 WECHAT_APPID / WECHAT_APPSECRET，或技能根目录放 .wechat_pub_key
  （两行：AppID\\nAppSecret）。所有子进程都 cwd=技能根目录，确保能找到凭证。
"""

import os
import re
import sys
import json
import glob
import shutil
import subprocess
import tempfile
from pathlib import Path

SKILL_ROOT = Path(os.environ.get(
    "WECHAT_SKILL_ROOT",
    "/Users/joe/.workbuddy/skills/wechat-publisher-maxpro",
)).expanduser()

def _default_node() -> str:
    """从已安装的 workbuddy node 版本中挑一个可用路径，避免版本升级后硬编码失效。"""
    base = Path.home() / ".workbuddy/binaries/node/versions"
    candidates = [base / "current/bin/node", base / "22.23.4-6/bin/node"]
    try:
        candidates += sorted(
            (p / "bin/node" for p in base.iterdir() if p.is_dir()), reverse=True
        )
    except OSError:
        pass
    for path in candidates:
        if path.is_file():
            return str(path)
    return "/usr/bin/node"


NODE = os.environ.get("WECHAT_NODE") or _default_node()
WEDRAFT = os.environ.get(
    "WECHAT_WEDRAFT",
    "/Users/joe/.local/share/wedraft/cli.mjs",
)
PY = os.environ.get(
    "WECHAT_PY",
    "/Users/joe/.workbuddy/binaries/python/envs/default/bin/python",
)


class WeChatPublishError(RuntimeError):
    pass


# 单步子进程超时（秒）：防止排版/上传/发布脚本卡死占用 worker。
# 与 manifest.timeout_s=600 的总时长上限配合，这里限制的是每一步。
_STEP_TIMEOUT_S = int(os.environ.get("WECHAT_STEP_TIMEOUT_S", "120"))


def _run(cmd, step):
    """在技能根目录执行子进程（带超时），失败抛出带上下文的异常。"""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(SKILL_ROOT),
            capture_output=True,
            text=True,
            timeout=_STEP_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise WeChatPublishError(
            f"[{step}] 超时（>{_STEP_TIMEOUT_S}s），已终止子进程；请检查下游服务或调大 WECHAT_STEP_TIMEOUT_S"
        )
    if proc.returncode != 0:
        raise WeChatPublishError(
            f"[{step}] 失败 (exit {proc.returncode}):\n"
            f"cmd: {' '.join(cmd)}\n"
            f"stdout: {proc.stdout[-2000:]}\n"
            f"stderr: {proc.stderr[-2000:]}"
        )
    return proc.stdout


def _extract_mermaid(md_text):
    """抽取 ```mermaid 块，返回 (仅含 mermaid 块的新 md, 是否有图)。"""
    blocks = re.findall(r"```mermaid\s*\n(.*?)```", md_text, re.DOTALL)
    md = "\n\n".join(f"```mermaid\n{b.strip()}\n```" for b in blocks)
    return md, len(blocks) > 0


# 与 skills/fix_wechat_html.py 的 _SLOT 保持一致：正文里可注入的图片槽位。
_IMAGE_SLOT_RE = re.compile(
    r'(?:<img\b[^>]*?\bsrc="data:image/[^"]+"[^>]*>'
    r'|&lt;!--\s*IMG\d+\s*--&gt;'
    r'|<!--\s*IMG\d+\s*-->'
    r'|\bIMGPH\d+\b)',
    re.I,
)


def _count_image_slots(html_text: str) -> int:
    """数出排版 HTML 中真实的图片槽位数，用于裁剪 body_images，防止 URL 数多于槽位。"""
    return len(_IMAGE_SLOT_RE.findall(html_text or ""))


def publish_wechat_oa(
    title: str,
    content: str,
    author: str = "",
    digest: str = "",
    mode: str = "draft",
    cover_path: str = "",
    body_images: list[str] | None = None,
) -> str:
    """
    把一篇文章一键排版并发布到微信公众号（草稿箱或群发）。

    当用户诉求是「发公众号 / 推送到公众号 / 公众号发布 / 微信图文群发 /
    存到草稿箱 / 公众号排版美化」，或提到公众号发布、草稿箱、微信公众平台时调用。
    文章（content）支持 Markdown 或纯文本，可含 ```mermaid 架构图/时序图```，
    会自动本地渲染成图片并注入正文；代码块会自动微信兼容化。

    参数:
      title:   文章标题（必填）
      content: 文章正文（Markdown/纯文本；首行非空行即标题）
      author:  作者名（可选）
      digest:  一句话摘要（可选；不填由排版阶段处理）
      mode:    "draft"（默认，存入草稿箱，所有号可用）或
               "publish"（群发，仅认证服务号，否则返回 48001 无权限）
      cover_path: 可选；已有封面 PNG 路径（工作流「出封面」节点产物）。
                  提供则复用该封面，跳过内部 generate_cover 步骤；缺省仍内部生成。
      body_images: 可选；正文内嵌图片路径列表，按文中 IMGPH0/1/2 槽位的顺序给出。
                   会上传到微信素材库并在兼容化阶段按序注入；不填则正文不得含图片槽位。

    返回: 发布结果摘要（含 media_id / 状态）。
    """
    if mode not in ("draft", "publish"):
        return "❌ mode 只能是 draft 或 publish"

    # 前置检查：关键二进制是否存在
    for name, path in (("WeDraft node", NODE), ("WeDraft CLI", WEDRAFT), ("workbuddy python", PY)):
        if not os.path.exists(path):
            return (f"❌ 未找到 {name}：{path}\n"
                    f"   请确认 WeDraft / workbuddy 二进制已安装，"
                    f"或通过环境变量 WECHAT_NODE / WECHAT_WEDRAFT / WECHAT_PY 指定。")

    work = SKILL_ROOT / "_work"
    # 每次运行前清空：否则上次残留的 _work/render、_work/_mermaid 会让 WeDraft /
    # render_mermaid 在 mkdir 时报 EEXIST（同目录重跑必现）。_work 仅作调试留痕，可重建。
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    # 上传结果缓存跨稿累积（技能 SKILL.md 已明确提示的坑），每次运行前清掉，
    # 避免上一稿的 media_id 串入本次发布。
    (SKILL_ROOT / "scripts" / "_upload_results.json").unlink(missing_ok=True)
    try:
        # 1) 落盘文章（保留原文）
        article_md = work / "article.md"
        article_md.write_text(content, encoding="utf-8")

        # 1.5) 抽取 mermaid 块单独渲染
        diagrams_md, has_mermaid = _extract_mermaid(content)
        if has_mermaid:
            (work / "article.diagrams.md").write_text(diagrams_md, encoding="utf-8")

        # 2) WeDraft 排版：render 产出 body.html / preview.html
        render_dir = work / "render"
        # 不预先创建：交给 WeDraft 自己 mkdir（它发现目录已存在会 EEXIST 报错）
        shutil.rmtree(render_dir, ignore_errors=True)
        _run([NODE, WEDRAFT, "render",
              "--input", str(article_md),
              "--asset-root", str(work),
              "--out", str(render_dir)], "WeDraft 排版")

        html_candidates = sorted(glob.glob(str(render_dir / "*.html")))
        body_html = None
        for p in html_candidates:
            if Path(p).name == "body.html":
                body_html = p
                break
        if body_html is None and html_candidates:
            body_html = html_candidates[0]
        if body_html is None:
            return f"❌ WeDraft render 未产出 HTML，检查 {render_dir}"
        rendered_html = body_html

        # 3) 渲染 Mermaid 图（WeDraft 不渲染，必须本地预渲染）
        image_names = []
        if has_mermaid:
            mermaid_dir = work / "_mermaid"
            shutil.rmtree(mermaid_dir, ignore_errors=True)
            _run([PY, str(SKILL_ROOT / "scripts" / "render_mermaid.py"),
                  "--md", str(work / "article.diagrams.md"),
                  "--out", str(mermaid_dir)], "渲染 Mermaid")
            mermaid_pngs = sorted(glob.glob(str(mermaid_dir / "mermaid_*.png")))
            image_names = [Path(p).name for p in mermaid_pngs]

        # 4) 生成封面（工作流已出封面则复用，避免重复绘制）
        cover_png = work / "cover.png"
        if cover_path and Path(cover_path).is_file():
            shutil.copyfile(cover_path, cover_png)
        else:
            _run([PY, str(SKILL_ROOT / "scripts" / "generate_cover.py"),
                  "--title", title,
                  "--out", str(cover_png)], "生成封面")

        # 正文内嵌图片：只注入正文里真实存在的槽位数，避免
        # "slots(0) != URLs(N)" 导致发布失败。
        # 注意：WeDraft 可能把 ```mermaid 渲染成 <pre> 代码块而非 <!--IMG0--> 槽位，
        # 此时渲染出的 mermaid PNG 没有对应槽位，必须一并裁掉。
        slot_count = _count_image_slots(
            Path(rendered_html).read_text(encoding="utf-8", errors="replace")
        )
        image_names = image_names[:slot_count]  # mermaid 图只保留有槽位的部分
        body_slot_capacity = max(0, slot_count - len(image_names))
        body_image_names: list[str] = []
        for idx, src in enumerate((body_images or [])[:body_slot_capacity]):
            src_path = Path(src)
            if not src_path.is_file():
                return f"❌ 正文图片不存在：{src}"
            name = f"imgph_{idx}{src_path.suffix.lower() or '.png'}"
            shutil.copyfile(src_path, work / name)
            body_image_names.append(name)

        # 5) 上传图片（封面 + mermaid 图 + 正文内嵌图），结果写 scripts/_upload_results.json
        upload_files = [str(cover_png)] + [
            str(mermaid_dir / name) for name in image_names
        ] + [str(work / name) for name in body_image_names]
        _run([PY, str(SKILL_ROOT / "scripts" / "upload_image.py"), *upload_files],
             "上传图片")
        upload_results = json.loads(
            (SKILL_ROOT / "scripts" / "_upload_results.json").read_text(encoding="utf-8")
        )
        cover_media_id = upload_results.get("cover.png", {}).get("media_id", "")
        if not cover_media_id:
            return "❌ 未拿到封面 media_id，发布中止"

        # 6) 微信兼容化：代码块改写 + data:image/占位 → 托管 URL
        final_html = work / "final.html"
        fix_cmd = [
            PY, str(SKILL_ROOT / "scripts" / "fix_wechat_html.py"),
            "--input", rendered_html,
            "--out", str(final_html),
            "--upload-results", str(SKILL_ROOT / "scripts" / "_upload_results.json"),
        ]
        # 图片按正文槽位出现顺序注入：mermaid 图在前，正文内嵌图（IMGPH）在后。
        # 对同时含两类图的文稿，调用方应按槽位顺序组织；当前技能文稿用 IMGPH，无 mermaid。
        fix_image_names = image_names + body_image_names
        if fix_image_names:
            fix_cmd += ["--image-names", *fix_image_names]
        _run(fix_cmd, "微信兼容化")

        # 7) 发布
        if mode == "draft":
            out = _run([PY, str(SKILL_ROOT / "scripts" / "publish.py"), "draft",
                        "--title", title,
                        "--author", author,
                        "--content-file", str(final_html),
                        "--digest", digest,
                        "--thumb-media-id", cover_media_id], "发布到草稿箱")
            return f"✅ 已存入草稿箱\n{out.strip()[-500:]}"
        else:
            # 先 draft 拿 media_id，再 publish 群发
            draft_out = _run([PY, str(SKILL_ROOT / "scripts" / "publish.py"), "draft",
                              "--title", title,
                              "--author", author,
                              "--content-file", str(final_html),
                              "--digest", digest,
                              "--thumb-media-id", cover_media_id], "存草稿拿 media_id")
            m = re.search(r"media_id:\s*(\S+)", draft_out)
            if not m:
                return f"❌ 未从 draft 输出解析到 media_id：\n{draft_out[-500:]}"
            media_id = m.group(1)
            pub_out = _run([PY, str(SKILL_ROOT / "scripts" / "publish.py"), "publish",
                            "--media-id", media_id], "群发发布")
            return f"✅ 已提交群发\n{pub_out.strip()[-500:]}"
    except WeChatPublishError as e:
        return f"❌ 发布失败：{e}"
    finally:
        # 保留 _work 便于排查；如需自动清理取消下行注释
        # shutil.rmtree(work, ignore_errors=True)
        pass


if __name__ == "__main__":
    # 本地自测（不会真实发布，用 dry-run 风格需手动加）
    sample = "# 测试标题\n\n正文一段。\n\n```mermaid\nflowchart TD;A-->B;\n```\n"
    print(publish_wechat_oa("测试标题", sample, mode="draft"))
