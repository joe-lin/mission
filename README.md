# Mission

**单议题、多角色、受控执行的决策控制台**：用户通过对话或表单向导明确需求，多个角色 Agent 议事形成共识，编译为可执行计划，经人工闸门授权后调用真实 Agent / LLM 执行，最后投影出可交付成果。

除主流程外，还提供 Mission 对话（单聊/群聊）、智能体与 AI 团队目录、自研画布的通用工作流 DAG（运行/审批/重试）、历史议题归档与审计回看。

- 生产地址：https://mission.datastory.chat
- 上游需求与设计：`docs/prd.md`、`docs/design.md`；现行架构：`docs/arch.md`（v2.0）

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vite 8 + Vue 3 (`<script setup>`) + Pinia + Element Plus + Sass；无 vue-router、无图表库（画布自研 DOM + SVG） |
| 后端 | FastAPI + SQLAlchemy (async) + Alembic + Pydantic；开发 SQLite(WAL) / 生产 PostgreSQL (psycopg3) |
| 运行时 | Python ≥ 3.12（镜像 `python:3.12-slim`）、Node ≥ 20（CI 用 22） |
| LLM / RAG | praisonaiagents[llm] + LangChain + Chroma + OpenAI 兼容接口 |
| 鉴权 | Logto BFF（HttpOnly Cookie，前端不接触 token） |
| 测试 | 后端 pytest + pytest-asyncio；前端 Vitest + @vue/test-utils + jsdom |
| 部署 | Docker 单阶段镜像 → GHCR → SSH 调用 `deploy.sh` → docker compose（mission + logto + postgres） |

---

## 目录结构

```
mission/
├── backend/               # FastAPI 服务、Agent 运行时、RAG、审计与事件内核
│   ├── app/               # API(v1)、服务层、仓储层、schema、中间件
│   ├── agent/             # Agent / LLM / 工具 / 工作流运行时
│   ├── models/            # SQLAlchemy 模型
│   ├── scripts/           # deploy_smoke.py 等运维脚本
│   ├── tests/             # 后端测试（pytest）
│   ├── pyproject.toml     # 依赖清单唯一事实源（extras 分组）
│   └── .env.example       # 环境变量模板
├── frontend/              # Vue 3 控制台
│   ├── src/               # 组件 / 视图 / store / 服务封装
│   ├── tests/             # 前端测试（Vitest）
│   └── package.json
├── docs/                  # PRD / 架构 / ADR / 评审与签字文档（不入库，见下）
├── .github/workflows/main.yml  # CI：测试门禁 + 构建推 GHCR + 部署
├── Dockerfile             # 生产镜像（构建上下文为仓库根）
├── docker-compose.yml     # 生产编排（部署机本地维护，被 .gitignore 忽略）
├── deploy.sh              # 生产部署脚本（拉镜像 → 迁移 → 重启 → 验收）
├── mission.sh             # 本地多进程启停脚本
└── README.md
```

> `docs/` 被 `.gitignore` 忽略（仅本地参考、不入库）；`backend/.env`、`docker-compose.yml` 同样含本机/生产配置，不入库。

---

![alt text](image.svg)


## 快速开始（本地开发）

### 1. 后端依赖与配置

```bash
cd backend
python -m pip install --upgrade pip
pip install -e ".[v2,rag,market,dingtalk]"   # 与生产镜像 extras 保持一致
cp .env.example .env                          # 填入真实 key；.env 被 .gitignore 忽略
python -m pytest -q                           # 后端测试（临时 SQLite，不连生产库）
```

依赖分组（`backend/pyproject.toml`，按需安装）：

| extra | 用途 |
| --- | --- |
| `v2` | FastAPI、SQLAlchemy、PG 驱动、Alembic、Logto、测试框架 |
| `rag` | LLM / RAG 链（praisonaiagents、langchain、chromadb、transformers），重依赖 |
| `market` | AKShare + pandas（工作流行情节点） |
| `dingtalk` | 钉钉 Stream SDK（缺它日志报 `dingtalk-stream SDK not installed`） |
| `ui` | 旧独立 Streamlit UI（`app_rag.py`），生产镜像不安装 |

> 配置读取唯一入口是 `backend/settings/__init__.py`；新增配置项须在该模块登记，业务代码不要裸调 `os.getenv()`。默认本地走 SQLite（`backend/mission.db`），生产用 `MISSION_DB_URL` 指向 PostgreSQL。

### 2. 前端依赖

```bash
cd frontend
npm install
npm test              # Vitest
npm run check:tokens  # 设计 Token 校验
```

### 3. 一键启动 / 停止

在仓库根目录用 `mission.sh` 管理四个本地进程（`main` / `worker` / `dingtalk` / `frontend`）：

```bash
./mission.sh start            # 启动全部
./mission.sh start main       # 只启动后端（端口 8003）
./mission.sh status
./mission.sh logs             # 跟踪全部日志
./mission.sh stop             # 停止全部
```

- 后端：http://127.0.0.1:8003 （`/docs` 为 Swagger）
- 前端：http://127.0.0.1:5173 （dev proxy 把 `/api` 反代到后端）
- 若自动探测不到带依赖的解释器，用 `PYTHON_BIN=/path/to/python ./mission.sh start` 指定。
- 多进程模式下 `main` 以 `MISSION_EXTERNAL_WORKERS=1` 启动，Event Worker 与钉钉 Stream 由独立进程承担。

---

## 构建与部署

CI（`.github/workflows/main.yml`）在 push 到 `main` / 打 `v*.*.*` tag / 手动触发时执行：

1. **后端测试门禁**：安装完整 extras → `python -m pytest -q`
2. **部署冒烟**：`python scripts/deploy_smoke.py`（提示词文件 / litellm / alembic / DB_URI）
3. **前端测试**：`npm test`
4. **前端构建与打包**：构建时注入 `VITE_API_BASE=/api/v1` → `npm run build` → 产物打成 `frontend-dist-<sha>.tar.gz` 并上传为 artifact
5. **构建镜像**：Buildx 构建根目录 `Dockerfile`，推送 GHCR（`ghcr.io/joe-lin/mission`），cosign 签名
6. **部署**：先把仓库版 `deploy.sh` 和前端 artifact 一起 SCP 到生产机 `/home/ubuntu/mission/`，再 SSH 执行更新后的 `deploy.sh`（登录 GHCR → 拉 mission 镜像 → alembic 迁移 → `up -d --force-recreate` → 验收 → 前端 `dist` 原子替换）

生产环境由 `docker-compose.yml` 编排 `mission` / `logto` / `postgres` 三服务，mission 监听 `8003`。Mission 独立部署在 `https://mission.datastory.chat`，与 `www.datastory.chat` 上的其它应用隔离；该子域的 Nginx 需一次性配置 root 为 `/home/ubuntu/mission/frontend/dist`，并把 `/api/` 反代到 `127.0.0.1:8003`（保留前缀）。前端静态目录由 `deploy.sh` 自动维护；因目录名固定，前端替换后无需 reload Nginx。手动执行 `deploy.sh` 且未上传前端产物时会跳过前端步骤，仅部署后端。生产机上的 `deploy.sh` 每次发布会被仓库版本自动覆盖，无需手工同步；`docker-compose.yml`、`.env` 与 GHCR 凭据独立维护，不在本仓库内。

手动构建：

```bash
docker build -t mission:local -f Dockerfile .
```

---

## 常用命令速查

```bash
# 后端
cd backend && python -m pytest -q                    # 测试
cd backend && python scripts/deploy_smoke.py         # 部署冒烟
cd backend && alembic upgrade head                   # 数据库迁移

# 前端
cd frontend && npm test                              # 测试
cd frontend && npm run build                         # 构建
cd frontend && npm run check:tokens                  # Token 校验

# 本地服务
./mission.sh start | stop | restart | status | logs [main|worker|dingtalk|frontend]
```

---

## 案例：外部事件监控与受控处理（优秀实践）

Mission 把「外部事件」统一收敛进**同一套事件内核**（`event` → 规则分派 → Agent 诊断 → 人工闸门 → append-only 审计 → 站内事件箱 timeline），已落地两条链路。注意：**日志诊断不自动创建 GitHub Issue**，两者是独立入口、共用内核。

### 链路一：Linux 日志错误诊断（日志侧推）

独立采集器 `backend/logwatch/`（纯标准库、systemd 托管）从 `journalctl` 或文件断点读取日志，识别 `ERROR/FATAL/PANIC/Traceback` 等错误，经 60s 窗口聚合后推送到 `/api/v1/sources/webhook/ingest`，生成 `linux.log.error` 事件 → 分派给 `senior_engineer` 诊断 → 结果留在站内事件箱 timeline。

```bash
# 采集器手动跑一次（或直接 systemd: systemctl enable --now logwatch@nginx）
cd backend
python -m logwatch.run --service nginx --source journal --unit nginx \
  --url http://127.0.0.1:8003/api/v1/sources/webhook/ingest \
  --token "$LOGWATCH_TOKEN" --state-file /var/lib/logwatch/nginx.json
```

### 链路二：GitHub Issue / PR 事件接入（Webhook 实时）

`builtin_github.py` 验签后归一化 `issues` / `pull_request` 事件（只收 `opened/closed/reopened/created`），`issues.closed` 视为结案、`reopened` 重新分派；Agent 处理完成后由 `github_reply_service` **回写评论**（URL 白名单 + token 守卫，未配置 token 则静默跳过）。

- 配置：`.env` 的 `EVENT_SOURCES` JSON 设 `github.secret`（HMAC）、`github.repos`（仓库→mission_id 映射）、`github_token`（回写用）；Webhook 指向 `/api/v1/sources/github/ingest`。
- HMAC 用**原始 body 字节**计算 `sha256=`，`hmac.compare_digest` timing-safe；未映射仓库直接 400。

### 值得复用的工程实践

| 实践 | 做法 |
| --- | --- |
| 幂等与降噪 | 采集端 fingerprint（`service+归一化错误首行+错误码`，时间戳/数字折叠）→ 入站 `event_id` 全局去重 → `dedupe_key` 窗口合并，三层把刷屏日志收敛为可追溯事件 |
| 指令数据分离 | Issue 的 `title`/`body`/comment 只进 `extra["context"]` 供 Agent 资料读取，**不进 prompt 可见字段**；subject/link 走字符白名单，压到最小的提示词注入面 |
| 人工闸门 | Agent 只能申请 allowlist 内动作、默认只读出方案；`waiting` 挂起，批准后按 `approved_access` 单轮提权重跑；`mission-cli events/approve` 查看与决策 |
| 不可后移的脱敏 | 采集端即脱敏 Bearer/token/密码/手机号/邮箱（进 Mission 前）；systemd `NoNewPrivileges` + `ProtectSystem=strict`，断点 `mkstemp+fsync+os.replace` 原子写 |
| 可观测 / 可回溯 | `GET /event-inbox/<id>/timeline` 与 `/why` 给出全链路与规则依据；`GET /runtime-ops/metrics` 暴露进程内指标；所有副作用 append-only 审计 |
| 显式失败而非静默 | 未实现的 outbox topic 抛 `ValueError` 走 dead-letter；sender 指数退避重试、4xx 不重试；live 默认 `dry_run` + 总闸 fail-fast |
| 测试策略 | 从「mock 全绿」升级为**真实 `run_once` + 真实 API + 真实 DB，只 mock 不可达的 LLM/CLI**——实机联调曾发现 mock 掩盖的正文丢失与审批门禁缺陷 |

相关端到端覆盖见 `backend/tests/test_log_monitor_e2e.py`、`test_log_monitor_approval.py`、`test_log_monitor_p0.py`、`test_github_cli.py` 等；设计与实机记录见 `docs/linux-log-monitor-integration.md`、`docs/github-source-plan.md`。

---

## 文档索引（本地 `docs/`，不入库）

| 主题 | 文档 |
| --- | --- |
| 需求规格 | `docs/prd.md` |
| 设计 / 交互 | `docs/design.md` |
| 现行架构（v2.0） | `docs/arch.md` |
| 立项与实施计划 | `docs/A-PLAN.md`、`docs/signoff-v2-initiation.md` |
| 工作流编排 ADR | `docs/ADR-workflow-orchestration.md` |
| 主 Agent 对话编排 | `docs/design-main-agent-chat-orchestration.md`、`docs/feasibility-main-agent-chat-orchestration.md` |
| 鉴权 / 记忆等签字文档 | `docs/signoff-b10-*.md`、`docs/memory-plan-*.md` |
| 历次评审 | `docs/review-*.md` |

> 详细契约、条款与验收证据以上述文档为准；本文只做工程入口说明。
