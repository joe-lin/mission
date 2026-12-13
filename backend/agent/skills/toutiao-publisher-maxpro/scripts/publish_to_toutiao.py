#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
toutiao-publisher-maxpro —— 通过 Playwright 自动将文章发布到今日头条创作者平台。

用法:
    python publish_to_toutiao.py \
        --title "文章标题" \
        --content-file ./article.html \
        --cover ./cover.png

    # 也可直接传 HTML 字符串
    python publish_to_toutiao.py --title "标题" --content "<p>正文</p>"

    # Markdown 自动转 HTML
    python publish_to_toutiao.py --title "标题" --content-file ./article.md --cover cover.png

说明:
    - 首次运行需手动扫码登录（登录态持久化在 skill 目录的 toutiao_profile/）。
    - 复用登录态后可直接无头发布 (--headless)。
    - 依赖: 任意 Python 3.10+ 环境，安装 playwright 与 markdown 即可
      (pip install playwright markdown && playwright install chromium)。

发布流程（已验证 2026-08 头条图文发布页）:
    1. 标题写入 textarea（placeholder 含"标题"）
    2. 正文通过 document.execCommand('insertHTML') 注入 contenteditable
    3. 封面：选"单图" -> 点 .article-cover-add -> 等待 .btn-upload-handle input[type=file]
       -> set_input_files -> 等待上传 -> 点"确定"（封面 URL 经 spice/image 转 tplv-tt-cover-v2）
    4. 点"预览并发布"切到预览态 -> 点"确认发布" -> POST /mp/agw/article/publish (code:0 即成功)
"""

import argparse
import os
import re
import sys
import json
import time
import base64

from playwright.sync_api import sync_playwright

# 登录态持久化目录：默认放在 skill 目录内，保证多次调用可复用；
# 可用环境变量 TOUTIAO_PROFILE_DIR 外置（升级/重装包时不丢失已扫码的登录态）
SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.environ.get("TOUTIAO_PROFILE_DIR") or os.path.join(SKILL_DIR, "toutiao_profile")

# 浏览器可执行文件：按平台自动选择系统 Chrome 路径，可用环境变量 CHROME_PATH 覆盖
if sys.platform == "darwin":
    DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
elif sys.platform == "win32":
    DEFAULT_CHROME = os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
else:  # linux
    DEFAULT_CHROME = "/usr/bin/google-chrome"

PUBLISH_URL = "https://mp.toutiao.com/profile_v4/graphic/publish"


def _md_to_html_lib(md):
    """优先用 markdown 库（支持表格/代码块/目录），失败回退到内置极简转换。
    先把 ```mermaid 块预渲染为 mermaid.ink 在线图，避免头条显示源码。"""
    md = _mermaid_blocks_to_img(md)
    try:
        import markdown
        return markdown.markdown(md, extensions=["tables", "fenced_code", "toc"])
    except Exception:
        return _md_to_html_naive(md)


def _mermaid_blocks_to_img(md):
    """把 ```mermaid 块替换为带序号的占位段落。正文注入后再通过'粘贴链路'把真实 PNG 粘入，
    占位段落随即被删除。

    原因：头条正文编辑器会直接剥离 execCommand('insertHTML') 注入的 <img>（诊断已验证），
    仅接受经自身粘贴/上传管线插入的图；故 mermaid 图必须经合成 paste 事件（携带 PNG 文件）
    自动上传，而非把 <img src> 写进 HTML。
    """
    pat = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)
    counter = [0]
    def repl(m):
        i = counter[0]; counter[0] += 1
        # 用纯文本标记占位（不依赖 data-* 属性，因头条编辑器会剥离 insertHTML 的自定义属性）；
        # 注入后按精确文本匹配定位，paste 真图后删除该占位段落。
        return '<p>%%MERMAID_IDX_{0}%%</p>'.format(i)
    return pat.sub(repl, md)


def _md_to_html_naive(md):
    out, in_list = [], [False]

    def close_list():
        if in_list[0]:
            out.append("</ul>"); in_list[0] = False

    for line in md.splitlines():
        s = line.strip()
        if not s:
            close_list(); continue
        if s.startswith("### "):
            close_list(); out.append("<h3>{}</h3>".format(s[4:]))
        elif s.startswith("## "):
            close_list(); out.append("<h2>{}</h2>".format(s[3:]))
        elif s.startswith("# "):
            close_list(); out.append("<h1>{}</h1>".format(s[2:]))
        elif re.match(r"^[-*]\s+", s):
            if not in_list[0]:
                out.append("<ul>"); in_list[0] = True
            out.append("<li>{}</li>".format(re.sub(r"^[-*]\s+", "", s)))
        else:
            close_list(); out.append("<p>{}</p>".format(s))
    close_list()
    return "\n".join(out)


def _read_content(content, content_file):
    if content_file:
        with open(content_file, "r", encoding="utf-8") as f:
            raw = f.read()
        if content_file.lower().endswith(".md"):
            return _md_to_html_lib(raw)
        if raw.lstrip().startswith("<"):
            return raw
        return "\n".join("<p>{}</p>".format(ln) for ln in raw.splitlines() if ln.strip())
    if content:
        return content if content.lstrip().startswith("<") else "<p>{}</p>".format(content)
    raise SystemExit("❌ 必须提供 --content 或 --content-file")


def _get_plain_text(html):
    t = html.replace("<p>", "\n").replace("</p>", "").replace("<br>", "\n")
    return re.sub(r"<[^>]+>", "", t).strip()


def hide_ai(page):
    """隐藏/移除可能拦截点击的 AI 助手抽屉/遮罩/侧边栏。

    修复点（2026-09-10）：
    1) 原 class 选择器漏写 '.'，导致 drawer/mask 根本没被选到；
    2) mermaid 注入后 AI 抽屉可能复现，直接把抽屉/遮罩从 DOM 移除（display:none 可能被脚本重置）；
    3) 移除全页 inert 属性（AI drawer 会给主内容区加 inert，导致封面按钮不响应 click）；
    4) 按 class 子串兜底匹配 drawer/mask/ai-assistant，并隐藏右侧 fixed 抽屉与高 z-index 遮罩。
    """
    try:
        page.evaluate(r"""() => {
            // 关键修复（2026-09-10）：hide_ai 绝不能误删封面上传弹层。
            // 封面上传弹层是一个 modal/dialog，旧逻辑按 'modal'/'drawer' 子串或高 z-index
            // 把封面弹层连同其 file input 一起 remove 了，导致"点击成功却永远检测不到 file input"。
            // 故：① 只移除 AI 助手专用 class 与含 AI 文本的元素；② 任何含 file input 的元素一律跳过。
            const hasFile = (el) => el && el.querySelector && el.querySelector('input[type=file]');
            const remove = (el) => {
                if(!el) return;
                // 跳过含 file input 的元素（封面上传弹层）——这是核心保护
                if (hasFile(el) || (el.parentElement && hasFile(el.parentElement))) return;
                try{ el.parentNode.removeChild(el); }catch(e){
                    el.style.display='none'; el.style.pointerEvents='none';
                    el.style.visibility='hidden'; el.style.zIndex='-1';
                }
            };

            // 1) AI 助手专用 class（带 .）——直接移除
            ['.byte-drawer-mask','.byte-drawer-wrapper','.ai-assistant-drawer','.ai-assistant',
             '.byte-modal-mask','.byte-modal-wrapper'].forEach(s=>
                document.querySelectorAll(s).forEach(remove));

            // 2) 仅按 AI 助手相关子串兜底（不再匹配通用的 modal/drawer，避免误删封面弹层）
            const classFragments = ['ai-assistant','byte-drawer'];
            [...document.querySelectorAll('*')].forEach(el => {
                const c = (el.className || '').toString();
                if(classFragments.some(f => c.includes(f))) remove(el);
            });

            // 3) 按文本匹配 AI 创作助手（覆盖 class 改名）；封面弹层文本不含这些关键词，安全
            const keywords = ['头条创作助手','AI 创作助手','AI 创作内容建议','创作热点推荐','AI 创作','AI 助手'];
            [...document.querySelectorAll('div,aside,section,nav')].forEach(el => {
                const t = el.innerText || '';
                if (el.children.length > 0 && el.children.length < 80
                    && keywords.some(k => t.includes(k)) && t.length < 3000) {
                    remove(el);
                }
            });

            // 4) 移除全页 inert 属性（关键：AI drawer 会给主内容区加 inert，使封面按钮失活）
            document.querySelectorAll('[inert]').forEach(el => el.removeAttribute('inert'));
        }""")
        page.wait_for_timeout(300)
    except Exception as e:
        print("⚠️ 关闭 AI 抽屉时忽略:", e)


def _uncheck_first_publish(page):
    """取消勾选「首发」控件，保证文章不带首发标识。

    头条发布确认层 / 右侧设置区存在「首发」开关（勾选后文章带「首发」标识）。
    本函数只处理 checked 态且文案含「首发」的控件，找不到/未勾选时静默返回 0，
    不干预「原创声明」等其他开关。原生 checkbox 与 el-switch 均用 click() 触发，
    直接改 checked 不会触发 React onChange。
    """
    try:
        return page.evaluate("""() => {
            const els = [...document.querySelectorAll('input[type=checkbox], input[type=radio], [role=switch], [role=checkbox], .el-switch, .ant-switch, .byte-switch')];
            let n = 0;
            for (const el of els) {
                let on = null;
                if (el.type === 'checkbox' || el.type === 'radio') {
                    on = !!el.checked;
                } else if (el.tagName === 'INPUT') {
                    on = !!el.checked;
                } else {
                    const cls = (el.className || '') + ' ' + (el.getAttribute('aria-checked') || '');
                    on = /is-checked|ant-switch-checked|checked|true/i.test(cls);
                }
                if (!on) continue;
                const label = ((el.closest('label') || {}).innerText || '') + ' '
                            + ((el.parentElement || {}).innerText || '') + ' '
                            + (el.innerText || '');
                if (!/首发/.test(label)) continue;
                el.click();
                n++;
            }
            return n;
        }""")
    except Exception:
        return 0


def _check_duplicate(page, title):
    """发布前查重：仅检查"已发布文章"列表（不查草稿箱）。

    草稿箱页面在持久化上下文中二次 goto 易触发 frame detached / 上下文关闭，
    故跳过该导航以保稳定；已发布文章列表足以覆盖重复发文风险。
    未登录时列表页会重定向到登录页，此时 body 不含标题，按未命中处理。
    返回 (已发布命中, 草稿命中)；草稿命中恒为 False。
    """
    core = (title or "").strip()
    if not core:
        return False, False
    try:
        page.goto("https://mp.toutiao.com/profile_v4/graphic/articles",
                  wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(3000)
        hit = page.evaluate("(t) => document.body.innerText.includes(t)", core)
        print("🔍 查重[已发布文章]: {}".format("发现同标题 ⚠️" if hit else "无同标题 ✓"))
        return bool(hit), False
    except Exception as e:
        print("⚠️ 查重[已发布文章]异常，按未命中继续: {}".format(e))
        return False, False


def _count_published(page, title):
    """发布后事实查重：跳已发布列表，数同标题出现次数。

    头条已发布列表可能分页，仅查第一页作为提示（>=2 即疑似真重复）。
    审核中的文章可能暂不显示在列表，此时返回 0 属正常，由调用方降级为 ℹ️。
    """
    core = (title or "").strip()
    if not core:
        return 0
    try:
        page.goto("https://mp.toutiao.com/profile_v4/graphic/articles",
                  wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(3000)
        cnt = page.evaluate("(t) => { const m=(document.body.innerText||'').match(new RegExp(t,'g')); return m?m.length:0; }", core)
        return int(cnt)
    except Exception as e:
        print("⚠️ 事实查重异常:", e)
        return 0


def set_title(page, title):
    return page.evaluate("""(t) => {
        const ta=[...document.querySelectorAll('textarea')].find(x=>/标题/.test(x.placeholder||''));
        if(!ta) return 'NO TITLE TEXTAREA';
        const setter=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
        setter.call(ta, t);
        ta.dispatchEvent(new Event('input',{bubbles:true}));
        ta.dispatchEvent(new Event('change',{bubbles:true}));
        return 'len='+ta.value.length;
    }""", title)


def set_content(page, html):
    page.evaluate("""(h) => {
        const c=document.querySelector('[contenteditable=true]');
        c.focus();
        c.innerHTML='';
        document.execCommand('insertHTML', false, h);
        c.dispatchEvent(new Event('input',{bubbles:true}));
    }""", html)


def open_cover_dialog(page):
    """打开封面选择弹层并返回是否成功出现本地上传 file input。

    加固点（2026-09-10 关键修复）：
    - hide_ai 原 class 选择器漏写 '.'，导致 AI 抽屉遮罩没被真正隐藏，mermaid 注入后抽屉复现会拦截封面点击；
    - headless 下上传按钮 class 为 .article-cover-add，headful 下为 .upload-btn，均覆盖；
    - 优先 Playwright 原生 click（事件链完整），失败则 fallback 到 dispatch_event / JS click；
    - 检测用更宽泛的 input[type=file]，兼容新版弹层 class 变化。
    """
    # 关闭/重关 AI 抽屉：mermaid 注入后抽屉可能复现，必须确保 cover 区可点
    for _ in range(2):
        hide_ai(page)
        page.wait_for_timeout(400)

    # 1. 选"单图"并滚动封面区到视口
    page.evaluate("""() => {
        const labels=[...document.querySelectorAll('label')].filter(x=>/单图/.test(x.innerText||''));
        for(const l of labels){ try{l.click();}catch(e){} }
        window.scrollTo(0, document.body.scrollHeight);
        const all=[...document.querySelectorAll('*')];
        const section=all.find(x=>/展示封面/.test(x.innerText||''));
        if(section && section.scrollIntoView) section.scrollIntoView({block:'center', behavior:'instant'});
    }""")
    page.wait_for_timeout(700)

    def _do_click():
        # 2.1 优先原生 click（事件链完整）
        for sel in ['.article-cover-add', '.upload-btn']:
            try:
                loc = page.locator(sel)
                if loc.count():
                    loc.first.scroll_into_view_if_needed()
                    loc.first.click(timeout=5000)
                    print("🖱️ 点击封面按钮 (native click):", sel)
                    return True
            except Exception as e:
                print("⚠️ native click", sel, "失败:", e)
        # 2.2 fallback: dispatch_event / JS click
        for sel in ['.article-cover-add', '.upload-btn']:
            try:
                loc = page.locator(sel)
                if loc.count():
                    loc.first.dispatch_event('click')
                    print("🖱️ 点击封面按钮 (dispatch_event):", sel)
                    return True
            except Exception:
                pass
        clicked = page.evaluate("""() => {
            const e = document.querySelector('.article-cover-add') || document.querySelector('.upload-btn');
            if(e){ e.scrollIntoView({block:'center', behavior:'instant'}); e.click(); return true; }
            return false;
        }""")
        print("🖱️ 点击封面按钮 (JS click):", clicked)
        return clicked

    _do_click()
    page.wait_for_timeout(1200)

    # 3. 轮询 file input 出现
    for i in range(24):  # 12 秒
        page.wait_for_timeout(500)
        hide_ai(page)
        cnt = page.locator('input[type=file]').count()
        if cnt:
            print("✅ 检测到封面上传 file input:", cnt)
            return True
        # 第 3、7 次仍未打开，重试点击
        if i in (3, 7):
            print("🔄 重试打开封面弹层...")
            _do_click()
            page.wait_for_timeout(1000)

    print("❌ 未检测到封面上传 file input")
    return False


def click_button(page, text_regex, label, exclude=("预览", "定时", "取消")):
    return page.evaluate("""(args) => {
        const {re, lab, ex} = args;
        const b=[...document.querySelectorAll('button,[role=button]')].find(x=>new RegExp(re).test(x.innerText) && !ex.some(s=>x.innerText.includes(s)));
        if(!b) return 'NO '+lab;
        b.click();
        return 'clicked '+b.innerText.trim();
    }""", {"re": text_regex, "lab": label, "ex": list(exclude)})


def _focus_placeholder(page, idx):
    """把真实光标放到占位段落上（原生点击 + End 键）。返回 (holder_id, 是否原生点击成功)。

    位置错乱根因（2026-09-11 修复）：旧版用 DOM Range 手工设置选区后再派发 paste，
    但头条 syl 编辑器的内部 selection 不跟随程序化 DOM 选区 → paste 永远插到编辑器
    自己记录的光标处（通常是 set_content 之后的正文末尾），图全部堆到文末。
    真实鼠标点击才会同步编辑器内部光标，paste 才会插到占位段落处。
    """
    mark = "%%MERMAID_IDX_{0}%%".format(idx)
    hid = page.evaluate("""(mark) => {
        const c = document.querySelector('[contenteditable=true]');
        if (!c) return null;
        const h = [...c.querySelectorAll('p,div,span')].find(el => (el.textContent||'').trim() === mark);
        if (!h) return null;
        h.id = '__mm_holder_' + Math.random().toString(36).slice(2, 8);
        h.scrollIntoView({block:'center', behavior:'instant'});
        return h.id;
    }""", mark)
    if not hid:
        return None, False
    try:
        page.locator("#" + hid).click(timeout=5000)
        page.keyboard.press("End")  # 光标移到占位文本行尾 → paste 插在该段内/后，位置即 mermaid 块原位
        # 关键同步（2026-10-29 移植自已验证修复）：click+End 后编辑器内部 selection 需一点时间同步，
        # 立即派发 paste 会插到编辑器自行记录的光标处（通常是正文末尾）→ 图掉文末。等 600ms 再 paste。
        page.wait_for_timeout(600)
        return hid, True
    except Exception as e:
        print("⚠️ 占位段落原生点击失败（将回退 DOM Range 定位）:", e)
        return hid, False


def _inject_one_mermaid(page, idx, png_path):
    """通过合成 paste 事件把一张 PNG 注入正文对应占位段落处。

    头条正文编辑器（contenteditable）会拦截 insertHTML 里的 <img>，但会接受经自身
    粘贴管线插入的图片——合成 ClipboardEvent('paste', {clipboardData: File}) 触发后，
    编辑器自动上传 PNG 并插入可渲染的 <img>。paste 偶发插入 2 份（同 URL），故按 URL 去重。

    位置保证（2026-09-11）：先真实点击占位段落同步编辑器内部光标，再派发 paste；
    注入后校验图是否落在占位段落处，不在则把图节点搬到占位段落之后（DOM 兜底）。

    成功判定：相比粘贴前的图 URL 基线，出现**新 URL**（不能只数 img 数量——
    多张图依次注入时，前一张已存在会导致轮询立即假成功）。
    """
    try:
        with open(png_path, "rb") as f:
            data = f.read()
    except Exception as e:
        print("⚠️ 读取 mermaid 图{}失败: {}".format(idx + 1, e))
        return False

    # 2026-11-11 实测：>600KB 的 PNG 经 paste 上传时，编辑器偶发插入一个永不完成
    # 的占位壳（naturalWidth=0），最终被清理成少一张图。压缩后再注入，仍保持 PNG
    # —— paste 事件的 MIME 硬编码为 image/png，不能换格式。
    if len(data) > 600_000:
        original = len(data)
        try:
            from PIL import Image
            import io
            src = Image.open(io.BytesIO(data))
            # 透明底 PNG 直接 convert("RGB") 会把透明区变黑，先合成到白底。
            if src.mode in ("RGBA", "LA") or (src.mode == "P" and "transparency" in src.info):
                rgba = src.convert("RGBA")
                bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                bg.alpha_composite(rgba)
                src = bg.convert("RGB")
            else:
                src = src.convert("RGB")
            for width in (1400, 1100, 900):
                im = src
                if im.width > width:
                    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG", optimize=True)
                data = buf.getvalue()
                if len(data) <= 500_000:
                    break
                # 照片/艺术图缩到 900px 的 RGB PNG 仍可能 >500KB；256 色调色板
                # 可把 1.15MB 官方截图压到 314KB，肉眼几乎无损。
                q = im.quantize(colors=256, method=Image.FASTOCTREE)
                buf = io.BytesIO()
                q.save(buf, "PNG", optimize=True)
                data = buf.getvalue()
                if len(data) <= 500_000:
                    break
            print("🖼️ mermaid 图{} 已压缩: {} -> {} bytes".format(idx + 1, original, len(data)))
        except Exception as e:
            print("⚠️ mermaid 图{} 压缩失败，按原图继续: {}".format(idx + 1, e))
    b64 = base64.b64encode(data).decode("ascii")

    # 粘贴前的 URL 基线（编辑器里已存在的图，含前面已注入的 mermaid）
    before_urls = page.evaluate(
        """() => { const c=document.querySelector('[contenteditable=true]');
            return c? [...new Set([...c.querySelectorAll('img')].map(im=>im.src))] : []; }"""
    )

    def _do_paste():
        hid, clicked = _focus_placeholder(page, idx)
        if not hid:
            print("⚠️ mermaid 图{} 未找到占位段落 %%MERMAID_IDX_{}%%".format(idx + 1, idx))
            return None, False
        sent = page.evaluate("""(args) => {
            const {idx, b64, setRange, hid} = args;
            const editor = document.querySelector('[contenteditable=true]');
            if (!editor) return 'NO_EDITOR';
            const holder = document.getElementById(hid);
            if (!holder) return 'NO_PLACEHOLDER_' + idx;
            if (setRange) {
                // 回退路径：原生点击失败时，手工把选区放到占位段落之后（不保证编辑器同步）
                editor.focus();
                const rg = document.createRange();
                rg.setStartAfter(holder);
                rg.collapse(true);
                const sel = window.getSelection();
                sel.removeAllRanges();
                sel.addRange(rg);
            }
            const bin = atob(b64);
            const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            const file = new File([arr], 'mermaid_' + idx + '.png', {type: 'image/png'});
            const dt = new DataTransfer();
            dt.items.add(file);
            const ev = new ClipboardEvent('paste', {bubbles: true, cancelable: true, clipboardData: dt});
            editor.dispatchEvent(ev);
            return 'PASTE_SENT';
        }""", {"idx": idx, "b64": b64, "setRange": not clicked, "hid": hid})
        if sent != "PASTE_SENT":
            print("⚠️ mermaid 图{} 粘贴事件未派发: {}".format(idx + 1, sent))
            return hid, False
        fresh = 0
        for _ in range(75):
            page.wait_for_timeout(400)
            fresh = page.evaluate("""(before) => {
                const c=document.querySelector('[contenteditable=true]');
                if (!c) return 0;
                const urls = [...new Set([...c.querySelectorAll('img')].map(im=>im.src))];
                return urls.filter(u => !before.includes(u)).length;
            }""", before_urls)
            if fresh >= 1:
                break
        return hid, fresh >= 1

    # 最多 2 次尝试（2026-10-29 移植自 DSH Soul 已验证修复）：首轮位置不理想时，
    # 先清掉本轮残留的多余图（与原始基线比对），再重新聚焦重贴，避免留下重复图或错序图。
    ok_pos = None
    for attempt in range(2):
        if attempt > 0:
            # 清掉上一轮插入的、不在原始基线内的图（避免重复图），再重贴
            page.evaluate("""(baseline) => {
                const c=document.querySelector('[contenteditable=true]'); if(!c) return;
                [...c.querySelectorAll('img')].forEach(im=>{ if(baseline.includes(im.src)) return;
                    let n=im,p=im.parentElement,d=0;
                    while(p&&p!==c&&d<4){ if(p.querySelectorAll('img').length===1&&(p.textContent||'').trim().length<=120)n=p; p=p.parentElement; d++; }
                    try{n.remove();}catch(e){im.remove();} });
                c.dispatchEvent(new Event('input',{bubbles:true}));
            }""", before_urls)
            page.wait_for_timeout(800)
        hid, ok = _do_paste()
        if not ok:
            print("⚠️ mermaid 图{} 第{}次粘贴未检测到新图，重试".format(idx + 1, attempt + 1))
            page.wait_for_timeout(1500)
            continue
        pos = _ensure_position(page, hid, before_urls)
        print("🖼️ mermaid 图{} 位置: {} (attempt {})".format(idx + 1, pos, attempt + 1))
        # MOVED 表示 _ensure_position 已把图容器搬到占位段落之后，位置已经正确。
        # 过去把 MOVED 当失败会触发重贴，重贴残留的旧图会掉到文末，
        # 进而被 _check_no_trailing_image 判为「尾部图」中止发布（2026-11-05 实测）。
        if pos in ("OK_ADJACENT", "OK_INSIDE", "MOVED"):
            ok_pos = pos
            break
        print("⚠️ mermaid 图{} 位置不理想，重新聚焦重贴".format(idx + 1))
        page.wait_for_timeout(1500)
    if ok_pos is None:
        hid, _ = _focus_placeholder(page, idx)
        if hid:
            _ensure_position(page, hid, before_urls)

    # 沉淀 1.5s 让偶发的重复副本全部落位，再去重 + 删占位段落
    page.wait_for_timeout(1500)
    final = _dedupe_and_clean(page, idx)
    # 二次去重兜底（重复副本可能更晚落位）
    page.wait_for_timeout(1200)
    final = _dedupe_and_clean(page, idx)
    return final > 0


def _ensure_position(page, hid, before_urls):
    """校验新图是否落在占位段落处；不在则把图的最小单图容器搬到占位段落之后。

    返回：OK_ADJACENT（图已紧跟占位段落）/ OK_INSIDE（图被插进占位段落内部，
    清理时会先抢救出来）/ MOVED（DOM 搬移兜底）/ FAR（无法定位，保持原样）。
    """
    return page.evaluate("""(args) => {
        const {hid, before} = args;
        const c = document.querySelector('[contenteditable=true]');
        if (!c) return 'NO_EDITOR';
        const holder = document.getElementById(hid);
        if (!holder) return 'NO_HOLDER';
        const news = [...c.querySelectorAll('img')].filter(im => !before.includes(im.src));
        if (!news.length) return 'NO_NEW_IMG';
        // 2026-11-11：paste 偶发先插入一个未上载完成的占位壳（naturalWidth=0）。
        // 若把壳当成新图搬走，真图会留在文末 -> 「图序异常」闸门拦截；优先搬就绪图。
        const ready = news.filter(im => im.complete && im.naturalWidth > 0);
        const img = (ready.length ? ready : news)[0];
        if (holder.contains(img)) return 'OK_INSIDE';
        // 已紧跟占位段落（允许中间隔 1~2 个空节点）
        let n = holder.nextElementSibling, hops = 0;
        while (n && hops < 3) {
            if (n === img || (n.contains && n.contains(img))) return 'OK_ADJACENT';
            n = n.nextElementSibling; hops++;
        }
        // 兜底：向上找"只含这一张图、文本很短"的最外层容器，整体搬到占位段落之后
        let node = img, p = img.parentElement, depth = 0;
        while (p && p !== c && depth < 4) {
            if (p.querySelectorAll('img').length === 1 && (p.textContent||'').trim().length <= 120) node = p;
            p = p.parentElement; depth++;
        }
        try { holder.parentNode.insertBefore(node, holder.nextSibling); } catch(e) { return 'FAR'; }
        return 'MOVED';
    }""", {"hid": hid, "before": before_urls})


def _dedupe_and_clean(page, idx):
    """按 URL 去重（保留首个，删重复块）+ 删除 %%MERMAID_IDX_idx%% 占位段落 +
    强制图片块级+最大宽度（关键：头条 paste 插入的 [__syl_tag] 容器默认无显式尺寸，
    offsetWidth=0 会导致 article/publish 返回 7050）。返回剩余 img 数。"""
    return page.evaluate("""(idx) => {
        const c=document.querySelector('[contenteditable=true]');
        if (!c) return 0;
        const seen = new Set(); const toRemove = [];
        [...c.querySelectorAll('img')].forEach(im => {
            if (seen.has(im.src)) {
                // 只删重复 img 自身，绝不删其祖先容器：
                // 多张图可能被包进同一 [__syl_tag] 容器，closest 删除会误删同容器的其他图
                toRemove.push(im);
            } else seen.add(im.src);
        });
        toRemove.forEach(e => e.remove());
        // 给所有正文图片设块级 + 宽度 100%，确保 offsetWidth > 0（7050 守卫）
        [...c.querySelectorAll('img')].forEach(im => {
            // 关键 7050 守卫：头条编辑器粘贴插入的图若 width:auto 且未加载
            // （naturalWidth=0），offsetWidth 会为 0，触发 article/publish 返回 7050「保存失败」。
            // 强制块级 + 宽度 100%（相对块级祖先），使 offsetWidth > 0；height:auto 保留比例。
            im.style.display = 'block';
            im.style.width = '100%';
            im.style.maxWidth = '100%';
            im.style.height = 'auto';
            im.style.margin = '8px auto';
            // 一路向上把所有祖先（到编辑器为止）设为块级 + 宽 100%，
            // 防止 inline span 把图片宽度压成 0
            let p = im.parentElement;
            while (p && p !== c) {
                p.style.display = 'block';
                p.style.width = '100%';
                p = p.parentElement;
            }
        });
        const mark = '%%MERMAID_IDX_' + idx + '%%';
        [...c.querySelectorAll('p,div,span')].forEach(el => {
            if ((el.textContent||'').trim() !== mark) return;
            // 关键（2026-09-11）：paste 可能插进占位段落内部（光标在该段行尾）。
            // 直接删段落会把图一起删掉 —— 先把段内图片的单图容器搬出段落，再删段落。
            let anchor = el;
            [...el.querySelectorAll('img')].forEach(im => {
                let node = im, p = im.parentElement;
                while (p && p !== el && p !== c && depth1(p) === 1 && (p.textContent||'').trim().length <= 120) {
                    node = p; p = p.parentElement;
                }
                try { anchor.parentNode.insertBefore(node, anchor.nextSibling); anchor = node; } catch(e) {}
            });
            el.remove();
        });
        function depth1(el){ return el.querySelectorAll('img').length; }
        c.dispatchEvent(new Event('input',{bubbles:true}));
        return c.querySelectorAll('img').length;
    }""", idx)


def _inject_all_mermaid(page, png_paths):
    """依次注入所有 mermaid 图，返回成功插入的张数。

    第 1 张注入后编辑器仍在异步上传/渲染上一张图，若紧接着派发第 2 张 paste，
    事件会被编辑器吞掉（事件派发成功但无新图落入）。故每轮之间留足沉淀时间。
    """
    ok = 0
    for i, png in enumerate(png_paths):
        if i > 0:
            page.wait_for_timeout(3000)  # 等上一张图完全落位，避免连续 paste 被吞
        if _inject_one_mermaid(page, i, png):
            ok += 1
    return ok


def _dump_content_order(page, tag=""):
    """按文档顺序打印正文里的标题/图片序列（与嵌套结构无关），用于核对图的位置。"""
    try:
        seq = page.evaluate("""() => {
            const c=document.querySelector('[contenteditable=true]');
            if (!c) return [];
            return [...c.querySelectorAll('h1,h2,h3,h4,img')].map(e =>
                e.tagName === 'IMG' ? 'IMG(' + ((e.src||'').slice(-18)) + ')' : 'H:' + (e.textContent||'').trim().slice(0, 22));
        }""")
        print("== 正文顺序{} ==".format(("（{}）".format(tag)) if tag else ""))
        for i, s in enumerate(seq):
            print("   {:>2}. {}".format(i, s))
        return seq
    except Exception as e:
        print("⚠️ 顺序诊断失败:", e)
        return []


def _check_no_trailing_image(page):
    """发布前硬闸门（2026-10-29 移植自 DSH Soul 已验证修复）：若正文里存在排在最后一个标题
    之后的图（说明 mermaid 图掉到了文末 / 错序），直接返回 False 中止发布，避免错版发出。
    覆盖图：正文顺序里 h1~h4 与 img 交替，若序列最后一个节点是 img，则必有图落在所有标题之后。"""
    seq = page.evaluate("""() => {
        const c=document.querySelector('[contenteditable=true]');
        if(!c) return [];
        // 2026-11-16：排除未上载完成的破图壳（naturalWidth=0 / blob: / data:）。
        // 这类壳是 paste 落位失败的残留（_drop_broken_images 会在后面清掉），
        // 若把它算作「尾部图」会在清理前误判中止——注入完成后图还在上载，天然 naturalWidth=0。
        const nodes=[...c.querySelectorAll('h1,h2,h3,h4,img')].filter(e=>{
            if(e.tagName!=='IMG') return true;
            return e.complete && e.naturalWidth>0 && !/^blob:|^data:/.test(e.src||'');
        });
        return nodes.map(e => e.tagName==='IMG' ? 'IMG' : 'H');
    }""")
    if not seq:
        return True
    if seq[-1] == 'IMG':
        # 二次确认：等一小段时间让图完成上载再复核，避免把「正在上载的真图」误杀。
        page.wait_for_timeout(1500)
        seq2 = page.evaluate("""() => {
            const c=document.querySelector('[contenteditable=true]');
            if(!c) return [];
            return [...c.querySelectorAll('h1,h2,h3,h4,img')].map(e => e.tagName==='IMG' ? 'IMG' : 'H');
        }""")
        if seq2 and seq2[-1] != 'IMG':
            print("ℹ️ 尾部图已完成上载并归位，闸门复核通过。")
            return True
        print("⛔ 检测到图排在最后一个标题之后（尾部图），疑似 mermaid 图序错乱，中止发布以避免错版。")
        print("   正文尾段顺序:", seq2[-8:] if seq2 else seq[-8:])
        return False
    return True


def _wait_images_ready(page, timeout=90):
    """等待正文所有图片真正上载完成：complete && naturalWidth>0 且 src 非 blob:/data:。
    大图（高分辨率 mermaid）上传慢，未完成就触发保存/发布会返回 7050「保存失败」。"""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        st = page.evaluate("""() => {
            const c=document.querySelector('[contenteditable=true]');
            if(!c) return {total:0,bad:0};
            const bad=[...c.querySelectorAll('img')].filter(im=>!im.complete||im.naturalWidth===0||/^blob:|^data:/.test(im.src)).length;
            return {total:c.querySelectorAll('img').length, bad:bad};
        }""")
        key = (st["total"], st["bad"])
        if key != last:
            print("🖼️ 图片就绪: {}/{}（未完成 {}）".format(st["total"] - st["bad"], st["total"], st["bad"]))
            last = key
        if st["total"] == 0:
            return True  # 纯文字文章（无图）：无图可等，直接放行
        if st["total"] and not st["bad"]:
            return True
        page.wait_for_timeout(1500)
    return False


def _drop_broken_images(page):
    """清除正文里"永不上载完成"的图片壳（!complete / naturalWidth=0 / blob:/data:）。

    2026-10-03 Spark 篇实测根因：某张 mermaid paste 落到正文末尾后被 DOM 兜底搬移，
    编辑器内部模型与外部 DOM 脱同步，会在原落点残留一张 URI 无效的图片壳；
    它与正常图 URL 不同，按 URL 去重删不掉，_wait_images_ready 恒 3/4，
    article/publish 因此恒 7050「保存失败」并最终 7115「图片uri非法」。
    破图对读者也只是裂图，删除是严格更优解。返回删除张数。"""
    return page.evaluate("""() => {
        const c=document.querySelector('[contenteditable=true]');
        if(!c) return 0;
        const bad=[...c.querySelectorAll('img')].filter(im=>!im.complete||im.naturalWidth===0||/^blob:|^data:/.test(im.src));
        bad.forEach(im=>{
            // 向上找"只含这一张图、文本很短"的最小单图容器整体删除，避免留下空壳段落
            let node=im, p=im.parentElement, depth=0;
            while(p && p!==c && depth<4){
                if(p.querySelectorAll('img').length===1 && (p.textContent||'').trim().length<=120) node=p;
                p=p.parentElement; depth++;
            }
            try{ node.remove(); }catch(e){ im.remove(); }
        });
        if(bad.length) c.dispatchEvent(new Event('input',{bubbles:true}));
        return bad.length;
    }""")


def publish_to_toutiao(title, content_html, cover_path=None, headless=False, allow_duplicate=False, mermaid_pngs=None, draft=False):
    chrome_path = os.environ.get("CHROME_PATH") or DEFAULT_CHROME
    launch_kwargs = dict(
        user_data_dir=PROFILE_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
    )
    if os.path.exists(chrome_path):
        launch_kwargs["executable_path"] = chrome_path
    else:
        print("⚠️ 未找到系统 Chrome ({}), 尝试使用 Playwright 自带 Chromium。".format(chrome_path))

    publish_resp = []
    publish_stat = {"count": 0, "success": False, "gids": set(), "article_id": ""}

    def on_resp(resp):
        u = resp.url
        is_pub = "article/publish" in u
        is_other = ("draft" in u) or ("article/" in u and resp.request.method == "POST")
        if not (is_pub or is_other):
            return
        if is_pub:
            publish_stat["count"] += 1  # 幂等计数只算真正的发布请求，草稿/自动保存不计入
        try:
            raw = resp.text()
            body = raw[:800]
            try:
                j = json.loads(raw)
                d = (j.get("data") or {}) if isinstance(j, dict) else {}
                gid = d.get("gid") or d.get("publish_id") or d.get("article_id") or ""
                if gid:
                    publish_stat["gids"].add(str(gid))
                    publish_stat["article_id"] = str(gid)
            except Exception:
                pass
        except Exception:
            body = ""
        # 成功判定只认真正的发布响应；draft_count/draft_list 等接口的 code:0
        # 不能污染 success（2026-09-11 事故：4 次 7050 全失败但被误报为成功）
        if is_pub and ('"code":0' in body or '"status":0' in body):
            publish_stat["success"] = True
        publish_resp.append((resp.status, u, body))

    # 根治：内嵌 shell 会注入 WorkBuddy MCP 本地代理（HTTP_PROXY/HTTPS_PROXY=127.0.0.1:*），
    # Playwright 启动的 Chromium 默认继承该代理，会把 toutiao.com 也劫持导致页面加载不出编辑器、
    # 误判「需扫码登录 / 登录超时」。发布需直连头条，故启动浏览器前显式清空代理环境变量。
    for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        os.environ.pop(_k, None)

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(**launch_kwargs)
        page = browser.pages[0] if browser.pages else browser.new_page()
        try:
            page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://mp.toutiao.com")
        except Exception:
            pass
        page.on("response", on_resp)

        # 调试开关：TT_DEBUG_SAVE=1 打印 article/publish 请求全部字段（排查 7050 用）。
        # ⚠️ 切勿再尝试把请求里的 save=0 重写为 save=1 —— 实测 save=1 会【直接提交发布】
        #    （2026-09-11 事故：测试文因此被真实发布）。save=0 才是草稿/自动保存路径。
        debug_save = os.environ.get("TT_DEBUG_SAVE") == "1"
        if debug_save:
            from urllib.parse import parse_qs, unquote

            def _rw(route, request):
                try:
                    pd = request.post_data or ""
                    print("== article/publish 请求字段 ==")
                    for k, v in parse_qs(pd).items():
                        print("   ", k, "=", unquote(v[0])[:130])
                    route.continue_()
                except Exception:
                    try:
                        route.continue_()
                    except Exception:
                        pass

            try:
                page.route("**/mp/agw/article/publish*", _rw)
            except Exception:
                pass

        # 0) 发布前查重（防重复发文，默认开启）
        if not allow_duplicate:
            dup_published, dup_draft = _check_duplicate(page, title)
            if dup_published or dup_draft:
                print("⛔ 检测到同标题内容已存在（已发布文章: {} / 草稿: {}），为避免重复发文已中止。".format(dup_published, dup_draft))
                print("   如确需重复发布，请传 allow_duplicate=True。")
                browser.close()
                return False

        # 0-pre) mermaid 块守卫：检测到 ```mermaid 源码但没传 --mermaid-pngs 时，
        # 正文里会残留占位段落 %%MERMAID_IDX_n%% 直接发布出去（实测踩坑 2026-09-09）。
        # 此处强校验：要么传 mermaid_pngs，要么确保 markdown 里没有 mermaid 块。
        if not mermaid_pngs:
            # content_html 中 mermaid 块已被替换为 %%MERMAID_IDX_n%% 占位段落；
            # 若占位段落仍在，说明有 mermaid 块但未传 PNG，强校验中止避免发布占位文本。
            if "%%MERMAID_IDX_" in content_html:
                print("⛔ 检测到 markdown 中存在 ```mermaid 块但未传 --mermaid-pngs。")
                print("   占位段落 %%MERMAID_IDX_n%% 会作为正文发布，读者将看到奇怪文本。")
                print("   处理方式二选一：")
                print("     1) 先用 render_mermaid.py 把 mermaid 渲染为 PNG，再传 --mermaid-pngs")
                print("     2) 从 markdown 中删除 mermaid 块（替换为表格/纯文字描述）后重发")
                browser.close()
                return False

        for attempt in range(3):
            try:
                page.goto(PUBLISH_URL, wait_until="domcontentloaded", timeout=20000)
                break
            except Exception as e:
                print("⚠️ 跳转发布页异常（第{}次），重试: {}".format(attempt + 1, e))
                page.wait_for_timeout(1500)
        else:
            print("❌ 多次跳转发布页失败，发布中止。"); browser.close(); return False
        page.wait_for_timeout(3500)
        hide_ai(page)

        # 登录态检查：标题 textarea 出现即视为已登录；否则等待扫码（最多 120s）
        try:
            page.wait_for_function(
                """() => !!document.querySelector('textarea') && /标题/.test(document.querySelector('textarea').placeholder||'') || !!document.querySelector('[contenteditable=true]')""",
                timeout=8000,
            )
        except Exception:
            print("⚠️ 未检测到编辑器，可能需扫码登录，等待最多 120 秒...")
            try:
                page.wait_for_function(
                    """() => !!document.querySelector('[contenteditable=true]')""",
                    timeout=600000,
                )
            except Exception:
                print("❌ 登录超时，发布中止。"); browser.close(); return False

        # 1) 标题
        print("📝 设置标题:", set_title(page, title))

        # 2) 正文（mermaid 块已替换为占位段落；占位稍后由粘贴链路替换为真实图）
        set_content(page, content_html)
        page.wait_for_timeout(1200)
        clen = page.evaluate("""() => { const c=document.querySelector('[contenteditable=true]'); return c? (c.innerText||'').length : 0; }""")
        print("📄 正文长度:", clen)

        # 3) 封面（必填）—— 必须在 mermaid 注入【之前】完成！
        # 关键修复（2026-09-10）：mermaid 注入通过合成 paste 事件改变编辑器状态后，
        # 封面按钮的 React onClick 会失效（点击无反应、弹层打不开）。
        # 故封面提前到注入前设置；封面 URL 属独立字段，注入正文不会使其丢失。
        if cover_path:
            if not open_cover_dialog(page):
                print("⚠️ 封面弹层未打开，发布可能失败")
            else:
                try:
                    # 弹层打开后，file input 通常唯一；优先用 btn-upload-handle 内，兜底取第一个
                    file_input = page.locator('.btn-upload-handle input[type=file]')
                    if not file_input.count():
                        file_input = page.locator('input[type=file]').first
                    file_input.set_input_files(cover_path)
                except Exception as e:
                    print("⚠️ 封面上传失败:", e)
                page.wait_for_timeout(5000); hide_ai(page)
                print("🖼️ 确认封面:", click_button(page, "^确定$", "确定"))
                page.wait_for_timeout(3000); hide_ai(page)
            cover_ok = page.evaluate(r"""() => {
                const srcs = [...document.querySelectorAll('img')].map(i=>i.src||'');
                return srcs.some(s=>/tplv-tt-cover-v2|cover|image\.bytedance|p[0-9]-tt\.byteimg/.test(s));
            }""")
            print("✅ 封面已设置:", cover_ok)
            if not cover_ok:
                print("❌ 封面未生效，发布中止（避免空封面触发 7050 循环）")
                browser.close()
                return False
        else:
            print("❌ 未提供 --cover，头条封面为必填项，发布中止")
            browser.close()
            return False

        # 0.5) mermaid 注入（放到封面之后；封面为独立字段不受影响，且避免破坏封面按钮的 React onClick）
        if mermaid_pngs:
            injected = _inject_all_mermaid(page, mermaid_pngs)
            print(f"🖼️ mermaid 图注入: {injected}/{len(mermaid_pngs)} 张成功")
            _dump_content_order(page, "注入完成后")
            # 尾部图闸门（2026-10-29）：注入后立即校验，发现图掉文末直接中止，避免错版发出。
            if not _check_no_trailing_image(page):
                print("❌ 图序校验未通过（尾部图），中止发布。请检查 mermaid 注入后手动处理。")
                browser.close()
                return False

        # 3.5) 草稿模式：只做注入/位置/清晰度校验，【不保存草稿、不发布】。
        # 实测（2026-09-11）：发布页草稿自动保存（save=0）在自动化环境恒返回 7050，
        # 无法可靠落草稿；而 save=1 会直接发布（严禁）。故本模式只产出校验信息后关闭页面。
        if draft:
            hide_ai(page)
            ready = _wait_images_ready(page, timeout=120)
            print("🖼️ 图片全部上载完成:", ready)
            seq = _dump_content_order(page, "最终校验")
            n_img = sum(1 for s in seq if s.startswith("IMG"))
            print("=== 草稿模式（仅校验，不落库）===")
            print("注入图数:", n_img, "| 图片就绪:", ready)
            print("⚠️ 头条自动化下草稿无法可靠保存（自动保存恒 7050），请以本页校验信息为准；页面即将直接关闭，不会发布。")
            browser.close()
            return True if (mermaid_pngs is None or n_img >= len(mermaid_pngs)) and ready else False

        # 4) 发布：预览并发布 -> 预览态 -> 确认发布
        ready = _wait_images_ready(page, timeout=120)  # 大图未上载完就点发布必吃 7050
        if not ready:
            # 有永不上载完成的破图壳时，盲发必吃 7050→7115（见 _drop_broken_images 注释）。
            dropped = _drop_broken_images(page)
            print("🧹 清除未完成图片壳:", dropped)
            ready = _wait_images_ready(page, timeout=30)
        if not ready:
            print("⛔ 正文图片未全部上载完成（清理破图后仍不就绪），发布中止以避免 7050/7115。")
            browser.close()
            return False
        hide_ai(page)
        # 发布前图序终检（2026-10-29）：双保险，确保没有图排在所有标题之后。
        if not _check_no_trailing_image(page):
            print("❌ 发布前图序终检未通过（尾部图），中止发布。")
            browser.close()
            return False
        print("🚀 点击预览并发布:", page.evaluate("""() => { const b=[...document.querySelectorAll('button,[role=button]')].find(x=>/预览并发布/.test(x.innerText)); if(!b) return 'NO 预览并发布'; b.click(); return 'clicked 预览并发布'; }"""))
        # 等待预览确认弹层的「确认发布」按钮出现并点击（最多 ~15s，兼容弹层加载延迟）
        confirm_clicked = False
        for _ in range(30):
            page.wait_for_timeout(500)
            hide_ai(page)
            # 点「确认发布」前确保「首发」未勾选（默认可能勾选，会导致文章带首发标识）
            _und = _uncheck_first_publish(page)
            if _und:
                print(f"🔘 已取消勾选「首发」控件 x{_und}")
            res = page.evaluate("""() => { const b=[...document.querySelectorAll('button,[role=button]')].find(x=>/确认发布/.test(x.innerText) && !/预览|定时|取消/.test(x.innerText)); if(!b) return 'NO'; b.click(); return 'clicked '+b.innerText.trim(); }""")
            if res != 'NO':
                print("✅ 点击确认发布:", res)
                confirm_clicked = True
                break
        if not confirm_clicked:
            print("⚠️ 未找到「确认发布」按钮，可能已自动提交或弹层未出现")

        # 成功即停：轮询等待首次发布成功信号，避免固定 sleep 给前端留出自动重试窗口。
        # 注意：7050「保存失败」为前端瞬时错误（封面/内容尚未就绪），前端会自动重试；
        # 此处仅在收到 code:0 或页面成功提示时视为成功，不对 7050 额外点击，避免重复提交。
        deadline = time.time() + 45
        while time.time() < deadline and not publish_stat["success"]:
            try:
                if page.evaluate("() => /发布成功|提交成功|已发布|发布完成/.test(document.body.innerText)"):
                    break
            except Exception:
                pass
            page.wait_for_timeout(1000)
        hide_ai(page)

        # 诊断
        diag = page.evaluate("""() => ({
            url: location.href,
            bodyHasSuccess: /发布成功|提交成功|已发布|发布完成/.test(document.body.innerText),
            toast: (()=>{const e=document.querySelector('[class*="toast"],[class*="message"]');return e?e.innerText.trim():null;})(),
        })""")
        print("=== 诊断信息 ===")
        print("URL:", diag["url"])
        print("正文含成功提示:", diag["bodyHasSuccess"])
        print("Toast:", diag["toast"])
        print("=== article/publish 响应 ===")
        success = publish_stat["success"]
        for st, u, b in publish_resp:
            print(f"[{st}] {u}")
            if b:
                print("   BODY:", b[:500])
        # === 幂等守护（三级分级）===
        n = publish_stat["count"]
        distinct_gids = len(publish_stat["gids"])
        aid = publish_stat["article_id"]
        print("== 幂等守护 ==")
        print("  article/publish 请求次数:", n)
        print("  不同 gid/落库标识数:", distinct_gids)
        if aid:
            print("  落库标识(gid):", aid)

        # #3 事实查重：发布后跳已发布列表，数同标题出现次数（审核中列表可能暂不显示，属正常）
        pub_count = _count_published(page, title)

        browser.close()

        if not success:
            # #5 fallback 分级：未监听到 code:0 时按页面提示与请求次数细分
            if n == 0 and diag["bodyHasSuccess"]:
                print("ℹ️ 页面显示成功但未监听到 publish 请求（SPA 路由未触发 fetch），草稿可能已保存，请到后台确认。")
                return False
            if n == 0 and not diag["bodyHasSuccess"]:
                print("❌ 未触发任何 article/publish 请求且页面无成功提示，发布失败。")
                return False
            if pub_count == 1:
                # 7050 可能是假错误（服务端已落库但返回失败，2026-09-11 实测：
                # publishTime 与最后一次 7050 请求时间戳精确吻合，itemStatus=10 审核中）
                print("⚠️ 未收到 code:0（全部 {} 次，疑似 7050），但已发布列表出现 1 篇同标题文章。".format(n))
                print("   头条存在『服务端已落库但响应报错』的假错误行为，请到后台核验内容完整性后视为成功。")
                return True
            print("⚠️ 未确认成功响应（{} 次请求均失败），请人工核对后台。".format(n))
            return False

        # success = True 分支
        if n <= 1:
            print("✅ 发布成功 (article/publish code:0, 单次提交)")
            return True
        if distinct_gids <= 1:
            # 头条前端自动重试（同源 gid），后端幂等去重，仅落 1 篇，无需人工核对
            print("ℹ️ 收到 code:0 且前端自动重试 {} 次（gid 一致 = {}），后端幂等去重，仅落库 1 篇，无需人工核对。".format(n, aid))
            if pub_count >= 2:
                print("🚨 事实查重：已发布列表同标题出现 {} 次，可能真重复，请到后台删除多余文章！".format(pub_count))
            elif pub_count == 1:
                print("✅ 事实查重：已发布列表同标题仅 1 篇，幂等去重生效。")
            else:
                print("ℹ️ 事实查重：列表暂未显示（可能审核中），稍后请到后台确认。")
            return True
        # distinct_gids > 1 → 真重复
        print("🚨 检测到 {} 次提交且 gid 不同（{} 个），可能产生重复发文，请到后台核对并删除多余文章！".format(n, distinct_gids))
        return True


def main():
    parser = argparse.ArgumentParser(description="发布文章到今日头条创作者平台")
    parser.add_argument("--title", required=True, help="文章标题（2~30 字）")
    parser.add_argument("--content", help="正文 HTML 字符串")
    parser.add_argument("--content-file", help="正文文件路径（.html / .md / 纯文本）")
    parser.add_argument("--cover", help="封面图片路径（头条封面为必填项）")
    parser.add_argument("--headless", action="store_true", help="无头模式（需已存在登录态）")
    parser.add_argument("--allow-duplicate", action="store_true", help="允许重复发布（跳过发布前查重）")
    parser.add_argument("--mermaid-pngs", help="逗号分隔的 mermaid PNG 路径（按 markdown 中 mermaid 块顺序），上传到头条图床后注入正文")
    parser.add_argument("--draft", action="store_true", help="只存草稿不发布（安全验证图位置/清晰度用）")
    args = parser.parse_args()

    mermaid_pngs = [p for p in (args.mermaid_pngs.split(",") if args.mermaid_pngs else []) if p.strip()]
    content_html = _read_content(args.content, args.content_file)
    ok = publish_to_toutiao(args.title, content_html, cover_path=args.cover, headless=args.headless, allow_duplicate=args.allow_duplicate, mermaid_pngs=mermaid_pngs or None, draft=args.draft)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
