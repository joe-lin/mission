---
name: toutiao-publisher-maxpro
icon: 📰
description: "通过 Playwright 自动将文章（标题/正文/封面）发布到今日头条创作者平台（mp.toutiao.com）。适合把已撰写好的文章、资讯稿、营销文案一键投递到头条账号，省去手动复制粘贴与上传封面的重复操作。支持首次扫码登录、登录态复用、无头发布、幂等去重与发布自检。"
display_name: 今日头条文章发布技能
display_name_en: Toutiao Publisher
description_zh: "通过 Playwright 自动将文章（标题/正文/封面）发布到今日头条创作者平台（mp.toutiao.com）。适合把已撰写好的文章、资讯稿、营销文案一键投递到头条账号，省去手动复制粘贴与上传封面的重复操作。支持首次扫码登录、登录态复用、无头发布、幂等去重与发布自检。"
description_en: "Automatically publish articles (title/body/cover) to the Toutiao creator platform (mp.toutiao.com) via Playwright. Ideal for one-click delivery of finished articles, news, or marketing copy to a Toutiao account, removing manual copy-paste and cover uploads. Supports first-time QR login, login-state reuse, headless publishing, idempotent dedup, and self-check."
version: "1.2.1"
license: Apache-2.0
metadata:
  author: Joe
  created: 2026-08-23
  packaged: 2026-10-24
agent_created: true
compatibility: Python 3.10+, playwright, 本机安装 Google Chrome（或 Playwright 自带 Chromium）
allowed-tools: execute_shell, create_file, read_file
permissions: [network_write]
risk_level: high
approval_required: true
---

# 今日头条文章发布技能 (Toutiao Publisher)

## 用途

将文章自动发布到今日头条创作者平台（图文发布页 `https://mp.toutiao.com/profile_v4/graphic/publish`）。
适合把已撰写好的文章、资讯稿、营销文案一键投递到头条账号，省去手动复制粘贴与上传封面的重复操作。

## 何时使用

- 用户明确要求"发布到今日头条 / 头条 / toutiao"。
- 用户已写好文章（Markdown / HTML / 纯文本），希望自动发文。
- 配合内容生成类任务，把产出直接投递到头条账号。

## 前置条件

1. **登录态**：首次运行会以可见浏览器打开头条并要求扫码登录。登录态保存在 skill 目录内的
   `toutiao_profile/`，之后调用会复用，**无需重复登录**。
2. **Chrome**：自动按平台选择系统 Chrome 路径（macOS / Windows / Linux），可用环境变量
   `CHROME_PATH` 覆盖；未找到时回退到 Playwright 自带 Chromium。
3. **封面为必填项**：头条发文必须有封面，请尽量提供 `--cover` 图片路径。
4. **登录态可外置**：默认保存在 `SKILL_DIR/toutiao_profile/`；如需升级/重装不丢登录态，
   可设环境变量 `TOUTIAO_PROFILE_DIR` 指向 skill 目录之外的持久路径。

## 安装（首次）

1. 需要 Python 3.10+ 与已安装的 Google Chrome（或允许脚本回退到 Playwright 自带 Chromium）。
2. 进入本 skill 目录，安装依赖：

```bash
cd <本 skill 所在目录>
python3 -m venv .venv && source .venv/bin/activate   # 可选，用虚拟环境隔离
pip install playwright markdown
playwright install chromium                            # 仅当用自带 Chromium 时需要
```

3. 把 `scripts/` 所在目录记为 `SKILL_DIR`，下文 `publish_to_toutiao.py` 即 `SKILL_DIR/scripts/publish_to_toutiao.py`。

## 调用方式

> 以下示例统一用 `SCRIPT=SKILL_DIR/scripts/publish_to_toutiao.py`，请替换为你本机的实际路径。

### 基本发布（提供 HTML 正文文件）

```bash
python3 "$SCRIPT" \
    --title "文章标题" \
    --content-file /path/to/article.html \
    --cover /path/to/cover.png
```

### 直接传 HTML 字符串

```bash
python3 "$SCRIPT" --title "标题" --content "<p>正文内容</p>" --cover cover.png
```

### 传 Markdown 文件（脚本会自动转为 HTML）

```bash
python3 "$SCRIPT" --title "标题" --content-file /path/to/article.md --cover cover.png
```

### 复用登录态无头发布

已有 `toutiao_profile/` 登录态后，加 `--headless` 可在后台静默发布：

```bash
python3 "$SCRIPT" --title "标题" --content-file a.html --cover c.png --headless
```

## 参数说明

| 参数 | 必填 | 说明 |
|------|------|------|
| `--title` | 是 | 文章标题 |
| `--content` | 二选一 | 正文 HTML 字符串 |
| `--content-file` | 二选一 | 正文文件路径，支持 `.html` / `.md` / 纯文本 |
| `--cover` | 否（建议必填） | 封面图片本地路径，头条封面为必填项 |
| `--headless` | 否 | 无头模式，需已存在登录态 |
| `--allow-duplicate` | 否 | 跳过"发布前查重"，允许重复发布（默认会查重，命中同标题即中止） |
| `--mermaid-pngs` | 否 | 逗号分隔的 mermaid PNG 路径（按 markdown 中 mermaid 块顺序），上传头条图床后注入正文 |

## 返回与结果判定

- 进程退出码：`0` 表示检测到"发布成功"提示；`1` 表示未检测到成功提示（需人工确认）。
- 脚本会打印诊断信息：当前 URL、是否含成功提示、弹窗/Toast 文本，便于排查。

## 注意事项

- **首次登录需人工扫码**：脚本会等待最多 120 秒。请勿在无人值守场景首次使用。
- **防重复发布**：发布前会自动查重（已发布文章 + 草稿箱，标题完全匹配即中止），避免同标题文章连发。
  确需重复发布时加 `--allow-duplicate` 跳过查重。
- **幂等守护**：脚本会统计 `article/publish` 请求次数，若 >1 次（前端自动重试导致）会打印醒目告警，提示人工核对后台。
  "确认发布"点击后改为轮询等待成功信号，首次成功即停，不再固定 sleep 给前端留重试窗口。
- **AI 助手遮罩**：脚本会自动隐藏可能拦截点击的"AI 助手"抽屉遮罩。
- **正文写入校验**：优先 HTML 粘贴（保留格式），落空时回退纯文本/键盘输入。
- **反爬**：已通过 `--disable-blink-features=AutomationControlled` 降低自动化特征。
- **byte-ui 浮层需真实点击**：头条"更多"菜单与确认框必须用 Playwright 的 `Locator.click()`（受信任事件），JS `.click()` 派发不会触发展开/提交；定位菜单项请以卡片 `findIndex` 限定作用域，避免误点其它卡片。
- **正文 H1 重复**：正文首行若残留 `# 标题` 会让标题字段与正文 H1 重复。发布前用 `markdown` 解析并剔除首个 H1（或 `_md_to_html_lib` 处理），否则需删除重发。
- **网络**：需能访问 `mp.toutiao.com`。
- **SingletonLock 残留**：若历史 Chrome 异常退出，profile 内可能残留 `Singleton{Lock,Cookie,Socket}`，
  再次运行会报 `TargetClosedError`。先删除这三个文件再重跑。
- **Mermaid 图**：头条编辑器不识别 ```mermaid 块，会显示源码，且**正文拒绝外链图**（mermaid.ink 外链会导致发布静默失败存草稿）。
  正确做法：先用 Playwright + mermaid.js 本地渲染 mermaid 块为 PNG，再通过 `--mermaid-pngs` 传入，
  脚本会复用封面 file input 上传到 `POST /spice/image` 拿头条图床 URL（`image-tt-private.toutiao.com`）注入正文。
  注意：`page.request.post` 直连 spice/image 会报 1053"无效图片数据"，必须走 UI file input 上传。
  **【坑 2026-09-09】mermaid 块占位符残留**：脚本 `_mermaid_blocks_to_img` 会把 ```mermaid 块替换为
  `<p>%%MERMAID_IDX_n%%</p>` 占位段落，**仅当 `--mermaid-pngs` 注入成功后才清理**。若 markdown
  里有 mermaid 块但没传 `--mermaid-pngs`（例如封面失败重试时去掉 mermaid 参数），占位段会作为正文
  落库，读者看到奇怪文本。**当前已在 `publish_to_toutiao` 入口加守卫**：检测到 mermaid 块但
  `mermaid_pngs` 为空 → 直接报错退出，要求二选一：(1) 渲染 PNG 后传 `--mermaid-pngs`；
  (2) 从 markdown 中删除 mermaid 块（替换为表格/纯文字描述）。
- **【坑 2026-09-09】mermaid 注入后封面弹层打不开**：`_inject_all_mermaid` 通过 paste 事件
  注入图后会修改编辑器内图片父容器的 `display/width/text-align`（为防止 7050）；这一改动虽然只在
  `[contenteditable=true]` 子树内，但合并触发了 `hide_ai` 没覆盖到的某个浮层，**导致 `open_cover_dialog`
  反复点 `.article-cover-add` 后 `.btn-upload-handle input[type=file]` 不出现**。**当前规避**：
  不要在同一次发布中既传 `--mermaid-pngs` 又设封面。两条路：
  (1) 先不带 mermaid 把基础文章 + 封面发出去，再走"修改文章"流程手动补图（自动化未覆盖）；
  (2) 不带 mermaid，把 mermaid 块在 markdown 里直接换成文字/表格描述，单次发布。
  该问题待后续修脚本（可能要把 mermaid 注入后强制 scroll/全屏重置 + 再次 hide_ai 全量清浮层）。

## 删除已发布文章（去重 / 纠错）

若发布产生重复或需纠错，可在登录态下删除指定文章。图文列表卡片（`.article-card`）操作栏含
`查看数据` / `查看评论` / `修改` / `更多`；点 `更多` 展开 byte-ui 浮层，含
`加入合集` / `取消置顶` / `分享` / `设为仅我可见` / `删除作品`。

**关键坑（已验证，2026-08）**：
- `更多` 浮层（`.byte-popover-content-inner`）**必须经受信任的真实鼠标点击才会展开**；用 `element.click()`（JS 派发）无效。
  正确做法：先 `card_loc.hover()` 露出操作栏，再用 Playwright Locator 的 `more.click(force=True)` 真实点击；
  按卡片 `.article-card` 的 `findIndex(c => c.innerText.includes(TITLE))` 定位，避免点错其它卡片的 `更多`。
- 点 `删除作品` 后弹出确认框 `.confirm-modal`，**确认按钮是 `确定`**（`.byte-modal-footer button.byte-btn-primary`，文本为"确定"而非"确认删除"），点它即删除；取消为 `取消`。**无原生 confirm 对话框**，无需 `dialog` accept（但保留 `b.on("dialog")` 兜底无害）。
- 删除后重新 `goto` 列表页，统计 `a[href]` 中标题命中数核对即可。

**现成脚本（2026-09-28 沉淀）**：`scripts/delete_article.py --title-key "关键词"` 一键删除（hover `更多` → `删除作品` → `确定` → 监听 `/mp/agw/article/delete/` → 复查列表）；`--list-all` 只截图列表不删。注意：标题关键词要与后台列表实际标题一致（可能与本地 md H1 不同）；删除接口响应偶发漏捕，最终以复查列表为准。仍可用下方手工路径排查。

参考一次性去重脚本（按 `OLD_TITLE` 删除、保留 `KEEP_TITLE`）：会话 `_publish/del_one.py`。

## 相关文件

- `scripts/publish_to_toutiao.py` —— 主发布脚本（含 CLI 参数解析、Markdown→HTML、正文粘贴、封面上传、发布与诊断）。
- `scripts/get_article_url.py` —— 发布后取公开 `/item/` 链接：复用同一登录态扫描 `/profile_v4/graphic/articles`，按标题精确匹配。**注意：刚发布的文章会先进入"审核中"，公开列表暂不渲染 `/item/` href，需等审核通过（通常几分钟到几小时）后再跑。**
- `toutiao_profile/` —— 运行后自动生成的登录态持久化目录（请勿手动删除，否则需重新扫码）。

## 发布后取公开链接

`publish_to_toutiao.py` 成功后只回传 `code:0` 与"事实查重 1 篇"，不回传 `https://www.toutiao.com/item/<id>/` 链接。取链接：

```bash
python3 "$SCRIPT_DIR/get_article_url.py" \
    --title "你的完整标题" --headless
```

- 命中会打印 `✅ 文章链接: https://www.toutiao.com/item/<id>/`。
- 若未命中，先确认：(1) 标题是否完全一致（含全/半角标点）；(2) 文章是否仍在审核中（刚发布时常见）。加 `--include-reviewing` 会放宽到含"审核中"的卡片（但这些卡片没有公开 href，仅用于核对是否落库）。

## 已知 transient：7050「保存失败」后自愈

发布接口 `POST /mp/agw/article/publish` 偶发返回 `{"code":7050,"message":"保存失败"}`（头条前端会自动重试）。脚本的"幂等守护"会：
- 统计 `article/publish` 请求次数（本次实测出现 2 次 7050 + 1 次 code:0）。
- 收集所有响应的 `gid/publish_id/article_id`，不同标识数 >1 才视为真重复。
- 实际命中时通常 1~2 次请求即成功；7050 多发于发布页 SPA 资源未就绪。

**应对**：脚本已自动处理（最终事实查重 1 篇 = 成功落库）。如连续 ≥3 次 7050 才需人工介入：到草稿箱确认是否已转草稿，补传封面或精简正文重试。
