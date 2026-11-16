# Mission Control Web · 架构方案（arch.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD `arch-A` 位置），字段结构按架构约束基线组织 |
| 条款标记 | `【基线】` = 可复用为组织级架构宪法；`【实例】` = 本需求专属 |
| 版本 / 状态 | v0.1 · 待 Joe 审核（含 3 项待确认决策 D1–D3） |
| 复杂度档位 | **档 2 · 多文件模块化架构**（规范第 3.1 节四档：单 html / 多文件模块化 / 游戏引擎 / 云原生全栈） |
| 技术栈锁定来源 | `uni-stockweb`（`/Users/joe/Documents/HBuilderProjects/uni-stockweb`，2026-11-08 架构分析） |
| 上游输入 | `prd.md`（事实基线 / FR / BR / NFR）、`design.md`（Token / 五态 / 红线）、`mission-control.html`（原型实现） |
| Who decides | Joe（D1–D3、技术栈是否允许调整） |
| Who designs | UI Designer |
| Who builds | 前端 / 逻辑 / 测试 Subagent（CODE 阶段分工） |
| Who owns | Joe |

> 复用方式：剥离 `【实例】` 条款后，第 2 / 3 / 4 / 7 / 12 节可升级为公司级 `arch-v1.md` 基线。档位一经选定不得在 CODE 阶段隐式升级为档 4。

---

## 1. 档位选择

| 档 | 适用 | 本项目判定 |
|---|---|---|
| 1 单 .html | Demo / 最简需求 | ❌ 原型已是档 1，迁移目的就是脱离它 |
| **2 多文件模块化** | **中小项目** | ✅ 单页、无后端、5 阶段状态机、13 个组件、3 个领域模块，规模与复杂度匹配 |
| 3 游戏引擎 | 交互密集型 | ❌ 无逐帧渲染、无画布 |
| 4 云原生全栈 | 复杂企业级 | ❌ v1 不接后端、不持久化、不多租户（prd.md Out of Scope 1–5） |

若 D1（接真实 Agent 后端）或 D3（多议题归档）获批，需**显式重评档位**并另开 ADR，不得顺手加服务层把档 2 撑成档 4。

---

## 2. 技术栈锁定 `【实例】`

| 层 | 选型 | 版本（对齐 uni-stockweb） | 锁定理由 |
|---|---|---|---|
| 构建 | Vite | `^5.3.1` | 与参照工程一致，`@` alias、SCSS `additionalData` 注入 token |
| 框架 | Vue 3 `<script setup>` | `^3.4.21` | Composition API + `defineOptions` 命名（原型已有同名概念） |
| 状态 | Pinia | `^2.1.7` | 原型单一 `S` 对象 → 单一 store + 纯函数引擎 |
| UI | **Element Plus**（Vue 3 版本；用户口中的「elementUI」在此锁定为 Element Plus，不是 Vue 2 的 Element UI） | `^2.7.5` | 表单、弹层、按钮、消息；`--el-*` 映射到自有 token（design.md 2.4） |
| 按需引入 | `unplugin-vue-components` + `unplugin-auto-import` | `^0.27.2` / `^0.17.6` | 避免全量包 |
| 样式 | Sass + CSS 自定义属性 | `sass ^1.77.6` | token 双轨收敛为单一来源 |
| 图标 | **原型内联 SVG `<symbol>`（5 个）** | 无依赖 | 不引入 `@element-plus/icons-vue`，避免全量图标注册 |
| 时间 | 原生 `Date` 封装（原型为 `clock` 分钟计数） | — | v1 不需要 dayjs |
| 网络 | **v1 不引入 axios** | — | 无后端请求；D1 通过后再按 uni-stockweb 模式加 |
| 路由 | **v1 不引入 vue-router** | — | 五阶段是同页状态切换，见 ADR-003 |
| 图表 | **不引入 ECharts** | — | 进度条用 CSS，见 ADR-008 |
| 测试 | Vitest（新增 devDep） | `^1.6.x` | 纯函数状态机单测，见第 13 节 |
| 质量 | ESLint + `eslint-plugin-vue` + **可用的 `.eslintrc.cjs`** | `^8.57.0` / `^9.26.0` | uni-stockweb 有 lint 脚本却无配置，本项目必须让脚本真能跑 |

`【基线】` 依赖只允许「按需引入 + 单一注册路径」；不得同时存在全量注册与按需解析器（uni-stockweb 的 1026KB element-plus chunk 即此坑）。

---

## 3. 目录结构 `【实例】`

```
mission-control-web/
├── docs/
│   ├── prd.md                      需求实例
│   ├── design.md                   设计约束与页面规格
│   ├── arch.md                     本文件
│   └── A-PLAN.md                   （步骤四产出，本轮不生成）
├── index.html
├── package.json
├── vite.config.js
├── .eslintrc.cjs
├── .gitignore
└── src/
    ├── main.js                     createApp + Pinia（不注册全量 ElementPlus）
    ├── App.vue                     TopBar / StageRail / ModeBar / Main / GateModal / ToastHost
    ├── domain/                     纯 JS，无 Vue 依赖，可独立单测
    │   ├── registry.js             ROLES / AGENTS / TYPES / LEVELS / STAGES / STANCE 常量 + 校验
    │   ├── fixtures.js             prd.md 第 2 节真实数据（TOPIC / DISCUSSION / CONSENSUS / PLAN_SEED / EXEC_STEPS）
    │   ├── state.js                createInitialState() / clonePlan() / 状态校验
    │   ├── engine.js               nextAction(state) / applyAction(state, action) / 闸门与依赖校验（纯函数）
    │   └── format.js               esc / stamp / percent / labelOf
    ├── stores/
    │   └── mission.js              唯一响应式容器：state + getters + dispatch(action, payload)
    ├── services/
    │   ├── runner.js               自动引擎调度器：只管 setTimeout / clearTimeout / autoDelay
    │   └── repository.js           Repository 契约 + LocalFixtureAdapter（v1）
    ├── components/
    │   ├── layout/                 TopBar.vue / StageRail.vue / ModeBar.vue / FleetPanel.vue / EventStream.vue
    │   ├── common/                 AppButton.vue / StatusBadge.vue / ProgressBar.vue / Tag.vue /
    │   │                           GateModal.vue / ToastHost.vue / SvgSymbols.vue
    │   ├── plan/                   PlanRow.vue
    │   ├── exec/                   TaskRow.vue / OrchestratorHeader.vue
    │   └── stages/                 Stage01Intake.vue / Stage02Deliberation.vue / Stage03Plan.vue /
    │                               Stage04Execution.vue / Stage05Delivery.vue
    ├── composables/
    │   └── useAutoRunner.js       组件侧接入 runner 的生命周期封装（onUnmounted 清理）
    └── styles/
        ├── tokens.scss             :root CSS vars + SCSS 变量（design.md 第 2 节）
        ├── global.scss             reset / 工具类 / 响应式 / reduced-motion
        └── element-overrides.scss  --el-* → 自有 token 映射
```

`【基线】` `domain/` 不得 import Vue / Pinia / 组件；`components/` 不得 import `services/runner.js`；`services/` 不得反向 import 组件。依赖方向单向：`components → stores → domain`，`services → stores → domain`。

---

## 4. 分层架构

```mermaid
flowchart TB
  subgraph VIEW["视图层 · components/"]
    A["App.vue / layout / stages / common"]
  end
  subgraph STATE["状态层 · stores/mission.js"]
    B["state + getters + dispatch()"]
  end
  subgraph DOMAIN["领域层 · domain/（纯函数）"]
    C["registry / fixtures / state / engine / format"]
  end
  subgraph SVC["服务层 · services/"]
    D["runner.js 调度器"]
    E["repository.js 数据源契约"]
  end
  A -->|"用户动作 data-act → dispatch"| B
  A -->|"自动开关 / 一键运行"| D
  D -->|"定时驱动 dispatch"| B
  B -->|"applyAction / nextAction"| C
  E -->|"初始 fixture"| C
  C -.->|"新状态"| B
  B -.->|"响应式渲染"| A
```

**单一动作入口**：用户点击（`data-act`）与自动引擎都调用 `store.dispatch(action, payload)`（prd.md BR-09）。`engine.applyAction` 是纯函数，返回「状态变更 + 日志条目 + 是否开弹层」的描述，`store.dispatch` 负责落地到响应式 state 并触发 `runner` 的调度决策。**任何组件不得直接写 state**。

---

## 5. 状态模型 `【实例】`

### 5.1 `useMissionStore`

| 分组 | 字段 | 初值 |
|---|---|---|
| 议题 | `topic / budget / deadline / forbid` | prd.md 2.1 真实值 |
| 角色 | `roles` | `['pm','eng','review','legal']` |
| 计划 | `plan` | `clonePlan()` 复制 `PLAN_SEED`（含 `on:true`）；`seq:0` |
| 运行时 | `tasks` | `{}`，`execStep:0` |
| 闸门 | `gateOpen / gateDone / gateManual / verified` | `false / false / false / false` |
| 运行模式 | `auto / autoRunning / autoPausedByGate / autoSteps` | `false / false / false / 0` |
| 导航 | `stage / maxStage / clock` | `1 / 1 / 542`（09:02） |
| 日志 | `log` | `[{tm:'09:02',kind:'info',tx:'议题已创建，等待召集专家'}]` |

**getters**（对应原型同名函数）：`activePlan()`、`taskOf(id)`、`doneCount()`、`allSettled()`、`overallPct()`、`autoTotal()` = `3 + EXEC_STEPS.length + 3 = 14`、`fleetStats()`。

**actions**：只暴露一个 `dispatch(action, payload)`，内部按 `engine.applyAction` 结果更新。动作枚举见 design.md 第 5 节（名称与原型 `data-act` 完全一致）。

**持久化**：v1 不持久化（prd.md D2 默认）。`reset()` 保留 `auto` 与 `gateManual`（FR-11）。**禁止 token/状态双写**（uni-stockweb 教训，见第 14 节）。

### 5.2 三台状态机

| 状态机 | 状态 | 迁移规则 |
|---|---|---|
| StageFSM | `1..5` | `unlock(n)` 同时推进 `maxStage`；`goto(n)` 仅允许 `n ≤ maxStage`；`verified` 后禁止推进类动作 |
| TaskFSM | `queued / assigned / running / review / blocked / done / escalated` | `done`/`escalated` 为终态之一；`escalated` 拒绝后续自动推进；`blocked` 可经重试/改派/转人工处置 |
| RunFSM | `idle / running / paused-at-gate / finished` | 由 `autoRunning` + `autoPausedByGate` + `verified` 组合推导；所有停机路径必须 `clearTimeout` |

### 5.3 自动引擎（可测性红线）

```mermaid
sequenceDiagram
  participant U as 用户点击
  participant S as store.dispatch
  participant E as engine.applyAction（纯函数）
  participant R as runner（调度器）
  U->>S: auto-run
  S->>E: applyAction(state, 'auto-run')
  E-->>S: state / logs / openGate
  S->>R: 若需续跑 → scheduleAuto()
  R->>S: setTimeout(autoDelay) 后 dispatch(nextAction(state))
  S->>E: applyAction(state, next)
  E-->>S: 新状态
  Note over R: gateManual 且 gateOpen 时暂停，不排下一次
```

- `nextAction(state)` 完全照搬原型 `autoNextAction()` 分支，产出 14 步序列：`start, compile, confirm, advance×8, approve, to-deliver, verify`。
- `autoDelay()`：`prefers-reduced-motion` → 120ms，否则 620ms；只影响节奏，不影响状态。
- `runner` 只持有 `_timer` 句柄；`toggleAuto / reset / reject / Escape / onUnmounted` 五条路径全部清理（FR-10、BR-10）。
- **测试可离线直接驱动 `engine.nextAction` 序列**，不需要真实定时器（原型 91 项冒烟验证过的设计，保留）。

---

## 6. 公共模块规范 `【基线】`

| 模块 | 职责 | 禁止 |
|---|---|---|
| `registry.js` | 所有枚举 ID、能力注册表映射、校验函数 `isValidRole / agentForType / levelLabel` | 不得含展示文案以外的业务判断 |
| `fixtures.js` | prd.md 第 2 节事实基线，逐字保留 | 不得在组件里复制同一份常量 |
| `state.js` | 初始状态工厂 + 深拷贝（`deps` 数组必须 slice） | 不得直接改 `PLAN_SEED` |
| `engine.js` | 状态迁移纯函数、闸门与依赖校验、日志生成 | 不得 import Vue / 不得调用 `setTimeout` / 不得弹 toast |
| `format.js` | `esc()`（HTML 转义）、`stamp()`、`percent()`、状态中文标签 | 不得拼接 HTML 字符串回视图（改由 Vue 模板渲染） |
| `repository.js` | `getInitialMission() / getExecSteps()` 契约 | 不得绕过契约直连网络 |
| `runner.js` | 定时器调度 | 不得承载业务判断 |

`【基线】` 原型用字符串拼 HTML + `esc()` 防注入；迁移后由 Vue 模板自动转义，**`v-html` 在本项目禁用**（红线，见第 14 节安全项）。

---

## 7. 接口契约 `【基线】`

### 7.1 Repository（唯一数据边界）

```js
// services/repository.js —— v1 只实现 LocalFixtureAdapter
export const MissionRepository = {
  async getInitialMission() { /* → { topic, budget, deadline, forbid, roles, plan, discussion, consensus } */ },
  async getExecSteps()      { /* → EXEC_STEPS[8] */ },
  async recordEvent(entry)  { /* v1: no-op，仅在内存 log 中追加 */ }
}
```

| 规则 | 内容 |
|---|---|
| 响应归一化 | 所有 adapter 返回统一形状 `{ code: 0, data, message }`；页面只消费 `data`（uni-stockweb 19 处兼容分支的反面） |
| 错误模型 | `{ code, message, retryable }`；`retryable` 决定是否走失败策略 |
| HTTP adapter | D1 通过后新增，`baseURL = import.meta.env.VITE_API_BASE`；请求/响应拦截只在这一层 |
| 副作用 | v1 `recordEvent` 不产生网络请求；`external` 动作只在授权后被模拟回写 |

### 7.2 组件契约（props / emits）

| 组件 | props | emits |
|---|---|---|
| `Stage01Intake.vue` | `topic, budget, deadline, forbid, roles, canStart` | `field-change`, `toggle-role`, `start`, `toggle-auto` |
| `Stage02Deliberation.vue` | `discussion, consensus, roleCount` | `compile` |
| `Stage03Plan.vue` | `plan, stats` | `toggle-plan`, `cycle-agent`, `remove-plan`, `add-plan`, `confirm` |
| `Stage04Execution.vue` | `tasks, activePlan, execStep, gateOpen` | `advance`, `to-deliver`, `retry`, `reassign`, `escalate` |
| `Stage05Delivery.vue` | `activePlan, consensus, forbid, budget, deadline, verified` | `verify`, `back-exec` |
| `GateModal.vue` | `open, impact, task` | `approve`, `reject`, `cancel(Escape)` |
| `ModeBar.vue` | `auto, gateManual, autoRunning, autoSteps, autoTotal, verified` | `toggle-auto`, `toggle-gate-manual`, `auto-run` |

`【基线】` 组件不得自行读取 fixtures；所有数据由父级通过 props 传入或从 store getter 取得。`emits` 名称与 `data-act` 一致。

---

## 8. 构建与环境 `【实例】`

| 项 | 配置 |
|---|---|
| `vite.config.js` | `resolve.alias '@' → ./src`；`css.preprocessorOptions.scss.additionalData: @use "@/styles/tokens.scss" as *;`；`plugins: [vue(), AutoImport({imports:['vue','pinia']}), Components({resolvers:[ElementPlusResolver()]})]` |
| Element 基础样式 | 按需解析器自动引入 `base.css`；若 `--el-*` 变量缺失，回退显式 `import 'element-plus/theme-chalk/base.css'`（不引入全量 `dist/index.css`） |
| `main.js` | `createApp(App).use(createPinia())` + 三个样式文件；**不** `app.use(ElementPlus)`、**不**循环注册图标 |
| `base` | 默认 `'/'`；若部署到子路径，用 `import.meta.env.BASE_URL` 统一拼接，**禁止任何 `window.location.href='/<path>'` 硬跳** |
| dev proxy | v1 不配（无后端）；D1 通过后照 uni-stockweb 增加 `/api` proxy + 生产 Nginx 反代与 history fallback 配置入库 |
| `.env` | v1 仅 `VITE_APP_TITLE=圆桌 · 执行中枢`；不得把任何密钥写入前端 |

**环境约束（来自既往踩坑）**：内嵌 shell 的 npm 依赖树安装因 Node shim / 本地代理污染会失败（`Invalid Version` / 空壳包）。`npm install` 由 Joe 在原生 Terminal.app 执行；本轮不安装依赖、不启动任何常驻进程、不跑 dev server。

---

## 9. ADR 声明 `【实例】`

| ID | 决策 | 上下文 | 备选与否决理由 | 后果 |
|---|---|---|---|---|
| ADR-001 | 选档 2 多文件模块化 | 原型是档 1 单文件，976 行全量重绘 | 档 1 无法扩展；档 4 无后端需求 | 组件/领域/服务分层，构建仍单页 |
| ADR-002 | Element Plus **按需引入**，不重复全量注册；图标用内联 SVG | uni-stockweb 全量注册 + 按需解析器并存，产出 1026KB chunk | 全量注册更简单但体积翻倍 | `--el-*` 覆盖层需显式验证；图标零依赖 |
| ADR-003 | v1 不引入 vue-router | 五阶段是 `S.stage` 状态切换，非页面导航；引入路由会改变 URL/刷新行为，破坏 1:1 迁移 | 5 条子路由便于分享，但会新增刷新恢复语义 | D3 通过时按 uni-stockweb `createWebHistory` + 懒加载模式引入 |
| ADR-004 | 状态与引擎分离：`engine.js` 纯函数 + `runner.js` 只管定时 | 原型 `autoTick` 可离线回归，91 项冒烟覆盖 | 把定时器写进 store 会导致测试不可控 | 单测可覆盖 14 步链路，无需假时钟 |
| ADR-005 | 单一 `useMissionStore`，不拆多 store | reset 要保留 auto/gateManual、autoTick 要调全部 action，拆 store 会引入跨 store 写 | 按领域拆 3 个 store 更「干净」但耦合更重 | store 文件较大，但只有一处真相源 |
| ADR-006 | v1 不接真实 Agent 后端；`external` 动作只模拟并强制 Gate 2 | prd.md Out of Scope 1/2 与合规红线 BR-04 | 接 LLM/Agent 服务会让档位隐式升到 4，且产生真实副作用 | Repository 预留 adapter，D1 通过才升级 |
| ADR-007 | v1 不持久化；`reset` 只保留运行模式 | 原型刷新回初始态，等价迁移 | localStorage / persistedstate 会引入双写与状态残留 | 刷新即重放；D2 通过再引入单一存储源 |
| ADR-008 | 不引入 ECharts / 图表库 | 全部进度是 0–100% 的条与百分比数字 | 引图表库增加 533KB 且无收益 | CSS 进度条，零外链 |
| ADR-009 | SCSS token 单一来源，样式文件三份固定 | uni-stockweb 69 处硬编码色架空了 token | 组件内就地写色更快但违反 design.md R2 | 红线检查纳入验收 V2/V7 |
| ADR-010 | Vitest 覆盖领域层，组件层只做冒烟 | 状态机是风险最高处，视图是纯渲染 | 全量 E2E 需要常驻浏览器进程，与环境约束冲突 | 构建验证 + 纯函数单测为主 |
| ADR-011 | 禁用 `v-html`，全部走 Vue 模板转义 | 原型字符串拼 HTML + `esc()`，迁移后无需再手工转义 | 保留 `esc()` 拼串会重演注入面 | `format.js` 只留纯文本格式化 |

---

## 10. 避开参照工程的已识别架构债 `【实例】`

2026-11-08 对 `uni-stockweb` 的静态分析结论，逐条转成本项目约束：

| uni-stockweb 问题 | 本项目约束 | 落地位置 |
|---|---|---|
| `base=/stockweb/` 但 `window.location.href='/user/login'` → 子路径 404 | 禁止硬跳；URL 统一走 `BASE_URL` | ADR 第 8 节 / `vite.config.js` |
| 后端响应格式不统一，19 处兼容分支散落 8 个页面 | Repository 边界归一化 `{code,data,message}`，页面只消费 `data` | 第 7.1 节 |
| 全量 ElementPlus + 图标 与 unplugin 按需并存（1026KB chunk） | 二选一：按需 | ADR-002 / `main.js` |
| token 在 `utils/auth` 与 Pinia persist 双写 | v1 无 token；D1 通过后单一存储源 | 第 5.1 节 / ADR-007 |
| 组件层三目录 + composables 全空，三个 700–1400 行单体页 | 组件分层目录与 props/emits 契约先行 | 第 3 / 7.2 节 |
| 69 处硬编码 hex 绕过主题 token | token 唯一来源 + 红线 R2 | design.md 第 2 / 8 节 |
| 主色白字 2.21:1、次要文字 2.54:1 未达 AA | 全部文字组合实测 ≥4.5:1 | design.md 第 2.1 节 |
| keep-alive 页面 `onBeforeUnmount` 不触发 + 匿名 resize 监听泄漏 | v1 不用 keep-alive；监听器统一在 `useAutoRunner` 的 `onUnmounted` 清理 | 第 3 节 / 第 5.3 节 |
| 无 Git / ESLint 配置（lint 脚本必失败）/ 无测试 | `.eslintrc.cjs` 与 Vitest 随工程一起交付 | 第 2 / 13 节 |
| 生产 `/api` 反代与 history fallback 无仓库内定义 | v1 无后端不欠债；D1 通过后配置必须入库 | 第 8 节 |

---

## 11. 风险与回退 `【基线】`

| 风险 | 触发 | 回退 |
|---|---|---|
| 按需引入后 `--el-*` 变量缺失、组件样式塌陷 | 首次构建 | 显式 `import 'element-plus/theme-chalk/base.css'`（仍不全量） |
| 自动引擎定时器残留导致重复推进 | 切模式 / 重放 / 拒绝 | 五条清理路径单测覆盖；失败即回退到「分步确认」单模式 |
| 等价迁移走样（视觉/行为偏差） | CODE 阶段 | 以 design.md V1–V8 与 prd.md 第 8 节为判据，逐项打回 |
| 范围蔓延（顺手接后端 / 加页面） | D1–D3 未签字 | 一律按 Out of Scope 拒绝，另开 ADR |
| 内嵌 shell 装依赖失败 | 执行 `npm install` | 交由 Joe 在 Terminal.app 执行；不重试、不换镜像硬撑 |
| 事实基线被「优化」 | 文案/ID 被改写 | prd.md 第 2 节为唯一事实源，红线 R11 |

---

## 12. 测试与验证策略 `【基线】`

| 层 | 内容 | 判据 |
|---|---|---|
| 单元测试 Vitest | `engine.nextAction` 14 步序列；`applyAction` 对 P1–P5 状态回写；闸门授权/拒绝/Escape；reset 保留模式；依赖与 `escalated` 跳过；`autoTotal=14` | 分支覆盖 100%，不依赖真实定时器 |
| 组件冒烟 | 13 个组件的五态渲染、props/emits 触发、键盘 Space/Enter/Escape | 至少覆盖 prd.md 验收组 A–E 的主路径 |
| 构建验证 | `npm run build` | 无报错；产物扫描零 CDN 引用、无 `v-html`、无集合外 hex |
| 人工走查 | 1080 / 900 / 640 三档、对比度、键盘全链路 | design.md V4–V7 |

**验证边界**：本轮只产出文档，未安装依赖、未启动 dev server、未做真机渲染。命令需在 CODE 阶段由 Joe 在原生终端执行：`npm install` → `npm run test` → `npm run build`。不擅自启动常驻进程；若临时起服务验证，测完立即按 PID 清理。

---

## 13. PLAN / CODE 阶段接口（规范第 4 节）

| 阶段 | 读取 | 输出 |
|---|---|---|
| PLAN | `prd.md` 第 4/5/8/10 节（功能点、BR、DoD、字段索引）<br>`design.md` 第 3/4/10 节（组件、布局、校验清单）<br>`arch.md` 第 3/5/7/9 节（模块、状态机、契约、ADR）<br>+ 剥离实例后的两份约束基线 | `A-PLAN.md`：原子任务拆解、并行/串行依赖、DoD、风险回退 |
| CODE | `A-PLAN.md` 单条原子任务 + 相关约束片段 | 源码；**一次只给一个原子任务**，不整包投喂 |
| Subagent 分工 | 前端 Subagent 只读 `design.md` + `design` 约束；逻辑 Subagent 只读 `arch.md` + `prd.md` BR；测试 Subagent 只读 `A-PLAN` 测试任务 | 各管一摊，上下文聚焦 |
| 人审 | 每份实例产出、每个原子任务交付 | Joe 调优 / 审核 / 兜底；通用实践反向升级基线 |

**提交前自查映射**（规范第 8 节）：A 基线层 = 本文 `【基线】` 条款 + 档位；B 实例层 = prd.md GWT + Out of Scope + 真实数据、design.md Token/字阶/五态/红线、本文技术栈/公共模块/接口/ADR；C 执行层 = 待 `A-PLAN.md`；D 组织层 = 三份文档第 9 节 / 第 10 节权责与升级流程。

---

## 14. 安全与合规约束 `【基线】`

1. 禁用 `v-html`；所有用户可控文本经 Vue 模板转义。
2. 零外链资源，不加载 CDN 字体/图标/脚本。
3. 前端不存密钥、token、用户身份信息。
4. `external` 级别动作必须有显式授权记录（事件流 `gate` / `ok` 日志），自动放行亦须留审计日志（BR-04）。
5. 禁止为演示方便绕过 Gate 1/2/3；禁止把模拟执行包装成「已真实发布」。

---

## 15. 待确认决策（需 Joe 签字后才进入 PLAN）

| ID | 决策 | 默认 | 影响 |
|---|---|---|---|
| D1 | v1 是否接只读议题模板接口 | 不接，Repository 预留 | 决定是否引入 axios / dev proxy / 生产反代，可能触发档位重评 |
| D2 | 是否 `localStorage` 持久化 | 不持久化 | 决定是否引入 persistedstate 与刷新恢复语义 |
| D3 | 是否需要多议题归档页 | 不做 | 决定是否引入 vue-router 与路由级状态 |

---

## 16. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-08 | v0.1 | 首版；档 2；技术栈锁定自 uni-stockweb；11 条 ADR；10 条架构债对照；状态待 Joe 审核 |
