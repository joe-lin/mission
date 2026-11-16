# Mission Control Web · 架构方案（arch.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD `arch-A` 位置），字段结构按架构约束基线组织 |
| 条款标记 | `【基线】` = 可复用为组织级架构宪法；`【实例】` = 本需求专属 |
| 版本 / 状态 | v0.9 · 已通过独立评审（`review-v0.9.md`，2026-11-12，附条件）｜ 2026-11-12 立项授权升版：改写 ADR-012「数据表结构未指定」为已指定、登记 ① fetch 豁免 + ② 精确版本 + ③ 鉴权口径；v1 档 2 与范围不变 |
| 复杂度档位 | **档 2 · 多文件模块化架构**（规范第 3.1 节四档：单 html / 多文件模块化 / 游戏引擎 / 云原生全栈） |
| 技术栈锁定来源 | `uni-stockweb`（`/Users/joe/Documents/HBuilderProjects/uni-stockweb`，2026-11-08 架构分析） |
| 评审依据 | **历次独立评审报告链 `review-v0.1.md` … `review-v0.N.md`（N 随每次评审递增）**；关闭状态以**针对当前版本**（与本文 `版本 / 状态` 字段标注的版本同版）的那一份为判定主体，若该轮报告尚未产出则状态保持「待评审」，**不得沿用上一版报告的结论**；本文不自证；v0.8 登记 v2 后端服务技术架构（第 17 节 / ADR-012），不改 v1 契约与第 12 节验证矩阵 |
| 上游输入 | `prd.md` v0.8（事实基线含 2.5 白名单例外 / FR-13 / BR-13 / NFR）、`design.md` v0.8（Token / C01–C15 + L01–L10 / 五态 / 附录 A·A.1·B 及 `BROW` / `EXPECT` / 红线）、**`design-A.html` 由 `../../mission-control.html` 承担**（相对 `docs/`，上溯两级到工作区根；见 design.md 9.1，试点期不复制） |
| Who decides | Joe（**D1–D4 逐项**、技术栈是否允许调整、试点期代签三角色与 5.2 豁免） |
| Who designs | UI Designer |
| Who builds | 前端 Subagent（档 2 中小项目，**单 Agent**、CODE 阶段一次一个原子任务） |
| Who owns | Joe |

> 复用方式：剥离 `【实例】` 条款后，第 2 / 3 / 4 / 7 / 12 节可升级为公司级 `arch-v1.md` 基线。档位一经选定不得在 CODE 阶段隐式升级为档 4。

---

## 1. 档位选择

| 档 | 适用 | 本项目判定 |
|---|---|---|
| 1 单 .html | Demo / 最简需求 | ❌ 原型已是档 1，迁移目的就是脱离它 |
| **2 多文件模块化** | **中小项目** | ✅ 单页、无后端、5 阶段状态机、design.md C01–C15 + L01–L10 共 25 个编号（15 个 C 实体 + 10 个 L 容器）/ 21 个 `.vue` 文件、3 个领域模块，规模与复杂度匹配 |
| 3 游戏引擎 | 交互密集型 | ❌ 无逐帧渲染、无画布 |
| 4 云原生全栈 | 复杂企业级 | ❌ v1 不接后端、不持久化、不多租户（prd.md Out of Scope 1–5） |

若 **D4**（接真实 Agent 执行后端 / LLM 服务）或 D3（多议题归档）获批，需**显式重评档位**并另开 ADR，不得顺手加服务层把档 2 撑成档 4。**D1 只是只读议题模板接口，不触发档位重评**（v0.2 消除定义漂移）。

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
| 图标 | **原型内联 SVG `<symbol>`（6 个：`check / arrow / shield / alert / refresh / plus`，见原型 `:303-308`）** | 无依赖 | 不引入 `@element-plus/icons-vue`，避免全量图标注册 |
| 时间 | 原生 `Date` 封装（原型为 `clock` 分钟计数） | — | v1 不需要 dayjs |
| 网络 | **v1 不引入 axios** | — | 无后端请求；D1 通过后再按 uni-stockweb 模式加；**v2 后端服务架构见第 17 节（ADR-012），v1 不变** |
| 路由 | **v1 不引入 vue-router** | — | 五阶段是同页状态切换，见 ADR-003 |
| 图表 | **不引入 ECharts** | — | 进度条用 CSS，见 ADR-008 |
| 测试 | Vitest（新增 devDep） | `^1.6.x` | 纯函数状态机单测，见第 12 节 |
| 质量 | ESLint + `eslint-plugin-vue` + **可用的 `.eslintrc.cjs`** | `^8.57.0` / `^9.26.0` | uni-stockweb 有 lint 脚本却无配置，本项目必须让脚本真能跑 |
| 测试依赖（v0.2 补） | `@vitest/coverage-v8` + `@vue/test-utils` + `jsdom` | 与 Vitest 同版本系 | 使「分支覆盖 100%」与组件冒烟判据**可执行**（第 12 节）；仅 devDep，不进产物 |

`【基线】` 依赖只允许「按需引入 + 单一注册路径」；不得同时存在全量注册与按需解析器（uni-stockweb 的 1026KB element-plus chunk 即此坑）。

---

## 3. 目录结构 `【实例】`

```
mission-control-web/
├── docs/
│   ├── prd.md                      需求实例
│   ├── design.md                   设计约束与页面规格（含附录 A / A.1 / B 与三组机检正则 + sectionB 界定）
│   ├── arch.md                     本文件
│   ├── review-v0.1.md … review-v0.N.md   独立评审报告链（N 随轮次递增；以针对当前版本的最新一份为判定主体）
│   └── A-PLAN.md                   （步骤四产出，本轮不生成）
├── index.html
├── package.json
├── vite.config.js
├── vitest.config.js                coverage v8 + 100% 阈值（第 12 节）
├── .eslintrc.cjs
├── .env                            VITE_APP_TITLE=执行中枢 · MISSION CONTROL
├── .gitignore
├── scripts/
│   └── check-tokens.mjs            design.md 附录 A / A.1 / B 一次性机检脚本（非常驻进程）；含三组正则文档自检
├── tests/
│   ├── fixtures.spec.js            V8 事实快照比对（prd.md 第 2 节 vs domain/fixtures.js）
│   ├── engine.spec.js              14 步时序 / 三闸门 / 日志层专项 / effects 契约
│   └── components.spec.js          C01–C15 五态 + L01–L10 容器冒烟
└── src/
    ├── main.js                     createApp + Pinia；只 import global.scss + element-overrides.scss
    ├── App.vue                     L01 应用根容器（design.md 3.0.1）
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
    │   ├── layout/                 TopBar.vue(L02) / StageRail.vue(C07) / ModeBar.vue(C02) /
    │   │                           FleetPanel.vue(L03) / EventStream.vue(C15)
    │   ├── common/                 AppButton.vue(C01) / StatusBadge.vue(C11) / ProgressBar.vue(C12) /
    │   │                           Tag.vue(C10) / GateModal.vue(C13) / ToastHost.vue(C14) /
    │   │                           SvgSymbols.vue(L04)
    │   ├── plan/                   PlanRow.vue(C08，内含 C04)
    │   ├── exec/                   TaskRow.vue(C09) / OrchestratorHeader.vue(L05)
    │   └── stages/                 Stage01Intake.vue(L06，内含 C03/C05/C06) /
    │                               Stage02Deliberation.vue(L07) / Stage03Plan.vue(L08) /
    │                               Stage04Execution.vue(L09) / Stage05Delivery.vue(L10)
    ├── composables/
    │   └── useAutoRunner.js       组件侧接入 runner 的生命周期封装（onUnmounted 清理）
    └── styles/
        ├── tokens.scss             只放 :root { --* }（V2 实际值来源；期望值见 design.md 附录 A / A.1 / B）
        ├── tokens-vars.scss        只放 SCSS $* 变量、无 :root 无输出，供 additionalData 注入
        ├── global.scss             @use './tokens.scss' 一次 + reset / 工具类 / 响应式 / reduced-motion
        └── element-overrides.scss  --el-* → 自有 token 映射
```

`【基线】` `domain/` 不得 import Vue / Pinia / 组件；`components/` 不得 import `services/runner.js`；`services/` 不得反向 import 组件。依赖方向单向：`components → stores → domain`，`services → stores → domain`。

**组件编号可追溯（v0.3 建立，v0.4 修正计数）**：目录树 **21 个 `.vue`** = **10 个 L 容器文件 + 11 个 C 宿主 / 独立文件**。括号内 C-ID 表示该文件**承载 / 内嵌的 C 实体编号，不是文件自身的组件编号**：`ModeBar.vue` 承载 C02、`StageRail.vue` 承载 C07、`EventStream.vue` 承载 C15、`ToastHost.vue` 承载 C14，`Stage01Intake.vue` 内嵌 C03 / C05 / C06，`PlanRow.vue` 内嵌 C04。15 个 C 实体中 7 个有同名独立文件、8 个以内嵌 / 异名宿主方式落地，与 `design.md` 3.0 / 3.0.1 逐项对应。L 容器不进 tab 序列、容器自身五态 `N/A + 原因`，承载 / 内嵌的 C 实体仍按 C 编号判（V3 两条独立断言）；新增 `.vue` 须先取得 L 编号或成为已注册 C 实体的宿主。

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

**单一动作入口**：用户点击（`data-act`）与自动引擎都调用 `store.dispatch(action, payload)`（prd.md BR-09）。**`engine.applyAction` 的返回契约（v0.2 固定）**：

```js
{
  state,                       // 新状态（纯数据）
  logs: [{ kind, tx }],        // 事件流条目，由 store 统一 stamp() 后追加
  effects: {
    toast:  string | null,     // 文案；toast 不在 engine 内弹出
    focus:  'gate' | null,     // 焦点移入目标
    modal:  'open' | 'close' | null,
    runner: 'schedule' | 'clear' | null
  }
}
```

`store.dispatch` 负责把 `state` 落地到响应式容器、按 `effects` 执行副作用、并触发 `runner` 的调度决策。**任何组件不得直接写 state、不得自行 `toast()`**（prd.md FR-01/06/07 的提示文案由 `effects.toast` 提供，避免破坏 BR-09 单一动作入口）。

**字段名约定（v0.3，P1 #5）**：`openGate` / `closeGate` 只是业务口语，**不是返回字段**——`openGate ≡ effects.modal='open'`、`closeGate ≡ effects.modal='close'`。第 5.3 节时序图统一写 `state / logs / effects`；CODE 阶段不得产出 `openGate` 字段或另起一套契约名。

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
| 授权状态（v0.2） | `gateDone` | **只写不读的死字段在 v0.2 转正**：`approve` 置 true；`engine.applyAction` 在回写 `level==='external'` 任务前必须校验 `gateDone`，为 false 时跳过该回写并写 warn 日志（prd.md FR-13 / BR-13）；`confirmPlan` 重置为 false |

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
  E-->>S: state / logs / effects
  S->>R: 若需续跑 → scheduleAuto()
  R->>S: setTimeout(autoDelay) 后 dispatch(nextAction(state))
  S->>E: applyAction(state, next)
  E-->>S: state / logs / effects
  Note over R: gateManual 且 gateOpen 时暂停，不排下一次
```

- `nextAction(state)` 完全照搬原型 `autoNextAction()` 分支，产出 14 步**真实时序**（v0.2 修正）：`start → compile → confirm → advance×6 → approve → advance×2 → to-deliver → verify`。第 6 次 `advance` 写入 `EXEC_STEPS[5]` 会置 `gateOpen=true`，此时必须先 `approve` 才能继续第 7、8 次推进；分组计数仍是 `3 + 8 + 3 = 14`。
- `applyAction` 在每条 EXEC_STEP 回写前执行**授权拦截**：任务 `level==='external' && gateDone===false` 时**仅跳过该任务的 `upd` 项**并写 warn 日志，`execStep++` 与其余任务回写照常（`prd.md` FR-13 / design.md 3.3，**禁止实现成整个 `advance` 被阻断**）；Escape 取消审批后 P5 保持 `review 80`，由 `reopen-gate` 重新打开弹层，不产生无出口状态。
- **日志层拦截（v0.3，P0-2）**：`gateDone===false` 或该任务 `escalated` 时，STEP 7 日志不得输出 `'P4 事件字典就绪；P5 发布完成'`，按 `prd.md` 2.5 白名单例外改为 `'P4 事件字典就绪；P5 未获授权，跳过发布'`，级别用 `warn` 而非 `ok`。引擎不得产出任何含「发布完成」的日志组合。
- **审批取消后的恢复语义（v0.3，P1 #12）**：Escape 停机后 `reopen-gate` → `approve` **不恢复** `autoRunning`（`autoSteps` 保持）；runner 不得在 `approve` 分支自行 `scheduleAuto()`，须由用户再点 `auto-run` 从保留步数续跑。
- `autoDelay()`：`prefers-reduced-motion` → 120ms，否则 620ms；只影响节奏，不影响状态。
- `runner` 只持有 `_timer` 句柄；`toggleAuto / reset / reject / Escape / onUnmounted` 五条路径全部清理（FR-10、BR-10）。
- **测试可离线直接驱动 `engine.nextAction` 序列**，不需要真实定时器（原型曾做过一次性运行时冒烟回归，无脚本留痕，不作为事实基线；此设计保留并以 Vitest 断言固化）。

---

## 6. 公共模块规范 `【基线】`

| 模块 | 职责 | 禁止 |
|---|---|---|
| `registry.js` | 所有枚举 ID、能力注册表映射、校验函数 `isValidRole / agentForType / levelLabel` | 不得含展示文案以外的业务判断 |
| `fixtures.js` | prd.md 第 2 节事实基线，逐字保留 | 不得在组件里复制同一份常量 |
| `state.js` | 初始状态工厂 + 深拷贝（`deps` 数组必须 slice） | 不得直接改 `PLAN_SEED` |
| `engine.js` | 状态迁移纯函数、闸门与依赖校验、日志生成、`effects` 描述 | 不得 import Vue / 不得调用 `setTimeout` / 不得弹 toast / **不得把 `gateDone=false` 的 external 任务置为 `done`** / **不得产出该任务的完成表述日志** |
| `format.js` | `esc()`（HTML 转义）、`stamp()`、`percent()`、状态中文标签 | 不得拼接 HTML 字符串回视图（改由 Vue 模板渲染） |
| `repository.js` | `getInitialMission() / getExecSteps()` 契约 | 不得绕过契约直连网络 |
| `runner.js` | 定时器调度 | 不得承载业务判断 |

`【基线】` 原型用字符串拼 HTML + `esc()` 防注入；迁移后由 Vue 模板自动转义，**`v-html` 在本项目禁用**（红线，见第 14 节安全项）。

---

## 7. 接口契约 `【基线】`

### 7.1 Repository（唯一数据边界）

```js
// services/repository.js —— v1 只实现 LocalFixtureAdapter
// 统一包裹：所有 adapter 返回 { code, data, message }；调用方只消费 data
import { TOPIC_DEFAULT, ROLES, PLAN_SEED, DISCUSSION, CONSENSUS, EXEC_STEPS } from '@/domain/fixtures.js'
export const MissionRepository = {
  async getInitialMission() { return { code: 0, message: 'ok',
    data: { topic: TOPIC_DEFAULT, roles: [...ROLES], plan: PLAN_SEED, discussion: DISCUSSION, consensus: CONSENSUS } } },
  async getExecSteps()      { return { code: 0, message: 'ok', data: EXEC_STEPS } },
  async recordEvent(entry)  { return { code: 0, message: 'ok', data: null } }  // v1 no-op
}
```

| 规则 | 内容 |
|---|---|
| 响应归一化 | 所有 adapter 返回统一形状 `{ code: 0, data, message }`；页面只消费 `data`（uni-stockweb 19 处兼容分支的反面） |
| 事实源唯一（v0.2） | `domain/fixtures.js` 是**唯一代码事实源**；`LocalFixtureAdapter` 只 import 并包装，**不得复制常量**，避免 `fixtures.js` / `repository.js` / 组件三处各存一份 |
| 错误模型 | `{ code, message, retryable }`；`retryable` 决定是否走失败策略 |
| HTTP adapter | D1 通过后新增，`baseURL = import.meta.env.VITE_API_BASE`；请求/响应拦截只在这一层；**v2 豁免（9.5 ①）**：v2 后端服务采用原生 `fetch`（不引入 axios），D1 只读模板接口与 B06+ 端点均经此层，v1「不引入 axios」条款不改 |
| 副作用 | v1 `recordEvent` 不产生网络请求；`external` 动作只在授权后被模拟回写 |

### 7.2 组件契约（props / emits）

| 组件 | props | emits |
|---|---|---|
| `Stage01Intake.vue` | `topic, budget, deadline, forbid, roles, canStart` | `field-change`, `toggle-role`, `start` |
| `Stage02Deliberation.vue` | `discussion, consensus, roleCount` | `compile` |
| `Stage03Plan.vue` | `plan, stats` | `toggle-plan`, `cycle-agent`, `remove-plan`, `add-plan`, `confirm` |
| `Stage04Execution.vue` | `tasks, activePlan, execStep, gateOpen, gateDone` | `advance`, `to-deliver`, `retry`, `reassign`, `escalate`, **`reopen-gate`** |
| `Stage05Delivery.vue` | `activePlan, consensus, forbid, budget, deadline, verified` | `verify`, `back-exec` |
| `GateModal.vue` | `open, impact, task` | `approve`, `reject`, `cancel(Escape)` |
| `ModeBar.vue` | `auto, gateManual, autoRunning, autoSteps, autoTotal, verified` | `toggle-auto`, `toggle-gate-manual`, `auto-run` |

**类型约定（v0.2 补）**：props 全部为必填，类型如下——字符串组 `topic/budget/deadline/forbid`；数组组 `roles: RoleId[]`、`plan: PlanItem[]`、`tasks: Record<string, TaskRuntime>`、`discussion: DiscussionItem[]`、`log: LogEntry[]`；布尔组 `canStart/gateOpen/gateDone/auto/gateManual/autoRunning/verified/open`；数值组 `execStep/autoSteps/roleCount`（**`autoTotal: number`，不传函数**）、`stats`/`impact`/`task` 为对象。`emits` 名称与 `data-act` 一一对应，不额外透传 `toggle-auto`（该动作由 `ModeBar.vue` 独占）。

**容器组件（v0.3 补，v0.4 修正口径）**：上表 `:265-269` 列出的 L06–L10 契约均为**父级透传的 props / emits 数据通道**，不是交互状态；容器自身不承载交互状态、不自建交互控件、不新造 `data-act` 动作名，五态按 `design.md` 3.0.1 判 `N/A + 原因`，而其承载 / 内嵌的 C 实体仍按 C 编号判五态（「**文件判 N/A、实体判 C 编号**」）。L09 的 `reopen-gate` 为**已登记动作的透传**（`design.md` 5 节已登记为 FR-13 合规缺陷修复、非视觉改动），非容器新造动作名；L06–L10 其余 emits 同理，均属父级数据通道。

`【基线】` 组件不得自行读取 fixtures；所有数据由父级通过 props 传入或从 store getter 取得。`emits` 名称与 `data-act` 一致。

---

## 8. 构建与环境 `【实例】`

| 项 | 配置 |
|---|---|
| `vite.config.js` | `resolve.alias '@' → ./src`；`plugins: [vue(), AutoImport({imports:['vue','pinia']}), Components({resolvers:[ElementPlusResolver()]})]`；SCSS 注入见下条 |
| SCSS 四份职责（v0.3 锁定三份，现行为四份；本文第 8 节与 design.md 2.1 各自文档侧口径一致） | `src/styles/tokens.scss` **只放 `:root { --* }`**（V2 机检的**实际值**来源；期望值来自 design.md 附录 A / A.1 / B）；`src/styles/tokens-vars.scss` **只放 SCSS `$*` 变量、无 `:root`、无 CSS 输出**，供 `additionalData: '@use "./src/styles/tokens-vars.scss" as *;'` 注入；`src/styles/global.scss` 只 `@use './tokens.scss'` 一次并由 `main.js` import 一次；`src/styles/element-overrides.scss` **只做 `--el-* → 自有 token` 映射、不定义新色值**，由 `main.js` import 一次（与第 12 节、ADR-009 的四份口径一致）。用相对路径而非 `@/`（dart-sass 的 `@use` 不保证解析 Vite alias）；避免 `:root` 被注入每个 SFC 重复输出、产物膨胀。**四处文件名与 design.md 2.1 / V2 完全一致** |
| Element 基础样式 | 按需解析器自动引入 `base.css`；若 `--el-*` 变量缺失，回退显式 `import 'element-plus/theme-chalk/base.css'`（不引入全量 `dist/index.css`） |
| `main.js` | `createApp(App).use(createPinia())` + **两个**样式文件（`global.scss` 含 `tokens.scss` 的 `:root`、`element-overrides.scss`）；`tokens.scss` / `tokens-vars.scss` 均不单独 import；**不** `app.use(ElementPlus)`、**不**循环注册图标 |
| `base` | **构建期**决策：v1 明确部署在域名根，`vite.config.js` 写 `base: '/'`；若将来改子路径，必须改构建配置并重新出包，`import.meta.env.BASE_URL` **只用于运行时 URL 拼接**，不能替代构建期 `base`。**禁止任何 `window.location.href='/<path>'` 硬跳**（uni-stockweb 子路径 404 的根因） |
| dev proxy | v1 不配（无后端）；D1 通过后照 uni-stockweb 增加 `/api` proxy + 生产 Nginx 反代与 history fallback 配置入库 |
| `.env` | v1 仅 `VITE_APP_TITLE=执行中枢 · MISSION CONTROL`（与顶栏一致）；不得把任何密钥写入前端 |

**环境约束（来自既往踩坑）**：内嵌 shell 的 npm 依赖树安装因 Node shim / 本地代理污染会失败（`Invalid Version` / 空壳包）。`npm install` 由 Joe 在原生 Terminal.app 执行；本轮不安装依赖、不启动任何常驻进程、不跑 dev server。

---

## 9. ADR 声明 `【实例】`

| ID | 决策 | 上下文 | 备选与否决理由 | 后果 |
|---|---|---|---|---|
| ADR-001 | 选档 2 多文件模块化 | 原型是档 1 单文件，976 行全量重绘 | 档 1 无法扩展；档 4 无后端需求 | 组件/领域/服务分层，构建仍单页 |
| ADR-002 | Element Plus **按需引入**，不重复全量注册；图标用内联 SVG | uni-stockweb 全量注册 + 按需解析器并存，产出 1026KB chunk | 全量注册更简单但体积翻倍 | `--el-*` 覆盖层需显式验证；图标零依赖 |
| ADR-003 | v1 不引入 vue-router | 五阶段是 `S.stage` 状态切换，非页面导航；引入路由会改变 URL/刷新行为，破坏 1:1 迁移 | 5 条子路由便于分享，但会新增刷新恢复语义 | D3 通过时按 uni-stockweb `createWebHistory` + 懒加载模式引入 |
| ADR-004 | 状态与引擎分离：`engine.js` 纯函数 + `runner.js` 只管定时 | 原型 `autoTick` 可离线回归；曾做过一次性运行时冒烟（无脚本留痕），v0.2 起由 Vitest 断言固化 | 把定时器写进 store 会导致测试不可控 | 单测可覆盖 14 步链路，无需假时钟 |
| ADR-005 | 单一 `useMissionStore`，不拆多 store | reset 要保留 auto/gateManual、autoTick 要调全部 action，拆 store 会引入跨 store 写 | 按领域拆 3 个 store 更「干净」但耦合更重 | store 文件较大，但只有一处真相源 |
| ADR-006 | v1 不接真实 Agent 执行后端（**D4** 默认否）；`external` 动作只模拟并强制 Gate 2 | prd.md Out of Scope 1/2 与合规红线 BR-04 / BR-13 | 接 LLM/Agent 服务会让档位隐式升到 4，且产生真实副作用 | Repository 预留 adapter，**D4 签字通过才升级；D1 只读模板接口与此无关**；v2 后端技术架构见第 17 节 **ADR-012** |
| ADR-007 | v1 不持久化；`reset` 只保留运行模式 | 原型刷新回初始态，等价迁移 | localStorage / persistedstate 会引入双写与状态残留 | 刷新即重放；D2 通过再引入单一存储源 |
| ADR-008 | 不引入 ECharts / 图表库 | 全部进度是 0–100% 的条与百分比数字 | 引图表库增加 533KB 且无收益 | CSS 进度条，零外链 |
| ADR-009 | SCSS token 单一来源，样式文件**四份**职责固定（`tokens.scss` / `tokens-vars.scss` / `global.scss` / `element-overrides.scss`） | uni-stockweb 69 处硬编码色架空了 token；v0.2 三处文件名冲突会让 V2 机检必然失败 | 组件内就地写色更快但违反 design.md R2 | V2 由 `scripts/check-tokens.mjs` 执行 design.md V2 四条断言：附录 A 26 条（`ROW`）+ 附录 A.1 身份色 11 条（`IDROW`）+ 附录 B 18 项（`BROW` / `EXPECT`）、双输入求交、`⊆` 越界断言（附录 B 第 5–7 行不参与，改列 V4 人工走查）、四份 SCSS 职责 |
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
| 等价迁移走样（视觉/行为偏差） | CODE 阶段 | 以 design.md **V1–V9** 与 prd.md 第 8 节验收组 A–G 为判据，逐项打回 |
| 范围蔓延（顺手接后端 / 加页面） | **D1–D4** 未逐项签字 | 一律按 Out of Scope 拒绝，另开 ADR |
| 内嵌 shell 装依赖失败 | 执行 `npm install` | 交由 Joe 在 Terminal.app 执行；不重试、不换镜像硬撑 |
| 事实基线被「优化」 | 文案/ID 被改写 | prd.md 第 2 节为唯一事实源，红线 R11 |
| 外部副作用绕过闸门 | Escape 取消审批后 EXEC_STEP 把未授权任务写成 done，**或日志仍输出「P5 发布完成」** | 以 `gateDone` 拦截 + 日志层白名单例外 + `reopen-gate` 恢复出口（FR-13 / BR-13 / prd.md 2.5 / design.md 3.3）；专项断言失败即回退到「仅分步确认」模式 |

---

## 12. 测试与验证策略 `【基线】`

| 层 | 内容 | 判据 |
|---|---|---|
| 单元测试 Vitest | `engine.nextAction` **正确 14 步时序**；`applyAction` 对 P1–P5 状态回写；闸门授权/拒绝/Escape；**`gateDone=false` 仅跳过该任务 `upd` 项、`execStep++` 不阻断**；**拒绝/Escape 路径日志不含「发布完成」**；**`reopen-gate` → `approve` 不自动续跑**；reset 保留模式；依赖与 `escalated` 跳过；`autoTotal=14` | 分支覆盖 100%，不依赖真实定时器；**执行者 = `tests/engine.spec.js`** |
| 组件冒烟 | **design.md C01–C15** 五态渲染（含显式 N/A）+ **L01–L10 容器 N/A 与文件↔实体映射**、props/emits 触发、键盘 Space/Enter/Escape、审批取消恢复控件可达 | 对齐 prd.md 验收组 A–G 中**涉及视图**的部分；B（自动链）与 C / D（闸门合规）由领域层单测覆盖；**执行者 = `tests/components.spec.js`** |
| 构建验证 | `npm run build` | 无报错；产物扫描零 CDN 引用、无 `v-html`、无集合外 hex |
| 人工走查 | **1081 / 1080 / 901 / 900 / 641 / 640 六个临界宽度**、对比度、键盘全链路、**V9 授权拦截与恢复专项**、V6 输入框焦点环例外 | design.md V4–V7 + V9；V8 由事实快照比对覆盖；**附录 B 第 5–7 行字阶位置映射按 design.md 2.2 逐项核对（基础正文 / 标题 / ≤640 标题 / 达成度数字，顺序不可对调）** |
| 事实快照比对 · Vitest | `prd.md` 第 2 节事实基线 vs `domain/fixtures.js`：议题原文 / DISCUSSION 4 条 / P1–P5 契约 / EXEC_STEPS 8 条日志 | **执行者 = `tests/fixtures.spec.js`**（从 `prd.md` 第 2 节 Markdown 表格提取字段，与 `fixtures.js` 常量逐字断言，不依赖浏览器）；**V8** 逐字一致，STEP 7 白名单例外仅在 `gateDone=false` 或 `escalated` 分支生效、授权通过路径保留原文；**CODE 阶段 DoD 必须包含该用例且全绿** |
| Token 机检 | `node scripts/check-tokens.mjs`（工程根执行，一次性，非常驻进程） | design.md V2 四条断言：附录 A 26 条 + 附录 A.1 11 条 + 附录 B 18 项（`BROW` / `EXPECT` 解析）、双输入求交、`⊆` 越界断言、四份 SCSS 职责，失败即判 V2 不通过；脚本按 `path.resolve(import.meta.dirname, '../docs/design.md')` 读取 design.md、不依赖 cwd；先跑 design.md 自身三组正则**文档自检**（26 / 11 / 18 编号连续、第 5–7 行 span 数 / 拆分项数回归；`BROW` **必须**扫 `sectionB` 且必须使用收紧后的正则，两道防线均为强制）；**附录 B 第 5–7 行不作期望值求交，改列 V4 人工走查** |

**覆盖率与依赖（v0.2 补，使判据可执行）**：`vitest.config.js` 配 `coverage.provider='v8'`、`coverage.include=['src/domain/**']`、`coverage.thresholds={branches:100,functions:100,lines:100,statements:100}`；devDeps 含 `@vitest/coverage-v8` / `@vue/test-utils` / `jsdom`（第 2 节）。若 100% 分支在 CODE 阶段确实无法达成，须由 Joe 签字把阈值降级并在 ADR 中记录，**不得默认忽略失败**。

**V8 DoD（v0.5）**：`tests/fixtures.spec.js` 须作为 CODE 阶段的一条独立原子任务交付，断言覆盖上述四类字段逐字一致，并对 STEP 7 白名单例外做分支断言；该用例未列入 `A-PLAN.md` 的 DoD 或执行未全绿时，V8 判「未验证」，不得进入交付验收。

**测试文件映射（v0.7 口径校准）**：第 12 节表格共 **6 行**，其中 **4 行有文件执行者**、2 行（构建验证 / 人工走查）由 CODE 阶段命令与人审承担、无文件执行者；4 个有文件执行者的验证与目录树 `tests/` / `scripts/` 一一对应——`tests/engine.spec.js` = 单元测试 Vitest（14 步 / 闸门 / 日志层专项 / effects）、`tests/components.spec.js` = 组件冒烟（C01–C15 五态 + L01–L10）、`tests/fixtures.spec.js` = V8 事实快照比对、`scripts/check-tokens.mjs` = V2 Token 机检（含三组正则文档自检）。`A-PLAN.md` 按这四个路径拆原子任务；任何判据里出现的测试文件，必须能在目录树找到同名文件。

**日志层专项断言（v0.3，P0-2）**：单测构造「拒绝授权」与「Escape 取消」两条路径，推进 STEP 7/8 后断言 `log` 数组**不含 `发布完成`**、**含 `未获授权，跳过发布`**，且该条 `kind==='warn'`；任一失败即判 FR-13 / BR-13 / 验收组 D、G 不通过，并触发第 11 节「回退到仅分步确认」。

**验证边界**：本轮只产出文档，未安装依赖、未启动 dev server、未做真机渲染。命令需在 CODE 阶段由 Joe 在原生终端执行：`npm install` → `npm run test` → `npm run build`。不擅自启动常驻进程；若临时起服务验证，测完立即按 PID 清理。

---

## 13. PLAN / CODE 阶段接口（规范第 4 节）

| 阶段 | 读取 | 输出 |
|---|---|---|
| PLAN | `prd.md` 第 4/5/8/9/10 节（**FR-01..FR-13、BR-01..BR-13、验收组 A–G**、字段索引、试点期豁免/代签/退出条件）<br>`design.md` 第 3.0/**3.0.1**/3.1/4/9/10 节（C01–C15 + L01–L10、布局、V1–V9）**+ 附录 A 26 条 / 附录 A.1 11 条 / 附录 B 18 项（含 `BROW` / `EXPECT`）**<br>`arch.md` 第 3/4/5/7/8/9 节（目录树编号映射含 `tests/` 三个用例文件、effects 契约、状态机、SCSS 四份职责、ADR）<br>**`design-A.html` 由 `../../mission-control.html` 承担**（相对 `docs/`，上溯两级到工作区根；design.md 9.1）<br>+ 两份约束基线：design.md / arch.md 中 `【基线】` 条款集合，按条款 ID 内联摘录（试点期豁免 + **Joe 代签三角色**，待本次签字）+ **历次独立评审报告链 `review-v0.1.md` … `review-v0.N.md`，以针对当前版本的最新一份未关闭项清单为准**（若该轮报告尚未产出，PLAN 不得启动；不得沿用上一版报告的结论） | `A-PLAN.md`：原子任务拆解、并行/串行依赖、DoD、风险回退 |
| CODE | `A-PLAN.md` 单条原子任务 + 相关约束片段 | 源码；**一次只给一个原子任务**，不整包投喂 |
| Agent 分工（v0.2 统一） | **档 2 中小项目采用单 Agent**：一次只给一个原子任务 + 该任务相关约束片段，不整包投喂。若 D3/D4 获批导致档位重评，再按规范第 4 节启用前端 / 逻辑 / 测试三 Subagent | 与 prd.md / design.md 的 Who builds 一致；上下文聚焦 |
| 人审 | 每份实例产出、每个原子任务交付 | Joe 调优 / 审核 / 兜底；通用实践反向升级基线 |

**提交前自查映射**（规范第 8 节）：**A 基线层 = 本文 `【基线】` 条款 + 档位；独立母版文件按「试点期豁免」暂缺，由 Joe 在本次 **代签 PM / 设计 / 架构三角色**，并同时签核规范 5.2 增量价值豁免与退出条件（prd.md 第 9 节）；产品化立项时补三角色独立签核**；B 实例层 = prd.md GWT + Out of Scope + 真实数据、design.md Token/字阶/C01–C15 五态/L01–L10 映射/红线/附录 A·B、本文技术栈/目录树编号/公共模块/effects 契约/ADR；C 执行层 = 待 `A-PLAN.md`；D 组织层 = 三份文档权责与升级流程。未签核豁免与 D1–D4 前不得进入 PLAN。

---

## 14. 安全与合规约束 `【基线】`

1. 禁用 `v-html`；所有用户可控文本经 Vue 模板转义。
2. 零外链资源，不加载 CDN 字体/图标/脚本。
3. 前端不存密钥、token、用户身份信息。
4. `external` 级别动作必须有显式授权记录（事件流 `gate` / `ok` 日志），自动放行亦须留审计日志（BR-04）；**`gateDone=false` 时引擎不得把该任务置为 `done`，不得在日志 / 徽章 / 产出物中出现完成表述**（BR-13 / FR-13）；STEP 7 日志按 `prd.md` 2.5 白名单例外条件化。
5. 禁止为演示方便绕过 Gate 1/2/3；禁止把模拟执行包装成「已真实发布」——**包括事件流日志文案在内的所有输出**。

---

## 15. 待确认决策（需 Joe 签字后才进入 PLAN）

| ID | 决策 | 默认 | 影响 |
|---|---|---|---|
| D1 | v1 是否接**只读议题模板接口** | 不接，Repository 预留 | 决定是否引入 axios / dev proxy / 生产反代；**只读模板不触发档位重评** |
| D2 | 是否 `localStorage` 持久化 | 不持久化 | 决定是否引入 persistedstate 与刷新恢复语义 |
| D3 | 是否需要多议题归档页 | 不做 | 决定是否引入 vue-router 与路由级状态 |
| D4（v0.2 新增） | 是否接**真实 Agent 执行后端 / LLM 服务** | 不做 | 与 D1 严格区分；若开启须显式重评档位、另开 ADR，不得由 D1 顺带引入 |

> **签字口径（本次，适用于本文 `版本 / 状态` 字段标注的版本）**：D1–D4 **四项须逐项签字**，不得合并成一次「全部默认否」；签字对象以本表定义为准（`prd.md` 第 1 / 9 / 10 节已同步为 D1–D4）。试点期代签三角色、规范 5.2 增量价值豁免与退出条件见 `prd.md` 第 9 节，同属本次签字项。

---

## 16. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-08 | v0.1 | 首版；档 2；技术栈锁定自 uni-stockweb；11 条 ADR；10 条架构债对照；状态待 Joe 审核 |
| 2026-11-09 | v0.2 | 按 `review-v0.1.md` 收敛：修正 14 步时序与 `gateDone` 拦截；固定 `effects` 返回契约；Repository 统一包裹 + 事实源唯一；补组件类型/`reopen-gate`/devDeps 与覆盖率阈值；SCSS 拆分与 `base` 构建期明确；D1/D4 拆分；单 Agent 与试点期豁免；状态待 Joe 审核 |
| 2026-11-09 | v0.3 | 按 `review-v0.2.md` 收敛：修订目录树 C-ID/L-ID 标注、SCSS 样式文件职责与 ADR-009、`effects` 字段名与 openGate 等价说明、头部决策记录、`vitest.config.js` / `.env` / `scripts/` 与 V1–V9；补日志层专项断言、引擎「仅跳过该任务 upd」语义、`reopen-gate` 不自动续跑、V9 走查、D1–D4 逐项签字与 Joe 代签三角色；关闭结论见 `review-v0.3.md`；状态待 Joe 审核 |
| 2026-11-09 | v0.4 | 按 `review-v0.3.md` 收敛：① 组件编号说明改为「21 文件 = 10 L + 11 C 宿主 / 独立，括号 C-ID 是承载实体编号」，7.2 容器说明改为透传数据通道、文件判 N/A 实体判 C 编号；② 第 12 节补 **V8 事实快照比对**专项，Token 机检改按 design V2 四条断言，ADR-009 与第 8 节同步「实际值来源 / 期望值来源」；③ 组件冒烟判据缩小到验收组 A–G 的视图部分；④ 目录树补第三轮评审报告、版本号与评审依据升 v0.4、PLAN 输入补「最近一轮评审报告及其未关闭项清单」、路径基准统一；⑤ 历史变更记录不再自证关闭。关闭结论以本版独立评审报告判定；状态待 Joe 审核 |
| 2026-11-09 | v0.5 | 按第四轮独立评审报告收敛：① 头部评审依据、目录树、PLAN 输入的「最近一轮报告」改为**不写死编号的规则**（`review-v0.1.md` … `review-v0.N.md`，以针对当前版本的一份为准，未产出则不得启动 PLAN）；② 第 12 节「事实快照比对」补执行者 `tests/fixtures.spec.js`、Vitest 断言形式与 V8 DoD；③ ADR-009 / Token 机检同步附录 B 的 `BROW` / `EXPECT`；④ 7.2 容器说明删去反驳已删命题的残留论证，补明 L09 `reopen-gate` 为已登记动作透传；⑤ 第 8 节与 PLAN 输入的样式文件份数统一为**四份**、补 `element-overrides.scss` 职责，与 ADR-009 一致；⑥ 版本号、上游输入、代签与签字口径同步 v0.5。关闭结论以本版独立评审报告判定；状态待 Joe 审核 |
| 2026-11-09 | v0.6 | 按第五轮独立评审报告收敛：① **P1-2** 目录树 `scripts/` 同级补 `tests/`（`fixtures.spec.js` / `engine.spec.js` / `components.spec.js`），第 12 节单元测试、组件冒烟两行补「执行者 = 对应 spec 文件」并新增**测试文件映射**段，PLAN 输入与目录树引用同步；② **P0-1 连带** Token 机检判据补 design.md 自身三组正则文档自检与 `sectionB` 作用域，目录树 scripts 注释补文档自检；③ **P1-1 连带** 第 8 节四份口径标注 design.md 2.1 已同步为四份；④ **P2-3** 头部评审依据去掉括号里写死的当前版本号常量；⑤ 版本号、上游输入、目录树内 prd/design 版本、代签与签字口径同步 v0.6。关闭结论以本版独立评审报告判定；状态待 Joe 审核 |
| 2026-11-10 | v0.7 | 按第六轮独立评审报告收口：① **P1-1 连带** 第 12 节 Token 机检与 ADR-009 同步「附录 B 第 5–7 行改列 V4 人工走查、不作期望值求交」，人工走查行补字阶位置判据；② **P2-1** 目录树注释去掉 v0.6 后缀，PLAN 输入 / 提交前自查 / 签字口径的写死版本改为「本次」；③ **P2-2** Token 机检判据的 `BROW` 作用域按 design.md 段落界定规则统一为「`sectionB` + 收紧正则均为强制」，不再有「只扫 `sectionB`」与「任一取其一」的二选一读法；④ **P2-3** 测试文件映射改「6 行中 4 行有文件执行者」、第 8 节 SCSS 第四份不再写死 v0.5 / v0.6；⑤ **P2-4** Token 机检补 `check-tokens.mjs` → `docs/design.md` 的路径基准（`path.resolve(import.meta.dirname, '../docs/design.md')`），与 9.1 原型基准区分。关闭结论以针对本版的独立评审报告判定；状态待 Joe 审核 |
| 2026-11-11 | v0.8 | 按 Joe 决策新增第 17 节 **ADR-012**：v2 后端服务技术架构 `FastAPI` + `SQLite` + `SQLAlchemy`（async / `AsyncSession`） + `aiosqlite` + `Alembic`；第 2 节网络行、ADR-006 后果列挂接索引，头部版本 / 评审依据 / 上游输入同步。**第 12 节验证矩阵、目录树、Gate 2 红线、v1 技术栈与 21 个 `.vue` 零改动**，v1 档 2 与范围不变。关闭结论以 `review-v0.8.md` 判定，本文不自证；状态待 Joe 审核 |
| 2026-11-12 | v0.9 | 2026-11-12 立项授权升版：改写 ADR-012「数据表结构未指定」边界为「已指定（见 `A-PLAN.md` 第 9.3 节）」；登记 ① `arch.md:262` v2 原生 `fetch` 豁免（不改 v1「不引入 axios」条款）、② 精确版本（`backend/pyproject.toml` 23 项）、③ 鉴权口径（会话级匿名标识 + 服务端签发）；v1 档 2 / 验证矩阵 / Gate 2 红线 / 21 个 `.vue` 零改动。关闭结论以针对 v0.9 的独立评审报告判定，本文不自证；状态待 v0.9 独立评审 |

---

## 17. v2 后端服务技术架构（ADR-012，v0.8 登记）`【实例】`

> 本节是 **v2 决策登记**，不是 v1 范围变更：档 2 单 Agent、`A-PLAN.md` 的 16 条原子任务、D1–D4 的 v1 全否行、`external` 仅模拟并强制 Gate 2、「零真实外部副作用」合规红线，以及第 3 节目录树（v1 不建 `backend/` 目录）**均不变**。登记在文末而非第 2 节技术栈表 / 第 11 节 ADR 表，是为避免在已冻结表格中插入行使第 12–16 节全部行号漂移、破坏 `A-PLAN.md` 与历次评审报告的证据链；第 2 节「网络」行与 ADR-006 已挂接本节索引。

| 层 | 选型 | 说明 |
|---|---|---|
| Web 框架 | `FastAPI` | Python 异步 Web 框架；v2 承载 D1 只读议题模板接口与 D4 Agent 执行服务 |
| 数据库 | `SQLite` | 本地文件数据库；v2 以服务端为事实源，刷新对账语义见 `A-PLAN.md` 第 6 节 D2 |
| ORM / 会话 | `SQLAlchemy`（async / `AsyncSession`） | 异步 ORM 与会话管理 |
| 异步驱动 | `aiosqlite` | SQLite 的 asyncio 驱动 |
| 迁移 | `Alembic` | 版本化 schema 迁移 |

**ADR-012 · 决策**：v2 后端服务采用 `FastAPI` + `SQLite` + `SQLAlchemy`（async / `AsyncSession`） + `aiosqlite` + `Alembic`。

- **上下文**：D4（真实 Agent 执行后端 / LLM 服务）已在 `A-PLAN.md` 第 6 节批准为 v2 P0 父项；D1 只读议题模板接口由同一服务承载、仍经 D4 的单一 HTTP adapter 吸收（`A-PLAN.md` 第 6 节），不另建 axios 层。
- **备选与否决理由**：本次决策为 Joe 直接指定的技术架构，**未做备选方案对比**；v2 立项重评档位时须补完整 ADR 论证，不得以「已选定」替代。
- **后果**：显式重评档位 → 档 4、另开 ADR、单 Agent 改前端 / 逻辑 / 测试三 Subagent；Gate 2 升级为真实副作用前授权 + 审计日志 + 可撤销；补个人信息与内容合规标注（个人信息保护法 / GDPR）。
- **边界（不得推断）**：数据表结构已在 `A-PLAN.md` 第 9.3 节**指定**（11 张表 + 字段 + 索引约定 `ix`），v2 立项时（2026-11-12）已批准；接口契约细节、部署形态、真实副作用清单、鉴权与审计日志方案其余项，B10 ADR（`signoff-b10-sideeffects-adr.md`）已签框架、具体落地仍待 B08–B13 评审推进；CODE 阶段出现任何超出已批准范围的后端依赖、HTTP adapter 或持久化实现，一律按 `A-PLAN.md` 第 5 节「范围蔓延」以 Out of Scope 拒绝。

**三份基线同步点**：`prd.md` 第 1 节 Out of Scope 1 / `design.md` 第 12 节 / 本文第 2 节与 ADR-006 / `A-PLAN.md` 第 6 节；关闭状态以 `review-v0.8.md` 判定。

**v0.9 已落地登记（2026-11-12 立项授权）**：
- **① fetch 豁免**：v2 后端服务采用原生 `fetch`（不引入 axios），D1 只读模板接口与 B06+ 端点均经 `arch.md:262` 的 HTTP adapter 层；v1「不引入 axios」条款不改（见 9.5 ① / 7.1 表）。
- **② 精确版本**：`backend/pyproject.toml` 为唯一事实源（23 项，均 agentenv 实测）；核心栈 `fastapi[standard]==0.141.1` / `uvicorn[standard]==0.46.0` / `sqlalchemy[asyncio]==2.0.49` / `pydantic==2.13.4` / `python-dotenv==1.2.2` / `aiosqlite==0.22.1` / `alembic==1.20.1`，详见 `A-PLAN.md` 第 10.3 节。
- **③ 鉴权口径**：操作者标识先用**会话级匿名标识 + 服务端签发**，`actor_ref` 保持占位，不建 `users` / `auth_*` 表；产品化时另开 ADR（见 9.5 ③ / 10.2 写库行）。
