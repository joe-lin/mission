#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
get_article_url.py —— 通过复用 toutiao_profile 登录态，在「图文作品管理」页
(/profile_v4/graphic/articles) 按标题精确匹配提取最近一篇的公开链接
(https://www.toutiao.com/item/<id>/)。

重要说明
---------
刚发布（code:0）的文章通常会先进入"审核中"状态，过几分钟到几小时后才
进入"已发布"。本脚本默认扫描"全部"状态，但头条图文作品管理页
（graphic/articles）在「已发布」筛选下才会显示 /item/ 公开链接；
若文章还在「审核中」，列表中该条没有可点击的 /item/ href，需等审核通过
后重跑本脚本取链接。

用法:
    python get_article_url.py --title "完整标题"
    python get_article_url.py --title "完整标题" --headless --pages 2

依赖: WorkBuddy 托管 venv（已装 playwright）。
"""

import argparse
import os
import sys
import time
from playwright.sync_api import sync_playwright

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.join(SKILL_DIR, "toutiao_profile")
DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# 头条图文作品管理页（不是 /content/manage，那个页面不渲染 /item/ 链接）
ARTICLES_URL = "https://mp.toutiao.com/profile_v4/graphic/articles"


def _launch_kwargs(headless):
    chrome_path = os.environ.get("CHROME_PATH") or DEFAULT_CHROME
    kw = dict(
        user_data_dir=PROFILE_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
    )
    if os.path.exists(chrome_path):
        kw["executable_path"] = chrome_path
    else:
        print("⚠️ 未找到系统 Chrome ({}), 尝试使用 Playwright 自带 Chromium。".format(chrome_path))
    return kw


def _wait_articles_loaded(page, timeout_s=15):
    """等待文章卡片渲染出来。"""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            if page.locator("a[href*='/item/']").count() > 0:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def get_article_url(title, headless=False, wait_pages=2, only_published=True):
    """按标题匹配提取最近一篇的文章链接。
    返回 (url, total_scanned, matched_index)；未命中返回 ('', total_scanned, -1)。"""
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(**_launch_kwargs(headless))
        page = browser.pages[0] if browser.pages else browser.new_page()
        found = ""
        total = 0
        for page_idx in range(wait_pages):
            url = ARTICLES_URL + (f"?page={page_idx + 1}" if page_idx > 0 else "")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
            except Exception as e:
                print("⚠️ 跳转管理页异常（page={}）: {}".format(page_idx + 1, e))
                continue
            _wait_articles_loaded(page, timeout_s=10 if page_idx == 0 else 6)
            # 抓卡片链接 + 关联标题文本
            data = page.evaluate(
                """(args) => {
                    const seen = new Set();
                    const out = [];
                    document.querySelectorAll('a[href*=\"/item/\"]').forEach(a => {
                        const href = (a.href || '').split('?')[0];
                        if (!href || seen.has(href)) return;
                        seen.add(href);
                        let n = a;
                        for (let i=0; i<6 && n; i++) {
                            n = n.parentElement;
                            if (n && n.innerText && n.innerText.length > 10 && n.innerText.length < 500) break;
                        }
                        const text = (n ? n.innerText : a.innerText).replace(/\\s+/g, ' ').trim();
                        const inPublished = !args.onlyPublished || /已发布/.test(text);
                        out.push({href, text, inPublished});
                    });
                    return out;
                }""",
                {"onlyPublished": bool(only_published)},
            )
            print("📋 page {}: 扫描到 {} 条文章链接".format(page_idx + 1, len(data)))
            total += len(data)
            for idx, d in enumerate(data):
                if d["inPublished"] and title and title in d["text"]:
                    found = d["href"]
                    browser.close()
                    return found, total, idx
            # 如果没限定已发布，再扫一遍兜底
            if not only_published and not found:
                for idx, d in enumerate(data):
                    if title and title in d["text"]:
                        found = d["href"]
                        browser.close()
                        return found, total, idx
        browser.close()
        return found, total, -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="", help="完整标题（精确匹配）")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--pages", type=int, default=2, help="最多扫描几页")
    ap.add_argument(
        "--include-reviewing",
        action="store_true",
        help="也匹配仍在审核中（无 /item/ 链接）的文章，仅用于核对是否落库",
    )
    args = ap.parse_args()
    url, total, idx = get_article_url(
        args.title,
        headless=args.headless,
        wait_pages=args.pages,
        only_published=not args.include_reviewing,
    )
    if url:
        print("✅ 文章链接:", url, "(page 内第", idx + 1, "条)")
        return 0
    print("⚠️ 未找到匹配标题的文章（共扫描 {} 条），可能仍在审核中或标题不完全匹配。".format(total))
    print("   如刚发布，请等几分钟到几小时审核通过后再跑；")
    print("   核对是否真落库可加 --include-reviewing 跑一次。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
