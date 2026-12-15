# Mission · 架构方案（arch.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD `arch-A` 位置） |
| 版本 / 状态 | **v2.0 · 现行架构**（2026-11-28，按 `frontend/` + `backend/` 实际代码重写）｜v0.1–v0.9 为 v1 前端迁移阶段版本，历史评审链见 `review-*.md` / `signoff-*.md` |
| 复杂度档位 | **档 4 · 全栈**（v2 重评；最小实现：单进程 + SQLite，不引入容器编排 / 消息中间件） |
| 技术栈事实源 | `frontend/package.json`、`backend/pyproject.toml` |
| 架构事实源 | `frontend/src/`、`backend/app/`、`backend/agent/`、`backend/models/` |
| 上游输入 | `prd.md`、`design.md`、`A-PLAN.md`、`ADR-workflow-orchestration.md`、`design-main-agent-chat-orchestration.md`、`signoff-b10-*.md` |
| Who decides | Joe |
| Who builds | AI Agent（按原子任务推进） |
| Who owns | Joe |

> **版本说明**：v2.0 是一次结构性重写，不再把 v2 当作 v1 文档的附注。v1 阶段「单页前端、无后端」的结论已被 v2 取代；仍然有效的 v1 前端约束（Token 单一来源、禁用 `v-html`、零外链、组件分层）保留并合并进本文。
>
> **行号引用提示**：本文重写后行号已变化。其他文档中 `arch.md:NNN` 形式的旧行号引用，以章节标题与条款 ID 为准；历史版本可从 git 记录与 `docs/review-*.md` 还原。

---

## 1. 系统定位与边界

### 1.1 一句话定位

Mission 是一个**单议题、多角色、受控执行**的决策控制台：用户通过对话或表单向导明确需求，多个角色 Agent 议事形成共识，编译为可执行计划，在 Gate 2 授权后调用真实 Agent / LLM 执行，最后投影出可交付成果。

### 1.2 用户主路径与旁路

| 路径 | 入口 | 说明 |
|---|---|---|
| 主流程 | `topView='mission'` | 需求访谈 → 专家议事 → 计划确认 → 执行落地 → 结果交付（Stage 01–05） |
| Mission 对话 | `topView='chat'` | 聊天驱动的全流程编排；含单聊与群聊 |
| 智能体发现 | `topView='agents'` | Agent 目录、能力、配置、自定义 Agent |
| AI 团队 | `topView='teams'` | 团队目录与团队对话 |
| 通用工作流 | `topView='workflow'` | 自研画布；任意 DAG 的定义、运行、审批、重试 |
| 历史提案 | `topView='history'` | 服务端议题列表、归档、审计轮次回看 |
| 审核视图 | `topView='review'` | 评审 / 验收相关只读视图 |

### 1.3 范围边界

**在范围内**

- 单议题生命周期（`mission` 主表）与 11 张固定业务表。
- 单进程 FastAPI 服务 + SQLite（WAL）；前端静态产物 + REST `/api/v1`。
- 真实 LLM 推理、联网搜索、发布类工具，均在设计中受闸门与显式 scope 控制；当前 B10 只接线 LLM 推理，发布 / 通知尚未接线。Mission 对话是独立 live 路径（见第 9 节与第 14 节风险 1）。
- 通用工作流 DAG 的定义与执行语义（节点、依赖、重试、人工闸门、SSE）。
- 跨议题全局记忆、交付物投影、outbox 异步任务、审计与可观测。

**非目标**

- 多租户 / 用户注册登录 / 权限体系（不建 `users` / `auth_*` 表）。
- SQLite 多实例并发写、水平扩展、微服务拆分、独立消息队列。
- 将模拟执行包装成「已真实发布」；任何未授权 external 动作不得呈现完成语义。
- 伪造 PowerPoint / HTML 二进制下载；交付物是结构化规格 / 大纲。

### 1.4 v2 阶段决策状态

| ID | 决策 | v2 状态 |
|---|---|---|
| D1 | 只读议题模板接口 | **已落地**：`topic_template` 表 + `/api/v1/templates` |
| D2 | 持久化 | **已落地**：服务端 SQLite 为事实源；前端仍不写 localStorage 状态快照 |
| D3 | 多议题历史 / 归档 | **已落地**：`/missions` 列表、归档、删除、历史轮次回看 |
| D4 | 真实 Agent / LLM 执行 | **已落地**：默认 `dry_run`，`live` 需总闸 + 服务端 token + 授权票据 + 显式 scope |

---

## 2. 技术栈

### 2.1 前端

| 层 | 选型 | 版本 | 说明 |
|---|---|---|---|
| 构建 | Vite | `^8.3.8` | `base: '/'`；`@` → `./src`；dev 期 `/api` 反代 `localhost:8000` |
| 框架 | Vue 3 `<script setup>` | `^3.4.21` | Composition API |
| 状态 | Pinia | `^2.1.7` | 单一 `stores/mission.js` |
| UI | Element Plus（按需） | `^2.7.5` | `unplugin-vue-components` + `unplugin-auto-import` |
| 样式 | Sass + CSS 自定义属性 | `^1.77.6` | Token 单一来源，四份 SCSS 职责不变 |
| 路由 | **不引入 vue-router** | — | `topView` + `stage` 状态切换；刷新由服务端复原 |
| 图表 | **不引入图表库** | — | 进度条用 CSS；工作流画布自研 DOM + SVG |
| 测试 | Vitest + `@vue/test-utils` + jsdom | `^5.1.0` | 15 个 spec 文件 |
| 运行时 | Node | `^20.19.0` 或 `>=22.12.0` | Vite 8 / Rolldown 要求；`.nvmrc` 固定 24 |

### 2.2 后端

| 层 | 选型 | 版本 | 说明 |
|---|---|---|---|
| 语言 | Python | `>=3.12` | 开发环境实测 3.12.7 |
| Web | FastAPI | `0.141.1` | 13 组 `/api/v1` 路由 |
| Server | uvicorn | `0.46.0` | `python app/main.py` 直接启动，`reload_dirs=backend/` |
| ORM | SQLAlchemy（async） | `2.0.49` | `AsyncSession`、`AsyncSessionFactory` |
| 驱动 | aiosqlite | `0.22.1` | SQLite asyncio 驱动 |
| 迁移 | Alembic | `1.20.1` | ORM metadata 是唯一 schema 来源 |
| 校验 | Pydantic | `2.13.4` | API 入参 / 出参、工作流契约 |
| 配置 | python-dotenv | `1.2.2` | `settings/` 唯一读取入口 |
| 测试 | pytest / pytest-asyncio / httpx | `9.2.0` / `1.5.0` / `0.28.1` | 37 个测试文件 |

**可选依赖组（`backend/pyproject.toml` 为唯一事实源）**

| 组 | 内容 | 用途 |
|---|---|---|
| `v2` | FastAPI 后端栈 + 测试栈 | API、Agent 运行时、治理链路 |
| `rag` | PraisonAI 1.7.14、LangChain 1.3.13 栈、Chroma 1.5.9、Streamlit 1.57.0、Tavily 0.8.5 | 实验性 agentic-rag 与 Streamlit 控制台 |

安装必须显式选组：`pip install .[v2]`、`.[rag]` 或 `.[v2,rag]`；默认 `pip install .` 不安装任何依赖。

---

## 3. 目录结构

```
mission/
├── frontend/                          # Vue 3 控制台
│   ├── src/
│   │   ├── main.js                    # createApp + Pinia + 两份全局样式
│   │   ├── App.vue                    # L01 根容器；topView 路由分支
│   │   ├── components/                # 30 个 .vue
│   │   │   ├── layout/                # AppSidebar / TopBar / StageRail / ModeBar / FleetPanel / EventStream
│   │   │   ├── stages/                # Stage01–Stage05
│   │   │   ├── common/                # AppButton / GateModal / ProgressBar / StatusBadge / Tag / ToastHost / SvgSymbols
│   │   │   ├── plan/  exec/           # PlanRow / TaskRow / OrchestratorHeader
│   │   │   ├── chat/                  # ChatHub / ChatWorkspace / AgentChat / ConversationList
│   │   │   ├── agents/                # AgentDiscover / GroupChat
│   │   │   └── workflow/              # WorkflowView / WorkflowCanvas
│   │   ├── domain/                    # 纯 JS，无 Vue 依赖
│   │   │   ├── engine.js state.js registry.js fixtures.js format.js
│   │   │   └── budgetGuard.js flowArtifact.js localFlowResult.js
│   │   │       missionHistory.js progressDigest.js topicTemplates.js
│   │   ├── stores/mission.js          # 唯一响应式容器 + dispatch
│   │   ├── services/
│   │   │   ├── repository.js          # HTTP 适配器（默认）/ 离线 fixture 回退
│   │   │   └── runner.js              # 只管理 setTimeout，不承载业务判断
│   │   ├── composables/useAutoRunner.js
│   │   └── styles/                    # tokens / tokens-vars / global / element-overrides
│   ├── tests/                         # 15 个 Vitest spec
│   ├── vite.config.js                 # /api → localhost:8000
│   └── package.json
│
├── backend/                           # FastAPI + Agent 运行时
│   ├── app/
│   │   ├── main.py                    # 应用装配、CORS、异常、/health /ready
│   │   ├── api/v1/                    # 13 组路由
│   │   ├── services/                  # 14 个业务服务
│   │   ├── repositories/              # 5 个数据访问
│   │   ├── schemas/                   # Pydantic 契约
│   │   └── core/                      # errors / responses / logging / actor_ref
│   ├── agent/
│   │   ├── llm/                       # service / factory / key_ledger
│   │   ├── runtime/                   # runner / guard / contracts / mission_flow
│   │   │                              # workflow_engine / workflow_bridge / chat_agent
│   │   │                              # deliberation / tool_registry / metrics / flow_spec
│   │   ├── tools/                     # web_search / stock_data / wechat_publisher / grill_me / agent_tools / chat_tools
│   │   ├── skills/                    # grill-me / grilling
│   │   └── （实验面）agent_factory / praisonai_* / rag_compare / agent_pm_ui
│   ├── models/                        # 11 张表，1:1 同名 .py
│   ├── alembic/versions/              # 3 个迁移版本
│   ├── db/                            # seed.py / baseline.py
│   ├── roles/registry.py              # 角色注册表
│   ├── prompts/                       # 角色提示词
│   ├── rag/                           # rag_service / vector_store（可选组）
│   ├── eval/                          # runner / judge / mock_agent / cases.jsonl
│   ├── scripts/                       # backup / restore_drill / smoke_b12
│   ├── tests/                         # 37 个 pytest 文件
│   ├── settings/__init__.py           # 配置唯一读取入口
│   ├── app_rag.py                     # Streamlit RAG 控制台（独立入口，可选组）
│   ├── pyproject.toml                 # 依赖唯一事实源（v2 / rag 两组）
│   └── mission.db                     # 运行期 SQLite；不入库
│
├── docs/                              # prd / design / arch / A-PLAN / ADR / 评审与签字
└── README.md
```

### 3.1 分层依赖规则

| 规则 | 内容 |
|---|---|
| 前端单向 | `components → stores → domain`；`components` 不得 import `services/runner.js`；`services` 不得 import 组件 |
| 后端单向 | `app/api → app/services → app/repositories → models`；`api` 不写业务规则，`repositories` 不写业务判断 |
| Agent 边界 | `app/services` 可调用 `agent/runtime`；`agent/runtime` 可依赖 `app/repositories` / `app/schemas`，**不得依赖 `app/api`** |
| 出域唯一 | LLM 推理只能经 `agent/llm/LLMService`；搜索 / 发布等工具出域必须显式接线，并受 Gate 2 / scope 控制，禁止在 service 内直连 SDK |
| 配置唯一 | 新配置项统一加在 `backend/settings/__init__.py`；现有 `app/main.py` 的 `CORS_ORIGINS` 读取为启动期例外 |
| 实验隔离 | `agent/agent_factory.py`、`agent/praisonai_*.py`、`app_rag.py` 属实验 / CLI / 独立控制台，生产链路不得 import |

---

## 4. 分层架构

```mermaid
flowchart TB
  UI["Vue 3 控制台<br/>30 个 .vue"] --> ST["Pinia<br/>stores/mission.js"]
  ST --> DM["domain/ 纯函数引擎"]
  ST -->|"fetch /api/v1"| API["FastAPI 路由<br/>app/api/v1 · 13 组"]
  API --> SVC["业务服务<br/>app/services · 14 个"]
  SVC --> REPO["数据访问<br/>app/repositories · 5 个"]
  SVC --> RT["Agent 运行时<br/>agent/runtime"]
  SVC --> CHAT["Mission 对话<br/>chat_agent"]
  RT --> GUARD["guard 授权闸门"]
  GUARD --> RUN["AgentRunner"]
  RUN --> LLM["LLMService<br/>唯一 LLM 出域入口"]
  CHAT --> LLM
  REPO --> DB[("SQLite<br/>11 张表")]
  RT -->|"只 INSERT"| AUD["audit_log<br/>工作流 / 记忆 / outbox / 交付投影"]
  LLM -->|"live"| EXT["外部 LLM / 搜索 / 发布"]
```

### 4.1 一次典型请求

以 `POST /api/v1/missions/{id}/advance` 为例：

1. `app/api/v1/execution.py` 解析入参，调用 `execution_service.advance()`。
2. `execution_service` 读取 `mission` / `exec_step` / `task_runtime`，复刻 FR-13 / BR-13 授权拦截。
3. 需要真实推理时，构造 `RunSpec`，交给 `agent/runtime/runner.AgentRunner`。
4. `AgentRunner` 先提交读事务，再调用 `guard.check()`；通过后在线程池执行 `LLMService.invoke_with_usage()`。
5. 结果写 `audit_log`（只 INSERT）、回写业务表、更新 `event_log`；失败按三级处置并 `escalated` 兜底。
6. 响应统一包裹 `{code, data, message}`，前端 `repository.js` 只消费 `data`。

---

## 5. 前端架构

### 5.1 状态与引擎

| 模块 | 职责 | 约束 |
|---|---|---|
| `stores/mission.js` | 唯一响应式容器；`dispatch(action, payload)` 是唯一动作入口 | 不拆多 store；不直接写 state |
| `domain/engine.js` | `nextAction` / `applyAction` 纯函数；闸门与依赖校验；日志与 effects 描述 | 不 import Vue / Pinia；不调 `setTimeout`；不弹 toast |
| `domain/state.js` | 初始状态工厂、快照、深拷贝 | 不改 `PLAN_SEED` |
| `domain/registry.js` | 角色 / Agent / 类型 / 等级 / 阶段 / 立场枚举与校验 | 不放展示文案以外的业务判断 |
| `services/repository.js` | HTTP 适配器为默认；`LocalFixtureAdapter` 供离线 / 测试 | 所有 adapter 返回 `{code,data,message}` |
| `services/runner.js` | 只管理定时器与 `autoDelay` | 不承载业务判断 |
| `composables/useAutoRunner.js` | 组件侧接入 runner，`onUnmounted` 清理 | 所有监听器统一清理 |

`applyAction` 固定返回契约：`{ state, logs, effects }`，`effects` 只含 `toast / focus / modal / runner` 四类。`store.dispatch` 负责落地 state、追加带时间戳的日志、执行副作用。

### 5.2 三台状态机

| 状态机 | 状态 | 迁移规则 |
|---|---|---|
| StageFSM | `1..5` | `unlock(n)` 推进 `maxStage`；`goto(n)` 仅允许 `n ≤ maxStage`；`verified` 后禁止推进类动作 |
| TaskFSM | `queued / assigned / running / review / blocked / done / escalated` | `done` / `escalated` 为终态；`escalated` 拒绝自动推进；`blocked` 可重试 / 改派 / 转人工 |
| RunFSM | `idle / running / paused-at-gate / finished` | 由 `autoRunning` + `autoPausedByGate` + `verified` 推导；所有停机路径必须 `clearTimeout` |

### 5.3 导航与刷新复原

- 不使用 `vue-router`。`topView` 决定顶层视图：`mission / history / review / chat / agents / teams / group / workflow`。
- 议题内 `stage` 决定 Stage 01–05；侧边栏通过 `setTopView` / `goto` 切换。
- 刷新复原（F03）：从服务端读取议题与 flow 产物，呈现 `loading / error+重试 / empty` 三态；不回放前端 localStorage 快照。
- 切换议题时用递增 `flowLoadToken` 丢弃过期响应，防止旧议题覆盖新议题。

### 5.4 视觉与安全基线（v1 保留）

| 约束 | 内容 |
|---|---|
| Token 单一来源 | `tokens.scss` 只放 `:root { --* }`；`tokens-vars.scss` 只放 SCSS `$*`；`global.scss` 只 `@use` 一次；`element-overrides.scss` 只做 `--el-*` 映射 |
| 禁止 `v-html` | 所有用户可控文本走 Vue 模板转义 |
| 零外链 | 不加载 CDN 字体 / 图标 / 脚本 |
| 图标 | 使用内联 SVG `<symbol>`，不引入图标包 |
| 组件分层 | 新增 `.vue` 必须有明确归属目录；不新建巨型单体页 |

> 组件数量（当前 30 个 `.vue`）是描述值，不是门禁；门禁以 `design.md` 的组件编号与 `npm run build` / Vitest 为准。

---

## 6. 后端 API 层

### 6.1 路由组

所有路由挂载在 `/api/v1`（除 `/health`、`/ready`）。

| 路由组 | 文件 | 关键端点 | 职责 |
|---|---|---|---|
| 议题 | `mission.py` | `POST/GET /missions`、`GET/PUT/DELETE /missions/{id}`、`archive`、`events`、`delivery`、`flows` | 议题 CRUD、归档、事件追加、刷新复原 |
| 模板 | `templates.py` | `GET /templates`、`GET /templates/{code}` | D1 只读议题模板 |
| 计划与执行 | `execution.py` | `plan/confirm`、`plan/generate`、`execution-authorize`、`execution-revoke`、`advance` | 计划确认 / 生成、执行推进、执行授权 |
| 闸门事件 | `events.py` | `POST/GET /missions/{id}/gates` | Gate 决策事件读写 |
| 闸门收件箱 | `gates.py` | `GET /gates/pending` | 跨议题待处理审批聚合 |
| Agent 运行 | `agent_runs.py` | `GET /agent/llm`、`GET /agent/key-rotation`、`POST /missions/{id}/agent-runs`、`invalidate` | 真实 Agent 运行、作废、密钥轮换状态 |
| 议事 | `deliberation.py` | `deliberation/authorize`、`deliberation`、`revoke` | D4 动态议事与一次性授权票据 |
| 五步流程 | `mission_flow.py` | `POST/GET /missions/{id}/flow`、`flow/scopes` | 五步编排执行与可授权 scope 查询 |
| 聊天 | `chat.py` | `chat`、`intake/confirm`、`deliberation/summary`、`deliberation/confirm`、`plan.md`、`delivery/artifacts`、`execution/summary` | Mission 对话、阶段确认、交付物投影 |
| 记忆 | `memory.py` | `GET/PUT /memory` | 跨议题全局记忆 |
| 智能体 | `agents.py` | `GET /agents`、`capabilities`、`custom`、`config`、`teams`、`chat` | Agent / 团队目录与对话 |
| 工作流 | `workflow.py` | `GET/PUT/DELETE /workflows`、`runs`、`continue`、`decision`、`cancel`、`stream` | 通用 DAG 定义、运行、审批、SSE |
| 运行时运维 | `runtime_ops.py` | `outbox/tasks`、`outbox/drain`、`artifacts`、`metrics` | outbox、交付物、指标 |

### 6.2 统一响应与错误

| 场景 | 形态 |
|---|---|
| 成功 | `{ "code": 0, "data": <payload>, "message": "ok" }` |
| 业务错误 | `AppError` → `{ "code": <业务码>, "data": null, "message": <文案> }` |
| 入参校验失败 | HTTP 422 → `{ "code": 42200, "data": [...], "message": "入参校验失败" }` |
| 未预期异常 | HTTP 500 → `{ "code": 50000, "data": null, "message": "服务器内部错误" }` |
| 就绪检查失败 | HTTP 503 → `{ "code": 50300, ... }` |

前端 `repository.js` 只消费 `data`；不允许各页面各写一套兼容分支。

### 6.3 横切能力

- **RequestID**：`RequestIDMiddleware` 注入 `X-Request-ID`，结构化 JSON 日志贯穿 service / agent / audit。
- **CORS**：显式来源（`CORS_ORIGINS`，默认 `localhost:5173,localhost:4173`），禁止通配符。
- **鉴权口径**：`actor_ref` 为会话级匿名标识，由服务端签发（`core/actor_ref.py`），不建用户表；真实 Agent 运行额外要求 `AGENT_RUN_TOKEN` 与 `approval_ref`。
- **健康检查**：`/health` 存活；`/ready` 执行 `SELECT 1` 验证数据库。
- **SSE**：工作流 run 通过 `GET /workflows/{id}/runs/{run_id}/stream` 推送；断线由前端降级轮询。

---

## 7. 服务层与数据访问

### 7.1 业务服务（14 个）

| 服务 | 职责 |
|---|---|
| `mission_service` | 议题 CRUD、乐观锁（`version`）、事件追加、归档、刷新复原 |
| `execution_service` | 执行推进、FR-13 / BR-13 授权拦截、三级失败处置 |
| `plan_service` | 计划编辑、确认、依赖与闸门校验 |
| `plan_projection_service` | 计划投影为 `plan.md` 版本 |
| `chat_service` | 对话回放、`TopicBrief` 解析、阶段确认事件派生 |
| `agent_chat_service` | Agent / 团队对话编排 |
| `agent_catalog_service` | Agent 目录、能力、配置、自定义 Agent、人设解析 |
| `memory_service` | 全局记忆快照、分层条目、版本递增 |
| `memory_recall` | 按相关性与字符预算召回记忆 |
| `delivery_artifact_service` | 四种交付形态投影（doc / ppt / dashboard / site） |
| `outbox_service` | 单机 durable outbox：lease / 重试 / 死信 / 恢复 |
| `progress_report_service` | 执行汇报与汇总 |
| `audit_service` | 审计查询、待处理闸门聚合 |
| `template_service` | 议题模板读取 |

### 7.2 数据访问（5 个 repository）

| Repository | 范围 |
|---|---|
| `mission_repo` | `mission`、`plan_item`、`task_runtime`、`exec_step`、`event_log`、`discussion_item`、`mission_consensus` |
| `execution_repo` | 执行推进相关读写与审计 |
| `chat_repo` | 对话、工作流定义 / 运行、记忆、outbox、交付物、artifact 的最新投影读取 |
| `audit_repo` | `audit_log` 只 INSERT 与查询 |
| `template_repo` | `topic_template` |

### 7.3 事务与投影规则

- **事务边界**：多步写入在 service 内 commit；真实外部调用前先提交读事务，**SQLite 事务不得跨 LLM 调用**。
- **乐观锁**：更新 `mission` 前校验 `version`，冲突返回 409，前端提示刷新。
- **append-only**：`audit_log` 不暴露 update / delete；作废、撤销、重跑均新增审计行。
- **最新行投影**：工作流定义 / 运行、全局记忆、outbox、交付物都以 `audit_log` 的「最新一条配置行」为事实源，不新增表。
- **幂等**：seed 按自然键查重、只插入缺失行；交付物按内容 hash 去重；outbox 按 `task_id` 最新状态恢复。

---

## 8. 数据模型与持久化

### 8.1 11 张业务表

| 分组 | 表 | 用途 |
|---|---|---|
| 议题与静态数据 | `mission` | 单议题主表：字段、阶段、闸门、运行模式、版本 |
| | `registry_item` | 9 类枚举字典（角色 / 子 Agent / 类型 / 权限 / 状态 / 立场 / 事件级别 / 阶段 / 闸门） |
| | `discussion_item` | 圆桌议事发言 |
| | `mission_consensus` | 共识原文（1:1 挂 `mission_id`） |
| | `topic_template` | D1 只读议题模板 |
| 计划与执行 | `plan_item` | P1–P5 契约种子与用户新增项 |
| | `task_runtime` | 任务运行时状态、进度、备注、产出物数、回答 |
| | `exec_step` | 8 步执行脚本、日志原文、白名单例外 |
| 事件与审计 | `event_log` | 事件流（append-only 业务约束） |
| | `gate_approval` | Gate 1/2/3 授权、拒绝、取消、重开、撤销决策 |
| | `audit_log` | 真实副作用前后镜像、请求追踪、工作流 / 记忆 / outbox / 交付投影 |

### 8.2 SQLite 与迁移

| 项 | 约定 |
|---|---|
| 连接 | `sqlite+aiosqlite:///backend/mission.db`；`MISSION_DB_PATH` 可覆盖 |
| PRAGMA | `foreign_keys=ON`、`journal_mode=WAL` |
| 并发 | 单进程 + WAL；多实例并发写为非目标 |
| Schema 来源 | `Base.metadata` 是唯一来源；只由 `alembic revision --autogenerate` 生成迁移 |
| 命名 | 主键 `pk_`、唯一 `uq_`、检查 `ck_`、外键 `fk_`、索引 `ix_` |
| 类型 | 布尔用 `Integer` + 显式 `CheckConstraint(name=...)`；时间用 ISO 8601 `Text`；JSON 用 `Text` + 应用层校验 |
| 迁移 | 当前 3 个版本：初始 schema、`mission.template_code`、`task_runtime.answer` |
| 零漂移 | `alembic check` 必须无 drift |
| Seed | `db/seed.py` 独立幂等脚本，不进 migration；事实基线来自 `prd.md` 第 2 节 |

---

## 9. Agent 运行时

### 9.1 运行链路

```mermaid
flowchart LR
  CALL["service / api 调用"] --> MF["mission_flow / workflow_engine"]
  MF --> RUN["AgentRunner"]
  RUN --> GUARD["guard.check"]
  GUARD -->|"dry_run"| OUT["RunOutcome"]
  GUARD -->|"live：总闸 + token + 票据 + scope"| LLM["LLMService"]
  LLM --> FACT["agent/llm/factory<br/>PraisonAI / LangChain"]
  LLM --> OUT
  OUT --> AUD["audit_log（只 INSERT）"]
  OUT --> STATE["业务表回写<br/>受 FR-13 拦截"]
```

> **例外路径**：Mission 对话（`chat_agent`）的 LLM 调用直接使用 `LLMService`，默认 `live`，不经过 `guard` 的票据 / 总闸检查；工具调用另经 `guard.check_capability`（manifest、启用、声明、网络读总闸）。这是 `design-main-agent-chat-orchestration.md` 的既定分层决定，其边界由 API 暴露面、`AGENT_RUN_TOKEN` 与反向代理控制；详见第 14 节风险 1。

### 9.2 领域契约

| 类型 | 内容 |
|---|---|
| `RunMode` | `dry_run` / `live`；默认 `dry_run` |
| `RunSpec` | 运行输入：mission、prompt、scope、approval_ref、mode、trace_id 等 |
| `RunOutcome` | 正文、token usage、状态、审计摘要；异常文案不含密钥与 prompt 全文 |
| `SideEffect` | `llm` / `publish` / `notify` / `write_db` / `deliberation` / `execution` |
| `Authorization` | `actor_ref` + `approval_ref` + `scopes` + `claim_key`；同票据原子占用 |

**授权不连带**：`gate_done=1` 只代表发布类动作已过 Gate 2，不构成 LLM 推理或议事的授权；`llm` / `deliberation` / `execution` 必须逐项显式给出。

### 9.3 LLM 出域边界

- `agent/llm/service.py` 是唯一真实调用入口；`factory.py` 只负责构造 `praison_llm` / `chat_model` / `embed_model`，延迟加载，避免仅装 `[v2]` 时启动失败。
- `key_ledger` 只登记密钥存在性与轮换状态，**绝不写密钥值**到数据库或日志。
- 默认超时 600s、重试 2 次；`dry_run` 恒不联网、不触发工具。
- 调用摘要日志只含耗时、字数、token usage，不含正文与密钥。
- `publish` / `notify` 已定义但 B10 未接线；当前真实出域仅 `llm`，议事 / 执行为专用授权 scope。

### 9.4 授权闸门 `guard.check()`

| 校验项 | 内容 |
|---|---|
| 总闸 | `AGENT_LIVE_ENABLED=true`，否则拒绝 live |
| 服务端令牌 | `AGENT_RUN_TOKEN` 必须配置；由启动期自检与 Agent 运行 API 校验 |
| 票据绑定 | `approval_ref` 必须绑定本议题最近一条 `approved` 的 `gate_approval.id` |
| Scope | 调用方显式给出；缺项本地拒绝、不触网 |
| 票据生命周期 | 议事 TTL 600s；执行 TTL 3600s；一次性消费（consumed 行） |
| 并发占用 | `claim_key` 原子占用，同 run/round 幂等 |
| 撤销 | 只新增 `*_revoked` / `run_invalidated` 审计行，不改历史行 |

### 9.5 `AgentRunner`

- **异步桥接**：同步 LLM 调用放线程池 + `wait_for` 超时，不阻塞事件循环；超时结果不采信、不写业务状态。
- **事务边界**：授权读事务在外部调用前提交。
- **编排**：闸门 → 执行 → 审计（只 INSERT）→ 失败 `escalated` 兜底 → 作废 / 重跑。
- **三级失败处置**：可重试 / 不可重试 / 需人工，映射到任务状态与事件流。
- **审计摘要**：只存脱敏后的输入输出摘要、token usage、耗时、request_id、actor_ref。

### 9.6 五步编排 `mission_flow`

| 步 | 产物 | 说明 |
|---|---|---|
| 1 约束 | `MissionConstraints` | 议题、目标、约束 |
| 2 议事 | `{research, compliance, tech}` | 研究 / 合规 / 技术三角色 |
| 3 计划 | `ExecutionPlan` | 任务、期限、负责人 |
| 4 执行 | `execution_result` | 逐任务派发；真实调用受 guard 与执行票据约束 |
| 5 验收 | `FinalReport` | 确定性 `acceptance_checks` + 最终报告 |

- 结构化产物只写 `audit_log.after_json`，不污染业务表；前端通过 `GET /missions/{id}/flow` 复原。
- 任一步失败即中止；已完成步骤产物保留（append-only）。
- `acceptance_checks` 为纯函数：校验 `status` 枚举、`issues` 非空不得 `PASS`、派发失败不得 `PASS`。

### 9.7 通用工作流 `workflow_engine`

- **定位**：通用 DAG 容器；`default-five-step` 只是预置实例，不是门禁。
- **节点**：`echo / script / agent / human_gate`；`agent` 可 `meta.use_llm=true` 显式 opt-in 真实调用。
- **边与执行**：按 `depends_on` 拓扑波次同步串行推进；支持重试、`on_failure=skip|abort`、`human_gate` 暂停待审批、`continue` / `decision` / `cancel`。
- **零新表**：定义、版本、run 状态、审批事件全部写 `audit_log`（`target_type='workflow'|'workflow_run'`）。
- **真实调用**：复用 `agent_catalog_service.resolve_agent_prompt()` + `RunSpec` + `runner.run()`；`meta.auth_scope` 映射为 `deliberation` 或 `execution`；live 必须 `mission_id` + 对应票据。
- **事件流**：SSE `stream`；断线降级轮询 run 状态。
- **兼容**：五步流程通过 `workflow_bridge.py` 映射为通用定义（9 节点 / 10 边），golden 行为等价。

### 9.8 对话、议事与记忆

| 能力 | 实现 | 边界 |
|---|---|---|
| Mission 对话 | `agent/runtime/chat_agent.py` | 默认 `live`；LLM 调用不经 guard 票据；工具调用经 `guard.check_capability`；挂载 `grill_me` / `web_search` / `stock_data`，不挂发布工具 |
| grill-me 技能 | `agent/tools/grill_me.py` + `agent/skills/` | 先产出状态包，再拼进 prompt；不额外开一条出域路径 |
| 动态议事 | `agent/runtime/deliberation.py` | 逐角色真实调用；`deliberation` + `llm` 双 scope；票据一次性、有 TTL |
| 全局记忆 | `memory_service` + `memory_recall` | 存 `audit_log`；版本递增；按相关性与字符预算召回；失败不影响主链路 |
| 对话记录 | `chat_repo` | 用户消息与图片只落审计；图片不送模型 |

### 9.9 工具与技能

| 工具 | 用途 | 当前接线 |
|---|---|---|
| `web_search_tool` | Tavily 联网搜索 | Mission 对话的 function calling 工具；经能力闸门 |
| `stock_data_tool` | 行情数据 | Mission 对话 / 选股场景；经能力闸门 |
| `wechat_publisher` | 公众号发布 | **B10 未接线**；Gate 2 前不得真实发布 |
| `grill_me` | 结构化追问 | Mission 对话使用 |
| `tool_registry` | 工具注册与描述 | 统一注册入口 |

### 9.10 RAG 与实验面

- `backend/rag/`（`rag_service.py` / `vector_store.py`）与 `app_rag.py`（Streamlit）属于 agentic-rag 实验控制台，依赖 `[rag]` 组。
- 生产 API 不依赖 RAG 组；`[v2]` 部署不 import `langchain_*` / `praisonaiagents`，避免启动失败。
- `eval/` 提供 runner / judge / mock_agent / cases，用于离线评测，不进入线上请求链路。

---

## 10. 治理、安全与合规

### 10.1 三道闸门

| 闸门 | 位置 | 规则 |
|---|---|---|
| Gate 1 | 计划确认 | 计划未确认不派发 |
| Gate 2 | 外部副作用 | 未授权不推进 external 任务；`gateManual` 可要求人工审批 |
| Gate 3 | 交付验收 | 未验收议题不关闭 |

### 10.2 副作用与授权矩阵

| Scope | 动作 | 控制 |
|---|---|---|
| `llm` | 外部 LLM 推理 | 总闸 + token + 票据 + 显式 scope；默认 dry_run |
| `deliberation` | 议事真实调用 | 一次性票据 + TTL 600s + `llm` 双 scope |
| `execution` | 执行真实调用 | 一次性票据 + TTL 3600s + `llm` 双 scope |
| `publish` | 对外发布 | 必须 Gate 2；B10 未接线 |
| `notify` | 邮件 / IM / Webhook | 必须 Gate 2；B10 未接线 |
| `write_db` | 内部写入 | 不进 Gate 2，但必须审计 |

### 10.3 红线

1. 禁用 `v-html`；用户可控文本全部模板转义。
2. 前端零外链资源；不加载 CDN 字体 / 图标 / 脚本。
3. 前端不存密钥、token、用户身份信息；密钥不落 SQLite、不进审计与日志。
4. `gate_done=false` 时，external 任务不得置为 `done`，日志 / 徽章 / 产出物不得出现完成表述（FR-13 / BR-13）。
5. 禁止绕过 Gate 1/2/3；禁止把模拟执行包装成「已真实发布」。
6. `audit_log` append-only：只 INSERT，不 UPDATE / DELETE。
7. 外部调用失败 / 超时结果一律不采信；按三级处置并保留审计。

---

## 11. 配置、运行与部署

### 11.1 配置入口

`backend/settings/__init__.py` 是配置唯一读取入口；`.env` 锚定 `backend/.env`，部署环境读进程环境变量。

| 变量 | 默认 | 说明 |
|---|---|---|
| `MISSION_DB_PATH` | `backend/mission.db` | SQLite 路径；相对路径按 `backend/` 解析 |
| `CORS_ORIGINS` | `localhost:5173,localhost:4173` | 显式来源，禁止 `*` |
| `LOG_LEVEL` | `INFO` | 日志级别 |
| `AGENT_LIVE_ENABLED` | `false` | 真实出域总闸 |
| `AGENT_RUN_TOKEN` | 空 | live 必填；启动期 fail-fast |
| `AGENT_LLM_BACKEND` | `praison` | `praison` / `langchain` |
| `AGENT_LLM_TIMEOUT` | `600` | 单次调用超时（秒） |
| `AGENT_LLM_MAX_RETRIES` | `2` | 重试次数 |
| `CHAT_*` / `PRAISON_*` / `EMBEDDING_*` | 空 | 模型、密钥、base_url |
| `HYDE_ENABLED` / `RERANK_MODEL` / `CANDIDATE_K` | `true` / BGE reranker / 20 | RAG 检索增强 |

### 11.2 本地开发

```bash
# 后端
cd backend
python -m pip install -e '.[v2]'
alembic upgrade head
python db/seed.py          # 幂等 seed（事实基线）
python app/main.py         # http://localhost:8000

# 前端
cd frontend
npm install
npm run dev                # http://localhost:5173，/api 反代 8000
```

### 11.3 生产形态

- 前端 `npm run build` 产出 `frontend/dist`，由静态服务器托管；`base` 构建期固定为 `/`，禁止运行时 `window.location` 硬跳。
- 后端 `uvicorn app.main:app`；Nginx / 网关把 `/api` 反代到后端，保留 `/api` 前缀。
- 反向代理需配置 history fallback；CORS 来源改为生产域名。
- 仓库内未提交容器编排 / IaC 文件；部署通过环境变量注入配置（含 CloudBase Run 场景）。

### 11.4 运维脚本

| 脚本 | 用途 |
|---|---|
| `scripts/backup_mission_db.py` | SQLite 备份 |
| `scripts/restore_drill.py` | 恢复演练 |
| `scripts/smoke_b12.py` | B12 冒烟检查 |
| `runtime_ops` API | outbox 查看 / 取消 / drain、artifact、metrics |

---

## 12. 测试与验证

### 12.1 后端

| 范围 | 代表用例 |
|---|---|
| 议题与计划 | `test_new_mission_baseline`、`test_plan_confirm`、`test_plan_generate`、`test_fixtures_seed_contract`、`test_seed_facts` |
| 执行与闸门 | `test_advance_contract`、`test_advance_observability`、`test_b08_b09_behavior`、`test_execution_real`、`test_gates_pending` |
| Agent / 治理 | `test_b10_agent_runner`、`test_guard_execution`、`test_key_ledger`、`test_d4_dynamic_deliberation`、`test_flow_scopes` |
| 五步编排 | `test_mission_flow`、`test_flow_spec`、`test_flow_spec_execution`、`test_flow_step5_equivalence`、`test_praisonai_mission_contract` |
| 工作流 | `test_workflow` |
| 对话 / 记忆 / 交付 | `test_chat_api`、`test_agent_catalog`、`test_memory_and_artifacts`、`test_memory_recall`、`test_progress_report`、`test_delivery` |
| 数据与运维 | `test_schema_metadata`、`test_audit_append_only`、`test_backup_script`、`test_restore_drill`、`test_runtime_ops` |
| 工具与角色 | `test_roles`、`test_grill_me_tool`、`test_stock_data_tool`、`test_web_search_tool`、`test_topic_templates` |

### 12.2 前端

15 个 Vitest spec：`engine`、`store`、`repository`、`components`、`chat`、`deliberation`、`flowArtifact`、`localFlowResult`、`missionHistory`、`progressDigest`、`budgetGuard`、`topicTemplates`、`domain-helpers`、`fixtures`、`config`。

### 12.3 验证命令

```bash
cd backend && pytest
cd frontend && npm run test && npm run build && node scripts/check-tokens.mjs
cd backend && alembic check
```

### 12.4 判据要点

- 五步 golden 行为零回归；工作流通用引擎迁移不得改变对外 API 契约。
- `gate_done=false` 路径：external 任务不得 `done`，日志不得含「发布完成」。
- `audit_log` append-only：无 UPDATE / DELETE 路径。
- Schema 零漂移：`alembic check` 通过。
- 构建产物：零 CDN 引用、无 `v-html`、无集合外 hex。

---

## 13. ADR 与决策记录索引

> v2.0 不重编号既有 ADR；外部 ADR 以源文件名为准。

| 来源 | 决策 | 状态 |
|---|---|---|
| ADR-001 | v1 选档 2 多文件模块化 | **被 v2.0 档 4 取代** |
| ADR-002 | Element Plus 按需引入，图标用内联 SVG | 仍有效 |
| ADR-003 | v1 不引入 vue-router | 仍有效（v2 仍用 `topView`） |
| ADR-004 | 状态与引擎分离；runner 只管定时 | 仍有效 |
| ADR-005 | 单一 `useMissionStore` | 仍有效 |
| ADR-006 | v1 不接真实后端 | **被 ADR-012 取代** |
| ADR-007 | v1 不持久化 | **部分取代**：服务端 SQLite 持久化；前端仍不写状态快照 |
| ADR-008 | 不引入 ECharts / 图表库 | 仍有效；工作流画布自研 |
| ADR-009 | SCSS Token 单一来源，四份职责 | 仍有效 |
| ADR-010 | Vitest 覆盖领域层，组件冒烟 | 仍有效，范围已扩展 |
| ADR-011 | 禁用 `v-html` | 仍有效 |
| ADR-012（原 v0.8 第 17 节） | v2 采用 FastAPI + SQLite + SQLAlchemy async + aiosqlite + Alembic | **现行** |
| `ADR-workflow-orchestration.md` | 通用工作流 DAG：自研画布、零新表、SSE | implemented 2026-11-25 |
| `design-main-agent-chat-orchestration.md` | Mission 对话驱动全流程；chat 独立 live 路径 | implemented 2026-11-21 |
| `signoff-b10-sideeffects-adr.md` | 四类真实副作用、授权不连带、作废 / 重跑 | signed |
| `signoff-b10-landing-adr.md` | B10 放行、鉴权三项、总闸 | signed 2026-11-15 |
| `signoff-d4-dynamic-deliberation-adr.md` | 动态议事接入真实 Agent | signed |
| `signoff-d4-execution-adr.md` | 执行接入真实 Agent | signed |
| `signoff-f09-privacy-adr.md` | 隐私与内容合规框架 | signed |

---

## 14. 已知架构债与风险

| # | 风险 / 债 | 影响 | 处理 |
|---|---|---|---|
| 1 | Mission 对话的 LLM 调用默认 `live` 且不经过 `guard` 票据 / 总闸；工具调用仅经 `check_capability` | 出域控制弱于 Agent 运行链路；联网搜索可在无 `approval_ref` 下发生 | 依赖 API 暴露面、`AGENT_RUN_TOKEN`、反向代理与网络读总闸；后续如需统一治理，应补 ADR |
| 2 | SQLite 单进程 + WAL | 不支持多实例并发写 / 水平扩展 | 明确定为本阶段非目标；扩展前先迁移数据库 |
| 3 | 工作流 / 记忆 / outbox / 交付物均以 `audit_log` 最新行投影 | 无独立表约束与索引，数据量增长后查询变慢 | 当前规模可接受；超阈值再评估建表（需单独 ADR） |
| 4 | 无用户体系，`actor_ref` 为匿名标识 | 不能做细粒度权限与多租户 | 当前以服务端签发 + token + 网关控制；产品化前另开 ADR |
| 5 | 实验面与生产面共存（`agent_factory` / `praisonai_*` / `app_rag.py`） | 误 import 可能产生未授权副作用或启动失败 | 生产链路禁止 import；`[v2]` 不安装 `[rag]` 依赖 |
| 6 | 前端无 router | 不支持深链接 / 多标签页独立状态 | 刷新由服务端复原；如需要再引入 router（需 ADR） |
| 7 | 依赖分组安装 | 默认 `pip install .` 无依赖，易误判环境损坏 | README / 本文明确 `.[v2]` / `.[rag]` 选组 |
| 8 | 仓库内无部署编排文件 | 环境一致性依赖人工配置 | 生产部署前补 IaC / 启动脚本 |
| 9 | v1 文档行号引用漂移 | 旧文档中的 `arch.md:NNN` 可能失效 | 以章节标题 / 条款 ID 为准；v2.0 已在头部提示 |

---

## 15. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-28 | **v2.0** | **按当前代码结构性重写**：档位重评为档 4；新增后端 API / 服务 / 数据访问 / 数据模型 / Agent 运行时 / 治理与安全 / 配置与部署 / 测试矩阵；前端章节更新为 30 个 `.vue`、`topView` 导航、HTTP 默认适配器、刷新复原；ADR 索引纳入 workflow / chat / B10 / D4 / F09 记录；新增已知架构债。v0.1–v0.9 变更摘要保留在上表 |
| 2026-11-12 | v0.9 | 立项授权升版：登记 v2 原生 fetch 豁免、精确版本、鉴权口径；v1 契约不变 |
| 2026-11-11 | v0.8 | 新增 ADR-012：v2 后端技术架构 FastAPI + SQLite + SQLAlchemy async + aiosqlite + Alembic |
| 2026-11-10 | v0.7 | 按第六轮评审收口：Token 机检 / 附录 B / 测试文件映射 / 路径基准 |
| 2026-11-09 | v0.6 | 补 `tests/` 三个用例、Token 文档自检、四份 SCSS 口径 |
| 2026-11-09 | v0.5 | 评审依据改为不写死编号；补 V8 事实快照比对；容器说明修正 |
| 2026-11-09 | v0.4 | 组件编号口径修正；V8 专项；Token 机检四条断言 |
| 2026-11-09 | v0.3 | 目录树 C/L 编号、SCSS 职责、effects 字段名、日志层专项断言 |
| 2026-11-09 | v0.2 | 14 步时序、gateDone 拦截、effects 契约、Repository 归一化 |
| 2026-11-08 | v0.1 | 首版：档 2、技术栈锁定自 uni-stockweb、11 条 ADR、10 条架构债对照 |

---

## 附录 A · 关键文件索引

| 主题 | 文件 |
|---|---|
| 应用装配 | [backend/app/main.py](../backend/app/main.py) |
| 配置唯一入口 | [backend/settings/__init__.py](../backend/settings/__init__.py) |
| ORM Base / 会话 | [backend/models/__init__.py](../backend/models/__init__.py) |
| Agent 运行器 | [backend/agent/runtime/runner.py](../backend/agent/runtime/runner.py) |
| 授权闸门 | [backend/agent/runtime/guard.py](../backend/agent/runtime/guard.py) |
| 五步编排 | [backend/agent/runtime/mission_flow.py](../backend/agent/runtime/mission_flow.py) |
| 通用工作流 | [backend/agent/runtime/workflow_engine.py](../backend/agent/runtime/workflow_engine.py) |
| LLM 出域 | [backend/agent/llm/service.py](../backend/agent/llm/service.py) |
| 前端状态入口 | [frontend/src/stores/mission.js](../frontend/src/stores/mission.js) |
| 前端 HTTP 适配 | [frontend/src/services/repository.js](../frontend/src/services/repository.js) |
| 依赖事实源 | [backend/pyproject.toml](../backend/pyproject.toml) · [frontend/package.json](../frontend/package.json) |
