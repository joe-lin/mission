#!/usr/bin/env python3
"""删除头条已发布文章（作品管理页 UI 自动化）。

用法：
  python delete_article.py --title-key "simon-skills"
  python delete_article.py --title-key "simon-skills" --list-all   # 只打印前 10 行列表不删除

流程：graphic/articles → 定位含关键词的行 → 行内「更多」→ 真实鼠标 hover 弹菜单
→ 「删除作品」→ 确认弹窗「确定」→ 监听 /mp/agw/article/delete/ 响应 → 复查列表。

⚠️ 已验证坑位：
- 确认弹窗出现后严禁调用 hide_ai（高 z-index 规则会误删弹窗）。
- 「更多」必须真实鼠标 hover（Playwright locator.hover），程序化 dispatch 无效。
- 标题关键词要与后台列表实际标题一致（可能与本地 md H1 不同）。
- 删除接口响应偶发捕获不到（resp 已 finish），最终以复查列表 + 截图为准。
"""
import argparse
import json
import os
import sys

from playwright.sync_api import sync_playwright

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.join(SKILL_DIR, "toutiao_profile")
CHROME = os.environ.get("CHROME_PATH") or \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
LIST_URL = "https://mp.toutiao.com/profile_v4/graphic/articles"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title-key", required=True, help="列表标题匹配关键词")
    ap.add_argument("--list-all", action="store_true", help="只截图列表，不执行删除")
    args = ap.parse_args()

    stat = {"delete_ok": False, "resp": "", "still": -1}

    def on_resp(resp):
        if "article/delete" in resp.url:
            try:
                stat["resp"] = resp.text()[:500]
                stat["delete_ok"] = json.loads(resp.text()).get("code") == 0
            except Exception as e:
                stat["resp"] += " | parse_err:" + str(e)

    kw = dict(user_data_dir=PROFILE_DIR, headless=True,
              args=["--disable-blink-features=AutomationControlled"])
    if os.path.exists(CHROME):
        kw["executable_path"] = CHROME

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(**kw)
        page = browser.pages[0] if browser.pages else browser.new_page()
        page.on("response", on_resp)
        page.goto(LIST_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(4000)

        if args.list_all:
            page.screenshot(path="/tmp/tt_list.png", full_page=True)
            print("LIST_SHOT:/tmp/tt_list.png")
            browser.close()
            return

        row = page.locator("tr, .article-card, li", has_text=args.title_key).first
        if row.count() == 0:
            print("NOT_FOUND: 列表首页未找到含关键词的文章")
            page.screenshot(path="/tmp/tt_delete_list.png", full_page=True)
            sys.exit(2)
        row.scroll_into_view_if_needed()
        print("FOUND:", row.inner_text()[:120].replace("\n", " | "))

        more = row.locator("text=更多").first
        if more.count() == 0:
            print("NO_MORE_BTN")
            sys.exit(3)
        more.hover()
        page.wait_for_timeout(1200)

        del_item = page.locator("text=删除作品").first
        del_item.wait_for(state="visible", timeout=5000)
        del_item.click()
        page.wait_for_timeout(1200)

        # 确认弹窗点「确定」；此后严禁 hide_ai
        ok_btn = page.locator("button:has-text('确定')").first
        ok_btn.wait_for(state="visible", timeout=5000)
        ok_btn.click()
        page.wait_for_timeout(2500)

        print("DELETE_RESP:", stat["resp"])
        print("DELETE_CODE0:", stat["delete_ok"])

        page.goto(LIST_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        stat["still"] = page.locator(
            "tr, .article-card, li", has_text=args.title_key).count()
        print("STILL_IN_LIST:", stat["still"])
        page.screenshot(path="/tmp/tt_delete_after.png", full_page=True)
        browser.close()

    ok = stat["still"] == 0  # 接口响应偶发漏捕，以列表复查为最终判定
    print("RESULT:", "DELETED" if ok else "UNCERTAIN")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
