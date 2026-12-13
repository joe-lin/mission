# toutiao-publisher-maxpro · 今日头条自动发文 Skill（打包版 v1.2.1）

> 把写好的文章一键发到今日头条创作者平台，省去手动复制粘贴、传封面、调格式的重复劳动。
> 这不是「能跑的脚本」——它经过真实发布验证，并内置防重复、7050 自愈、Mermaid 图注入等生产级护栏。

## 它能做什么

- 将 **Markdown / HTML / 纯文本** 文章自动发布到头条图文（标题、正文、封面一次到位）。
- 自动把正文里的 `mermaid` 流程图**本地渲染成图片**并注入（头条编辑器不识别 mermaid 源码、且拒绝外链图）。
- 自动生成/复用头条登录态，二次发布可 `--headless` 静默运行。
- 发布前**查重**、发布时**幂等守护**、平台 `7050` 瞬时错误**自动自愈**。

## 包含文件

```
toutiao-publisher/
├── SKILL.md                # Skill 说明（供 AI Agent 调用）
├── README.md               # 本文件（售卖/上架说明）
├── EVAL.md                 # 可靠性验证报告（真实发布证据）
├── install.sh              # 一键安装依赖
└── scripts/
    ├── publish_to_toutiao.py   # 主发布脚本
    ├── get_article_url.py      # 发布后取公开链接
    └── delete_article.py       # 去重/纠错删除
```

## 环境要求

- Python 3.10+
- 本机 Google Chrome（或允许脚本回退到 Playwright 自带 Chromium）
- 一个今日头条创作者账号（首次运行扫码登录，登录态持久化）

## 快速开始

```bash
bash install.sh
python3 scripts/publish_to_toutiao.py \
  --title "你的标题" --content-file ./article.md --cover ./cover.png
```

## 许可与定价

- **License**：Apache-2.0（源码可商用、可再分发，需保留版权声明）。
- **SKU 建议**（卖家自行设置）：
  - 单次授权 / 按次服务：¥9.9–29
  - 买断打包（本 zip + EVAL + 安装脚本）：¥199–499
  - 订阅（后续叠加多平台）：按月定价
- **支持**：平台 UI 变更导致选择器失效时提供脚本更新（建议写入售后条款）。

## 安全说明

- 本包 **不包含任何账号、Cookie、登录态**（`toutiao_profile/` 不随包分发，首次运行由买家自行扫码）。
- 脚本无硬编码密钥；Chrome 路径按平台自动探测，可用 `CHROME_PATH` 覆盖。
- 登录态目录可用环境变量 `TOUTIAO_PROFILE_DIR` 外置，升级/重装不丢失。
