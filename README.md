# Mission

**面向 C 端用户的事件驱动决策控制台**：用户登录后通过对话、通用工作流 DAG、自动化任务与事件收件箱驱动 Agent 执行；高风险动作（删文件、支付、外发、人工闸门）经用户自建通知渠道发送一句话决策小卡，本人确认后放行。`audit_log` 是唯一业务事实源（event-centric、append-only、零新增表演进）。

主要能力：

- **登录与隔离**：Logto BFF（HttpOnly Cookie，前端不接触 token），`member / operator / admin` 角色与 scopes，Principal 归属隔离（会话快照投影 `audit_log`，不建用户表）。
- **聊天（默认首页）**：单聊 / 群聊、会话目录持久化（刷新后恢复标题、置顶、预览与当前会话）、在途发送队列；聊天窗口 session 可**绑定钉钉会话**（`relay` 仅监听消息入库 / `assist` 监听并由 AI 回复），聊天回复按绑定精确回投钉钉、严禁跨会话回落。
- **智能体目录**：Agent / 专家团 / 技能 / 工具四 Tab，自定义创建与配置；多角色协作（PraisonAI AgentTeam）。
- **工作流**：自研画布的通用 DAG（定义 CRUD、运行实例、审批门禁、SSE 反馈、画布错误定位、重试/重跑），聊天可桥接启动工作流并回推进度卡片。
- **自动化**：模板 + 「我的自动化」，创建 / 修改 / 暂停 / 恢复 / 删除，定时任务驱动。
- **事件箱**：入站事件验签与分流规则、Agent 诊断、人工闸门、事件案例库、全链路 timeline 回放与 Token 用量。
- **连接器与通知**：内置 / MCP 连接器；用户自建通知渠道（`local_event / webhook / dingtalk`）+ 一句话决策小卡确认流 + 高风险工具审批票据（once/session/always）。
- **钉钉 Stream 双向通道**：allowlist fail-closed、`sessionWebhook` 随入站刷新、ask / Gate / followup / inbox 多路由。
- **可审计**：审计哈希链与 WORM、隐私导出/删除、全局记忆与 dreaming、部署冒烟与指标。

- 示例地址：`https://mission.example.com`（实际部署域名按环境配置）
- 上游需求与设计：`docs/prd.md`、`docs/design.md`；现行架构：`docs/arch.md`（v3.0 event-centric）

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vite 8 + Vue 3 (`<script setup>`) + Pinia + Element Plus + Sass；无 vue-router、无图表库（画布自研 DOM + SVG） |
| 后端 | FastAPI + SQLAlchemy (async) + Alembic + Pydantic；开发 SQLite(WAL) / 生产 PostgreSQL (psycopg3) |
| 运行时 | Python ≥ 3.12（镜像 `python:3.12-slim`）、Node ≥ 20（`.nvmrc` = 24，CI 用 22） |
| LLM / RAG | praisonaiagents[llm] + LangChain + Chroma + OpenAI 兼容接口 |
| 鉴权 | Logto BFF（HttpOnly Cookie，前端不接触 token） |
| 测试 | 后端 pytest + pytest-asyncio（85 个测试文件 / 约 530 例）；前端 Vitest + @vue/test-utils + jsdom（18 个 spec / 166 例） |
| 部署 | Docker 单阶段镜像 → GHCR → SSH 调用 `deploy.sh` → docker compose（mission + logto + postgres） |

---

## 目录结构

```
mission/
├── backend/               # FastAPI 服务、Agent 运行时、RAG、审计与事件内核
│   ├── app/               # API(v1，16 组路由 / 110 端点)、服务层、仓储层、schema、中间件
│   ├── agent/             # Agent / LLM / 工具 / 工作流运行时
│   ├── logwatch/          # Linux 日志采集器（纯标准库，systemd 托管）
│   ├── models/            # SQLAlchemy 模型
│   ├── policy/            # OutboundPolicy / permissions.yaml
│   ├── scripts/           # deploy_smoke.py 等运维脚本
│   ├── tests/             # 后端测试（pytest）
│   ├── pyproject.toml     # 依赖清单唯一事实源（extras 分组）
│   └── .env.example       # 环境变量模板
├── frontend/              # Vue 3 控制台（21 个 .vue）
│   ├── src/               # 组件 / 视图 / store / 服务封装
│   ├── tests/             # 前端测试（Vitest）
│   └── package.json
├── docs/                  # PRD / 架构 / 方案 / ADR / 评审文档（不入库，见下）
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
| `v2` | FastAPI、SQLAlchemy、PG 驱动、Alembic、Logto、mcp、测试框架 |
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
npm run check:tokens  # 设计 Token 校验（当前已知基线 PASS=72 FAIL=2）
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

CI（`.github/workflows/main.yml`）在 push 到 `main` / 打 `v*.*.*` tag / 手动触发时依次执行：后端测试门禁、部署冒烟、前端测试与构建、镜像构建推送、调用 `deploy.sh` 部署。

生产环境由 `docker-compose.yml` 编排 `mission` / `logto` / `postgres` 三服务；前端静态产物放在示例路径 `/srv/mission/frontend/dist`，`/api/v1` 反代到后端默认端口 `127.0.0.1:8003`。具体域名、凭据与部署机路径按环境配置，不在仓库内维护。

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
cd backend && alembic upgrade head                   # 数据库迁移（head a9f3e2d1c4b5）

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

### 链路三：聊天窗口 session 绑定钉钉会话（监控信息收发）

参考 OpenWorker 的订阅模型：聊天窗口的 `chat-${uid()}` 会话可与钉钉 `conversationId` 建立独占绑定（`app_config` 正反向 append-only 投影，零新增表）：

- **relay（默认）**：钉钉群 / bot 监控消息经 allowlist 后只写入绑定会话的聊天历史，前端刷新即可见，不触发 LLM、不回帖刷屏；
- **assist**：同步消息并由 Agent 回复，回复经 `sessionWebhook` 回帖同一钉钉会话；
- **出站**：聊天窗口回复按绑定精确投递（用户同源授权，不走全局 OutboundPolicy 审批流），webhook 缺失返回 `no_session_webhook`，严禁跨会话回落；
- 会话目录（标题 / 置顶 / 预览）持久化到 `app_config`，刷新后自动恢复最近会话并读回历史与钉钉绑定。

设计与契约见 `docs/dingtalk-chat-session-binding-plan.md`。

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

相关端到端覆盖见 `backend/tests/test_log_monitor_e2e.py`、`test_log_monitor_approval.py`、`test_log_monitor_p0.py`、`test_github_cli.py`、`test_dingtalk_chat_binding*.py` 等；设计与实机记录见 `docs/linux-log-monitor-integration.md`、`docs/github-source-plan.md`、`docs/dingtalk-chat-session-binding-plan.md`。

---

## 文档索引（本地 `docs/`，不入库）

| 主题 | 文档 |
| --- | --- |
| 需求规格（v1 冻结基线 + v3 补记） | `docs/prd.md` |
| 设计 / 交互（v1 冻结 Token + v3 补记） | `docs/design.md` |
| 现行架构（v3.0 event-centric） | `docs/arch.md` |
| 聊天 session 绑定钉钉会话方案 | `docs/dingtalk-chat-session-binding-plan.md` |
| 权限控制方案 | `docs/permission-control-plan.md` |
| 钉钉通道设计 | `docs/dingtalk-channel-plan-b.md` |
| 立项与实施计划 | `docs/A-PLAN.md`、`docs/signoff-v2-initiation.md` |
| 工作流编排 ADR | `docs/ADR-workflow-orchestration.md` |
| 主 Agent 对话编排 | `docs/design-main-agent-chat-orchestration.md`、`docs/feasibility-main-agent-chat-orchestration.md` |
| 鉴权 / 记忆等签字文档 | `docs/signoff-b10-*.md`、`docs/memory-plan-*.md` |
| 历次评审 | `docs/review-*.md` |

> 详细契约、条款与验收证据以上述文档为准；本文只做工程入口说明。
