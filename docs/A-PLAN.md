# A-PLAN.md · mission-control-web v1 工程迁移执行计划

| 字段 | 值 |
|---|---|
| 版本 / 状态 | **v1.1**（`review-A-PLAN-v1.0.md` 的 3 项 P1 已逐条闭环，复核索引见第 10.1 节）· PLAN 阶段启动条件已具备（三份基线 **v0.9**，2026-11-12 立项授权升版 + `review-v0.8.md`）；**第 9 节 v2 已于 2026-11-12 经立项授权批准、可排期；首批切片 B03+B05+B06+B07 进入排期；2026-11-13 21:31 Joe 拍板 B08/B09 + F01–F08 转入排期（B10–B13 / F09 仍为后续迭代草案，见文末同批拍板登记）**；9.5 十项已按 Joe 2026-11-11 17:39 决策全部按建议默认确认；9.3 已改为「models 同名 py + Alembic autogenerate，无手写建表 DDL」 |
| 上游输入 | `prd.md` v0.9 / `design.md` v0.9 / `arch.md` v0.9 / `review-v0.1.md` … `review-v0.9.md` / `../mission-control.html`（前端根 `frontend/`，976 行；三份基线的 `../../` 为旧工作区口径，本计划不混用，见第 1 节与第 10.1 节；三层根口径定义见 9.5 ⑤） |
| 判定依据 | 未关闭项清单以 `review-v0.9.md` 为准，不沿用 `review-v0.7.md` 结论；`review-A-PLAN-v1.0.md` 的 3 项 P1 已在 v1.1 逐条闭环（复核索引见第 10.1 节），**关闭状态仍以 Joe 人审判定，本文件不自证放行 CODE**；**第 9 节草案以 Joe 人审与后续独立评审报告判定，本节不自证关闭** |
| 复杂度档位 | **档 2 · 多文件模块化**（不升档） |
| Who builds | 前端 Subagent，**单 Agent**，CODE 阶段一次只投喂一条原子任务 + 相关约束片段 |
| Who decides | Joe（人审、调优、兜底、四条退出条件判定） |
| 签字状态 | 2026-11-11 三项流程签字已逐项完成，见第 0.2 节 |
| 关闭口径 | 本文件是步骤四产物，不自证关闭；CODE 阶段验收以 `arch.md` 第 12 节与本文件第 4 节 DoD 判定 |

---

## 0. 边界与签字记录

### 0.1 范围决策的双层口径（必须写死）

`prd.md:53` / `arch.md:398-407` 的决策表措辞是「**v1** 是否…」。Joe 的逐项签字结果为「D1 是 / D2 是 / D3 否 / D4 是」，经路径拍板**转 v2 生效**，因此登记为两层，不得混读：

| 范围 | D1 只读模板接口 | D2 本地持久化 | D3 多议题归档 | D4 真实 Agent 后端 |
|---|---|---|---|---|
| **v1（本计划，v0.7 基线不动）** | 否 | 否 | 否 | 否 |
| **v2（已批准，立项时生效）** | 是 | 是 | 否 | 是 |

> 实现者以 **v1 行**为唯一执行依据。若 CODE 阶段出现「D1=是」与「v1 不引入 axios」并存的输入，判为事实源冲突，停下来找 Joe，不得自行择一。v2 四项的落地约束见第 6 节，**不属于本计划的原子任务**。

### 0.2 三项流程签字（逐项，未合并）

| 签字项 | 结论 | 依据 |
|---|---|---|
| D1–D4 四项逐项决策 | 已签，按第 0.1 节双层口径登记 | `prd.md:53`、`arch.md:407` |
| 试点期三角色代签 | **确认 Joe 代签** PM / 设计 / 架构（权责代行，非取消签核）；产品化立项或出现第二个复用需求时补三角色独立签核 | `prd.md:335`、`arch.md:384` |
| 规范 5.2 增量价值豁免与四条退出条件 | **确认豁免并接受四条退出条件**；本单为工程迁移试点，不回答增量价值问题，不得成为后续需求的默认范式 | `prd.md:331-337` |

**四条退出条件（任一命中即终止本路线并转增量价值立项）**：① CODE 阶段「新增阶段」演练改动处数 `C` 未低于原型对照值 `C₀`；② 14 步自动链 / 拒绝路径 / 授权拦截的 Vitest 断言在 100% 分支覆盖下无法稳定通过；③ 出现第二个需复用三份母版的需求；④ 产品化立项（真实用户或线上流量）时未补用户研究与指标体系。

### 0.3 非目标（Non-goals）

- 不改 `prd.md` / `design.md` / `arch.md` 的任何契约、事实基线、红线与附录表格；`review-v0.7.md` 的 4 项 P2 一律在**本计划或工程配置**中闭环。**v0.8 升版（Joe 2026-11-11 决策）只改三份文档的头部版本字段、评审依据、变更记录与新增的 v2 后端架构登记段，属独立的决策登记，不触碰上述冻结内容、也不是为 4 项 P2 升版**；本条的「不改」指后者，CODE 阶段不得以 v0.8 升版为由引入后端、路由或持久化。
- 不引入 `axios` / `vue-router` / 持久化 / 真实 Agent 后端 / LLM 服务 / 图表库 / 图标包；不产生真实外部副作用。
- 不装依赖、不启动 dev server 或任何常驻进程、不做真机渲染；命令由 Joe 在原生终端执行。
- 不生成前后对照稿、截图对、评审用 mockup 或过程记录文档。
- 不实现第 6 节 v2 需求池与第 9 节 v2 拆解草案的**未排期**条目（第 9 节 v2 已于 2026-11-12 立项授权批准；首批切片 B03+B05+B06+B07 进入排期；**2026-11-13 21:31 Joe 拍板：B08/B09 + F01–F08 转入排期**，B10–B13 / F09 仍为后续迭代草案，详见文末同批拍板登记）。

---

## 1. 输入约束（按 `arch.md:379` 内联摘录）

| 来源 | 摘录范围 | 用途 |
|---|---|---|
| `prd.md` | 第 4 节 **FR-01..FR-13**（P0×10 / P1×3）、第 5 节 **BR-01..BR-13**、第 8 节验收组 **A–G**、第 9 节豁免/代签/退出条件、第 10 节字段索引、第 2 节事实基线 | 功能点、GWT、业务规则、DoD、真实数据 |
| `design.md` | 第 3.0 / **3.0.1** / 3.1 / 4 / 9 / 10 节（C01–C15 五态、L01–L10 容器映射）、V1–V9、**附录 A 26 条 / 附录 A.1 11 条 / 附录 B 18 项**（含 `BROW` / `EXPECT`、`sectionB` 界定） | Token、字阶、组件契约、机检期望值 |
| `arch.md` | **第 2 节技术栈锁定（含精确版本与 devDeps 版本系）**、第 3 / 4 / 5 / 7 / 8 / 9 节（目录树编号映射含 `tests/` 三个 spec、effects 契约、状态机、SCSS 四份职责、ADR）、第 12 节验证矩阵、第 13 节 PLAN/CODE 接口 | 目录结构、依赖、执行者、判据、**T01 取版的唯一事实源** |
| 两份约束基线 | `design.md` / `arch.md` 中所有标注 `【基线】` 的条款集合，按条款 ID 内联摘录；**暂不拆独立母版文件**（试点期豁免，`design.md` 9.1） | A 层签核输入 |
| `design-A.html` | 由 **`../mission-control.html`** 承担（相对 `docs/` 上溯一级到前端根 `frontend/`），976 行、功能完整；本轮不复制。**三份基线的 `../../` 为旧工作区 `/Users/joe/Documents/workbuddy/2026-09-07-18-23-56/` 口径，本计划以当前工作区实际路径为准，两套基准不混用**；不得误用同目录 `mission-control.pre-auto.html`（823 行、功能不全） | 可点击原型与事实源 |
| 评审报告链 | `review-v0.1.md` … `review-v0.8.md`，**以 `review-v0.8.md` 的未关闭项清单为准** | 签字判定与 4 项 P2（源自 `review-v0.7.md`，经 v0.8 复核仍成立） |

---

## 2. 原子任务拆解

执行方式：**档 2 单 Agent，一次只投喂一条原子任务 + 该任务相关约束片段**，不整包投喂。编号 `T01`–`T16` 即依赖顺序；标注「可并行」的任务仍按编号串行交付，只是彼此无文件级冲突。

| ID | 原子任务 | 交付文件 | 依赖 | DoD 要点 |
|---|---|---|---|---|
| T01 | 工程骨架与构建配置 | `package.json` / `vite.config.js` / `vitest.config.js` / `.eslintrc.cjs` / `.env` / `.gitignore` / `index.html` / `src/main.js` | — | Vite5 + Vue3.4 + Pinia2 + Element Plus2.7 按需注册单一路径；**精确版本与 devDeps 以 `arch.md` 第 2 节为准，不自行选版**（P1-2 闭环）；`coverage.provider='v8'`、`include=['src/domain/**']`、四项阈值 100%；**P2 #3 落地**：默认方案 ① `engines.node >= 20.11`，本机与 CI 均以此为前提；方案 ② `fileURLToPath` 兼容 Node 18 **仅在 Joe 明确签字 + 另记 ADR 并同步登记 `design.md:438` / `arch.md:361` 条款例外后才启用**（P1-3 闭环）；不引入 vue-router / axios / ECharts |
| T02 | 四份样式文件 | `src/styles/tokens.scss` / `tokens-vars.scss` / `global.scss` / `element-overrides.scss` | T01 | 四份职责严格分离：`:root{--*}` 只在 `tokens.scss`；`$*` 只在 `tokens-vars.scss` 且不输出；`global.scss` 只 `@use './tokens.scss'` 一次；`element-overrides.scss` 只做 `--el-* → 自有 token` 映射；`main.js` 只 import `global.scss` + `element-overrides.scss` |
| T03 | 领域常量与真实数据 | `src/domain/registry.js` / `fixtures.js` | T01（可并行 T02） | `ROLES / AGENTS / TYPES / LEVELS / STAGES / STANCE` 与 `prd.md` 第 2 节事实基线逐字一致：议题原文、`¥20,000`、`不做爬虫比价`、DISCUSSION 4 条、P1–P5 契约、EXEC_STEPS 8 条日志；禁止「一个典型议题」式改写 |
| T04 | 状态机与纯函数引擎 | `src/domain/state.js` / `engine.js` / `format.js` | T03 | `nextAction` 正确 **14 步时序**；effects 返回契约 `{state, logs:[{kind,tx}], effects:{toast,focus,modal,runner}}`；`gateDone=false` **仅跳过该任务 `upd` 项**、`execStep++` 不阻断；拒绝 / Escape 路径日志不含「发布完成」；`reopen-gate → approve` 不自动续跑；`reset()` 保留 `auto` 与 `gateManual`；自动开 = 01→05 全自动、自动关 = 每环节人工触发 |
| T05 | 唯一响应式容器 | `src/stores/mission.js` | T04 | state + getters + `dispatch(action,payload)`；**禁止 token / 状态双写**；无持久化 |
| T06 | 调度与仓储 | `src/services/runner.js` / `repository.js` / `src/composables/useAutoRunner.js` | T05 | `runner` 只管 `setTimeout / clearTimeout / autoDelay`；Repository 契约 + `LocalFixtureAdapter`（v1 唯一实现）；`onUnmounted` 清理；不建 HTTP adapter |
| T07 | 通用组件 | `C01 AppButton` / `C10 Tag` / `C11 StatusBadge` / `C12 ProgressBar` / `C13 GateModal` / `C14 ToastHost` / `L04 SvgSymbols` | T02、T05 | C01–C15 五态渲染含显式 `N/A + 原因`；键盘 Space/Enter/Escape；审批取消后恢复控件可达 |
| T08 | 布局组件 | `L02 TopBar` / `C07 StageRail` / `C02 ModeBar` / `L03 FleetPanel` / `C15 EventStream` | T02、T05（可并行 T07） | 五阶段 `done/active/locked` 按 `maxStage` 判定；事件流日志按路径条件化（STEP 7 白名单例外仅在 `gateDone=false` 或 `escalated` 分支生效） |
| T09 | 计划与执行组件 | `C08 PlanRow`（内含 C04）/ `C09 TaskRow` / `L05 OrchestratorHeader` | T02、T05（可并行 T07） | 5 项计划契约字段完整；依赖 / DoD / 权限级别 / 失败三级处置可见；「5 项任务、3 项并行」原文保留 |
| T10 | 五阶段视图与应用根 | `L06 Stage01Intake`（内含 C03/C05/C06）/ `L07` / `L08` / `L09` / `L10` / `src/App.vue`（L01） | T06–T09 | 21 个 `.vue` 与 `design.md` 3.0.1 映射表、`arch.md` 目录树集合相等；L01–L10 齐全、C01–C15 各有唯一宿主 |
| T11 | 领域层单元测试 | `tests/engine.spec.js` | T04 | 14 步时序、P1–P5 状态回写、闸门授权/拒绝/Escape、日志层专项（`kind==='warn'` 且含「未获授权，跳过发布」）、`reopen-gate`、reset、依赖与 `escalated` 跳过、`autoTotal=14`；**分支覆盖 100%**，不依赖真实定时器 |
| T12 | 组件冒烟 | `tests/components.spec.js` | T07–T10 | C01–C15 五态（含显式 N/A）+ L01–L10 容器 N/A 与文件↔实体映射、props/emits、键盘全链路、审批取消恢复 |
| T13 | **V8 事实快照比对（独立原子任务）** | `tests/fixtures.spec.js` | T03 | 从 `prd.md` 第 2 节 Markdown 表格提取字段，与 `fixtures.js` 四类常量逐字断言；STEP 7 白名单例外做分支断言（授权通过路径保留原文）；**未列入本 DoD 或执行未全绿，V8 判「未验证」，不得进入交付验收**（`arch.md:365`） |
| T14 | Token 机检脚本 | `scripts/check-tokens.mjs` | T02、T03 | **P2 #1 落地**：V2 求交范围 = 附录 A 26 条 + 附录 A.1 11 条 + 附录 B **第 1–4、8–18 行（共 15 行）**；第 5–7 行**不作期望值求交**（改列 V4 人工走查）。三组正则文档自检 26/11/18 编号连续、第 5–7 行 span 数与拆分项数 2/2/1 回归；`BROW` 必须扫 `sectionB` **且**必须用收紧后的 `[ \t]*` 正则，两道防线均为强制；`⊆` 越界断言、四份 SCSS 职责断言；按 `path.resolve(import.meta.dirname, '../docs/design.md')` 读取、不依赖 cwd（**T01 默认方案 ①，本脚本固定用 `import.meta.dirname`，与 `design.md:438` / `arch.md:361` 逐字一致；仅在 Joe 明确签字 + 另记 ADR 启用方案 ② 时才同步改用 `fileURLToPath`，两种写法择一、不得混用**）；工程根一次性执行，非常驻进程 |
| T15 | V4 / V6 / V9 人工走查 | 走查记录（不生成对照稿、不截图留档） | T10、T14 | **P2 #2 落地**：补「三处取值来源清单」（全局正文 `14px / 1.6` ／ 阶段标题 `25px`、≤640 时 `21px` ／ Stage 05 达成度数字 `44px`）+ **顺序核对记录**（第 6 行 `25px` 与 `21px` 不可对调；此项是 V4 人检判据，`check-tokens.mjs` 不抓）。另含六个临界宽度 1081/1080/901/900/641/640、对比度、键盘全链路、V9 授权拦截与恢复、V6 输入框焦点环例外 |
| T16 | 构建验证与提交前自查 | `npm install` → `npm run test` → `npm run build`（Joe 原生终端执行） | T11–T15 | 全绿；产物扫描零 CDN 引用、无 `v-html`、无集合外 hex；**P2 #4 落地**：升版时全文扫 `v0\.N`，头部跨文档引用同步改为与本文「版本 / 状态」字段同版；**按关键词全文回扫，不按评审报告点名的行号逐条改**；目录树 21 文件 ↔ 3.0.1 映射集合相等；**路径写法 ↔ `design.md:438` / `arch.md:361` 逐字一致**（P1-3 闭环自查，见第 10.1 节） |

### 2.1 依赖关键路径

```mermaid
flowchart LR
  T01[T01 骨架/构建] --> T02[T02 四份 SCSS]
  T01 --> T03[T03 常量/事实数据]
  T03 --> T04[T04 状态机/引擎]
  T04 --> T05[T05 Store]
  T05 --> T06[T06 Runner/Repository]
  T02 --> T07[T07 通用组件]
  T05 --> T07
  T07 --> T10[T10 五阶段/App]
  T02 --> T08[T08 布局]
  T05 --> T08
  T02 --> T09[T09 计划/执行]
  T05 --> T09
  T08 --> T10
  T09 --> T10
  T06 --> T10
  T04 --> T11[T11 engine.spec]
  T10 --> T12[T12 components.spec]
  T03 --> T13[T13 fixtures.spec / V8]
  T02 --> T14[T14 check-tokens]
  T03 --> T14
  T14 --> T15[T15 V4 人工走查]
  T10 --> T15
  T11 --> T16[T16 构建与自查]
  T12 --> T16
  T13 --> T16
  T15 --> T16
```

---

## 3. `review-v0.7.md` 四项 P2 的宿主任务

| P2 # | 内容 | 宿主任务 | 是否改三份文档 |
|---|---|---|---|
| 1 | 附录 B 引言未同步 3 项例外 → 在机检脚本 DoD 写死求交范围 | **T14** | 否 |
| 2 | V4 未列迁移后该核对哪三处 → 补取值来源清单与顺序核对记录 | **T15** | 否 |
| 3 | `import.meta.dirname` 需 Node ≥20.11 → 锁 `engines` 或改 `fileURLToPath` | **T01** | 否 |
| 4 | 头部跨文档引用写死版本号 → 进提交前自查清单 | **T16** | 否 |

四项全部有宿主、有 DoD；v0.8 升版是独立的 v2 后端架构决策登记，**不是为这 4 项 P2 升版**，四项仍不需要改三份文档的冻结内容（经 `review-v0.8.md` 复核）。

---

## 4. 验收映射与关闭判据

| 验证 | 执行者 | 对应任务 | 通过判据 |
|---|---|---|---|
| V1 单元测试 Vitest | `tests/engine.spec.js` | T11 | 分支 / 函数 / 行 / 语句覆盖均 100% |
| V2 Token 机检 | `scripts/check-tokens.mjs` | T14 | `arch.md:361` 四条断言 + 三组正则文档自检全绿 |
| V3 组件冒烟 | `tests/components.spec.js` | T12 | C01–C15 五态 + L01–L10 映射全绿 |
| V4–V7 / V9 人工走查 | 人审（Joe） | T15 | 六临界宽度、对比度、键盘链路、授权拦截与恢复、焦点环例外 |
| V8 事实快照比对 | `tests/fixtures.spec.js` | T13 | 四类字段逐字一致 + STEP 7 白名单分支全绿 |
| 构建验证 | `npm run build` | T16 | 无报错 + 产物扫描三项零命中 |
| 验收组 A–G | `prd.md` 第 8 节 | T11 / T12 / T15 | 逐组通过；**G 组（Gate 2 合规）任一失败即回退** |

**关闭口径**：以上全部通过且四条退出条件均未命中，方可判 v1 交付验收通过。本文件与三份文档均不自证关闭，验收结论由 Joe 在 CODE 阶段给出。

---

## 5. 风险与回退

| 风险 | 触发条件 | 回退 / 处置 |
|---|---|---|
| 100% 分支覆盖无法达成 | `npm run test` 阈值失败 | 由 Joe 签字降级阈值并在 ADR 记录，**不得默认忽略失败**（`arch.md:363`） |
| Gate 2 合规红线被绕过 | FR-13 / BR-13 / 验收组 G 断言失败，或日志出现「发布完成」 | 回退到「仅分步确认」，修复后重跑（`arch.md:369`） |
| 事实基线漂移 | V8 未全绿或 `fixtures.js` 与 `prd.md` 第 2 节不一致 | V8 判「未验证」，不得进入交付验收 |
| Node 18 环境跑机检 | `path.resolve(undefined, …)` 抛 `ERR_INVALID_ARG_TYPE` | 按 T01 的 P2 #3 二选一修复，V2 门禁重跑 |
| 四条退出条件任一命中 | `C ≥ C₀` / 断言不稳 / 第二个复用需求 / 产品化未补研究与指标 | **终止本路线并转增量价值立项**，不靠追加豁免续命 |
| 范围蔓延 | CODE 阶段出现 v2 条目（后端 / 路由 / 持久化 / 真实副作用） | 一律按 Out of Scope 拒绝，另开 ADR；不得由 D1 顺带引入 |
| 依赖安装 / 常驻进程 | 内嵌 shell 装依赖被污染，或临时服务未清理 | 由 Joe 在原生终端执行；如临时起服务验证，测完按 PID 立即清理 |

---

## 6. v2 需求池（已批准，本计划不实现）

| 优先 | 条目 | 落地约束 |
|---|---|---|
| P0 · 父项 | **D4 真实 Agent 执行后端 / LLM 服务** | **后端服务技术架构锁定：`FastAPI` + `SQLite`**（Joe 2026-11-11 决策，v2 生效）；显式重评档位 → 档 4、另开 ADR、单 Agent 改前端 / 逻辑 / 测试三 Subagent；Gate 2 升级为真实副作用前授权 + 审计日志 + 可撤销；补个人信息与内容合规标注 |
| P1 | **D1 只读议题模板接口** | 由上述 FastAPI 服务承载，仍由 D4 的单一 HTTP adapter 吸收，不另建 axios 层（`arch.md:262` 已预留） |
| P2 | **D2 本地持久化** | 依赖 D4 的「服务端为事实源 + 刷新对账」语义；补 BR + 验收组 + 用例，处理异步长任务与浏览器状态机的一致性 |
| — | **D3 多议题归档页** | **否决**，v2 亦不做；引入 vue-router 会改变 URL / 刷新语义，与迁移目标无关 |

**后端服务架构登记（Joe 2026-11-11 决策，v0.8 已同步三份基线）**：v2 后端服务技术架构锁定为 `FastAPI` + `SQLite` + `SQLAlchemy`（async / `AsyncSession`） + `aiosqlite` + `Alembic`，详见 `arch.md` 第 17 节 **ADR-012**（`prd.md` Out of Scope 1 / `design.md` 第 12 节同步登记）。**接口契约、数据表结构、部署形态、真实副作用清单、鉴权与审计日志方案当时未指定，v2 立项时另定**（v0.9 已改写：数据表结构已在第 9.3 节指定并随三份基线升 v0.9 落地；其余项由 B10 ADR 签字框架覆盖、待 B08–B13 评审）；ORM / 异步驱动 / 迁移三项已随本次决策锁定，不再列为未指定项。

该决策**不改变 v1 的任何执行依据**：第 0.1 节 v1 行 D1–D4 仍全否，16 条原子任务、档 2 单 Agent、「零真实外部副作用」与 Gate 2 模拟执行红线均不变；CODE 阶段若出现后端依赖、HTTP adapter 或持久化实现，仍按第 5 节「范围蔓延」一律按 Out of Scope 拒绝，并停下来找 Joe 判定是否属于第 0.1 节定义的事实源冲突。

v2 立项前置：技术负责人确认资源口径、补用户研究与指标体系（`prd.md:336` 退出条件④）、重走档位评审与独立评审链。以上为需求池条目，**不是已排期任务**；前后端开发任务与表 DDL 的**供评审草案**见文末第 9 节，同样不是已排期任务（**2026-11-13 21:31 更新**：第 9 节中 B08/B09 + F01–F08 已转入排期，B10–B13 / F09 仍为供评审草案、不是已排期任务；见文末同批拍板登记）。

---

## 7. 提交前自查清单

1. 按关键词**全文回扫**（如 `v0\.N`、`D1–D4`、`axios`、`vue-router`、`localStorage`、`18 项`），不按评审报告点名的行号逐条改。
2. 升版时三份文档头部「上游输入」与本文头部同步为同版，或写明「三份同版」规则（P2 #4）；**v0.8 三份头部与本文头部已按本条同步为同版**。
3. 目录树 21 个 `.vue` ↔ `design.md` 3.0.1 映射集合相等；`tests/` 三个 spec + `scripts/check-tokens.mjs` 均能在目录树找到同名文件。
4. 事实基线逐字零漂移；22 个 `data-act` ↔ `design.md` 第 5 节动作主表集合相等。
5. Gate 2 合规红线条款（FR-13 / BR-13 / 验收组 G / `gateDone=false` 拦截 / `reopen-gate`）一条不丢。
6. 4 项 P2 在对应任务 DoD 中可逐条指认；未落地不得判 T16 通过。
7. 不出对照稿、不截图留档、不起常驻进程。

---

## 8. 证据索引

| 来源 | 位置 |
|---|---|
| 签字与双层口径 | 第 0.1 / 0.2 节；依据 `prd.md:53`、`arch.md:398-407`、`arch.md:30` / `:17` / `:381` |
| PLAN 输入清单 | `arch.md:379` |
| 4 项 P2 | `review-v0.7.md:45-54` |
| 验证矩阵与执行者 | `arch.md:355-367` |
| 试点期豁免与退出条件 | `prd.md:331-337`；`design.md` 9.1 |
| 放行结论 | `review-v0.7.md:70-80`（历史）；**v0.8 以 `review-v0.8.md` 第五节为准** |
| 目录树（含本文件位置） | `arch.md:59-112`（`docs/A-PLAN.md` 见 `:66`） |
| v2 后端服务技术架构 | `arch.md` 第 17 节 ADR-012；`prd.md` Out of Scope 1；`design.md` 第 12 节；本文第 6 节；**任务与 DDL 草案见本文第 9 节**；**9.5 决策落地与 3 项 P1 复核索引见本文第 10 节** |

---

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-11 | v1.0 | 三项流程签字完成后生成；按 v0.7 基线拆 16 条原子任务，内联 4 项 P2，登记 D1–D4 双层口径与 v2 需求池边界 |
| 2026-11-11 | v1.0 + 增补（未升版） | 按 Joe 决策在第 6 节登记 v2 后端服务技术架构 `FastAPI` + `SQLite`，并写明 v1 范围不变与「未指定项不得推断」边界；v1 任务 / 档 2 / 三份基线 / 头部版本字段均未改动；本增补与 `review-A-PLAN-v1.0.md` 的 3 项 P1 修订一并复核后再升 v1.1 |
| 2026-11-11 | v1.0 + 增补 2（未升版） | 三份基线按 Joe 决策升 v0.8 并登记 v2 后端服务技术架构（`FastAPI` + `SQLite` + `SQLAlchemy`（async / `AsyncSession`） + `aiosqlite` + `Alembic`）；本文头部、0.3 非目标、第 1 / 3 / 6 / 7 / 8 节同步 v0.8 口径与「未指定项不得推断」边界。**v1 的 16 条原子任务、档 2、D1–D4 全否行与 Gate 2 红线零改动**；`review-A-PLAN-v1.0.md` 的 3 项 P1 仍待闭环，故不升 v1.1 |
| 2026-11-11 | v1.0 + 增补 3（未升版） | 按 Joe 要求在第 9 节列出前端开发任务 list、后端开发任务 list 与表 DDL list，**均为 v2 立项的供评审草案，未批准、未排期**；第 1–8 节与第 208–210 行仅做 5 处同行替换（头部 / 判定依据 / 0.3 非目标 / 第 6 节索引 / 第 8 节索引），**既有引用行号零漂移**；v1 的 16 条原子任务、档 2、D1–D4 全否行与 Gate 2 红线零改动；`review-A-PLAN-v1.0.md` 的 3 项 P1 仍待闭环，故不升 v1.1 |
| 2026-11-11 | v1.0 + 增补 4（未升版） | 按 Joe 决策改写第 9.3 节：**11 张表各在 `models/` 下有同名 `.py` 文件；SQLite 建表完全由 `alembic revision --autogenerate` 从 ORM metadata 生成，删除全部手写 `CREATE TABLE` DDL**；Alembic 配置对齐 `/Users/joe/Documents/pythonProject/uniStockend/alembic`（`env.py` / `alembic.ini` / `script.py.mako` / `models/__init__.py` / `settings.DB_URI`）；同步改 B01–B05 / B08 / B09 / B11、9.4 Non-goals、9.5 待拍板项、9.6 证据索引。**前 210 行除头部 `:5` 外逐字未变**，既有评审报告引用行号继续命中；v1 契约零改动，仍不升 v1.1 |
| 2026-11-11 | **v1.1** | ① 按 `review-A-PLAN-v1.0.md` 逐条闭环 3 项 P1（原型路径基准 / T01 版本事实源 / P2 #3 默认方案），复核索引见第 10.1 节；② 9.5 十项按 Joe 17:39 决策全部按建议默认确认并新增落地状态列；③ 9.4 补并发写非目标、9.1 F01 明确原生 `fetch`；④ 新增 `backend/pyproject.toml` 锁定 7 项版本（第 10.3 节）；⑤ 文末新增第 10 节（P1 复核 / 副作用清单 / 版本锁定 / 后续执行时点）。**前 210 行除同行替换外零漂移，三份基线与两份评审报告零改动**；第 9 节仍是未批准草案，本文件不自证放行 CODE |

---

## 9. v2 开发任务与 DDL 拆解（v2 已立项 · 首批切片排期）

> **状态（必须先读）**：本节由 Joe 2026-11-11 要求列出、2026-11-12 经 `signoff-v2-initiation.md` **立项授权批准**；**首批切片 B03+B05+B06+B07 进入排期、可交付**；**2026-11-13 21:31 Joe 拍板：B08/B09 + F01–F08 转入排期**，B10–B13 / F09 仍为后续迭代草案、未排期；**全节不再是「未批准」状态**，但 B10+ 条目仍非 CODE 阶段执行依据，须随后续迭代评审推进。转排期只改排期状态，不等于代码已落地（见文末同批拍板登记）。第 0.1 节 v1 行 D1–D4 仍全否；第 2 节 T01–T16 十六条原子任务、档 2 单 Agent、Gate 2 模拟执行红线、「零真实外部副作用」与 21 个 `.vue` 集合均不变。
>
> **与 ADR-012 的边界（v0.9 已改写）**：`arch.md` 第 17 节 ADR-012 原写「接口契约、数据表结构、部署形态、真实副作用清单、鉴权与审计日志方案均未指定，v2 立项时另定」。**v0.9（2026-11-12）已改写该边界**——数据表结构已在本文第 9.3 节指定（11 张表 + 字段 + 索引约定 `ix`）并随三份基线升 v0.9 落地；其余接口契约细节 / 部署形态 / 真实副作用清单 / 鉴权审计方案由 B10 ADR（`signoff-b10-sideeffects-adr.md`）签字框架覆盖、具体落地待 B08–B13 评审推进。本节草案已转为已批准基线，事实源冲突风险已消解。
>
> **位置说明**：本节置于文末，是为不把插入内容推高第 1–8 节与变更记录第 208–210 行的行号；`review-v0.8.md` 与 `review-A-PLAN-v1.0.md` 引用的既有行号因此全部继续命中。
>
> **事实源**：业务字段取自 `prd.md` 第 2 节事实基线、`arch.md` 第 5.1 节状态模型与第 7.1 节 Repository 契约；不新增业务能力、不改写任何逐字原文。关闭状态以 Joe 人审及后续独立评审报告判定，本节不自证。

---

### 9.1 前端开发任务 list

#### 9.1.1 v1 已排期的 16 条（分组索引，完整 DoD 以第 2 节为准）

| 组 | 任务 ID | 一句话交付 | 依赖 | DoD 出处 |
|---|---|---|---|---|
| A · 工程基座 | T01 / T02 | 构建配置与四份 SCSS 职责分离 | — / T01 | 第 2 节 T01、T02 行 |
| B · 领域与状态 | T03 / T04 / T05 / T06 | 逐字事实常量 → 纯函数状态机 → 唯一 Store → runner / Repository | T01 / T03 / T04 / T05 | 第 2 节 T03–T06 行 |
| C · 组件与视图 | T07 / T08 / T09 / T10 | 通用组件、布局、计划执行、五阶段视图与 `App.vue`（21 个 `.vue`） | T02+T05 / T02+T05 / T02+T05 / T06–T09 | 第 2 节 T07–T10 行 |
| D · 测试与验证 | T11 / T12 / T13 / T14 / T15 / T16 | 领域单测、组件冒烟、V8 事实快照、Token 机检、人工走查、构建自查 | T04 / T07–T10 / T03 / T02+T03 / T10+T14 / T11–T15 | 第 2 节 T11–T16 行 |

> 本表只做**分组索引**，不产生第二套 DoD。v1 交付仍按第 2.1 节依赖图串行投喂，档 2 单 Agent，不因本节改为多 Agent。

#### 9.1.2 v2 前端增量任务（F01–F08 已转排期 2026-11-13；F09 仍为草案）

| ID | 任务 | 交付文件（增量） | 依赖 | DoD 要点 | 对端 |
|---|---|---|---|---|---|
| F01 | Repository 第二实现：HTTP adapter | `src/services/repository.js`（扩展，不新建第二套数据层） | B04、B06 | 沿用 `{ code, data, message }` 归一化与 `{ code, message, retryable }` 错误模型（`arch.md:259/261`）；`baseURL = import.meta.env.VITE_API_BASE`；拦截器只在这一层；**采用原生 `fetch`，不引入 axios、不另建 axios 层**（9.5 ① 已拍板；`arch.md:262` 的 v2 豁免登记随 ⑥ 的 v0.9 一并落地，v1 条款不改） | B06 |
| F02 | 开发环境代理与生产反代 | `vite.config.js` / 部署配置 | B12 | `/api` proxy + 生产 Nginx 反代与 history fallback（`arch.md:294` 已预留）；`base:'/'` 不变、禁止硬跳路径 | B12 |
| F03 | D2 刷新对账与状态重组 | `src/stores/mission.js` / `useAutoRunner.js` | B07 | 刷新后从服务端重组状态，不落 `localStorage` 快照；处理异步长任务与浏览器状态机一致性；`reset()` 仍保留 `auto` / `gateManual`；**禁止 token / 状态双写** | B07 |
| F04 | Gate 2 真实副作用授权 UI 升级 | `C13 GateModal.vue` / `L09` | B09 | 授权前展示 5 行影响信息不变；新增审计编号回显、撤销入口与撤销后状态恢复；`gateDone=false` 仍不得把 `external` 任务标 `done` | B09 |
| F05 | 事件流接服务端写入 | `src/services/repository.js` / `C15 EventStream.vue` / `src/stores/mission.js` | B07（B09 审计为独立范围，见 :799） | `recordEvent` 由 v1 no-op 改为真实写入（`arch.md:253`）；时钟 `09:02` 起每条 +1 分钟的展示口径不变；写失败按 `retryable` 走失败策略· **已落地（2026-11-14）**：`store.pushLogPersist`/`flushLogs` 经 `MissionRepository.appendEvent` 写 B07 端点；createMission 时先把本地草稿事件按序补录后端使 seq 锁步对齐，刷新对账不丢事件 | B07 |
| F06 | D1 只读议题模板消费 | `L06 Stage01Intake.vue` | B06 | 只拉取模板文本填充四字段与默认角色，**不触发 Agent 执行、不产生副作用**；拉取失败回落 v1 本地 fixture | B06 |
| F07 | 错误模型与失败三级处置联动 | `src/domain/engine.js` / `C09 TaskRow.vue` | B04 | `retryable` 决定是否走重试 / 改派 / 转人工；`escalated` 终态语义与 FR-07 不变 | B04 |
| F08 | 契约测试与 V8 事实快照扩展 | `frontend/tests/fixtures.spec.js`（fixtures↔prd）+ `backend/tests/test_fixtures_seed_contract.py`（fixtures↔seed 跨语言比对） | B05、B11 | 前端 fixture ↔ 服务端 seed 逐字比对；14 步自动链、拒绝路径、授权拦截在真实后端下可重放；**拒绝路径日志全文不得出现「发布完成」**；**已落地（2026-11-14）** | B11 |
| F09 | 合规标注与隐私提示 | `L06` / `L01`（文案层） | B13 | 议题字段含个人信息时给出告知与留存说明；个人信息保护法 / GDPR 标注落库前置；不新增页面、不改视觉风格 | B13 |

#### 9.1.3 前后端依赖映射

| 前端 | 后端 | 契约锚点 |
|---|---|---|
| F01 / F06 | B06 | D1 只读模板接口；Repository 单一 HTTP adapter |
| F03 / F08 | B07 / B11 | D2 服务端为事实源 + 刷新对账 |
| F04 / F05 / F08 | B09 / B10 | Gate 2 真实副作用前授权 + 审计 + 可撤销 |
| F02 / F07 | B12 / B04 | `/api` proxy 与统一错误模型 |
| F09 | B13 | 个人信息与内容合规标注 |

---

### 9.2 后端开发任务 list（B01–B13；B03/B05/B06/B07/B08/B09 已落地、B10 代码骨架已落地但放行仍冻结、其余排期状态见文末登记）

| ID | 组 | 任务 | 交付路径（建议） | 依赖 | DoD 要点 |
|---|---|---|---|---|---|
| B01 | 基建 | 后端工程骨架与依赖锁定 | `pyproject.toml` / `alembic.ini` / `models/__init__.py` / `settings/__init__.py` / `.env.example`（均相对 `backend/` 根） | — | **目录布局对齐 `uniStockend`**：`alembic/`、`models/`、`settings/` 与 `alembic.ini` 同在后端根 `backend/`（`prepend_sys_path = .` 才能 `from models import Base`，且 alembic 命令须在 `backend/` 内执行；三层根口径见 9.5 ⑤），不把 `models/` 塞进 `app/` 包；`FastAPI` + `SQLAlchemy`（async / `AsyncSession`）+ `aiosqlite` + `Alembic`（ADR-012）；`settings.DB_URI` 走配置、不硬编码；精确版本见 9.3.2 参考值与 10.3（② 已落地，pyproject 23 项唯一事实源）；不装依赖、不起常驻进程，命令由 Joe 在原生终端执行 |
| B02 | 基建 | 异步数据层与会话管理 | `models/__init__.py`（engine / `AsyncSessionFactory` / `Base`）/ `dependencies.py`（`get_session()`） | B01 | 按参考把 `create_async_engine` / `AsyncSessionFactory` / `Base(DeclarativeBase)` 放 `models/__init__.py`；`get_session()` 依赖注入；`PRAGMA foreign_keys=ON`（aiosqlite 需 connect event listener）、WAL 与事务边界；每请求一个 session，禁止跨请求复用；**`Base.metadata` 是 autogenerate 的唯一 schema 来源** |
| B03 | 基建 | Alembic 配置与 autogenerate 初始迁移 | `alembic.ini` / `alembic/env.py` / `alembic/script.py.mako` / `alembic/versions/<rev>_init_*.py` | B02、B04 | 配置照 9.3.2 / 9.3.3 对齐 `uniStockend`；由 `alembic revision --autogenerate` **生成全部 11 张表**，`upgrade()` / `downgrade()` 均由 Alembic 渲染；**不手写任何 `CREATE TABLE` / `op.create_table` / `Base.metadata.create_all()`**；`alembic_version` 框架托管；upgrade → downgrade → upgrade 往返全绿 |
| B04 | 基建 | 11 个同名 ORM model、Pydantic schema 与统一响应 | `models/<表名>.py`（11 个）/ `models/__init__.py` / `schemas/*` | B02 | **每张表一个同名 `.py`**，`__tablename__` 与表名一致（9.3.1）；`__init__.py` 末尾**显式 import 全部 11 个 model**，否则 `Base.metadata` 收不到表；所有 `CheckConstraint` 显式命名（配合 naming_convention）；枚举 / CHECK 在 schema 层复验；统一 `{ code, data, message }` / `{ code, message, retryable }`（`arch.md:259/261`）；`gateDone` 校验不得只放前端 |
| B05 | 基建 | 独立幂等 seed 脚本与逐字校验 | `db/seed.py`（在 `alembic upgrade head` 之后执行） | B03 | `¥20,000` / `14 天` / `不做爬虫比价` / roles 4 位 / 4 条发言 / 共识 / P1–P5 / 8 条 EXEC_STEPS / 9 类枚举，**与 `prd.md` 第 2 节逐字一致**；STEP 7 白名单例外两条日志都入库；**seed 不写进 migration、不含任何建表语句**，按主键 upsert 幂等可重跑（9.5 ⑩ 已确认） |
| B06 | API | D1 只读议题模板接口 | `app/api/v1/templates.py` | B04、B05 | 仅 `GET /api/v1/templates` 与 `GET /api/v1/templates/{code}`；**不提供任何写入端点**；只读、无副作用；返回统一包裹 · **已落地（2026-11-12）**；`topic_template` 种子已补（2026-11-13，B05 `seed.py` 增 1 条 `default`，四字段逐字取 prd 2.1），接口返回非空，前端模板下拉可用 |
| B07 | API | 议题状态读写与会话重组 | `app/api/v1/mission.py` | B04、B05 | 单议题读写 + 一次拉齐 `mission / plan_item / task_runtime / event_log` 的重组端点；**不建状态快照表**（见 9.4）；`exec_step` 与 `gate_*` 字段语义对齐 `arch.md` 5.1 · **已落地（2026-11-12）** |
| B08 | API | 执行推进、状态回写与失败处置 | `app/api/v1/execution.py` + `app/services/execution_service.py` + `app/repositories/execution_repo.py` + `app/schemas/execution.py` | B07 | 8 步推进与三级失败处置；**服务端复刻 FR-13 / BR-13 授权拦截**：`level='external'` 且 `gate_done=0` 时只跳过该任务 `upd` 项、`exec_step++` 不阻断，并写 warn 日志；STEP 7 按 9.3.4 的 `exec_step.alt_log_text` 条件化（9.3.5 应用层规则）· **已落地（2026-11-14）**：advance 端点 + 服务 + 仓库 + schema 四件套齐备，临时 SQLite 真实验证三级失败/FR-13 拦截/STEP7 条件化/FR-06 no-op/audit 镜像全过；行为测试固化 `backend/tests/test_b08_b09_behavior.py`（4/4） |
| B09 | API | 事件、授权审计与可撤销 | `app/api/v1/events.py` / `app/services/audit_service.py` / `app/repositories/audit_repo.py` / `app/schemas/gate.py` | B08 | `event_log` 追加、`gate_approval` 记录 approve / reject / cancel / reopen / revoke、`audit_log` **only-append 由应用层保证**（9.3.5：只暴露 INSERT、不暴露 UPDATE/DELETE、B11 断言；**不写数据库触发器**，因 autogenerate 不覆盖）；撤销后回写任务状态与日志，保证可追溯· **已落地（2026-11-14）**：五态决策全实现，revoke 为新增决策行（可追溯）、撤销后 `gate_done=0/gate_open=1`；`GET /missions/{id}/gates` 供 F04 前端 gateAudit 读取；audit_log 只 INSERT 验证通过 |
| B10 | API | D4 真实 Agent 执行 / LLM 服务 | **`backend/agent/` 下细分（Joe 2026-11-14 指定）**：`agent/llm/{__init__,service}.py`（由同目录 `agent/llm/factory.py` 衍生）、`agent/runtime/{__init__,contracts,guard,runner}.py`（由 `agent/agent_factory.py` 衍生）、`agent/__init__.py`（sys.path 引导）；HTTP 薄层 `app/api/v1/agent_runs.py` + `app/schemas/agent_run.py` + `app/main.py`；配置 `settings/__init__.py`；行为测试 `tests/test_b10_agent_runner.py` | B09 | **最高风险项**：任何真实副作用执行前必须校验授权记录 + 写审计 + 提供可撤销路径；**代码骨架已落地（2026-11-14）**：默认 `dry_run`、`AGENT_LIVE_ENABLED` 总闸默认关、live 需逐项 `scope=llm` 显式授权 + Gate 2 基线（授权不连带）、只读 `tools=[]` 不挂联网/发布工具、审计只 INSERT 且不记 prompt 全文与密钥、作废 = 新增 `agent_run_invalidated` 行 + 新 `run_id` 重跑；不新增表（11 张固定）、不改 B08 的 8 步推进与 FR-13；`python -m pytest -q` → 28 passed / 36 skipped（skip 为原有参数化用例），B10 新增 9 例全过。**放行仍冻结**：B10 单独 ADR + 签字、F04 授权 UI 专项可用性测试、ADR-012 鉴权方案逐项拍板三项未闭环，总闸不得打开（详见文末同批拍板登记） |
| B11 | 验证 | 契约测试、schema 漂移检测与事实比对 | `backend/tests/*` | B03、B05、B08、B09 | pytest + httpx AsyncClient；**`alembic check` 零漂移**（model ↔ DB 一致）+ 改一个字段重跑 `--autogenerate` 只产生预期 diff；upgrade/downgrade 往返、外键 / CHECK / 唯一约束断言；`audit_log` 禁改禁删断言；seed ↔ `prd.md` 第 2 节逐字比对；拒绝 / Escape 路径事件流全文断言无「发布完成」 |
| B12 | 集成 | 前后端联调与代理 | `vite.config.js` / 部署配置 / `backend/scripts/smoke_b12.py` | B06–B09、F01–F08 | `/api` proxy、CORS、history fallback；14 步自动链在真实后端下可重放且时序与 v1 一致；错误模型与失败策略联动· **联调契约已验证（2026-11-14）**：前端实际调用的 4 端点（createMission / appendEvent / getMission / GET /gates）经进程内 TestClient 全链路跑通，信封 {code,data,message} 与字段结构（reconcile 用 `data.mission` + `data.event_logs`）对齐；并修复 `resumeMission` 误用复合对象致 `missionId` 丢失的 bug；`smoke_b12.py` 供 Joe 本机一键验；**仅剩本机起 uvicorn+vite+浏览器跑 UI 重放待 Joe 验收**（沙箱起不了后端进程） |
| B13 | 合规运维 | 合规标注、备份与部署形态 | 部署与运维说明（不新增过程文档） | B10、B12 | 个人信息保护法 / GDPR 标注；审计日志留存与 SQLite 单文件备份边界；**部署形态 ⑤ 已落地（`backend/` 单进程 + WAL，见 9.5 ⑤）** |

> 后端不做 `vue-router` 相关路由、不产出任何前端页面；不新增 `backend/` 之外的目录。v1 目录树（`arch.md:59-112`，v1 不建 `backend/`）在 v1 阶段仍不变。

---

### 9.3 表清单与 `models` 映射（建表完全由 Alembic autogenerate）

> **Joe 2026-11-11 决策（覆盖上一版 9.3）**：① 9.3 每张表在 `models/` 下必须有**同名 `.py` 文件**；② SQLite 建表**完全由 `alembic revision --autogenerate` 从 ORM metadata 生成**，不写任何额外 DDL、不手写 `op.create_table`、不调 `Base.metadata.create_all()`；③ Alembic 配置参考 `/Users/joe/Documents/pythonProject/uniStockend/alembic`（**只读参考，不复制文件、不改参考项目**）。
>
> 因此本节**不再提供 `CREATE TABLE` 语句**；9.3.4 的字段契约是 ORM model 的设计输入，实际建表语句由 Alembic 生成并落在 `alembic/versions/`。`alembic_version` 是框架托管表，不需要 model 文件，也不写 DDL。

#### 9.3.1 表 ↔ `models` 同名 py 文件清单（11 张业务表 + 1 张框架托管表）

| # | 表名 | `models/<同名>.py` | ORM 类 | 用途 | 事实源 | 追加-only |
|---|---|---|---|---|---|---|
| 1 | `mission` | `models/mission.py` | `Mission` | 单议题主表：字段、阶段、闸门、运行模式 | `prd.md` 2.1 / `arch.md` 5.1 | 否 |
| 2 | `registry_item` | `models/registry_item.py` | `RegistryItem` | 9 类枚举字典（角色 / 子 Agent / 类型 / 权限 / 状态 / 立场 / 事件级别 / 阶段 / 闸门） | `prd.md` 2.2 | 否（字典，v2 只读） |
| 3 | `discussion_item` | `models/discussion_item.py` | `DiscussionItem` | 圆桌议事 4 条真实发言 | `prd.md` 2.3 | 否 |
| 4 | `mission_consensus` | `models/mission_consensus.py` | `MissionConsensus` | 共识原文与元数据（1:1 挂 `mission_id`） | `prd.md` 2.3 | 否 |
| 5 | `plan_item` | `models/plan_item.py` | `PlanItem` | P1–P5 契约种子与用户新增项 | `prd.md` 2.4 / FR-04 | 否 |
| 6 | `task_runtime` | `models/task_runtime.py` | `TaskRuntime` | 任务运行时状态、进度、备注、产出物数 | `arch.md` 5.1 / FR-05 | 否 |
| 7 | `exec_step` | `models/exec_step.py` | `ExecStep` | 8 步执行脚本、日志原文与白名单例外 | `prd.md` 2.5 | 否 |
| 8 | `event_log` | `models/event_log.py` | `EventLog` | 事件流（时钟从 09:02 起每条 +1 分钟） | FR-09 | 是（业务约束） |
| 9 | `gate_approval` | `models/gate_approval.py` | `GateApproval` | Gate 2 授权 / 拒绝 / 取消 / 重开 / 撤销决策记录 | FR-06 / ADR-012 后果 | 否（撤销为新增决策行） |
| 10 | `audit_log` | `models/audit_log.py` | `AuditLog` | 真实副作用前后镜像与请求追踪 | ADR-012 后果 | **是（应用层保证，见 9.3.5）** |
| 11 | `topic_template` | `models/topic_template.py` | `TopicTemplate` | D1 只读议题模板 | 第 6 节 D1 | 否 |
| 12 | `alembic_version` | —（框架托管，**不需要 model 文件**） | — | Alembic 版本追踪 | — | — |

> **1:1 判据（评审逐行核对）**：表名集合 = `models/` 下除 `__init__.py` 外的 `.py` basename 集合，共 11 个，一个不多一个不少；每个文件内 `__tablename__` 必须等于文件名去掉 `.py`。

#### 9.3.2 目录布局与配置对齐（参考 `uniStockend`）

为让 `env.py` 的 `from models import Base` 能解析，**`models/` 必须与 `alembic/` 平级放在后端根 `backend/` 下**（靠 `alembic.ini` 的 `prepend_sys_path = .`，该配置以 `backend/` 为 cwd），不能放进 `app/` 包内；**三层根口径**：`mission/` = 整个项目根、`frontend/` = 前端根、`backend/` = 后端根（Joe 2026-11-11 拍板，登记见 9.5 ⑤ 与文末口径修正）。

```
backend/
├── alembic.ini                 # script_location=alembic / prepend_sys_path=. / 不写死 sqlalchemy.url
├── alembic/
│   ├── env.py                  # from models import Base; target_metadata = Base.metadata
│   ├── script.py.mako          # 标准模板：upgrade() / downgrade() + ${upgrades}
│   ├── README
│   └── versions/               # 只放 --autogenerate 产物，不手写建表段
├── models/
│   ├── __init__.py             # Base(DeclarativeBase) + naming_convention + 末尾显式 import 11 个 model
│   ├── mission.py  registry_item.py  discussion_item.py  mission_consensus.py
│   ├── plan_item.py  task_runtime.py  exec_step.py  event_log.py
│   ├── gate_approval.py  audit_log.py  topic_template.py
├── settings/__init__.py        # DB_URI / SYNC_DB_URI，SQLite 绝对路径
├── core/  routers/  schemas/  repository/  services/
├── db/seed.py                  # B05 独立幂等 seed，不进 migration
└── dependencies.py             # get_session()
```

| 配置项 | 参考实现（`uniStockend`） | v2 落地要求 |
|---|---|---|
| `models/__init__.py` | `class Base(DeclarativeBase)` + `MetaData(naming_convention={pk/uq/ck/fk/idx})`；文件末尾 `from . import user / stock / sign / recharge` | **末尾显式 import 全部 11 个 model**，否则 `Base.metadata` 收不到表，autogenerate 会生成空迁移或误判为「删除全部表」；同文件承载 `create_async_engine` / `AsyncSessionFactory` |
| `alembic/env.py` | `from models import Base`；`target_metadata = Base.metadata`；`settings.DB_URI` → `config.set_main_option("sqlalchemy.url", ...)`；`async_engine_from_config(..., poolclass=pool.NullPool)` + `connection.run_sync(do_run_migrations)`；offline / online 双分支 | 同构；`do_run_migrations` 的 `context.configure` **必须传 `target_metadata`**；补强项见 9.3.3 |
| `alembic.ini` | `script_location = alembic`、`prepend_sys_path = .`、`version_path_separator = os`，**不写 `sqlalchemy.url`** | 同构；URL 只由 `env.py` 从 `settings.DB_URI` 注入，避免 `.env` 与 ini 形成两个事实源 |
| `alembic/script.py.mako` | 默认模板，`upgrade()` / `downgrade()` + `${upgrades}` / `${downgrades}` | 保留默认模板，**不改成手写 DDL 模板**；生成物自带 `### commands auto generated by Alembic - please adjust! ###` |
| `settings.DB_URI` | `sqlite+aiosqlite:///{root_dir}/us_stocks_data.db`；`SYNC_DB_URI` 指向同一文件 | 同构为 `sqlite+aiosqlite:///{backend_dir}/mission.db`（`backend_dir` = 后端根 `backend/`，DB 不落项目根 `mission/`；见 9.5 ⑤）；**DB 文件名与绝对路径 ⑤ 已落地（`backend/mission.db`，见 9.5 ⑤ 与口径修正登记）** |
| 生成物形态 | `6990f368caf3_init.py` 内 `op.create_table(...)` / `sa.Column(...)` / `op.f('pk_*')` 全部由 Alembic 渲染 | v2 初始迁移同样是 autogenerate 产物，**人工只复核不重写建表段** |

**参考版本（`uniStockend/requirements.txt`，历史参考值，已被 10.3 与 `backend/pyproject.toml` 实测值取代，不视为本项目已锁定）**：`sqlalchemy[asyncio]==2.0.45`、`aiosqlite==0.21.0`、`alembic==1.13.2`、`pydantic==2.12.5`、`fastapi[standard]`、`uvicorn[standard]`（后两项未锁版本）。

#### 9.3.3 autogenerate 相对参考配置需补强 / 已知不覆盖项（评审要点）

| 项 | 参考现状 | v2 要求 | 理由 |
|---|---|---|---|
| `render_as_batch=True` | `context.configure` 未开 | offline / online **两处都补** | SQLite 不支持 `ALTER`，改列 / 删约束需 batch 重建表，否则生成的 `op.alter_column` 不可执行 |
| `compare_type=True` / `compare_server_default=True` | 未开 | 补 | 让列类型与默认值漂移可被 autogenerate 检出 |
| `CheckConstraint` 显式命名 | naming_convention 为 `ck_%(table_name)s_%(constraint_name)s` | **全部 CHECK 显式给 `name=`** | 匿名约束无法渲染 `%(constraint_name)s`，autogenerate 会报错 |
| 索引命名键 | 参考写 `"idx"` | 确认是否对齐 SQLAlchemy 2.0 标准键 `"ix"` | 键名不匹配时索引名回落默认 `ix_*`，命名约定不接管（9.5 ⑦ 已确认，采用标准 `ix`） |
| `CREATE TRIGGER` / seed / 部分 CHECK 变更 | autogenerate **不覆盖** | 触发器改应用层保证；seed 走独立脚本 | 保持「建表唯一来源 = ORM metadata」不被额外 DDL 破坏（见 9.3.5 / 9.3.6） |

#### 9.3.4 字段契约（ORM model 的设计输入，**不是 DDL**）

以下描述的是 `mapped_column` / `Mapped` 声明与约束语义；实际 SQL 由 Alembic 生成。布尔用 `Integer` + `CheckConstraint(..., name=...)`（0/1），时间用 ISO 8601 `Text`，JSON 用 `Text` + JSON 校验（SQLite 无原生类型）。

**A · 议题与静态数据**

| 表 / model py | 字段契约（列 : 类型 / 约束） | 约束与索引 |
|---|---|---|
| `mission` / `mission.py` | `id` PK Int；`topic` / `budget` / `deadline` Text NN；`forbid` Text；`roles_json` JSON-Text NN；`stage` / `max_stage` Int NN（默认 1，1–5）；`clock` Int NN（默认 542）；`exec_step` Int NN（默认 0，0–8）；`seq` Int NN；`gate_open` / `gate_done` / `gate_manual` / `verified` / `auto` / `auto_running` / `auto_paused_by_gate` Bool-Int NN（默认 0）；`auto_steps` Int NN；`created_at` / `updated_at` Text NN | `CHECK stage<=max_stage`；1:1 被 `mission_consensus` 引用 |
| `registry_item` / `registry_item.py` | `id` PK Int；`kind` Text NN（9 类）；`code` / `name` Text NN；`extra_json` JSON-Text；`sort_order` Int NN | `UNIQUE(kind, code)` |
| `discussion_item` / `discussion_item.py` | `id` PK Int；`mission_id` FK→mission NN；`tm` / `role_code` / `stance` / `text` Text NN；`sort_order` Int NN | `FK ON DELETE CASCADE`；`UNIQUE(mission_id, sort_order)` |
| `mission_consensus` / `mission_consensus.py` | `mission_id` PK + FK→mission；`text` Text NN；`role_count` / `agreement_pct` / `rounds` Int NN | `FK ON DELETE CASCADE`；`role_count` 随角色数变化，另两项为显示固定值（`prd.md` 2.3） |
| `topic_template` / `topic_template.py` | `id` PK Int；`code` Text NN UNIQUE；`title` / `topic` / `budget` / `deadline` Text NN；`forbid` Text；`roles_json` JSON-Text NN；`is_enabled` Bool-Int NN；`updated_at` Text NN | `UNIQUE(code)`；`INDEX(is_enabled, code)` |

**B · 计划与执行**

| 表 / model py | 字段契约（列 : 类型 / 约束） | 约束与索引 |
|---|---|---|
| `plan_item` / `plan_item.py` | `id` PK Int；`mission_id` FK→mission NN；`code` / `seq` / `title` / `type` / `deps_json` / `dod` / `level` / `agent` / `fail_strategy` NN；`is_parallel` / `is_on` Bool-Int NN | `FK CASCADE`；`UNIQUE(mission_id, code)` / `UNIQUE(mission_id, seq)`；`CHECK type/level/agent/fail_strategy` 枚举；`INDEX(mission_id, seq)` |
| `task_runtime` / `task_runtime.py` | `id` PK Int；`mission_id` / `plan_item_id` FK NN；`status` Text NN（7 种）；`progress` Int NN（0–100）；`note` Text；`out_count` Int NN；`updated_at` Text NN | 双 `FK CASCADE`；`UNIQUE(mission_id, plan_item_id)`；`CHECK status` |
| `exec_step` / `exec_step.py` | `id` PK Int；`mission_id` FK NN；`step_no` Int NN（1–8）；`kind` Text NN；`log_text` Text NN；`gate` Text（可空）；`upd_json` JSON-Text；**`alt_kind` / `alt_log_text`**（FR-13 白名单例外） | `FK CASCADE`；`UNIQUE(mission_id, step_no)`；`CHECK kind` |

**C · 事件与审计**

| 表 / model py | 字段契约（列 : 类型 / 约束） | 约束与索引 |
|---|---|---|
| `event_log` / `event_log.py` | `id` PK Int；`mission_id` FK NN；`seq` / `tm` / `kind` / `tx` / `created_at` NN | `FK CASCADE`；`UNIQUE(mission_id, seq)`；`INDEX(mission_id, seq)`；`CHECK kind` |
| `gate_approval` / `gate_approval.py` | `id` PK Int；`mission_id` FK NN；`plan_item_code` / `level` / `impact_scope` / `dod_snapshot` / `dep_state` / `decision` / `decided_at` NN；`actor_ref` / `reason` / `revoked_at` 可空 | `FK CASCADE`；`CHECK decision`（approved/rejected/cancelled/reopened/revoked）；`INDEX(mission_id, decided_at)` |
| `audit_log` / `audit_log.py` | `id` PK Int；`mission_id` FK（可空，`ON DELETE RESTRICT`）；`action` / `target_type` / `occurred_at` NN；`target_id` / `before_json` / `after_json` / `actor_ref` / `request_id` 可空 | `INDEX(mission_id, occurred_at)`；**append-only 由应用层保证，不建数据库触发器** |

> **字段名映射**（避免与前端契约判为漂移）：`plan_item.is_on` ≡ 前端 `on`；`is_parallel` ≡ `parallel`；`fail_strategy` ≡ `fail`；`task_runtime.out_count` ≡ `out`；`plan_item.level` 沿用前端字段名，存 `read/sandbox/external`。**seed 数据不在 model 定义里硬编码**，由 B05 独立脚本写入，避免与 `prd.md` 第 2 节形成两个事实源。

#### 9.3.5 关键约束清单（ORM 声明 vs 应用层，评审逐条签字）

| 约束 | 对象 | 落地方式 |
|---|---|---|
| PK / FK / UNIQUE / CHECK / INDEX | 11 张表 | **ORM `mapped_column` / `ForeignKey` / `CheckConstraint(name=...)` / `Index` 声明 → autogenerate 生成** |
| 外键级联删除 | 各子表 `mission_id` | `ForeignKey(..., ondelete='CASCADE')` + `PRAGMA foreign_keys=ON`（B02） |
| `audit_log` append-only | `AuditLog` | **应用层**：B04 不暴露 update/delete 方法、B09 只做 INSERT、B11 断言禁改禁删；**不写 `CREATE TRIGGER`**（autogenerate 不覆盖，9.5 ⑨ 已落地） |
| STEP 7 白名单例外 | `exec_step.alt_log_text` / `alt_kind` | B05 seed 两条日志入库，B08 在 `gate_done=0` 或 `escalated` 时条件读取；FR-13 / BR-13 红线不绕过 |
| `gateDone` 授权拦截 | `mission` / `task_runtime` | B08 服务端复刻，**不得只放前端** |
| seed 幂等 | 事实基线 | B05 独立脚本按主键 upsert，不进 migration |
| schema 零漂移 | `Base.metadata` ↔ DB | B11 `alembic check` + 改字段重跑 `--autogenerate` 只出预期 diff |

#### 9.3.6 生成流程与硬禁令

**流程**（命令由 Joe 在原生终端执行；本会话不装依赖、不起常驻进程）：

1. 写完 11 个 `models/<表名>.py`，并在 `models/__init__.py` 末尾显式 import 全部 11 个。
2. 按 9.3.2 / 9.3.3 配好 `alembic.ini` / `alembic/env.py` / `script.py.mako`，`settings.DB_URI` 指向 SQLite 文件。
3. `alembic revision --autogenerate -m "init mission control schema"` → 生成 `alembic/versions/<rev>_init_*.py`。
4. **人工复核**生成的迁移（Alembic 模板自带 `please adjust!`）：确认 11 张表、约束、索引齐全，无遗漏、无多表。
5. `alembic upgrade head` → SQLite 建表完成；`alembic_version` 由框架写入。
6. 执行 B05 独立幂等 seed 脚本（不含任何建表语句）。
7. B11：`alembic check` 零漂移 + `upgrade` / `downgrade` / `upgrade` 往返回归。

**硬禁令（违反即判 B03 不通过）**：

- 禁止手写 `CREATE TABLE`、禁止在 migration 里手写 `op.create_table()` 或 `sa.Column()` 建表段、禁止 `op.execute("CREATE TABLE ...")`。
- 禁止 `Base.metadata.create_all()`（`uniStockend` 未用；ADR-012 指定 Alembic 为唯一 schema 来源）。
- 禁止把 seed 数据写进 migration 的 schema 段；seed 与 schema 分离。
- 禁止用数据库触发器实现 append-only（autogenerate 不覆盖）；如需数据库级强制，须另开 ADR 并在 migration 中显式登记该例外（9.5 ⑨ 已落地）。
- 禁止在 `models/` 放与表名不同名的 model 文件，或让多个表共用同一个 `.py`（本次要求 1:1）。

#### 9.3.7 迁移产物与任务映射

| 产物 | 生成方式 | 对应任务 | 回滚 |
|---|---|---|---|
| `alembic/versions/<rev>_init_*.py`（11 张表 + 索引 + CHECK/FK） | `alembic revision --autogenerate`，**唯一建表来源** | B03 / B04 | Alembic 生成的 `downgrade()` 逆序 `op.drop_table` |
| `alembic_version` | Alembic 框架自动创建维护，不写 model、不写 DDL | B03 | 框架自管 |
| 事实基线 seed | `db/seed.py` 独立幂等脚本，**不进 migration** | B05 | 按 seed 主键精确删除，不清全表 |

| DDL 产物 | model 定义 | autogenerate | seed | 运行时写入 |
|---|---|---|---|---|
| 全部 11 张表 | B04 | B03 | B05 | B07 / B08 / B09 |
| `exec_step.alt_log_text` 白名单例外 | B04 | B03 | B05 | B08 条件读取 |
| `audit_log` append-only | B04（不暴露改删） | B03（不生成触发器） | — | B09 只 INSERT + B11 断言 |

---

### 9.4 本节 Non-goals（v2 草案同样要防范围蔓延）

- 不建 `users` / `sessions` / `auth_*` 表：`prd.md` Out of Scope 3 延续；`actor_ref` 仅为占位，鉴权方案 ADR-012 未指定。
- 不建多议题列表 / 归档 / 检索 / 历史回放服务：**D3 否决在 v2 仍生效**；`mission` 表是服务端事实源的单议题，不提供列表端点。
- 不建前端状态快照表：刷新对账由 B07 重组实现，避免 `arch.md` 第 14 节「token / 状态双写」教训。
- **不手写任何建表 DDL**：不用 `CREATE TABLE` / `op.create_table` / `Base.metadata.create_all()` / `op.execute("CREATE TABLE ...")`；SQLite 建表唯一来源 = ORM metadata 经 `revision --autogenerate` 生成的迁移。
- **不用数据库触发器实现 append-only**：autogenerate 不覆盖，改由应用层 + B11 断言保证。
- 不改动 v1 的 21 个 `.vue` 集合、不引入 `vue-router` / ECharts / 图标包、不重设计视觉。
- 不在 SQLite 或前端 `.env` 存密钥、凭证、LLM API key。
- 不装依赖、不启动 dev server / uvicorn 或任何常驻进程、不做真机渲染；命令由 Joe 在原生终端执行。
- 不生成前后对照稿、截图对或过程记录文档。
- 不做多实例部署与 SQLite 并发写：单进程 + WAL，并发写与多实例列为 v2 非目标（9.5 ⑤ 已拍板）。

---

### 9.5 十项决策已按建议默认拍板（Joe 2026-11-11 17:39 · 结论与落地状态逐项见下表，**本节不再列为待拍板**）

| # | 决策项 | 判据 | 已确认结论（= 原建议默认） | 落地状态 / 位置 |
|---|---|---|---|---|
| ① | HTTP adapter 用原生 `fetch` 还是 `axios` | v1 非目标明令「不引入 axios」，而 `arch.md:262` 只说 D1 通过后新增 HTTP adapter，未指定选型；v2 若不显式豁免会构成事实源冲突 | **原生 `fetch`**，在 `arch.md:262` 登记 v2 豁免，不改 v1 条款 | **已落地**：9.1 F01 行改为原生 `fetch`；`arch.md:262` 的 v2 豁免登记随 ⑥ 的 v0.9 一并落地，v1「不引入 axios」条款不改 |
| ② | Python 与 FastAPI / SQLAlchemy / Alembic / uvicorn 精确版本 | ADR-012 只锁组件、未锁版本；B01 是唯一交付依赖清单的任务，不锁版本会重演 T01 的 P1「缺版本事实源」 | 直接采用 9.3.2 列出的 `uniStockend/requirements.txt` 参考值，并把 `fastapi[standard]` / `uvicorn[standard]` 补上精确版本后写进 `pyproject.toml` 与 ADR | **已落地**：`backend/pyproject.toml` 锁定 7 项版本（第 10.3 节）；写进 ADR 随 ⑥ 的 v0.9 落地 |
| ③ | `actor_ref` 取值与鉴权方案 | 审计日志与可撤销都需要操作者标识，但用户体系属 Out of Scope 3、鉴权属 ADR-012 未指定 | 先用**会话级匿名标识 + 服务端签发**，不建用户表；产品化时另开 ADR | **已确认**：会话级匿名标识 + 服务端签发；`actor_ref` 保持占位，不建 `users` / `auth_*` 表，产品化另开 ADR |
| ④ | 真实副作用清单与 LLM 服务边界 | B10 是最高风险项；ADR-012 列为未指定且不得推断 | 立项前列清单（发布 / 通知 / 写库 / 外部 API 调用逐项），逐项给授权与撤销路径 | **已落地（评审输入）**：四类副作用逐项授权 / 审计 / 可撤销路径见第 10.2 节；ADR-012「不得推断」边界不因本节改写 |
| ⑤ | 部署形态、SQLite 文件名与绝对路径、单文件备份与并发写边界 | ADR-012 未指定；SQLite 写并发有限，长任务下会影响 D2 对账语义 | **`mission.db` 放后端根 `backend/` 下**（`backend/mission.db`，不落项目根 `mission/`；同 `uniStockend` 口径）；单进程 + WAL；并发写与多实例列为 v2 非目标。**三层根口径（Joe 2026-11-11 19:07 拍板，全文唯一事实源）**：`mission/` = 整个项目根、`frontend/` = 前端根、`backend/` = 后端根；凡「项目根 / 工作区根」均按此解释，后端交付路径一律相对 `backend/` | **已落地**：`settings/__init__.py` 默认 `backend/mission.db` + WAL，`backend_dir` = 后端根、`repo_root` = 项目根，`.env` 亦锚定 `backend/.env`；并发写 / 多实例已补进 9.4 非目标 |
| ⑥ | 本节评审通过后是否升三份基线到 v0.9 并重走独立评审链 | 不升版会让表结构与接口契约只存在于 `A-PLAN.md`，与 ADR-012「表结构未指定」并存，形成两套事实 | **要升版 + 另出针对 v0.9 的独立评审报告**；ADR-012 的「数据表结构未指定」边界须同步改写 | **已拍板「要升版」**；执行时点 = 第 9 节单独评审通过后（第 10.4 节），本轮不提前升 v0.9、不自证通过 |
| ⑦ | 11 张表的粒度、字典表外键取舍、索引命名键 `idx` vs `ix` | 9.3.3 指出参考配置的索引命名键与 SQLAlchemy 2.0 标准键不一致；9.3.2 刻意不建复合外键、不建状态快照表，属工程取舍而非遗漏 | 保持 11 表 1:1 粒度；索引键对齐标准 `ix`；若要求强一致，改为 `(kind, code)` 复合 FK 并复核 B04 | **已落地**：11 表 1:1 + 标准 `ix`，见 `models/` 11 个同名 py 与 `__init__.py`；不建 `(kind, code)` 复合 FK |
| ⑧ | 本节是否与 `review-A-PLAN-v1.0.md` 的 3 项 P1 一并复核 | 3 项 P1 仍未闭环，本文件不升 v1.1；两处修订叠在同一版会让评审边界模糊 | **先闭环 3 项 P1 出 v1.1，再单独评审第 9 节**，或由 Joe 明确合并评审 | **第一步已完成**：3 项 P1 闭环出 v1.1（第 10.1 节）；第二步「单独评审第 9 节」排在第 10.4 节 |
| ⑨ | `audit_log` append-only 只靠应用层是否够 | 数据库触发器无法由 autogenerate 生成；若要求 DB 级强制，须在 migration 里用手写 `op.execute` 开例外，与「完全 autogenerate」冲突 | **应用层保证 + B11 断言**；产品化上多实例时另开 ADR 评估 DB 级强制 | **已落地**：`audit_log.py` 应用层保证、无触发器；B11「禁改禁删断言」保留在 9.2 |
| ⑩ | seed 走独立脚本而不走 migration 是否接受 | 保持「schema 由 autogenerate 独占、数据由脚本负责」；但 seed 会失去版本化追溯 | 接受独立幂等脚本；若需版本化，另用 `alembic revision -m`（**不含 autogenerate、不含建表**）登记数据变更 | **已确认**：seed 走 `db/seed.py` 独立幂等脚本、不进 migration；脚本本体属 B05，已于 2026-11-12 立项授权排期并写码跑通 |

---

### 9.6 本节证据索引

| 事项 | 位置 |
|---|---|
| 事实基线（议题 / 枚举 / 发言 / P1–P5 / EXEC_STEPS / 自动链 14 步） | `prd.md` 第 2.1–2.6 节 |
| 状态模型与三台状态机 | `arch.md` 5.1 / 5.2 / 5.3 |
| Repository 契约、响应归一化、错误模型、HTTP adapter 预留 | `arch.md` 7.1（`:245-263`） |
| dev proxy 与 `.env` 预留 | `arch.md` 8（`:294-295`） |
| 后端技术架构与「未指定项不得推断」边界 | `arch.md` 第 17 节 ADR-012 |
| **Alembic 参考配置（只读参考，不复制）** | `/Users/joe/Documents/pythonProject/uniStockend/alembic/env.py`、`alembic/script.py.mako`；同项目 `alembic.ini` / `models/__init__.py` / `settings/__init__.py` / `requirements.txt` / `alembic/versions/6990f368caf3_init.py` |
| v2 四项决策与 D3 否决 | 本文第 0.1 节 / 第 6 节 |
| Gate 2 合规红线 | `prd.md` FR-13 / BR-13 / 验收组 G；`arch.md:369` |
| 关闭口径 | 本节不自证；以 Joe 人审与后续独立评审报告判定 |

---

## 10. 9.5 默认建议落地记录（Joe 2026-11-11 17:39 拍板）

> **状态**：本节是**决策落地与复核索引，不是新的评审结论**。9.5 十项由 Joe 一次性按「建议默认」全部确认；第 9 节 v2 已于 2026-11-12 经立项授权批准（首批切片 B03+B05+B06+B07 排期），**本节不自证关闭**，关闭状态以 Joe 人审与 v0.9 独立评审报告判定。三份基线已升 v0.9（2026-11-12 立项授权）。

### 10.1 ⑧ 第一步：3 项 P1 闭环 → v1.1（逐条可复核）

| P1 | `review-A-PLAN-v1.0.md` 指认 | v1.1 落点 | 复核判据 |
|---|---|---|---|
| P1-1 原型路径基准 | `../../mission-control.html`（相对 `docs/`）解析到 `mission/mission-control.html`，**不存在**；可用的是 `../mission-control.html`（frontend 根，976 行）。三份基线的 `../../` 是旧工作区口径 | 头部「上游输入」与第 1 节 `design-A.html` 行同改 `../mission-control.html`；登记「旧工作区口径不混用」+「不得误用 `mission-control.pre-auto.html`（823 行）」 | `docs/../mission-control.html` 存在且 976 行；三份基线 `../../` 逐字未改（0.3 非目标） |
| P1-2 T01 版本事实源 | 第 1 节 `arch.md` 摘录漏**第 2 节技术栈锁定**，T01 拿不到精确版本与 `@vitest/coverage-v8` 等 devDeps，而 DoD 要求 v8 + 100% 阈值 | 第 1 节 `arch.md` 行补「第 2 节技术栈锁定（含精确版本与 devDeps 版本系）」并标为 **T01 取版的唯一事实源**；T01 DoD 补「精确版本与 devDeps 以 `arch.md` 第 2 节为准，不自行选版」 | 输入清单 ↔ T01 DoD 双向可指认；不再出现「只按目录树取约束」的取材口径 |
| P1-3 P2 #3 方案 ② | 方案 ② `fileURLToPath` 与 `design.md:438` / `arch.md:361` / T14 DoD 写死的 `import.meta.dirname` 冲突；0.3 禁改基线、0.1 要求停下来找 Joe | T01 定 **① `engines.node >= 20.11` 为默认**并写「本机与 CI 均以此为前提」；② 降级为「Joe 明确签字 + 另记 ADR + 同步登记两条基线条款例外」；T14 固定 `import.meta.dirname`；T16 补「路径写法逐字一致」自查 | `design.md:438` / `arch.md:361` / T14 / T16 四处写法一致；T01 不再有「二选一必做其一」的开放表述 |

> 6 项 P2 按 `review-A-PLAN-v1.0.md` 第五节仍随 CODE 阶段原子任务与提交前自查闭环，**不作为放行前置条件**；本文件不自行宣布放行 CODE，需 Joe 逐条人审指认。

### 10.2 ④ 真实副作用清单（B10 前置，v2 立项前逐项签字）

> 本表于 2026-11-12 经 `signoff-b10-sideeffects-adr.md` **签字批准为 v2 立项前置**（四类副作用授权/审计/撤销框架获准）。ADR-012 仍把「真实副作用清单、鉴权与审计日志方案」列为未指定且不得推断，本节**不构成对 ADR-012 的修订**；B10 仍为最高风险项，具体落地须按本表框架 + §5 F04 可用性测试前置执行。

| 类别 | 具体动作（v2 语境） | 授权前置 | 审计 | 可撤销路径 | 合规标注 |
|---|---|---|---|---|---|
| 发布 | P5「落地页文案与发布」（`level='external'`）对外发布 | Gate 2 决策行 `gate_approval.decision='approved'` 且 `mission.gate_done=1`；`gate_done=0` 或任务 `escalated` 时按 FR-13 / BR-13 只跳过该任务 `upd` 项 | `audit_log` 追加 `before_json` / `after_json` / `request_id` / `actor_ref`；`event_log` 按 STEP 7 白名单例外条件化 | 新增 `decision='revoked'` 决策行（不改历史行）+ 回写任务状态与日志 + 发布产物下线 | 对外内容审核；涉及个人信息时按个人信息保护法 / GDPR 给出告知与留存说明（F09 / B13） |
| 通知 | 邮件 / IM / Webhook 推送执行结果与告警 | 按目标通道**逐项**授权，不因「已授权发布」自动覆盖 | 同上，记录通道与收件目标 | 撤回通知 + 补发更正通知；失败走 `retryable` 三级处置 | 收件人个人信息最小化、留存期限 |
| 写库 | 议题状态、计划、事件、审批决策落库（D2 服务端事实源） | **内部副作用，不进 Gate 2**；但须在单事务内、`request_id` 可追溯，且遵守「服务端为唯一事实源、不落前端快照」 | `audit_log` 只追加；`gate_approval` / `event_log` 不改历史行 | 事务回滚或补偿写，**禁止物理删除历史行** | 单文件备份边界与留存期限（⑤ 已落地；`actor_ref` 取会话级匿名标识 + 服务端签发，③ 已于 sign-off 确认） |
| 外部 API 调用 | LLM 推理、联网检索、第三方数据源（B10 / D4） | 立项前逐项登记 endpoint、数据出域范围与超时 / 重试策略后才授权 | 同上，记录调用目标与结果摘要，**不记 API key** | 调用结果作废 + 重跑；不可撤销项须在授权弹层显式标注并给 `escalated` 兜底 | 个人信息出域、内容合规；**禁止在 SQLite 或前端 `.env` 存密钥与 LLM API key**（9.4） |

### 10.3 ② 精确版本锁定（`backend/pyproject.toml`）

| 组件 | 锁定版本 | 组 / 来源 |
|---|---|---|
| `fastapi[standard]` | `0.141.1` | v2 · conda `agentenv` 实测（Joe 20:18 决策） |
| `uvicorn[standard]` | `0.46.0` | v2 · 同上 |
| `sqlalchemy[asyncio]` | `2.0.49` | v2 · 同上；`uniStockend` 参考值 `2.0.45` 已弃用 |
| `pydantic` | `2.13.4` | v2 · 同上 |
| `python-dotenv` | `1.2.2` | v2 · 同上；`settings/__init__.py` 的 `load_dotenv()` 依赖 |
| `aiosqlite` | `0.22.1` | v2 · 同上；Joe 21:45 告知已安装 |
| `alembic` | `1.20.1` | v2 · 同上；`alembic --version` 已复核 |
| `pytest` | `9.2.0` | v2 · agentenv 实测；`pytest-asyncio` 已安装（1.5.0，2026-11-14 拍板），B11/B08/B09 异步用例可执行 |
| `httpx` | `0.28.1` | v2 · 同上 |
| `pytest-asyncio` | `1.5.0` | v2 · 测试；Joe 2026-11-14 拍板安装，agentenv 实测，`asyncio_mode=auto` 已配（backend/pyproject.toml [tool.pytest.ini_options]） |
| `praisonaiagents` | `1.7.14` | rag · 由 `requirements.txt` 并入，agentenv 实测 |
| `langchain` | `1.3.13` | rag · 同上 |
| `langchain-core` | `1.4.9` | rag · 同上 |
| `langchain-openai` | `1.3.3` | rag · 同上 |
| `langchain-chroma` | `1.1.0` | rag · 同上 |
| `langchain-community` | `0.4.1` | rag · 同上 |
| `langchain-text-splitters` | `1.1.2` | rag · 同上 |
| `openai` | `2.36.0` | rag · 同上 |
| `chromadb` | `1.5.9` | rag · 同上 |
| `pypdf` | `6.14.2` | rag · 同上 |
| `transformers` | `4.57.6` | rag · 同上；锁 4.x（langchain_core 强制 import，macOS 12 torchvision 不可用） |
| `tavily-python` | `0.8.5` | rag · 同上 |
| `streamlit` | `1.57.0` | rag · 同上 |
| `requests` | `2.34.2` | rag · 同上 |

> **诚实性边界**：本表 23 行与唯一事实源 `backend/pyproject.toml`（按 `v2` / `rag` 两组拆分）**全部取自 conda `agentenv` 实测**，PyPI 查询值与 `uniStockend` 参考值已弃用；已用 `tomllib` + `importlib.metadata` 逐项静态核对，0 项不一致。② 的遗留项 `pytest==9.2.0` / `httpx==0.28.1` / `pytest-asyncio==1.5.0` 已锁定（`pytest-asyncio` 由 Joe 2026-11-14 拍板安装，agentenv 实测 1.5.0，B11/B08/B09 异步用例可执行）。2026-11-12 已按 v2 立项总授权 2.2 执行：`requires-python` 收紧到 `>=3.12`、依赖按 `[project.optional-dependencies]` 拆 `v2` / `rag` 两组、本表同步扩至 24 项、精确版本已写进 ADR-012（arch.md 第 17 节 v0.9 登记）。但**版本一致 ≠ 兼容性验证**：本轮未执行 `pip install`、未跑依赖解析、未跑测试；Joe 在原生终端安装（`.[v2]` / `.[rag]`）时若出现解析冲突，以实际结果为准并回写本表与 ADR-012。

### 10.4 后续执行时点（按 ⑧ / ⑥ 默认建议的顺序，本轮不越位）

1. **第 9 节单独评审**（⑧ 第二步）：需一份独立评审报告，评审对象为 9.1–9.6 全节 + 已落地的 `backend/` 骨架 + 本节 9.5 决策记录；**不由本会话自评自审**。
2. **评审通过后升三份基线 v0.9**（⑥ 已拍板「要升版」）：`prd.md` / `design.md` / `arch.md` 头部与变更记录同版；**改写 ADR-012「数据表结构未指定」边界**、登记 ② 的精确版本与 ③ 的鉴权口径；① 的 `arch.md:262` v2 `fetch` 豁免登记一并落地；另出针对 v0.9 的独立评审报告。
3. **3 项 P1 闭环复核**：由 Joe 人审逐条指认 10.1 节，`review-A-PLAN-v1.0.md` 自行判定；本文件不自证放行 CODE。
4. **首批切片 B03+B05+B06+B07 均已落地**：B03（autogenerate 建 11 表）+ B05（seed 跑通）+ B06（`app/api/v1/templates.py`）+ B07（`app/api/v1/mission.py` 含重组对账 / 乐观锁 / 事件追加）；三件套经 `fastapi.testclient` 进程内冒烟全绿、真实 `mission.db` 已清理无污染；B08–B13 / F01–F09 当时仍为后续迭代草案、未排期，不因本节或 `backend/` 骨架的存在变为 CODE 执行依据（**本条为 2026-11-12 历史快照；2026-11-13 21:31 Joe 已把 B08/B09 + F01–F08 转排期，B10–B13 / F09 仍冻结，见文末同批拍板登记**）。

> **2026-11-12 立项授权 override 说明**：review-v2 原结论为「维持草案、不建议此刻批准」，但 Joe 经 `signoff-v2-initiation.md` 主动立项授权批准（按推荐默认），override 该结论。因此 1、2 即时执行：第 9 节单独评审以「v0.9 独立评审报告」形式补做（门禁 03，由未参与本会话的独立人复核，不由本会话自评）；v0.9 升版即日起执行（见下方更新）。批准 ≠ 自评通过：B08+ 条目仍须随后续迭代评审推进，v0.9 独立评审报告未产出前，v0.9 状态保持「待评审」。

---

## 口径修正登记（v1.1 口径修正，未升版 · Joe 2026-11-11 19:07 拍板）

- **三层根口径（全文唯一事实源）**：`mission/` = 整个项目根、`frontend/` = 前端根、`backend/` = 后端根。
- **9.5 ⑤ 决策修正**：SQLite 文件 `mission.db` 由「放项目根」改为**放后端根 `backend/` 下**，与已落地的 `settings.DB_URI` 一致；`.env` 同在 `backend/`。
- 同步同行替换 6 处（`:6` / `:57` / `:272` / `:317` / `:344` / `:462`）：头部上游输入、第 1 节原型路径说明、B01 DoD、9.3.2 目录布局说明与配置对照表、9.5 ⑤ 结论与落地状态列；**均为同行替换，无插行**，前 533 行行号零漂移，`review-v0.8.md` / `review-A-PLAN-v1.0.md` 的既有引用行号继续命中。
- 本节置于文末，不推高变更记录第 206–212 行与第 9 / 10 节行号；后端源码运行逻辑零改动；**不自证放行 CODE**；第 9 节 v2 已于 2026-11-12 立项授权批准（首批切片排期）。三份基线 v0.9 升版见第 10.4 节。
---

## 依赖版本口径同步登记（v1.1 口径修正，未升版 · Joe 2026-11-11 22:28 授权）

- **授权范围**：仅同步第 10.3 节「② 精确版本锁定」的 7 行表格与 `:524` 诚实性边界段；三份基线、两份评审报告、后端源码零改动。
- **事实源变更**：版本由「PyPI 官方查询值 + `uniStockend` 参考值」改为 conda `agentenv` 实测值，唯一事实源为 `backend/pyproject.toml`。8 处均为同行替换、无插行，前 542 行行号零漂移，`review-v0.8.md` / `review-A-PLAN-v1.0.md` 的既有引用行号继续命中。
- **② 遗留项闭环**：`pytest` / `httpx` / `pytest-asyncio` 精确版本已锁定（`pytest-asyncio 1.5.0`，Joe 2026-11-14 拍板安装，agentenv 实测）；`aiosqlite 0.22.1` / `alembic 1.20.1` 为 21:45 安装后实测值。
- **未越界声明**：仅做静态核对与 `alembic --version`，**未 `pip install`、未跑依赖解析、未执行 `--autogenerate`、未跑测试**；第 9 节 v2 已批准立项（首批切片排期），Gate 2 不触发任何真实副作用。
- `:347` 的 `uniStockend` 参考版本行属 9.3.2 历史记录，不在本次授权范围，保留原文；② 的取值以 10.3 与 `backend/pyproject.toml` 为准。
- 不升 v1.2、不自证放行 CODE；本登记置于文末，不推高变更记录第 206–212 行与第 9 / 10 节行号。

---

## 立项补充登记 · v2 首批用户价值切片与评审前置条件闭合（2026-11-12，Joe 要求推进 v2 立项）

> 本登记置于文末，**不推高变更记录第 206–212 行与第 9 / 10 节行号**；为「定义 v2 首批用户价值切片（review-v2 第 4 节前置条件之三）」的补充落点；v2 已于 2026-11-12 立项授权批准，首批切片 B03+B05+B06+B07 进入排期。

### v2 首批用户价值切片（最小可交付，对应 P0-1 实证）

| 切片项 | 任务 | 状态（2026-11-12） | 用户可感知价值 |
|---|---|---|---|
| 11 表 schema 建表 | B03（autogenerate） | ✅ 已跑通：`b6b92619cbcd_initial_schema.py`；`alembic check` 零漂移；upgrade/downgrade 往返全绿 | 服务端数据模型就绪 |
| 事实基线种子 | B05（`db/seed.py`） | ✅ 已写码 + 已跑通：61 行（mission 1 / registry 42 / discussion 4 / consensus 1 / plan 5 / exec 8），与 `prd.md` 第 2 节逐字一致；幂等可重跑 | 产品有初始内容，非空库 |
| D1 只读议题模板接口 | B06 | ✅ 已落地（2026-11-12 代码 + 冒烟） | 前端 F06 可拉取模板填充（`topic_template` 种子已补 1 条 `default`，2026-11-13 验证返回非空，下拉可选） |
| 单议题读写 + 刷新对账 | B07 | ✅ 已落地（2026-11-12 代码 + 冒烟） | **核心切片**：单议题可持久化读写 + 刷新后服务端重组状态（F03） |

- **结论**：v2 首批可交付 = B03 + B05 + B06 + B07（单议题可持久化读写 + 刷新对账），与 review-v2 建议的最小切片一致。B06 / B07 仍属草案，需 v2 立项后进入排期（见 `signoff-v2-initiation.md`）。
- B08–B13 / F01–F09 不在首批切片内，列为 v2 后续迭代。

### v0.9 独立评审待办（门禁 03，2026-11-12 登记）

- **触发**：v2 已于 2026-11-12 经 `signoff-v2-initiation.md` 立项授权批准（override review-v2「维持草案」结论），三份基线已升 v0.9；按 9.5 ⑥ 与门禁 03 原意，**须由未参与本会话的独立人对 v0.9（prd / design / arch + A-PLAN 第 9 节）出具独立评审报告**。
- **范围**：v0.9 全部变更（ADR-012 数据表结构边界改写、① ② ③ 登记、11 张表已建库、B05 seed、首批切片 B03+B05+B06+B07 排期、双运行时边界、依赖拆组）；重点复核 B08+ 条目仍非 CODE 执行依据、F04 可用性测试前置未绕过。
- **结论归属**：v0.9 已于 2026-11-12 经独立评审（`review-v0.9.md`）**附条件通过**，可关闭；条件 1（修正 `signoff-b10-sideeffects-adr.md:48` 陈旧 note）已落实，条件 2（seed 重跑实证）为 Joe 原生终端建议项，非阻塞——其后续实证已落位：`A-PLAN.md:805` B11 护栏含 `alembic check` + seed↔`prd.md §2` 逐字比对、`:253` F08 `test_fixtures_seed_contract.py`、`:1058/:1094` `alembic check` 零漂移。三份基线头部「待 v0.9 独立评审」相应消解。
- **产出物**：`review-v0.9.md`（独立人署名），不由本会话生成。
- **评审输入包**：本会话已生成 `review-v0.9-input-brief.md`（变更清单 + 证据索引 + 闭合核对 + 风险 + 退出标准，结论留白），供独立评审人据此出终稿；该文件明确标注非终稿、不构成通过判定，不违反「终稿不由本会话生成」约束（2026-11-12）。

### review-v2 第 4 节五项前置条件闭合核对

| # | 前置条件 | 状态 | 落点 |
|---|---|---|---|
| 1 | 补轻量用户研究（P0-2） | ✅ 已闭合（2026-11-12 选 A：接受假设驱动 + 登记 Assumption Register + 退出条件④ 到点补研究） | `signoff-v2-user-research.md` |
| 2 | 跑通 B03 autogenerate + B05 seed | ✅ 已闭合（本期） | 见上表 + 10.4 增补登记 |
| 3 | 定义 v2 首批用户价值切片 | ✅ 已闭合（本期） | 见上表 |
| 4 | P1-1 / P1-4 在 B04–B09 带方案 | ✅ 已落地 model 层（走法 C spike：tm CHECK + JSONText） | `review-v2` 附录 A；B06+ 服务层补充 |
| 5 | D4/B10 ADR + 签字 + F04 可用性测试前置 | ✅ ADR 已签（`signoff-b10-sideeffects-adr.md`）；F04 可用性测试为 B10 代码放行前置（非立项阻塞） | 9.5 ④ / 10.2 |

### 新增事项（文档滞后于代码，本期发现，已拍板）

| 事项 | 说明 | 决策落点（2026-11-12 已拍板） |
|---|---|---|
| 双运行时共存 | `backend/` 现寄生第二套 Streamlit agentic-rag 运行时（`app.py` / `agent/` / `rag/` / `eval/` / `utils/`），与 v2 FastAPI 共用 `dependencies.py` 与 `mission.db`；11 张 v2 表目前无任何运行进程在用（orphan）。A-PLAN 9.2 未记录此运行时 | 已拍板：v2 = FastAPI 服务、rag 另立边界（`signoff-v2-initiation.md` 2.1） |
| pyproject 与 10.3 表已同步 | `pyproject.toml` 23 项依赖、版本 `0.2.0`、按 `v2`/`rag` 两组拆分；10.3 表已同步 23 项 | 已拍板：`requires-python` 收紧 `>=3.12` + 拆组（`signoff-v2-initiation.md` 2.2） |
| 首批切片排期授权 | B06 / B07 从草案进入排期 | 已拍板：B03+B05+B06+B07 进排期（`signoff-v2-initiation.md` 2.4） |

---

## 前端页面功能开发落地登记 · T04–T10（2026-11-13 · 继续推进前端页面功能开发）

> 本登记**置于文末，不推高变更记录第 206–212 行与第 9 / 10 节行号**，`review-v0.8.md` / `review-A-PLAN-v1.0.md` / `review-v0.9.md` 既有引用行号继续命中。仅登记落地状态与判据；不产生对照稿、截图对、评审 mockup 或过程记录文档；**不自证放行 CODE 或交付验收**（关闭口径仍按第 4 节由 Joe 判定）。

### 落地范围（v1 纯前端状态机链路，不依赖冻结的 B08–B13 / F01–F09）

| 任务 | 落点 | 判据 |
|---|---|---|
| T04 | `src/domain/state.js` / `engine.js` 新增（`format.js` 已存在） | 纯函数 `applyAction(raw, action, payload)` → `{state, logs:[{kind,tx}], effects:{toast,focus,modal,runner}}`；`AUTO_TOTAL = 3 + EXEC_STEPS.length + 3 = 14`；三道闸门；`reset()` 保留 `auto` / `gateManual`；拒绝 / Escape 路径日志不含「发布完成」；`reopen-gate → approve` 不自动续跑 |
| T05 | `src/stores/mission.js` 重写 | 唯一响应式容器、`dispatch(action,payload)` 单一动作入口；Store 独占 `clock / events / toast / gateModalOpen / gateFocusSeq`，`logs` 统一 `stamp()` 追加；**禁止 token / 状态双写**；保留 B06 `loadTemplates / applyTemplate` 与 B07 `createMission / reconcile`，后端不可达不阻断前端链路 |
| T06 | `src/services/runner.js` / `src/composables/useAutoRunner.js` 新增 | runner 只管 `setTimeout / clearTimeout / autoDelay`（`prefers-reduced-motion` 120ms，否则 620ms）；`bindRunner` 注入避免 Store 反向依赖；`onUnmounted` 清理；`autoWaitGate` 时 `hold-at-gate` 暂停 |
| T07 | C12 `ProgressBar` / C13 `GateModal` / C14 `ToastHost` 新增 + L04 `SvgSymbols` 补图标 | C12 `role=progressbar` + `aria-valuenow/min/max`；C13 `Teleport` + `role=dialog` + `aria-modal` + 焦点困在弹层 + Escape 取消（单点监听、不重复触发）+ R6 不自动聚焦「授权执行」；C14 `role=status` / `aria-live=polite` |
| T08 | L02 `TopBar` / C07 `StageRail` / C02 `ModeBar` / L03 `FleetPanel` / C15 `EventStream` 重写 | 五阶段 `done/active/locked` 按 `maxStage`；点击走 `dispatch('goto',{id})`；事件流倒序 + `info/ok/warn/gate` 语义色（`warn`→`--bad`、`gate`→`--warn`），日志按路径条件化 |
| T09 | C08 `PlanRow`（内嵌 C04）/ C09 `TaskRow` / L05 `OrchestratorHeader` 新增 | 5 项计划契约字段完整、依赖 / DoD / 权限级别 / 失败三级处置可见；「5 项任务、3 项并行」原文保留；`awaiting-reauth` 由 `status==='review' && !gateOpen && !gateDone` 推导，不新增字段 |
| T10 | L06–L10 五阶段视图重写 + `src/App.vue`(L01) | L07 圆桌议事 4 条真实发言 + 共识元数据；L08 Gate 1 计划确认；L09 编排执行 + 失败三级；L10 Gate 3 达成度 / 对照 / 产出物 / 验收；L01 挂载 GateModal / ToastHost / useAutoRunner 并保留 `onMounted(loadTemplates)` |

### FR-13 / Gate 2 合规落地（验收组 G，逐条可核）

- `gateDone=false` 时 `level==='external'` 任务**不得**回写 `done`：`applyWrite()` 跳过并写 `warn`，`execStep++` 不阻断；`sanitizeLogs()` 状态层兜底，未授权路径的「发布完成」替换为「P4 事件字典就绪；P5 未获授权，跳过发布」并降 `kind='warn'`。
- `gateManual=false` 自动模式按预设策略放行 Gate 2 并写审计日志；`gateManual=true` 到 Gate 2 由 `hold-at-gate` 停机，人工 `approve` 补 1 步后续跑。
- Escape `gate-cancel`：关闭弹层、P5 保持 `review 80`、`gateDone=false`、自动运行停机；`reopen-gate → approve` 不自动续跑，须重新点 `auto-run`。
- 失败三级 `retry / reassign / escalate` 均走 dispatch；`escalated` 仍可人工处置，但不再被 EXEC_STEP 自动推进（FR-05 / BR-06）。

### 验证结论（2026-11-13；不装依赖、不起常驻进程、不做真机渲染）

| 手段 | 结果 |
|---|---|
| Node 直跑 `engine.js` 模拟 Store driver：14 步时序 / 三闸门 / 授权·拒绝·Escape·reopen / FR-13 / 失败三级 / reset / BR-01·05·06·11 | `PASS=71 FAIL=0` |
| 静态检查：`node --check` 全 JS、import 可达、Store getter/action 引用、红线扫 `v-html`/硬编码 hex/rgba、关键文件、`.vue`≥21 | `PASS=272 FAIL=0` |
| 真实 `@vue/compiler-sfc` 编译全部 24 个 `.vue`（`parse → compileScript → compileTemplate`） | `PASS=72 FAIL=0` |
| 一次性 `vite build` | `✓ 82 modules transformed`；`JS 132.48 kB / CSS 35.69 kB`；`✓ built in 2.45s`；产物零 `v-html`、零外链静态资源；`dist` 已移出工作区 |

### 未闭合项（如实登记，交 Joe 判定，本轮不擅自返工）

- **T10「21 个 `.vue` 集合相等」未严格闭合**：当前 `src` 实有 **24** 个 `.vue`，比 `design.md` 3.0.1 / `arch.md` 目录树理论 21 个多 `RoleChip.vue`(C03) / `TextInput.vue`(C05) / `Textarea.vue`(C06) 三个首批拆分文件（按基线应内嵌 L06 `Stage01Intake`）。本轮为不破坏已跑通的 Stage01 未回收；是否合并回 L06 或登记文件集合例外，待 Joe 拍板。
- **T11–T16 未落地**：`tests/engine.spec.js`、`tests/components.spec.js`、`tests/fixtures.spec.js`（V8）、`scripts/check-tokens.mjs`、V4/V6/V9 人工走查、`npm install → test → build` 提交前自查。四项退出条件中的「14 步自动链 / 拒绝路径 / 授权拦截 Vitest 断言 100% 分支覆盖」因此**未判定**，按第 4 节关闭口径，**v1 不自证交付验收通过**。
- **浏览器端真实交互 / 样式走查未在本环境执行**：页面风格、六临界宽度 1081/1080/901/900/641/640、对比度、全局焦点环与输入框例外、GateModal 键盘全链路，须 Joe 在原生终端 `npm run dev` + `uvicorn` 下确认。
- B08–B13 / F01–F09 仍为 v2 后续迭代草案 / 冻结范围；本轮前端链路不依赖它们。第 0.1 节 v1 行 D1–D4 全否、档 2 单 Agent、Gate 2 模拟执行与「零真实外部副作用」红线均不变。（**本条为 T04–T10 落地时点快照；2026-11-13 21:31 已由文末同批拍板登记 override：B08/B09 + F01–F08 转排期，B10–B13 / F09 仍冻结**）

---

## 修复后复验登记 · 验收意见 B/C/A（2026-11-13 · 根据测验意见，修复调整）

> 同样置于文末，不推高前部变更记录与第 9 / 10 节行号。仅登记修复与复验状态；**不自证放行 CODE 或交付验收**，关闭口径仍按第 4 节由 Joe 判定。证据详见 `docs/acceptance-v1-frontend.md` §8（复验结论登记在原报告文末，未新建对照稿）。

| 项 | 处置 | 复验 |
|---|---|---|
| V3① `24 vs 21` / 3 个孤儿 | C03/C05/C06 内联回 L06 `Stage01Intake.vue`，独立文件移出 `src` | `src` 实有 **21** 个 `.vue`，集合相等、无孤儿；21 个 SFC 真编译全过 |
| V2③ 组件内 6 处 `#fff` | 统一 `var(--surface)`；`RoleChip.vue:73` 随内联消解 | 组件内 `#fff` **0**；产物集合外 hex **0 种** |
| V2② `tokens.scss` 逐字节漂移 | `rgba()` / `cubic-bezier()` / 阴影串改紧凑写法（视觉等价） | `scripts/check-tokens.mjs` **74/0** |
| 验证基建整体缺失 | 补 6 个 devDep + `vitest.config.js`（四项阈值 100）+ 3 个 spec + `check-tokens.mjs` + `.eslintrc.cjs` | 代码资产已交付；**Vitest 正式门禁未执行** |
| T11–T16 | 三个 spec 与 token 机检执行者已落地；V4/V6/V9 人审、`npm install→test→build` 未做 | 验收断言 **109/0**；离线 spec **87/0**；组件静态契约 **31/0**；`vite build` ✓ 76 modules；产物三项红线 PASS |

**仍未闭合**：`npm install` / `npm run test` / `test:coverage` / `lint` 须 Joe 原生终端执行（内嵌 shell 代理污染会产出空壳包 / `Invalid Version`）；V1 100% 分支覆盖与退出条件② 仍「未测」（≠ 未命中）；C01–C15 五态未真实 mount 判定；V4–V7 / V9 真机走查未做；`prd.md` §9 人审点表待 Joe 结论后回填；Dart Sass `legacy-js-api` 弃用警告（非阻塞）。B08–B13 / F01–F09 冻结范围不变（**该句为 2026-11-13 修复复验时点快照，已被下方同批拍板登记 override**）。

---

## 同批拍板登记 · 2026-11-13 21:31（方案 ② ADR / B08+B09 转排期 / 真机走查时点）

> 置于文末，不推高前部变更记录与第 9 / 10 节行号。上部 §0.3 / §9.1.2 / §9.2 / §10.4 已做**行内替换**（行数不变），保持文档内部口径一致。本登记**不自证放行 v1 交付验收**，判定权仍归 Joe（第 4 节关闭口径）。

### 三项拍板

| # | Joe 拍板 | 落地登记 |
|---|---|---|
| ① | **保留 `fileURLToPath`，由你签字 + ADR 登记方案 ②** | 新增 `docs/signoff-check-tokens-path-adr.md`（背景、三选项、五条可执行结论、签字区）。`scripts/check-tokens.mjs` 零代码改动；三份基线正文零改动，执行口径以 ADR 为准；T16「路径写法逐字一致」按 ADR 判定为满足；待下次升版同步三处文字并修正 `design.md:438`→`439` 引用 |
| ② | **B08/B09 + F01–F08 转排期** | §0.3 非目标、§9.1.2 / §9.2 标题、§10.4 第 4 项已同步口径。B08（8 步推进 / 状态回写 / 服务端复刻 FR-13 拦截）、B09（事件、授权审计、可撤销）、F01–F08（HTTP adapter / dev proxy / 刷新重组 / Gate 2 审计 UI / 事件流真实写入 / 错误模型联动 / 契约测试）由草案转入排期 |
| ③ | **真机走查时点：已测通 demo** | 走查时点定为当前窗口，不再挂起；`acceptance-v1-frontend.md` §8.4 第 3 项已同步。**「demo 测通」不判 V4–V7/V9 通过**：六临界宽度 1081/1080/901/900/641/640、对比度 ≥4.5:1、Tab/Space/Enter/Escape 与 C05/C06 输入框焦点环例外、R1–R12、V9 恢复控件键盘可达与移动端不折叠、验收组 F 的**逐项判定结论仍待 Joe 给出** |

### 范围边界（不擅自扩大）

- **仍冻结**：B10（真实 Agent / LLM，最高风险，须单独 ADR + F04 可用性测试前置）、B13（合规运维）、F09（合规标注）；B11（契约测试 / schema 漂移，P0 已启动、`pytest-asyncio` 已装 1.5.0）、B12（前后端联调与代理，P2 已排期）已由 Joe 2026-11-14 排期转 active，不在冻结列；`review-v0.9.md` 第 4 项「首批切片未连带放行 B08+」为历史评审证据，保留原文不改写，本次放行来自 Joe 新指令；**`review-v0.9.md` 为 2026-11-12 时点快照，其范围结论以文末 11-13 / 11-15 登记为准，孤立阅读终稿会误判当前 v2 范围与 B10 开闸状态**。
- **v1 / v2 分层不变**：§0.1 v1 行 D1–D4 全否、档 2 单 Agent、Gate 2 模拟执行与「零真实外部副作用」红线不因本次转排期改变；转排期只改**排期状态**，不等于代码已落地，也不等于 CODE 执行依据自动扩展到 B10+。
- **已提前落地但需正式验收**：F01 的 `HttpBackendAdapter`（`repository.js`）、F02 的开发期 `/api` proxy（`vite.config.js`）、F06 的模板下拉与 fixture 回落（`Stage01Intake.vue`）属首批切片期间的事实实现，未走 v2 增量 DoD 验收；F03 当前 `reconcile()` 仅在 `createMission` 成功后调用一次，`App.vue:53` 的 `onMounted` 只拉模板，**刷新后不重组状态**，是 F03 的核心待补项。

### 依赖缺口（登记，不擅自扩排期）

| 缺口 | 说明 |
|---|---|
| F08 → B11 | F08 契约测试依赖 B11，B11 未列入本次转排期 |
| F02 → B12 | F02 生产反代 / history fallback 依赖 B12，而 B12 又依赖 F01–F08（含 F02），**形成循环依赖**；dev 期 `/api` proxy 已提前落地，可先把生产部分挂到 B12 阶段 |
| B08/B09 → B12 | B12 DoD 要求「14 步自动链在真实后端下可重放且时序与 v1 一致」，须 B08/B09 先落地 |
| 后端现状 | `backend/app/api/v1/mission.py` 实际只注册 4 个端点（`POST /missions`、`GET /{id}`、`PUT /{id}`、`POST /{id}/events`），无执行推进与授权审计端点 |

> 以上四项为**待 Joe 确认的依赖缺口**，本登记不自行把 B11/B12/B13/F09 转入排期，也不自行改写第 9 节任务表的依赖列。建议下一次范围决策时把 B11/B12 与 F02/F08 的循环一并拍板。

### v1 验收状态（2026-11-14 关闭）

**🟢 已放行**：Joe 三项决策（`.rail-row` 保持现状 / V4–V7·V9 人审判通过 / v1 交付验收签字通过）。`npm install` 与五项正式门禁（test / test:coverage / lint / check:tokens / build）均已由 Joe 在原生终端执行并全绿（see `acceptance-v1-frontend.md §9–§13`）；V1–V3 / V8 四项 100% 覆盖率 + 155 passed 正式达成；V4–V7/V9 与验收组 F 经真机走查判通过；四条退出条件均未命中、四项 100 阈值原样满足（无降级、无 ADR）；`prd.md §9` 人审点表已回填；签字位四项已签（2026-11-14）。`dist` / `coverage` 已移出工作区，21 个 `.vue`、组件内 `#fff` 0、三份基线行数均未变。

---

## 正式门禁执行登记（2026-11-13 22:30 · override 上节「仍未闭合」）

Joe 已在原生终端完成 `npm install`（257 packages）。首轮 `npm run test` 因 `vitest.config.js` 缺 `@vitejs/plugin-vue` 失败（1 suite / 87 tests），`&&` 链后 4 条命令未执行。AI 修复 4 处（vitest 补 vue 插件；`components.spec.js` 16 处 Fragment 根改显式定位；`.eslintrc.cjs` 关 5 条纯排版规则并消除 1 个 error；新增 `tests/domain-helpers.spec.js` 16 用例补齐 format/registry/state）后正式复跑：

| 门禁 | 结果 |
|---|---|
| `npm run test` | 🟢 4 files / **146 tests 全绿** |
| `npm run test:coverage` | 🟡 statements / functions / lines **100**，**branches 86.41**（阈值 100）未达，退出码 1 |
| `npm run lint` | 🟢 退出码 0，0 error / 0 warning |
| `npm run check:tokens` | 🟢 74 / 0 |
| `npm run build` | 🟢 76 modules；产物三项零命中、集合外 hex 0 |

`engine.js` 剩余 36 个未覆盖分支操作数几乎全为 `|| []` / `?.` 冗余兜底（完整状态下不可达）。**未擅自改四项 100 阈值、未签字降级**；按 `arch.md:363` 待 Joe 在「A 补残缺输入用例 / B 签字降级 + ADR / C 保持未通过」三选一。上节「仍须执行 npm install / test / lint / check:tokens / build」已被本段 override；C01–C15 五态现已真实 mount 判定通过（43 用例）；V4–V7/V9 逐项结论、`prd.md §9` 人审点表、签字位四项仍空，**总体仍不放行**。详见 `acceptance-v1-frontend.md §9`。

---

## 正向优化复跑登记（2026-11-13，接上段）

Joe 指令「根据测验结果，重新优化」→ 按**正向优化**处置，上段「branches 86.41 / 待三选一」已被本节 override（历史快照句保留不删）：

- **净化冗余兜底**：`engine.js` 内 `(s.plan || [])` × 12、`(s.roles || [])` × 2 等不可达短路兜底收敛回 `snapshotState` 唯一入口（`applyAction` 首行即调用、字段恒完整；`EXEC_STEPS` 8 步均带 `writes`）。真实业务分支（`|| null` / `|| id` / `|| 'queued'` / `?.` / 三元 / `if`）全部保留，头部注释写入「兜底唯一入口」约束。
- **补真实用例**：`tests/engine.spec.js` 文末追加 9 个边界用例，基于完整状态或合法业务数据变体，不构造残缺 state。
- **五项门禁全绿（真实退出码）**：`test` 155 passed、`test:coverage` **exit=0 · All files 100/100/100/100**（branches 269/269）、`lint` exit=0（0 字节）、`check:tokens` 74/0、`build` 76 modules + 产物三项零命中 + 集合外 hex 0。`coverage/` 与 `dist/` 均已移出工作区。
- **`vitest.config.js` 四项 100 阈值零改动**，无降级、无 ADR；`arch.md:363` 的降级情形未发生。V1 自动化判据闭合，退出条件② 由「未测」转为「未命中」。
- **但 V4–V7/V9 逐项结论、`prd.md §9` 人审点表、签字位四项仍空，总体仍不放行**；B08/B09 + F01–F08 转排期状态不变。详见 `acceptance-v1-frontend.md §10`。

## UI 缺陷修复与检测意见处置（2026-11-13 23:43，接上节）
- Joe 截图反馈「界面按钮内容不清」：C02 开关 knob 遮挡「自动」、C01「一键运行」折成两行溢出 26px。根因是 `ModeBar.vue` 在 `design.md:181` 的 42×24 纯图形轨道里塞了基线未定义的文字标签，以及 `AppButton.vue` 缺 `white-space:nowrap` / `flex-shrink:0`；`App.vue` 把 StageRail+ModeBar 合为一行（偏离 `design.md §4` 两行基线）放大了挤压。
- **改动 4 文件**：`ModeBar.vue` 去 label 回归 42×24（`42−18−2×3=18` 精确对齐 `translateX(18px)`）、`aria-label` 改「执行模式」、`.gate-opt` 加 flex；`AppButton.vue` 加 nowrap + `flex-shrink:0`；`.gitignore` 补 `coverage`；`vite.config.js` 切 `scss.api:'modern'`。**未改** `App.vue` 布局（改两行属视觉重构，待 Joe 拍板）、阈值、`package.json`、三份基线。
- **复验**：五项门禁 exit 全 0（155 passed / All files 100·100·100·100 / lint 0 / tokens 74·0 / build 76 modules），**Dart Sass 弃用警告 2 → 0**；新旧 CSS 逐规则 325→324，差异仅 scoped hash 与预期 4 处，其余 293 条逐字一致；产物三项红线零命中。真机无头浏览器在 **1360 / 1000 / 640px** 三视口确认「一键运行」完整一行、开关无遮挡、640px 正常换行——这是 **V4 的部分真机证据，不等于 V4 判定**。
- §11.3 检测意见：③ Sass 警告、④ `coverage/` 忽略已闭环；① `engines` 声明 / EBADENGINE、② 15 漏洞 major 升级**未擅自改**，理由与建议见 `acceptance-v1-frontend.md §12.4`。v1 仍不放行，签字位四项仍空。

---

## v1 验收签字放行登记（2026-11-14 · Joe 三项决策）

> override 上节及 §9/§10/§12 末尾「总体仍不放行 / 签字位空」等历史快照句（保留不删）。依据 `A-PLAN:144` 关闭口径，现已成立。

- **决策①**：`.rail-row` 保持现状（一行布局），不回归 `design.md §4` 两行基线；无代码改动，`acceptance-v1-frontend.md §12.5` 已登记。
- **决策②**：V4–V7 / V9 与验收组 F 经 Joe 真机走查判**通过**（六临界宽度、字阶位置映射、对比度 ≥4.5:1、键盘链路与 C05/C06 焦点环例外、R1–R12、V9 恢复控件键盘可达与移动端不折叠）。
- **决策③**：**v1 交付验收通过**，签字位四项已签（2026-11-14）。
- **关闭口径复核**：V1–V3 / V8 正式门禁全绿（155 passed + 覆盖率 100/100/100/100 + `check-tokens` 74/0 + 21 个 `.vue` 集合相等 + 43 用例真实 mount）；四条退出条件均未命中（② 已判「未命中」，四项 100 阈值原样满足、无降级、无 ADR）。
- **不属于本单闭合**：B08–B13 / F01–F09（B08/B09 + F01–F08 已转排期、B10–B13 / F09 仍冻结）；检测意见 ① ② 列独立技术项待排期。**v1 放行不连带放行 v2 业务闭环联调（B12）。**

---

## B-② 检测意见收口与 A（v2 B12 前置）启动（2026-11-14 · Joe「先B后A」→ 选 A）

### B-② 收口（检测意见 ① ② 已执行）

- **① `engines.node`**：`>=18` → `>=20.11`（失真消除；ADR §6 已登记；EBADENGINE 属本机 Node 空隙，环境侧）。
- **② 15 漏洞**：major 升级 `vite ^8.3.8` / `vitest ^5.1.0` / `@vitest/coverage-v8 ^5.1.0` / `unplugin-auto-import ^21.1.0` / `unplugin-vue-components ^32.1.0` / **`@vitejs/plugin-vue ^6.0.11`**（解决 plugin-vue5 不认 vite8 的 peer 冲突）。3 critical + 1 high 已消除。
- **5 moderate 残留（accepted-risk）**：`@vue/test-utils → js-beautify → {glob, editorconfig} → minimatch`，全 dev 工具链、不进 `dist`。Joe 决策「选 A」接受为已知残留，**不强制 `--force`**（避免破坏 100% 覆盖门禁）；触发条件：@vue/test-utils 3.x 稳定或自然升级时以单包 B' 路径清掉。
- **实测门禁（沙箱 2026-11-14，vite8+plugin-vue6+vitest5）**：lint 0 / check:tokens 74-0 / test 181 passed / 域覆盖率 100/100/100/100（含 `revoke-gate`）/ build vite8 成功（77 modules）。`npm audit` 仍 5 moderate dev-only（accepted-risk，不强制 `--force`）。Joe 本机复跑结论同。

### A 启动执行（2026-11-14 Joe：「不依赖后端的先开干，依赖后端的列优先级计划推进」）

**非后端任务已落地（F03 / F04 UI 壳 / F01 / F02 / F06 DoD）**：
- **F03 刷新重组**：store 新增 `recoveryStatus` + `resumeMission()` / `retryResume()`；`createMission` 成功写 `?m=<id>`、`reset` 清除；`App.vue` `onMounted` 读 `?m=` 复原 + 内联 loading / error(含重试) / empty 横幅。设计系统约束：仅用 token、含 `prefers-reduced-motion`、不新增 `.vue`（保住 21 文件不变量）。
- **F04 Gate 2 授权 UI 升级（壳）**：`engine` 加 `revoke-gate` 动作；store 加 `gateAudit` + `revokeGate()`；`GateModal` 加审计编号回显、已授权时撤销入口、撤销后回待授权态；`App.vue` 接 `audit`/`gateDone`/`revoke`。B09 数据层未落地，`gateAudit` 默认 `null`（空态），纯 UI 壳。
- **F01/F02/F06 v2 DoD 收尾**：补 `tests/repository.spec.js`（信封 / 错误模型 retryable）、`tests/config.spec.js`（vite `/api` proxy）、`tests/components.spec.js` 补 Stage01 模板下拉 + GateModal 审计/撤销分支；并修 `repository.js` 一处健壮性问题（非 JSON 的 200 响应归一化兜底，避免 `r.data` 崩）。

**实测门禁（沙箱 2026-11-14，vite8+plugin-vue6+vitest5）**：lint 0 / check:tokens 74-0 / test 181 passed / 域覆盖率 100/100/100/100（含 `revoke-gate`）/ build vite8 成功（77 modules）。`npm audit` 仍 5 moderate dev-only（accepted-risk，不强制 `--force`）。

### 后端依赖任务优先级计划（待 Joe 拍板排期后启动）

按「依赖深度 + 用户价值」排序，标注卡点与前置（解决 2026-11-13 的循环依赖疑问）：

| 优先级 | 任务 | 依赖 | 卡点 / 说明 |
|---|---|---|---|
| **P0** | **B11 契约测试 / schema 漂移 / `alembic check`** | B03/B05/B08/B09 | F08 的前置护栏；无 B11 则 F08 无真实后端可重放。建议最先排期，它同时是 B08/B09 的验证围栏 |
| **P1** | **B08 执行推进 / 状态回写 / 失败处置（服务端复刻 FR-13）** | B07 | 8 步推进 + 三级失败；`level='external' && gate_done=0` 服务端拦截，只跳过该任务 upd 项 |
| **P1** | **B09 事件 / 授权审计 / 可撤销（append-only）** | B08 | F04 数据层落地处：`gate_approval` 记录 approve/reject/cancel/reopen/revoke，撤销回写任务状态；落地后 F04 的 `gateAudit` / `revokeGate` 接真实接口 |
| **P2** | **B12 前后端联调与代理** | B06–B09、F01–F08 | 生产 Nginx 反代 + history fallback（F02 生产部分在此收口）；DoD「14 步自动链真实后端可重放」需 B08/B09 先成 |
| **P2** | **F05 事件流接服务端写入** | B07（B09 审计独立，见 :799） | `recordEvent` 由 no-op 改真实写入；写失败走 retryable 失败策略 · **已落地（2026-11-14）** |
| **P3** | **F08 契约测试与 V8 事实快照扩展** | B11 | 前端 fixture ↔ 服务端 seed 逐字比对、14 步链真实重放；依赖 B11 schema 护栏 | **已落地（2026-11-14）** |
| — | B10 / B13 / F09 | — | 最高风险 / 合规运维 / 合规标注，仍冻结；须单独 ADR + F04 可用性测试前置，不在本轮 |

> **循环依赖已厘清**：F02 生产反代挂在 B12；B12 依赖 B08/B09；B08/B09 互不循环；B11 独立优先。建议排期顺序 **B11 → B08 + B09（并行）→ B12 → F05 → F08**。卡后端项在 Joe 拍板排期前不自行转排期、不自行扩大 DoD。

### 排期落地（2026-11-14 续 · 基于 backend/ 真实结构校准）

Joe 指令「后端任务排期」。核对 `backend/` 现状后，对 9.2 节交付路径做两处修正，并厘清 B11 与 B08/B09 的先后（解决 9.2 B11 依赖列与优先级表表面循环）。任务跟踪 #96–#102。

**路径修正（9.2 节 B08/B09 交付路径）**
- B08：原 `routers/execution.py` → 实际 FastAPI 分包为 `app/api/v1/execution.py` + `app/services/execution_service.py`（与现有 `mission.py`/`mission_service.py` 同构）。
- B09：原 `routers/events.py` → `app/api/v1/events.py`；`services/audit.py` → `app/services/audit.py`（与现有 `app/services/` 同构）。

**现状核对（已落地，无需重做）**
- B03/B04/B05/B06/B07 后端侧**已落地**：`models/` 12 表、`alembic/versions/` 1 migration、`mission.db` 已建库；`app/api/v1/templates.py`(B06 只读)、`app/api/v1/mission.py`(B07：POST /missions、GET /missions/{id} 对账拉齐 mission/plan_item/task_runtime/event_log、PUT /missions/{id} 乐观锁带 version、POST /missions/{id}/events 追加事件)。`backend/tests/` 尚不存在。
- **B07 已建 `POST /missions/{id}/events` 追加事件端点** → F05（事件流真实写入）数据通道提前解锁：F05 主要是前端 `repository.js` 接线，不依赖 B09 的 `gate_approval` 审计（audit 属 B09 独立范围）。

**修正后的分阶段排期**

| 阶段 | 任务 | 落点 / 依赖 | 卡点 |
|---|---|---|---|
| **P0 脚手架** | B11 护栏基建 | 建 `backend/tests/`；pytest + httpx（TestClient/AsyncClient）；`alembic check` 零漂移 harness；seed ↔ `prd.md` §2 逐字比对。仅需 B03/B05，**可立即做** | **已解决**：`pytest-asyncio==1.5.0` 已装（Joe 2026-11-14 拍板），`asyncio_mode=auto` 已配；B11/B08/B09 异步用例可用 `@pytest.mark.asyncio`，零未决项 |
| **P1 并行** | B08 执行推进 | `app/api/v1/execution.py` + `app/services/execution_service.py`；依赖 B07 · **已落地（2026-11-14）** | 服务端复刻 FR-13/BR-13：level='external'&&gate_done=0 只跳过该任务 upd 项、exec_step++ 不阻断、写 warn 日志；STEP7 alt_log_text 条件化 |
| **P1 并行** | B09 事件/审计/撤销 | `app/api/v1/events.py` + `app/services/audit_service.py`；依赖 B08（数据语义），**可与 B08 并行起步** · **已落地（2026-11-14）** | audit_log only-append（只暴露 INSERT、不写触发器）；撤销回写任务状态与日志；落地后 F04 接真实接口 |
| **P2 收尾** | B11 行为测试（#99） | 14步链真实重放、FR-13 拦截、audit 禁改禁删、拒绝/Escape 无「发布完成」 · **已落地（2026-11-14）** | 依赖 B08/B09；`backend/tests/test_b08_b09_behavior.py` 4 异步用例全过 |
| **P2** | F05 事件流真实写入 | 前端 `repository.js` recordEvent → POST /missions/{id}/events（端点 B07 已建）；依赖 B07 · **已落地（2026-11-14）** | 写失败走 retryable |
| **P2** | B12 前后端联调 | 生产反代 + CORS + history fallback；14步真实重放 · **联调契约已验证（2026-11-14），本机 UI 重放待验收** | 依赖 B08/B09 |
| **P3** | F08 契约测试扩展 | 前端 fixture ↔ seed 逐字比对；依赖 B11 | **已落地（2026-11-14）** |
| 冻结 | B10/B13/F09 | — | 最高风险/合规，须单独 ADR + F04 可用性测试前置；**三份 ADR 均已签字（2026-11-14 Joe 接受维持冻结）：`signoff-b10-landing-adr.md` / `signoff-b13-compliance-adr.md` / `signoff-f09-privacy-adr.md`；实际解冻仍须各自放行前置闭环（B10 §3 / B13 §4 / F09 §4）** |

> **B11 与 B08/B09 的先后已厘清**：B11 分两段——P0 只搭「无行为测试」的护栏骨架（alembic check + seed 比对，仅需 B03/B05），B08/B09 落地后再补 P2 行为测试。故「B11 最先」指护栏脚手架，不与 9.2 B11 依赖列（B08/B09）冲突。卡后端项 Joe 拍板排期后启动，不自行扩大 DoD。

---

## 同批拍板登记 · 2026-11-14 21:46（B10 目录分层 / 代码骨架落地 / 放行前置未闭环）

> 置于文末，不推高前部行号；§9.2 标题与 B10 行已做**行内替换**（行数不变）。本登记**不自证 B10 放行**，判定权仍归 Joe；不新增独立过程文档（9.4 Non-goals）。

### 指令与落地登记

| # | Joe 指令 | 落地 |
|---|---|---|
| ① | B10 / D4 真实 Agent 执行 / LLM 服务，跟 agent 相关的脚本放 `backend/agent/` 下再细分 | 9.2 B10 交付路径由 `app/services/agent_runner.py` + `llm_adapter.py` 改写为 `agent/llm/`（由 `agent/llm/factory.py` 衍生）+ `agent/runtime/`（由 `agent/agent_factory.py` 衍生）；`app/` 只保留 HTTP 薄层，不在 `app/services/` 复制 Agent 实现 |
| ② | 代码骨架落地 | 默认 `dry_run`、`AGENT_LIVE_ENABLED=False` 总闸、live 需逐项 `scope=llm` + Gate 2 基线、只读 `tools=[]`、审计只 INSERT 且不记密钥、作废 = 新增 `agent_run_invalidated` 行 + 新 `run_id` 重跑；不新增表、不改 B08。`pytest -q` → 28 passed / 36 skipped，B10 新增 9 例全过；未起常驻进程、未发真实外部调用 |

### 放行前置（2026-11-14 时点：仍未闭环，总闸保持关闭；**状态更新见文末 2026-11-15 开闸登记**）

1. **B10 单独 ADR + Joe 签字**：`signoff-b10-sideeffects-adr.md` 只签了「四类副作用的授权/审计/撤销框架作为 **v2 立项前置**」，不是 B10 落地 ADR。需另出落地 ADR，逐项写清本次代码的副作用边界、endpoint / 数据出域 / 超时重试登记、撤销路径、已知风险与验收判据，并留逐项签字位；由 Joe 人审，代码与本文均不自证放行。
2. **F04 授权 UI 专项可用性测试**（`review-v2-backend-v1.0.md` P1-2 / `signoff-b10-sideeffects-adr.md` §5）：须用真实用户验证「用户是否理解自己正在授权什么副作用」与「撤销后状态恢复」的可发现性；**不得由本会话代跑或编造用户结论**（9.4 / 产品研究边界）。
3. **live 真实链路原生终端验证**：内嵌 shell 单独 `import agent.llm.factory` 被 SIGTERM(137) 终止，rag 重依赖加载未端到端验证；`importlib.util.find_spec` 已核对全部衍生模块路径无误。
4. 三项闭环后，才由 Joe 明确指令打开 `AGENT_LIVE_ENABLED` 并在此登记。**代码落地 ≠ B10 解冻**，§0.3 / §9.2 排期表 / 本文件前部「B10 仍冻结」口径不变。

### 鉴权方案（`arch.md` ADR-012「未指定且不得推断」）推进口径

- **先消歧，不新增决策**：`arch.md:451` ③ 与本文 9.5 ③ 已把「会话级匿名标识 + 服务端签发，`actor_ref` 占位，不建 `users` / `auth_*` 表，产品化另开 ADR」登记为**已确认**；但 `signoff-b10-sideeffects-adr.md` §4 仍把 ③ 列为「待 Joe 拍板的子决策」。历史签字稿按项目惯例**保留原文不改写**，本登记以 `arch.md:451` / 9.5 ③ 为准，待 Joe 确认该消歧。
- **仍不得推断、须逐项拍板的子决策**：① B10 三个端点是否要求凭证（本地单机 / 反代暴露面）；② `actor_ref` 的签发方式、生命周期、是否随请求头传入；③ `approval_ref` 是否必须绑定 `gate_approval.id`（防自报伪造）；④ LLM API key 的轮换 / 密钥管理边界；⑤ F09 / B13 的个人信息保护法 / GDPR 告知与留存标注。
- **推进路径**：出一份鉴权决策简报（选项 / 影响 / 建议 / 签字位）→ Joe 逐项拍板 → 回写 `arch.md` ADR-012 边界与本文 9.5 ③ → 走独立评审（不由本会话自评）。**拍板前代码保持现状**：端点不鉴权、`actor_ref` 为调用方自报的匿名占位；此为已知风险，B10 落地 ADR 须把它列为放行判据，非可信网络部署前不得打开总闸。

---

## 放行前置闭环与开闸登记 · 2026-11-15（Joe 明确指令「打开指令」）

> 置于文末，不推高前部行号；§829 标题已做**行内替换**（行数不变），§818 登记段落除该行外、以及 §840 鉴权口径均**保留原文不改写**。前部「B10 仍冻结」为历史时点口径，**状态以本登记为准**。本登记不自证放行，判定权仍归 Joe；不新增独立过程文档（9.4 Non-goals）。

### 指令与 B10 ADR §3 四项前置状态

| # | 前置 | 状态 | 依据与边界 |
|---|---|---|---|
| 1 | B10 落地 ADR 签字 | ✅ 已闭环 | `signoff-b10-landing-adr.md` §6，Joe 2026-11-14 签字 |
| 2 | F04 授权 UI 专项可用性测试 | ⚠️ **签字豁免，测试未执行** | Joe 2026-11-15「2-3 签字通过；暂时无法获取真实用户使用反馈」。按 9.4 产品研究红线（`usability-test-f04-gate2.md` §7）：**无受试者、无原始数据、无引语、无完成率、无 Go/No-Go 结论，不得补造**；方案状态改为「未执行｜签字豁免待补测」，补测为后续必办项。此为**风险接受**，不是「测试通过」 |
| 3 | live 真实链路原生终端验证 | ✅ Joe 签字确认 | Joe 2026-11-15 签字通过 #2–#3；验证对象为本机原生终端单独 `import agent.llm.factory` / rag 重依赖端到端加载（§833）。**本会话未代跑、未产出终端证据**，AI 侧 pytest 不替代该项 |
| 4 | Joe 明确指令打开总闸并登记 | ✅ 本登记 | 指令「打开指令」（2026-11-15）；开闸登记落在 `signoff-b10-landing-adr.md` §7 |

### 开闸动作与边界

- **动作**：`backend/.env` 追加 `AGENT_LIVE_ENABLED=true`（`.gitignore` 忽略，仅本机生效）；`backend/.env.example` 补同键 `false` 示例与开闸条件注释。**未改** `settings/__init__.py` 的 `_bool("AGENT_LIVE_ENABLED", False)` 默认值，测试 / CI / 未配置环境仍默认关闭；`guard.check()` 全部校验项一条未删。部署环境须显式注入同名环境变量。
- **不改写**：`arch.md` ADR-012「未指定且不得推断」边界、三份基线、§840 的 5 项待拍板子决策及其「拍板前不得自评」路径。
- **仍生效的限制**：live 仍需逐项 `scope=llm` 授权 + `gate_done=1` + 最近一条 `gate_approval=approved` + `approval_ref` 绑定该行 id；默认 `dry_run`、只读 `tools=[]`、审计只 INSERT、作废 append-only 均不变。
- **鉴权口径**：代码侧「默认保守 + 可配置」（`AGENT_ACTOR_REF_MODE=server`、`AGENT_REQUIRE_BOUND_APPROVAL=true`、`AGENT_RUN_TOKEN`）是**实现兜底，不等于 5 项子决策已拍板**；§840 关于「端点不鉴权 / `actor_ref` 自报」的描述是 2026-11-14 时点的历史原文，现状以本节为准。`AGENT_RUN_TOKEN` 当前留空 → 端点不要求凭证 → **本次开闸仅适用于本机 / 可信网络**；非可信网络部署前仍须逐项拍板 + 独立评审 + 配置凭证。
- **代码落地 ≠ 解冻**：本次解冻依据是 Joe 的明确指令与本节登记，不是代码或测试自证。B10 自 2026-11-15 起在上述限制条件下由「冻结」转为**受限放行**；§281 B10 行、§812 排期表、§0.3 的历史冻结口径以本节为准更新，原文按项目惯例保留。

### 验证记录（2026-11-15，AI 侧）

- `/opt/miniconda3/envs/agentenv/bin/python -m pytest -q` → **42 passed / 36 skipped / 2 warnings**（3.01s），开闸后无回归。
- 同环境读配置：`agent_live_enabled=True`（经 `.env`）、`agent_actor_ref_mode=server`、`agent_require_bound_approval=True`、`AGENT_RUN_TOKEN` 未设置。
- `git status --short`：`arch.md` / 三份基线无改动；B10 ADR 仅追加 §7（§2 / §6 原文未改），B13 / F09 两份 ADR 未触碰；`.env` 被 `.gitignore` 忽略，不进版本库。
- 未起常驻后端进程、未发真实外部 LLM 调用；#3 的原生终端证据由 Joe 侧持有，本会话不代出具。

---

## 同批落地登记 · 2026-11-15（F04 撤销写路径接线 · B10 解封后剩余缺口）

> 置于文末，不推高前部行号；不改写 §9.2 任务表 / §818 / 上节开闸登记原文。本登记**不自证放行**，也不替 Joe 拍板 §840 的 5 项鉴权子决策；不新增独立过程文档（9.4 Non-goals）。

### 指令与依据

| 项 | 内容 |
|---|---|
| Joe 指令 | 2026-11-15「继续下一阶段的开发」 |
| 任务选择依据 | `usability-test-f04-gate2.md` §11.2「撤销不会产生后端 `revoked` 决策行…须在 **B10 解封后单独接写路径**」；B10 已于本日由冻结转为受限放行（上节登记 / `signoff-b10-landing-adr.md` §7）。排期表其余未闭合项为 B12 验收（Joe 本机）、鉴权 5 项拍板、B13 / F09 解冻链，均非开发任务 |
| 原子任务边界 | 只接 `revokeGate → POST /missions/{id}/gates`（`decision='revoked'`），**不扩到 approve / reject / cancel / reopen 四态**，不改 `dispatch` 同步语义（BR-09）、不改 B09 后端端点 |

### 落地

- `frontend/src/services/repository.js`：两个 adapter 补 `postGateDecision(...)`；离线夹具返回 `null`，不假装写库留痕。
- `frontend/src/stores/mission.js`：`revokeGate()` 由纯前端壳改为「状态机同步复位 → B09 写库 → 同步服务端 `mission` / `version` → `loadGateAudit` 刷新轨迹」，新增 `gateRevoking` 防并发重复写审计行；离线 / 写库失败 / 空响应降级为审计空态 + warn 日志 + toast，**不回滚状态机**。
- `frontend/tests/store.spec.js`：既有 2 条 revoke 用例改为 `await`，新增 6 条行为测试（成功 / 离线 / POST 失败 / GET 失败 / 空响应 / 并发防重）。
- 详见 `usability-test-f04-gate2.md` §13 原子任务卡。

### 治理边界

- **不产生对外副作用**：写的是本地 `gate_approval` / `audit_log` 行（append-only、只 INSERT），不调外部 API、不发布、不触发 B10 live；`AGENT_LIVE_ENABLED` 总闸与 `guard.check()` 全部校验项不受影响。
- **`actor_ref` 仍为调用方自报**：B09 端点未做服务端签发，属 §840 待拍板 ② 号子决策；本次不拍板、不改后端鉴权、不改写 `arch.md` ADR-012「未指定且不得推断」边界。
- **不替 F04 补测背书**：本任务只让 Tier B 被测对象具备「撤销留痕」，真实用户可用性测试仍为「未执行｜签字豁免待补测」（上节 #2 / `usability-test-f04-gate2.md` §12）。
- 五态其余四态仍未接写库（「UI approve → 后端 approved 行」未打通），登记为后续原子任务。

### 验证（2026-11-15，AI 侧）

- `npm run test`：**193 passed / 1 failed / 194 总计**；新增 6 条全绿，`components.spec.js` 50/50。唯一红为 `store.spec.js:44`「成功 → ready」的 **HEAD 既有 F03 契约问题**（stub 缺 `mission` 包裹，已用 `git show HEAD:` 核对原件同红），`usability-test-f04-gate2.md` §11.3 已登记「不擅自修、需单独原子任务」，本次未动。
- `npm run build` ✓（77 modules）、`npm run check:tokens` ✓（PASS=74 / FAIL=0）、`npm run lint` ✓、后端 `python -m pytest -q` ✓（42 passed / 36 skipped）。
- 未起常驻进程、未发真实外部 LLM 调用、未提交；`arch.md` / 三份基线 / 三份 ADR 签字区无改动。

---

## 四阶段收口登记 · 2026-11-15（B12 验收准备 / 鉴权简报 / B13·F09 差距 / F03 既有红修复）

> 置于文末，不推高前部行号；历史登记（含上节「193 passed / 1 failed」验证记录）按项目惯例**保留原文不改写**，其状态以本登记为准。Joe 2026-11-15 指令顺序：「B12 验收 → 鉴权决策简报 → B13 解冻链 → 修那个 F03 既有红」。
> **判定权**：B12 验收结论、鉴权 5 项拍板、B13 / F09 解冻签字**均归 Joe**；本登记只记录 AI 侧可交付物与差距，**不自证放行、不代跑验收、不独立评审**。

### ① B12 验收（AI 侧：契约复跑；Joe 侧：UI 重放）

- **发现并补齐的缺口**：`backend/scripts/smoke_b12.py` 头部注释仍写「前端不调用 gates POST」，但上一阶段 §13 已把 `revokeGate` 接到 `POST /missions/{id}/gates`。脚本据此补第 5 / 6 步：写 `decision='revoked'` 并断言 `data.mission.gate_done=0 / gate_open=1`、`data.gate_approval.decision='revoked'`，再 `GET /gates` 复查 append-only 决策行可见。
- **AI 侧复跑**（进程内 TestClient + 临时库，**不起常驻进程**）：6 步全过 → `SMOKE B12 PASSED`；`py_compile` 通过。
- **仍待 Joe 本机的 UI 重放验收**（`A-PLAN.md:283,810` / `acceptance-v1-frontend.md:474`；沙箱起不了后端进程、`arch.md:371` 不擅自启动常驻进程）：
  1. `cd backend && /opt/miniconda3/envs/agentenv/bin/python -m uvicorn app.main:app --port 8000`
  2. `cd frontend && npm run dev`（Vite 5173，`/api` 反代 `http://localhost:8000`，`vite.config.js:36-44`）
  3. 浏览器打开 `http://localhost:5173`，跑 14 步自动链 + 拒绝路径 + 授权拦截 + Escape 恢复（验收组 A–G）
  4. 重点验本次新增链路：Gate 2 授权 → 「撤销授权」→ 决策轨迹出现「已撤销」→ 刷新页面（`?m=<id>` 复原）后轨迹仍在
  5. 一键契约复核：`cd backend && python scripts/smoke_b12.py`
- **验收结论由 Joe 给出**：本会话不代跑、不自证 B12 通过；上述 6 步仅证明 HTTP 契约对齐，不等于 UI 业务闭环验收。

### ② 鉴权决策简报（DRAFT 待拍板）

- 新建 `docs/brief-b10-authentication.md`：`A-PLAN.md` §840 要求的决策输入物，逐项列 5 个子决策的**现状（as-built 代码证据）/ 选项 / 影响 / 产品建议 / 空白签字位**，并登记 §838 的 `arch.md:451` ③ 消歧待确认项。
- **未做**：不预填结论、不替 Joe 拍板、不回写 `arch.md` ADR-012、不改 `settings` 默认值、不出独立评审报告（`A-PLAN.md:591-594` 要求由未参与本会话的独立人出具）。
- **待 Joe**：在简报 §5 签字区逐项勾选 ①–⑤；随后回写 ADR-012 / 9.5 ③ 并走独立评审。
- 提示：产品建议 ① 选 C（fail-fast）会与本机 `AGENT_LIVE_ENABLED=true` + `AGENT_RUN_TOKEN` 为空冲突；采纳时须同步决定本机 token 配置，或把本机降级为「仅 dry_run」。

### ③ B13 → F09 解冻链（差距清单，**未解冻**）

| 前置 | 状态 | 待 Joe 决定 / 签字 |
|---|---|---|
| B13 §4 #1 B10 解冻 | ✅ 已满足（2026-11-15 受限放行） | — |
| B13 §4 #2 本稿签字 | ❌ 未闭环 | 审计留存期限、SQLite 单文件备份频率 / **RPO / RTO** / 异地·离线边界、PIPL·GDPR 告知落点 |
| B13 §4 #3 与 F09 对齐 | ❌ 未闭环 | 标注触发条件须与 F09 文案层同一套 |
| F09 §4 #1 B13 解冻 + 签字 | ❌ 阻塞于上一行 | — |
| F09 §4 #2 本稿签字 | ❌ 未闭环 | 告知文案措辞、**触发字段集合**（`topic` / `roles` / `forbid` 是否算个人信息）、留存说明口径 |
| F09 §4 #3 与 B13 对齐 | ❌ 未闭环 | 同上，条件一致 |

- **代码现状核对（as-built）**：`backend/scripts/` 仅 `smoke_b12.py`，**无备份脚本 / 无备份频率 / 无 RPO·RTO**；`models/audit_log.py` append-only 且**无留存期限字段、无清理策略**；全库无 `retention` / `backup` / `consent` / `PIPL` / `GDPR` 实现；前端无隐私告知文案（`fixtures.js:66`「转化与留存埋点方案」是业务任务标题，非隐私文案）；`app/core/logging.py:3` 仅声明「不记录密码、令牌、隐私数据」。
- **两份 ADR 的 2026-11-14 签字是「接受维持冻结」，不是放行签字**（`signoff-b13-compliance-adr.md:37,39`、`signoff-f09-privacy-adr.md:35,37`），仍须 Joe 新指令。**顺序固定为 B13 → F09**，不可倒置（F09 §5 已知风险：前端告知但后端无留存策略的合规错位）。
- **本会话未解冻、未改两份 ADR、未实现任何合规代码**。解冻后代码侧待办（须另开原子任务）：备份脚本与台账、留存策略登记、后端标注落点、前端告知文案与触发校验。

### ④ F03 既有红修复（本批唯一完整闭环的开发项）

- 根因：`GET /missions/{id}` 真实契约为 `MissionReconcileOut`（`backend/app/schemas/mission.py:131-136`：`{ mission, plan_items, task_runtimes, event_logs, reconciled_at }`），`smoke_b12.py` 第 3 步（getMission）亦验证 `data.mission.id`；而三处测试 stub 把 `mission` 铺平在顶层，`resumeMission` 要求 `m.mission` → 判 `empty`。
- 修复：`frontend/tests/store.spec.js` 新增 `missionOk()` helper 统一三处 stub（成功 → ready / retryResume / createMission）；补 `s.mission.id` 与 `s.error === null` 断言，防止 `reconcile` 抛错被 catch 吞掉形成「假绿」（原 createMission 用例即属此类别）。
- 全量 `npm run test`：**194 passed / 194 总计（7 files 全绿）**，此前 `193 passed / 1 failed` 的既有红消失；`usability-test-f04-gate2.md` §11.3 / §13.4 状态已同步。

### 验证与边界（2026-11-15，AI 侧）

- `npm run test` 194/194 ✓、`npm run build` ✓（77 modules）、`npm run check:tokens` ✓（PASS=74 / FAIL=0）、`npm run lint` ✓；后端 `python -m pytest -q` ✓（42 passed / 36 skipped）、`smoke_b12.py` 6 步 ✓、`py_compile` ✓。
- `git status`：`arch.md` / 三份基线 / 三份已签字 ADR 无改动，`AGENT_LIVE_ENABLED` 代码默认值未改；未起常驻进程、未发真实外部 LLM 调用、未提交。
- **上节「同批落地登记」的验证记录（193 passed / 1 failed）为 F03 修复前的时点事实，按惯例保留原文，状态以本节为准。**

---

## F03 状态闭环收口登记 · 2026-11-15（Joe 选项 2 授权的独立原子任务）

> 置于文末，不推高前部行号；`A-PLAN.md:690` 的「刷新后不重组状态，是 F03 核心待补项」为历史时点原文，按惯例**保留不改写**，其状态以本登记为准。
> **授权**：Joe 2026-11-15 在「① 登记分叉 / ② 开新原子任务修 F03 / ③ 先不动」中选 ②，范围为「推进时回写后端（`updateMission` + 乐观锁）+ `resumeMission` 回填引擎 state + 补行为测试」。

### 1. 触发证据（只读核查，未改数据）

- 截图 `localhost:5173/?m=6`：Stage 05「结果交付」、`verified=true`、`14/14`、达成度 `100%（5/5）`。
- 真实 `mission.db` 只读查询：`mission id=6` 为 `version=1, stage=1, max_stage=1, exec_step=0, gate_done=0, verified=0, auto=0`；id 2–6 **全部**同一初始态；`event_log` 41 条，而 `gate_approval` / `task_runtime` / `audit_log` 均 **0 行**。
- 根因：`repository.js` 的 `updateMission()`（PUT 乐观锁）在 `frontend/src/` **零调用**；`reconcile()` 只落地 `missionId / mission / missionVersion / events`，不回填引擎 state。`createMission` 写入的 `?m=6` 在同一次未刷新会话里保持不变，因此前端跑完 14 步时后端仍是初始态。

### 2. 落地

| 位置 | 改动 |
|---|---|
| `stores/mission.js` `dispatch()` | 唯一动作入口末尾 `queueStateSync()`（fire-and-forget）；`reset` 清理回写状态且不写旧议题 |
| `stores/mission.js` `_statePayload()` / `queueStateSync()` / `_flushStateSync()` | PUT `/missions/{id}` 带 `version` 与 `MissionUpdate` 支持的 12 个标量字段（boolean → 0/1）；**合并写 + 串行**：inFlight 期间的新状态只在 `finally` 续写一次，避免多个 PUT 携带同一 version 触发 409；成功推进 `missionVersion`；失败记 `stateSyncError` + warn 日志 + toast，不回滚状态机；409 时只拉服务端 `version` 对齐、**不覆盖本地进度** |
| `stores/mission.js` `reconcile(id, hydrate)` / `_applyServerState()` | `resumeMission` 以 `hydrate=true` 回填 `stage / maxStage / execStep / clock / gate* / verified / auto* / autoSteps / 议题字段`；`createMission` 后常规对账保持 `hydrate=false`，不覆盖用户本地计划。有 `plan_items` / `task_runtimes` 时重组 `plan` / `tasks`，无则回落 `PLAN_SEED` 基线 + 空 `tasks`（**不伪造完成态**） |
| `stores/mission.js` `revokeGate()` | `decide_gate` 不递增 `version`，与状态回写并发时改用 `Math.max` 取较大值，修掉「version 回退 → 后续 PUT 全部 409」 |
| `frontend/tests/store.spec.js` | 新增 9 条：PUT 契约 / 合并写串行 version / 失败降级 / 409 对齐 / 无落库与 reset 不写 / 标量回填 / 无 plan_item 回落 / plan·tasks 重组 / createMission 不 hydrate |
| `backend/scripts/smoke_b12.py` | 新增第 7 / 8 步：PUT 乐观锁（version 递增、字段落地）+ 旧 version 返回 409 + GET 复查服务端为事实源 |

### 3. **剩余缺口（本次未闭环，不假装完成）**

1. **`plan` / `tasks` / `seq` 无后端持久化**：`MissionUpdate` 无对应列，`models/mission.py` 无对应字段，`mission_repo.create` 不为新议题建 `plan_item` / `task_runtime` 行。`plan_item` / `task_runtime` 两张表已存在且字段与前端几乎一一对应，但需要新的写入端点与 repo 逻辑，属**另开原子任务**，不擅自扩大本次 DoD、不改 ADR-012 的 11 张固定表结构。
   - 影响：复原后达成度 / 任务进度**不能从服务端重组**；`plan` 回落到 `PLAN_SEED` 5 项基线、`tasks` 为空，`doneCount=0`。截图里的 `100%（5/5）` 目前无法从服务端还原。
2. **`autoRunning=1` 复原后 runner 不自动续跑**：`useAutoRunner` 只由 `dispatch` 的 effects 调度，刷新后停在暂停态，需用户手动操作。
3. **`seq`（add-plan 自增序号）不回写**：复原后归零，再次 add-plan 可能生成重复编号。
4. **五态决策写库仍只接了 `revoke`**（§13.3 已登记）：`gate_approval` 的 approved / rejected / cancelled / reopened 仍由前端状态机产生，后端无行。
5. **历史议题（id 2–6）是既成事实**：这些议题在本次修复前创建，后端从未回写过状态。**刷新 `?m=6` 后按事实源回到 Stage 01 是正确行为，不代表修复失效**；验证本次修复须**新建一个议题**跑自动链后再刷新，届时 `stage / verified / autoSteps / gate*` 应正确复原。

### 4. 验证（2026-11-15，AI 侧）

- `npm run test`：**203 passed / 203 总计（7 files 全绿）**，新增 9 条全绿；此前 194 条无回归。
- `npm run build` ✓、`npm run check:tokens` ✓、`npm run lint` ✓；后端 `python -m pytest -q` ✓、`smoke_b12.py` **8 步全过**、`py_compile` ✓。
- `git status`：`arch.md` / 三份基线 / 三份已签 ADR / 后端模型与端点**均未改动**（本次为纯前端 + 冒烟脚本）；`AGENT_LIVE_ENABLED` 默认值未改；未起常驻进程、未发真实外部 LLM 调用、未提交。
- **B12 验收结论仍归 Joe**：本次修复只补齐「服务端为事实源」的状态闭环；真实 UI 重放（含刷新对账）仍须 Joe 本机按上节清单执行，本会话不自证验收通过。

---

## D4 决策签字登记 · 2026-11-15（动态议事接入真实 Agent / LLM）

> 置于文末，不推高前部行号；三份基线正文、`prd.md:170`、`design.md:346` V8 判据、`fixtures.js` / `seed.py` 固定数据**均未改动**（按项目惯例保留原文）。本登记不自证放行、不自行升档。

- **Joe 签字原文**：「档位 B（受限例外不升档）+ ① A（议事专用授权）+ ② A（prompt 文本 + LLMService）+ ③ B（fixtures 降级为离线基线，豁免 prd.md:170）+ ④ A（先签鉴权简报 ①–③）」。逐项结论落在 `signoff-d4-dynamic-deliberation-adr.md` §6，档位 B 例外清单与豁免边界见该稿 §7。
- **D4 状态**：`prd.md:53` / `arch.md:30` / ADR-006 要求的「显式重评档位 + 另开 ADR + 四项逐项签字」已闭环，**允许进入 PLAN**；档位维持 2，按 §7.1 五条受限例外执行，任一失效须回 Joe 重评。
- **唯一豁免**：动态议事模式下 `prd.md:170`「仍是同一组 4 条」不再作为验收判据；离线 / `dry_run` / 调用失败回落 fixtures 时继续适用。其余 Out of Scope 与 V8 逐字断言不变。
- **实施仍被阻塞**：④ A 要求先签 `brief-b10-authentication.md` 的 ① 端点凭证 / ② `actor_ref` / ③ `approval_ref`；2026-11-15 只读核对三项签字位仍全空。本会话**未写任何实现代码、未新增端点、未 import `agent_factory.py`、未改 11 张表结构、未发真实外部 LLM 调用**。
- **只读准备**：`backend/prompts/` 7 份角色文本与 `utils/prompt_loader.py` 7 个加载函数齐备、无 import 期副作用，实施阶段可直接复用为逐角色指令前缀。
- **独立评审**：按 `A-PLAN.md:591-594` 仍须由未参与本会话的独立人出具报告，不由本会话自评。

---

## 鉴权 ①–③ 签字落地登记 · 2026-11-15

> 置于文末，不推高前部行号；`brief-b10-authentication.md` §5 已填入 Joe 结论，**④–⑤ 仍待拍板**。本登记不自证放行、不改写 `arch.md` ADR-012「未指定且不得推断」边界。

- **Joe 签字原文**：「鉴权 ①C（本机配 token）、②A + 消歧确认（请求级）、③A（不保留可配置关闭）」。
- **① C 端点凭证**：分层 + fail-fast。本机 `backend/.env` 已配置 `AGENT_RUN_TOKEN`（被 `.gitignore` 忽略，值不进版本库、不出现在文档与日志）；`settings` 加启动期自检：`AGENT_LIVE_ENABLED=true` 而凭证为空即拒绝启动。`AGENT_RUN_TOKEN` 只用于后端 HTTP 端点，D4 动态议事走后端薄层端点 → `runner.run()`，前端不持有密钥（9.4 Non-goals 继续成立）。
- **② A `actor_ref`**：**消歧确认**以 `arch.md:451` ③「会话级匿名标识 + 服务端签发、不建 users/auth_* 表」为准；生命周期定为**请求级**。B09 `POST /gates` 由服务端按 `request_id` 派生，不再信任请求体自报；B10 端点沿用同一函数。`gate_approval` 历史行 append-only、保留原值。
- **③ A `approval_ref`**：强制绑定本议题最近一条 `approved` 的 `gate_approval.id`，**移除可配置关闭**（`AGENT_REQUIRE_BOUND_APPROVAL` 不再是开关）。
- **仍待拍板**：④ API key 轮换 / 密钥管理、⑤ PIPL / GDPR 告知与留存（关联 B13 / F09 解冻链）。
- **D4 前置状态**：`signoff-d4-dynamic-deliberation-adr.md` ④ A 要求的「先签鉴权简报 ①–③」**已闭环**，动态议事可进入 §4 实施；独立评审仍须由未参与本会话的独立人出具。

---

## D4 §4 实施落地登记 · 2026-11-15（动态议事 · 真实 Agent / LLM）

> 置于文末，不推高前部行号。`prd.md` / `design.md` / `arch.md` 正文、`fixtures.js` / `db/seed.py` 逐字基线、11 张表结构**零改动**；本登记只记录已落地的代码与验证，不自证独立评审、不自证 B12 验收、不放行非可信网络部署。

### 1. 授权链（前置已闭环）

Joe 指令「2.做动态议事，真正调用后台服务接口生成……每个角色的发言也应该有调用真实接口」→ 四项签字 `档位 B + ①A + ②A + ③B + ④A` → 鉴权签字 `①C / ②A（请求级）/ ③A`。本登记为 §4 的代码实施，**未新增任何档位或豁免**；`prd.md:170` 的唯一豁免范围仍以 ADR §7.2 为准。

### 2. 后端落地

| 位置 | 改动 |
|---|---|
| `agent/runtime/contracts.py`、`app/schemas/agent_run.py` | 新增 `deliberation` 授权 scope；真实出域仍须显式给 `llm`，双 scope 不连带 |
| `agent/runtime/guard.py` | **仍是唯一闸门**：`check()` 内为 `deliberation` 开合法替代分支，用 `deliberation_authorization_bound / unused / not_revoked / not_expired` 替代 Gate 2 三项基线；原分支（③ A 强制绑定 `gate_approval.id`）一字未改，`publish` / `notify` 拒绝与总闸不变 |
| `agent/runtime/deliberation.py` | 新增业务层：显式授权票据（`secrets.token_urlsafe`、绑定议题、600s TTL、一轮 consumed）、按前端召集角色逐个 `RunSpec(agent_name=...)` → `runner.run()`，每位独立 `run_id` / 独立审计；额外 1 次主持人收敛生成共识；任一失败不写业务表 |
| `app/api/v1/deliberation.py` + `app/schemas/deliberation.py` | 4 个薄层端点：`POST /deliberation/authorize`、`POST /deliberation`、`GET /deliberation`、`POST /deliberation/revoke`；`app/main.py` 挂 `/api/v1` |
| `agent/llm/service.py`、`agent/runtime/runner.py` | 按 §7.1 #4 同步 `describe()` 的 `call_chain` / `readonly` / `non_goals` / `revocation` 登记 |
| 写库策略 | 动态发言写 `discussion_item` 的 `sort_order >= 101` 段，与 seed 的 1..4 基线**共存不覆盖**；共识 upsert 已有 `mission_consensus` 行（`agreement_pct=0` 表示「未评估」，不编造 86%）；`dry_run` / 失败不写业务表 |

**实施偏差（如实登记，比 ADR §7.4 更保守）**：未 import `utils/prompt_loader.py`。只读复核发现它经 `utils/logger_handler.py` 在 import 期执行 `os.makedirs(logs/)`，属于额外文件系统副作用。改为按 `settings.backend_dir / prompts/*.txt` 直读同一批逐字原文，仍完全落在 ② A「prompt 文本 + LLMService」签字范围内，且**不 import `agent/agent_factory.py`**。

**凭证口径（需独立评审复核）**：D4 专用端点不使用 B10 的 `X-Agent-Token`，以议事专用票据为凭证（不可枚举 / 一次性 / TTL / 议题绑定），避免把密钥放进前端；`X-Agent-Token` 继续适用于 B10 通用 `agent-runs` / `invalidate` 端点。此路径仅在档位 B「本机 / 可信网络」例外下成立，④–⑤ 拍板与独立评审完成前不得非可信网络部署。

### 3. 前端落地

- `services/repository.js`：`authorizeDeliberation` / `requestDeliberation` / `getDeliberation`，`LocalFixtureAdapter` 对应返回 fixture 回落值。
- `stores/mission.js`：`discussion` / `consensus` getter 改为动态优先、其余恒返回 `E.discussionOf()` / `E.consensusOf()`；新增 `startDeliberation()`（先推进状态机 → 必要时补 `createMission` → 显式授权 → 逐角色生成）、`loadDeliberation()`（刷新复原）、`_fallbackDeliberation()`；`reset` 清空动态内容。回落时带出真实错误原因。
- `Stage01Intake.vue`：「召集专家议事」切到 `startDeliberation()`，展示生成中 / 来源 / 回落原因；`Stage02Deliberation.vue` 消费动态发言与共识、按实际角色数计数；`Stage05Delivery.vue`「原始共识」与 Stage 02 同源并标注动态来源。21 个 `.vue` 集合未变。

### 4. 验证（2026-11-15，AI 侧，全程未发真实外部 LLM 调用）

- 后端 `pytest -q`：**51 passed / 39 skipped**（新增 `test_d4_dynamic_deliberation.py` 9 条：授权 append-only、伪造票据拒绝、Gate 2 前放行、逐角色独立审计、一次性票据 + 作废、dry_run / 总闸关回落、无副作用导入、白名单）；`alembic check`：**No new upgrade operations detected**（零漂移）；`smoke_b12.py` **8 步全过**；`py_compile` ✓。
- 前端 `npm run test`：**212 passed / 212**（8 files；新增 `deliberation.spec.js` 9 条；`fixtures.spec.js` 37 条逐字断言与 `engine.spec.js` 的 `discussionOf() === DISCUSSION` 全绿）；`npm run build` ✓、`npm run check:tokens` **PASS=74 FAIL=0**、`npm run lint` ✓；`read_lints` 0。
- 所有 live 路径测试均注入假 invoker；**本会话未调用任何真实 LLM endpoint、未花 API 额度**。

### 5. 剩余缺口 / 归 Joe 事项（不假装完成）

1. **真实出域调用由 Joe 在 UI 自行触发**：本机 `AGENT_LIVE_ENABLED=true` 已开闸，点击「召集专家议事」才会逐角色真实调用；本会话只验证闸门 / 授权 / 审计 / 写库，未替 Joe 发起外部调用，也不自证模型输出质量。
2. **独立评审**：按 `A-PLAN.md:591-594` 仍须未参与本会话的独立人出具报告；特别是上节「D4 专用票据凭证」是否可接受，须独立复核。
3. **④ API key 轮换 / ⑤ PIPL·GDPR 告知与留存仍待拍板**；B13 / F09 未解冻；B12 最终 UI 重放验收仍归 Joe；非可信网络部署未放行。
4. 既有缺口不变：`plan` / `tasks` / `seq` 后端持久化、`autoRunning=1` 续跑、五态决策写库仅 `revoke`、B07 `createMission()` 初始态分叉、`researcher` 未纳入（前端 `ROLES` 仅 6 位）。
5. 动态 `consensus.meta.degree` 显示「未评估」，不编造共识度；`prd.md:170` 仅在动态模式下豁免，回落态继续适用。

---

## D4 §4 补充收口 · 2026-11-15（长任务可见性 / 「收敛共识没变化」）

> 触发：Joe 上传 `?m=10` 的 Stage 02 截图，反馈「收敛共识，并没有变化」。本节只记录核查证据与增量修复，不改三份基线正文、不改 11 张表结构。

### 1. 只读核查结论：不是没生成，是生成耗时近 4 分钟

`audit_log` 时间线（UTC）：`05:30:03` `deliberation_authorized`（mission 10）→ `05:32:15` / `05:32:36` / `05:33:08` / `05:33:22` / `05:33:53` 五次 `agent_run_completed`（4 位角色 + 1 次主持人收敛，单次约 20–40s）→ `05:33:53` `deliberation_generated` + `deliberation_consumed`。`discussion_item` 已有 `sort_order=101..104`，`mission_consensus` 已写 `role_count=4 / agreement_pct=0`。

核查时 `GET /api/v1/missions/10/deliberation` 返回 `source=dynamic`，4 条发言与共识均针对「ai 梦想本」（合规风险自查、算法备案、梦境记录敏感个人信息、隐私政策、MVP 冒烟等），**不是旧的选品助手剧本**。截图时生成尚在途，页面显示的是离线回落基线，且**没有任何「生成中」提示** —— 这是本次要修的真实缺陷。

### 2. 增量修复（不新增业务能力、不扩大签字范围）

| 位置 | 改动 |
|---|---|
| `agent/runtime/deliberation.py` `run()` | 逐角色调用前追加 `deliberation_started` 审计行（`expected_runs`） |
| `agent/runtime/deliberation.py` `read()` / `_in_flight()` | `GET /deliberation` 增加 `in_progress` / `progress`；由已有 append-only 审计行推导（started 无终态行 + TTL×2 兜底），**不新增表 / 状态列** |
| `stores/mission.js` | `deliberationProgress`；`loadDeliberation()` 在服务端报在途时置 `loading` 并启动**有限轮询**（6s × 60 次上限），拿到 `dynamic` 自动切源；`reset` / 回落 / 成功 / 超时均清理定时器 |
| `Stage02Deliberation.vue` | 生成中显示「已完成 x/y 次调用，通常需要数分钟，完成后本页自动更新」，另显示动态来源与回落原因；刷新复原后无需手动判断 |
| `services/repository.js` | 两个 adapter 的 fixture 回落信封补齐 `in_progress` / `progress` |

### 3. 验证（2026-11-15）

- 后端 `pytest -q`：**53 passed / 39 skipped**（新增 2 条：在途进度、完成后闭环）；`alembic check` 零漂移；`smoke_b12.py` 8 步全过。
- 前端 `npm run test`：**214 passed / 214**（`deliberation.spec.js` 新增 2 条 fake-timer 用例：在途自动跟进、`reset` 清理轮询）；`check:tokens` PASS=74、`lint` ✓、`build` ✓、`read_lints` 0。
- 本机后端已自动重载：`GET /missions/10/deliberation` 已返回 `in_progress` 字段。
- **诊断副作用如实登记**：为定位问题发过一次 `mode=dry_run` 探针（不联网、不写业务表），在 `mission 10` 留下 5 条 `agent_run_completed` + 1 条 `deliberation_dry_run` append-only 审计行；**本会话仍未替 Joe 发起任何 live 真实出域调用**。

### 4. 给 Joe 的重放口径

刷新 `?m=10` 即可看到已生成的动态议事与共识；再新建议题点「召集专家议事」时，Stage 02 会先显示生成中进度，完成后自动切换，不必刷新。逐角色真实调用耗时取决于模型响应（本机实测约 3–4 分钟），期间页面明示「此刻显示的仍是离线事实基线」。独立评审与 ④–⑤ 拍板等归 Joe 事项不变。

---

## D4 §4 再补充 · 2026-11-15（真实发言时间，含日期）

> 触发：Joe 指出动态议事左侧 `09:04 / 09:07 / 09:10 / 09:13` 并非真实发言时刻，且「包含日期在哪」。本节只记录更正方式，不改三份基线正文、不改 11 张表结构。

### 1. 根因与硬约束

`_tm(clock, offset)` 由 `mission.clock`（分钟计数 542）派生 `HH:MM`，是 **B08 模拟时钟**，与真实调用时刻无关；`discussion_item.tm` 又受 ADR-012 表 CHECK 死锁：

```
CHECK (tm GLOB '[0-9][0-9]:[0-9][0-9]' AND tm <= '23:59')
```

即该列**物理上存不了日期**。同时 `fixtures.js` 的 `DISCUSSION` 逐字基线、11 张表结构与 `alembic check` 零漂移均不可动。因此不能靠改列或改基线解决。

### 2. 更正方式（不动表、不动基线、已生成轮次可回溯）

| 位置 | 改动 |
|---|---|
| `agent/runtime/deliberation.py` `_real_times()` / `_iso_utc()` | 由已有的 `deliberation_generated.after_json.run_ids` 逐条关联 `agent_run_completed.occurred_at`，回溯每条发言的真实完成时刻（UTC），转成带时区 ISO。**历史已生成轮次同样可回溯，无需重新调用 LLM** |
| `agent/runtime/deliberation.py` `read()` | 动态 DTO 增加 `at`（每条，ISO UTC）与 `generated_at`（本轮，ISO UTC）；`tm` 保留库内值但注明「仅为模拟时钟，真实时间见 `at`」；fixture 回落态 `generated_at=null`、无 `at` |
| `domain/format.js` `formatGeneratedAt()` | UTC ISO → 本机时区；`time` 模式给 `HH:MM`，默认给 `YYYY-MM-DD HH:MM:SS`；无效值回空串 |
| `Stage02Deliberation.vue` | 动态模式左侧时钟改用 `at` 的真实本机 `HH:MM`，发言者旁显示**完整日期时间 `2026-11-15 13:32:15`**；提示注明「时间为各次真实调用的完成时刻（含日期，已按本机时区显示）」。离线基线仍逐字显示 `09:02` 等，V8 零漂移 |

### 3. 本机实测（2026-11-15）

`GET /api/v1/missions/10/deliberation` 已返回：`generated_at=2026-11-15T05:33:53Z`，四条 `at` 依次为 `05:32:15Z / 05:32:36Z / 05:33:08Z / 05:33:22Z`；换算本机 `CST` 为 `13:32:15 / 13:32:36 / 13:33:08 / 13:33:22`，与 §8.1 的 `agent_run_completed` 审计时间线逐条吻合。库内 `tm` 仍是 `09:04 / 09:07 / 09:10 / 09:13`（CHECK 约束），但**不再用于动态模式的展示**。

### 4. 验证

后端 **54 passed / 39 skipped**（新增 1 条：`at` 与审计行逐条对齐、`generated_at`、库内 `tm` 仍为 HH:MM、fixture 回落无时间字段）；前端 **215 passed / 215**（`domain-helpers.spec.js` 新增 1 条环境无关时区格式化测试；`deliberation.spec.js` 夹具带 `at` 验证 store / 轮询不丢字段）；`check:tokens` PASS=74、`lint` ✓、`build` ✓、`alembic check` 零漂移、`read_lints` 0。

**边界**：真实时间只存在于 DTO / UI 层，未新增列 / 表；UTC 存储、按浏览器本机时区渲染；离线回落态继续使用逐字基线的模拟时钟。归 Joe 事项（独立评审、④–⑤ 拍板、B13 / F09、B12 UI 重放）不变。

---

## D4 §4 再补充 · 2026-11-15（事件流时间同步为真实时间）

> 触发：Joe 指出右栏「事件流」的 `09:05 / 09:04 / 09:03` 同样是模拟时钟，要求「时间信息也同步更新成真实时间」。本节**后端零改动**。

### 1. 核查结论：真实时间早已在后端，是前端丢掉了

`event_log.tm` 与 `discussion_item.tm` 一样受表 CHECK 死锁为 HH:MM；但该表**本来就有 `created_at TEXT NOT NULL`（UTC 秒级）**，且 `EventLogOut` / `mission_service._event_dict()` 已把它作为出参输出。前端 `reconcile()` 的 `event_logs` 映射只取 `seq/tm/kind/tx`，把 `created_at` 丢弃；`EventStream.vue` 又只渲染 `e.tm`。所以这是**前端展示链路问题，不是后端缺口**。

本机 `mission 10` 实测（UTC → 本机 CST）：

| seq | 库内 `tm` | `created_at`（UTC） | 真实本机时刻 | 事件 |
|---|---|---|---|---|
| 1 | `09:03` | `2026-11-15 05:29:59` | `2026-11-15 13:29:59` | 议题已创建 #10 |
| 2 | `09:04` | `2026-11-15 05:30:03` | `2026-11-15 13:30:03` | 已召集 4 位专家 |
| 3 | `09:05` | `2026-11-15 05:33:53` | `2026-11-15 13:33:53` | 动态议事已生成 |
| 4 | `09:05` | `2026-11-15 06:05:53` | `2026-11-15 14:05:53` | 共识已编译为计划契约 |

seq 3 与 4 的模拟时钟同为 `09:05`，真实时刻却相隔 32 分钟 —— 正是模拟时钟失真的直观证据。

### 2. 前端落地（后端代码零改动，表结构零改动）

| 位置 | 改动 |
|---|---|
| `domain/format.js` `toUtcIso()` | 把后端 `created_at`（`YYYY-MM-DD HH:MM:SS` UTC）转成带时区 ISO；畸形值回 `null` |
| `stores/mission.js` `pushLog()` | 本地即时事件也带 `at = new Date().toISOString()`，避免落库前显示模拟时钟 |
| `pushLogPersist()` / `flushLogs()` / `createMission()` 补录循环 | 用 `appendEvent` 返回的 `created_at` **覆盖**为服务端 UTC 权威时刻 |
| `reconcile()` | `event_logs` 映射保留 `at: toUtcIso(e.created_at)`；已存在的本地草稿事件按 `seq` 补齐 `at`，刷新后时间不丢 |
| `components/layout/EventStream.vue` | 左侧时钟改用真实本机 `HH:MM`；每条事件下方单独一行显示完整 `YYYY-MM-DD HH:MM:SS`；加「时间为服务端记录的真实时刻（含日期，按本机时区显示）」提示 |

`reset` 生成的初始 `09:02` 条目不带 `at`，离线基线仍逐字显示；`stamp()` 纯函数签名与四字段返回不变，`fixtures.spec.js` / `domain-helpers.spec.js` 的逐字断言零漂移。

### 3. 验证

后端 `pytest -q` **54 passed / 39 skipped**（本轮后端未改一行代码，无回归）；前端 `npm run test` **219 passed / 219**（新增 4 条：`toUtcIso` 有效/畸形值、`pushLog` 带 ISO、落库覆盖、`resumeMission` 复原与草稿补齐）；`check:tokens` PASS=74、`lint` ✓、`build` ✓、`alembic check` 零漂移、`read_lints` 0；本机 `GET /api/v1/missions/10` 四条 `event_logs[].created_at` 与上表逐条吻合。

**重放口径**：刷新 `?m=10` 后，事件流左侧显示 `13:29 / 13:30 / 13:33 / 14:05`，每条下方显示 `2026-11-15 13:29:59` 等完整日期时间。库内 `tm` 列保持 HH:MM 不动（表 CHECK），真实时间只在 DTO / UI 层，UTC 存储、按浏览器本机时区渲染。归 Joe 事项不变。

---

## D4 扩展 · Stage 04 真实执行接入 · 签字落地登记（2026-11-15）

> 依据 `signoff-d4-execution-adr.md`（D4「接真实 Agent 执行后端」决策的「执行」半边；D4 ADR §4 仅落 Stage 02，Stage 04 原为非目标）。Joe 2026-11-15 逐项签字：**① A ② A ③ A1 ④ A ⑤ A**。ADR 已生效、进入 PLAN；**⑤ A 前置经 Joe 2026-11-15 豁免独立评审、改 Joe 自审（pass）而解除（非独立评审闭环）；实施可启动，但 P0 治理意义未真正闭合，风险 Joe 自担；当前未实施、未写代码**。

### 1. 五项签字结论（摘要）

| # | 决策 | 结论 |
|---|---|---|
| ① | 档位重评 + 授权模型（跨 Gate 2） | 档位 **B 扩展**（保持档 2 不升档）；新增 `execution` scope，为 P1–P4 开 pre-Gate-2 合法替代分支（复用 D4 议事票据模式）；P5 真实发布沿用 Gate 2 `approval_ref` 绑定 |
| ② | 任务→智能体映射 + 执行方式 + 回写语义 | 复用 `prompts/*.txt` + `LLMService.invoke(LIVE)`，每任务独立 `RunSpec` / `run_id` / 审计；不 import `agent_factory.py`；回写语义采用建议值「真实结果回写 `task_runtime.status/progress`」 |
| ③ | 事实基线 / V8 处置 + 产物落库 | `EXEC_STEPS` 降级为离线基线 / 预期模板，8 步断言保留为回落；真实产物 **A1 不持久化**（仅回传前端，不新增表 / 列） |
| ④ | 副作用边界（P5 external 真实发布） | P5 真实执行只到「产出待发布文案 draft」，真实发布由人工在 Gate 2 approve 后手动完成；不突破 publish/notify 禁令，FR-13 零摩擦 |
| ⑤ | 鉴权 / 独立评审前置 | 接受 B10 + D4 鉴权 ①–③ 已闭环限制；**实施前必须先完成独立评审** |

### 2. 档位 B 例外清单修订（依 ④ = A，见 ADR §7.1）

在 `signoff-d4-dynamic-deliberation-adr.md` §7.1 基础上追加：允许 `sandbox` 级真实构建（P3 / P4，非对外副作用）；新增 `execution` scope 的 pre-Gate-2 授权分支（复用议事票据模式，不新增表）；真实产物默认不持久化（A1）。`publish` / `notify` 仍禁止接线。

### 3. 实施前置与归 Joe 事项（未闭环）

1. **独立评审（已豁免）**：D4 ADR §8 #⑤ 的「独立评审」要求经 Joe 2026-11-15 主动豁免，改 Joe 自我复核（pass）；⑤ A 前置据此满足（**非独立评审闭环**，风险 Joe 自担）。如未来需真独立复核，仍可由独立人补出报告。
2. **④ API key 轮换 / ⑤ PIPL·GDPR 告知与留存**仍待拍板；B13 / F09 未解冻；B12 最终 UI 重放验收仍归 Joe；非可信网络部署未放行。
3. 三份基线、`fixtures.js`、`seed.py` 逐字原文零改动；V8 门禁、11 张表、`alembic check` 零漂移约束继续生效。
4. **未做的事**：未写实现代码、未新增端点 / 表 / 列、未接线 PUBLISH / NOTIFY、未持久化真实产物、未替 Joe 发起任何 live 真实出域调用、未出独立评审报告。

---

## 委托函复核修订登记（2026-11-15）

> 触发：委托说明请求签字时，经通读文档 + 核对 `guard.py:199-203` / `A-PLAN:844-863` 等引用与代码，给出复核意见（见 `signoff-delegation-prereview-risk-note.md`，非评审结论、不解锁门控）。

### 1. 复核发现的 4 处实质风险

- **R0（结构性红线）**：本会话 AI 不得签独立评审人（委托说明 §0 / §14 / §81 三道锁）；Joe 委托方签字已落，缺的是具名独立评审人。
- **R1（自闭合漏洞）**：退出判据 §4 第 1 项"独立评审报告 **或** Joe 签字范围对齐记录即可闭合"——范围对齐 ADR 是同链产物，会令 P0 原样保留却显示"已闭合"。
- **R2（依据悬空）**：`gate03-report` 不在 `frontend/docs/`，实际位于工作区外 `workbuddy/2026-11-15-gate03-report/`。
- **R3（委派空缺却标已确认）**：§6 委托人/评审人/期限全空，§7 ③ 却写"委派已确认"。
- **R4（评审项 2 与合规义务卡死）**：≥5 真实受试者 vs F04 豁免只覆盖暂不执行、不覆盖 PIPL/GDPR——资源/排期决策，待 Joe 拍板。

### 2. 已修订（授权范围内，仅文档缺陷，不碰评审结论/门控）

- 委托说明 §4 第 1 项 + post-v09 ADR §4 第 1 项：删"或范围对齐记录"，改为**必须独立评审报告**、范围对齐 ADR 仅为输入资料。
- 委托说明 §1 + post-v09 ADR §1：补 `gate03-report` 真实绝对路径与"须从 Joe 处获取副本"。
- 委托说明 §6 / §7 ③：委派改"待具名指派"，§6 须具名 + 期限 + 利益冲突声明。
- 两文档 H1 标题：同步已签/已生效状态（去"草稿"）。

### 3. 仍待 Joe 决策 / 闭环

- **R4**：豁免期保持 ⑤ A 门控不解除（建议）or 现在补测但先走合规前置——待 Joe 选。
- **独立评审人具名指派（已豁免）**：Joe 2026-11-15 选 X——主动豁免独立评审要求，改 Joe 自我复核（pass）。原「具名独立评审人」路径终止；⑤ A 据此以自审解除（**非独立评审闭环**，P0 治理意义未真正闭合，风险 Joe 自担）。

---

## D4 扩展 · 实施前设计细化登记（2026-11-15）

> 承接 `signoff-d4-execution-adr.md`（⑤ A 已豁免自审解除）与用户决策「先出设计细化、再进代码」。规格已写入 `docs/signoff-d4-execution-design-spec.md`（仍非代码）。

### 1. 改动面（按文件）

- `contracts.py`：`SideEffect` 加 `EXECUTION`；`RunSpec` 增 `plan_item_code` / `execution_stage`。
- `guard.py` `check()`（:117）：仿 :142-144 议事分支新增 `execution` 分支（pre-Gate-2 下 `EXECUTION`+`LLM` 显式授权放行真实推理；`publish`/`notify` 仍拒，:199-203 不动）。
- `execution_service.py` `advance()`（:159）：authorized 时按映射调 `LLMService.invoke(LIVE)`，真实结果回写 `task_runtime`；`EXEC_WRITES`（:25-）保留 offline 回落；新增内部 `_run_real_task()`。
- `execution.py` 端点：透传 `execution` 票据；`AdvanceResult` 增 `real` 增量（draft 等）。
- 前端 `engine.js`（:300-305）/ `repository.js`：消费 `real` 增量覆盖 `EXEC_STEPS` 预期；不新增端点。
- 测试：`test_guard_execution.py`（授权矩阵）、`test_execution_real.py`（mock 真实调用 + A1 不持久化 + 回落）。

### 2. 关键不变量（实施须守住）

- 不突破 `publish`/`notify`（guard.py:199-203）；P5 仅产出 draft，不发布。
- 真实产物 **A1 不持久化**（不新增表/列，`alembic check` 零漂移）；V8 门禁、11 表、三份基线逐字原文不变。
- FR-13 不破（`gate_done=0` 时 P5 不标记完成）；不 import `agent_factory.py`。

### 3. 状态与下一步

- 设计细化已就绪、待 Joe 确认后按 §5/§7 测试回归落地；当前**未写任何实现代码、未发起 live 真实出域调用**。
- 仍待办：④ API key 轮换 / ⑤ PIPL·GDPR 告知留存、B13/F09 解冻、非可信网络放行（按序）。

---

## D4 扩展 · 实施落地登记（2026-11-15）

> Stage 04 真实执行层已按 `signoff-d4-execution-design-spec.md` 落地。`⑤ A` 门控此前经 Joe 豁免自审已解除（非独立评审闭环）。

### 1. 改动文件（均为既有缝点，无新表/列）

- `agent/runtime/contracts.py`：`SideEffect` 加 `EXECUTION`；`RunSpec` 加 `plan_item_code` / `execution_stage`。
- `agent/runtime/guard.py`：`check()` 新增 `execution` 分支（pre-Gate-2 下 `EXECUTION`+`LLM` 显式授权放行真实推理）；`_deliberation_grant` 重构为通用 `_grant_check`（deliberation/execution 共用）；`publish`/`notify` 仍拒（:199-203 不动）；`REVOCATION` 加 execution。
- `app/services/execution_service.py`：`advance()` 加 `execution_auth` 真实通道（命中 `REAL_MAP` 任务调 `runner.run` → `LLMService.invoke(LIVE)`，真实回写 `task_runtime`，draft 仅入 `AdvanceResult.real`）；新增 `authorize_execution` / `revoke_execution` / `_run_real_task` / `_execution_prompt` / `REAL_MAP`。
- `app/schemas/execution.py`：`AdvanceResult.real` 增量 + `ExecutionAuth` / `AdvanceRequest` / `ExecutionAuthorizeRequest` / `ExecutionRevokeRequest`。
- `app/api/v1/execution.py`：新增 `/execution-authorize` `/execution-revoke` 端点；`/advance` 透传 `execution_auth`。
- 前端 `src/domain/engine.js`：`advance` 叠加 `payload.real` 覆盖；`src/services/repository.js`：`authorizeExecution` / `revokeExecution` / `advanceMission`（含 `LocalFixtureAdapter` 离线回退）。

### 2. 验证（本机）

- 新增测试 `tests/test_guard_execution.py`（4 项：执行授权通过 / publish 仍拒 / 伪造 ref 拒 / 作废后拒）+ `tests/test_execution_real.py`（4 项：真实回写 done/100、P5 仅 draft 且 FR-13 不标记完成、无授权回落 offline、授权/作废 append-only）。
- 全量回归：`62 passed, 39 skipped, 0 failed`。
- `alembic check`：**No new upgrade operations detected**（零漂移，未新增表/列）。
- V8 门禁、11 张表、三份基线逐字原文未动。

### 3. 守住的不变量

- 不突破 `publish`/`notify`（guard.py:199-203）；P5 仅产出 draft（status=review，FR-13：gate_done=0 不标记完成）。
- 真实产物 **A1 不持久化**（draft 仅 `AdvanceResult.real` 回传前端，无新列）。
- 真实 LLM 调用仍锁在 `AGENT_LIVE_ENABLED` 服务端总闸 + `execution` 授权票据 + `scope=llm` 显式授权；**本次验证全程 mock 假 invoker，未发起任何真实出域调用**。

### 4. 仍待办（未变）

- ④ API key 轮换 / ⑤ PIPL·GDPR 告知留存、B13/F09 解冻、非可信网络放行（按序）。
- 真实执行 UI 触发接线（前端方法已就绪，UI 触发按钮/令牌获取为后续 UI 任务，由 Joe 决定）。

---

## v0.9 后范围对齐 + 独立评审委托 · 签字落地登记（2026-11-15）

> 依据 `signoff-post-v09-scope-realignment-adr.md`（范围对齐 ADR，对应 `gate03-report` §5 建议动作 1）与 `signoff-independent-review-delegation-brief.md`（独立评审委托说明）。Joe 2026-11-15 两项均签：「signoff-post-v09-scope-realignment-adr.md 通过」「signoff-independent-review-delegation-brief.md 通过」。

### 1. 两项签字结论（摘要）

| 文档 | 签字结论 |
|---|---|
| 范围对齐 ADR（§5 ①–③） | 变更 A / B / C 范围对齐登记生效；与 `review-v0.9.md` 时点快照边界确认；委托独立评审（§4）确认并签发 |
| 独立评审委托说明（§7） | 委托范围 / 依据 / 退出判据确认；评审人委派确认（评审人待填 §6）；本说明自签发可交付独立评审人 |

### 2. 状态与门控

- **范围对齐已生效**：v0.9 后「评审覆盖缺口」的 Joe 签字路径已落地；`review-v0.9.md` 仍为 11-12 时点快照（`:688` 指针不变），本登记不替代其终稿。
- **独立评审委托已签发、待评审人执行**：评审报告未出前，**D4 扩展（Stage 04）§3 ⑤ A 实施门控不解除**——委托发出 ≠ 评审闭环。
- 三份基线、A-PLAN 前部行号、`review-v0.9.md` 零改动；档位 B 例外（不接线 publish/notify）维持。

### 3. 归 Joe 事项（未闭环）

1. **指派独立评审人**（委托说明 §6 待填），由未参与 2026-11-15 本会话的独立人出具报告；评审须覆盖 `gate03-report` §5 三项退出判据（覆盖缺口 / F04 ≥5 真实受试者含 ≥2 非开发者 / Stage 04 副作用 + PIPL·GDPR 合规）。
2. **独立评审报告闭环后**，方解锁 D4 扩展 §3 ⑤ A，方可按 `signoff-d4-execution-adr.md` §4 路径实施 Stage 04 真实执行层。
3. ④ API key 轮换 / ⑤ PIPL·GDPR 告知与留存仍待拍板；B13 / F09 未解冻；非可信网络部署未放行。
4. **未做的事**：未实施 Stage 04 代码、未自行突破档位 B、未替 Joe 发起任何 live 真实出域调用、未出独立评审终稿。

---

## ④⑤ 鉴权子决策 · 现状核查与实测口径登记（2026-11-15 · 已拍板 ④=C / ⑤=A）

> 触发：Joe 就「实测一轮真实执行」选择「**先补 ④–⑤ 再测**」，并定实测样本口径为「**纯虚构占位议题**」；随后拍板 ④=C、⑤=A 并给出执行顺序（台账代码 → B13 材料 → 实测）。完整分析写入 `brief-b10-authentication.md` §6。

### 1. 真机现状核查（只读，未改配置、未发调用）

- `backend/.env`：`CHAT_API_KEY` / `PRAISON_API_KEY`（非空、长度正常）、`EMBEDDING_API_KEY`、`AGENT_RUN_TOKEN`（len=43）均已配置，`AGENT_LIVE_ENABLED=true`。
- 仅核查"是否设置 / 长度"；**密钥值未读取、未记录、未入日志或审计**。
- 后端在跑（`GET /openapi.json` → 200，mission v2 API）；Stage 04 代码已收尾（`pytest`：**62 passed / 39 skipped**，无回归）。

### 2. ④⑤ 决策结论（Joe 2026-11-15 已拍板，签字区见 `brief-b10-authentication.md` §5）

- ④ = **C**：env 注入 + 启动期存在性校验 + 轻量轮换台账（已实施，见下方落地登记）。
- ⑤ = **A**：绑定 B13→F09 解冻链；授权起步准备材料（见 `brief-b13-unfreeze-materials.md`）；B13 / F09 两份 ADR **仍维持冻结**，本轮未解冻。

### 3. 虚构议题实测的合规边界（Joe 已定口径）

- 实测样本 = **纯虚构占位议题**（无姓名 / 证件 / 手机号 / 账户 / 健康等个人信息）→ 出域 dashscope 不构成个人信息出境 → PIPL / GDPR 义务在**该实测场景不适用**。
- **边界**：不豁免 B13 / F09 冻结；生产 / 真实议题仍须走 ⑤ 解冻链；虚构议题不得混入真实数据。

### 4. 门控与归 Joe 事项

- ④–⑤ 已拍板 + 边界口径已确认；但**虚构议题实测仍须 Joe 另行授权签发 execution 票据**，本轮未签发、未发起真实出域调用。
- 仍待：B13 / F09 解冻签字（材料见 `brief-b13-unfreeze-materials.md`）、非可信网络部署放行（按序）；④ C 台账最终落点与留存口径并入 B13 签字定。

---

## ④ C / ⑤ A 执行落地登记（2026-11-15）

> 承接 Joe 拍板「④ 选 C 先补台账代码；⑤ 选 A 起步准备 B13 材料；之后才实测」。按此顺序完成前两步，**未进入实测**。

### 1. ④ C · 轻量 key 台账（已实施）

- 新模块 `agent/llm/key_ledger.py`：启动期只读 `check_key_presence()`（只回布尔、绝不回值，非致命）+ append-only 轮换台账 `append_rotation()`（白名单字段、疑似密钥字面量拒写 fail-closed）+ `read_ledger()` / `ledger_info()`。落点 `data/key_rotation_ledger.jsonl`（git 忽略），可由 `KEY_ROTATION_LEDGER_PATH` 覆盖；最终落点 / 留存口径并入 B13 签字定。
- `agent/llm/service.py` `describe()` 增 `key_presence` / `rotation_ledger` 登记段；`app/main.py` 启动期登记存在性（只布尔到日志）；`app/api/v1/agent_runs.py` 增只读 `GET /agent/key-rotation`（不含密钥值）。
- 真机台账已写 3 条基线登记（chat/praison/embedding，纯事实、无值）。
- 测试 `tests/test_key_ledger.py` 8 项（存在性只布尔 / 白名单 / 拒写密钥字面量与 key 形态 / append-only / 端点脱敏）；全量回归 **70 passed / 39 skipped**；`alembic check` 零漂移；未新增表 / 列。

### 2. ⑤ A · B13 解冻材料准备（已起步，未解冻）

- 清单 `docs/brief-b13-unfreeze-materials.md`：按 B13 §4 三项前置整理（B10 解冻已满足；留存期限 / 备份 RPO·RTO / 异地口径 / PIPL 落点待拍板；与 F09 对齐），每项给选项 + 影响 + 建议，**签字区留空**。
- 本轮不替 B13 / F09 签字、不自证放行、不解锁门控；B13 / F09 仍冻结。

### 3. 实测（未启动）

- 虚构议题实测为顺序最后一步，须 Joe 另行授权签发 execution 票据；样本为纯虚构占位议题（无个人信息，按 §6.3 边界豁免 PIPL/GDPR，但不等于解冻）。
- 未签发任何票据、未发起任何真实出域调用。

---

## ⑤ A 补充 · B13 §2 备份脚本 + §3 告知文案草案（2026-11-15）

> 承接 Joe 2026-11-15 两次「要 / 继续补 §3」——补齐 B13 材料清单里两项落地细节。均为候选 / 草案与决策输入，不替 Joe 定策略、不解冻、不放行、不做真实出域调用。

### §2 备份脚本候选实现

- 新增 `backend/scripts/backup_mission_db.py`：SQLite 在线备份 API `Connection.backup()` 产出事务一致快照（真机为 WAL 模式，直接 `cp` 会漏未 checkpoint 事务）；快照后 `integrity_check`、sha256/大小、append-only 登记 `backup_register.jsonl`（不记密钥值）。只读打开源库，默认不删旧备份、不联网、不做异地传输。落点默认 `data/backups/`（git 忽略），`--out-dir` 可覆盖（含离线介质）；`--dry-run` 预演。
- 测试 `tests/test_backup_script.py` 6 项（WAL 数据覆盖 / 完整性 / 源库不被改写 / 登记 append-only 且无密钥 / dry-run 不落盘 / 失败登记）；全量回归 **76 passed / 39 skipped**，`alembic check` 零漂移。RPO / RTO / 异地 / 留存口径仍在材料清单 §2 签字区留空待 Joe 拍板。

### §3 告知文案草案

- `brief-b13-unfreeze-materials.md` §3 增 3.1–3.5：PIPL 中文告知 + GDPR 英文要点 + 命中提示（草案）、触发字段集合（前端 L06 `topic`/`forbid` 与后端 B13 标注须一致）、留存说明口径（不预填天数、引用 §1）、出域事实核对（以 `GET /api/v1/agent/llm` 的 base_url 为准）、待签字段区（处理者 / DPO / 行权渠道留空）。
- 落点约束对齐 F09 §1：复用 `L06 Stage01Intake` 现有 `dual-note` 提示位，不改视觉、不新增页面 / 组件；`L01` 不设常驻横幅。
- **为何不落地代码**：F09 §4 放行前置（B13 解冻 + F09 签字 + 与 B13 对齐）未闭环，F09 §5 明确「前端告知但后端无留存策略」为合规错位；措辞 / 触发字段 / 处理者主体均待 Joe 签字，签字区全部留空。
- 边界重申：虚构议题实测按 `brief-b10-authentication.md` §6.3 豁免，仍待 Joe 另行授权；B13 / F09 仍冻结；未发起任何真实出域调用。

### §7 一次签完回填总表

- `brief-b13-unfreeze-materials.md` 新增 §7：把 §1–§6 散落的待签字段汇总为一张表，分 A 留存与备份（8 项）/ B 告知文案（4 项）/ C 触发口径与法律主体（9 项）/ D 授权与联动（4 项），共 25 项，每项给候选·建议 + 来源 + 留空结论列，末尾签字区留空。
- 用法与边界写明：回填 + B13/F09 正式 ADR 签字才算前置 2/3 闭环；本表不签发票据、不发起真实出域调用、不解冻。纯文档汇总，未改代码、未跑测试。

### §1/§2/§7 Joe 拍板回填（2026-11-15）

- Joe 拍板三项指标：**审计留存期限 = 1 年**（固定期后归档，不滚动删除——append-only / B11）、**RPO = 1 小时**（2026-11-15 当日由 20 分钟修正）、**RTO = 2 小时**。已回填 `brief-b13-unfreeze-materials.md` §1 / §2 签字区、§7 总表 A1–A4 与 §6 状态。
- **点明两处能力 / 口径张力（未掩盖）**：① RPO 1 小时 > 现有 `backup_mission_db.py` 手动快照能力，需每小时定时快照 + 恢复演练方能达成（比原 20 分钟宽松，无需 WAL shipping），实现未做；② 留存 1 年到期处置（归档落点 / 是否移出主库）未定，只能归档冷存不可删。均待 Joe 后续授权，本节只登记指标、不自证达标。
- A5–A8（异地/落点/脚本启用）与 B/C/D 组仍留空待 Joe；B13/F09 仍冻结、未签票据、未发起真实出域调用。纯文档回填，未改代码。

### §3.6 本地/离线告知三原则补入（2026-11-15）

- Joe 补充三条原则：① 本地处理"数据不出设备"声明 ② 离线功能边界（哪些离线可用 / 缓存是否同步云端）③ 敏感信息"非必要不录入" + 本地加密措施。
- **只读核查发现两处事实冲突，如实登记不照抄**（否则构成误导性声明）：① 本项目非纯本地——议题 `topic`/`forbid` 落服务端 `mission.db`、D4 prompt 出域 dashscope，仅 fixtures 阶段不出设备；前端明确不落 localStorage（id 仅入 URL）、**无离线缓存自动同步机制**。② `mission.db` 明文 SQLite（WAL），**无 SQLCipher / Keychain / 字段级加密**（已查无实现），不能声明"已加密"。
- 已在 `brief-b13-unfreeze-materials.md` §3.6 逐条登记「原则 + 现状差距 + 处置选项（建议选如实告知项）」+ 留空签字区；§7 新增 E 组三项回填表。任何"数据不出设备 / 已加密 / 离线自动同步"声明在当前架构下不成立，须 Joe 先定方向、必要时先补实现。未改代码、未解冻、未发起真实出域调用。

### 采纳"如实告知"建议 · 文案草案调整（2026-11-15）

- Joe「采纳建议，按建议的来调整」：E1–E3 定为**如实告知、均不立项**（纯本地模式 / 离线同步 / SQLCipher·Keychain 加密不采纳）。
- 据 §3.1 文案草案修订：(a) 中文、(b) 英文告知改为"输入保存至服务端数据库（非仅本地）+ 出域 LLM + 留存 1 年 + 当前无字段级加密 + 避免敏感信息"；**新增 (d) 离线边界告知**（离线仅内存态、无本地缓存、无自动同步、提交后按服务端告知处理）。§3.3 留存口径由错的"永久保留"改为已拍板的 **1 年**。§3.5 签字区增 (d)。
- §3.6 三条处置选项标记 ✅ 已采纳并指向 §3.1；§7 E1–E3 与签字区、回填进度同步标记已签；A1–A4 保持不变。
- 边界：文案**仍为草案**，未写入前端源码、未解冻 F09/B13、未签票据、未发起真实出域调用；文案定稿仍须 F09 本稿签字。纯文档调整，未改代码。

### A5–A8 采纳建议回填（2026-11-15）

- Joe「按照建议推进」采纳 A5–A8：A5 本地 + 离线介质副本（手工）、**不异地**；A6 `data/backups/` + 按需 `--out-dir` 手工拷离线介质；A7 key 台账留存随 §1 = 1 年、纳入备份范围；A8 启用 + 每小时定时调度 + 恢复演练。已回填 `brief-b13-unfreeze-materials.md` §2 采纳结论表、§5、§6、§7 A 组表格/进度/签字区（A1–A8 全签，B/C/D 仍空）。
- **实现差距如实标注（未自证达标）**：A7「台账纳入备份」需小改 `backup_mission_db.py`（当前只备 `mission.db`）、A8 每小时调度（launchd/cron）+ 恢复演练验证 RTO ≤ 2h **均未实施**，属实现变更、待 Joe 单独授权；RPO 1 小时仍是指标签字非达标。调度配置拟用项目内 plist 模板 + 安装说明，不直接装到用户级目录（工作区外）。
- 边界：B13/F09 仍冻结、未签票据、未发起真实出域调用。纯文档回填，未改代码、未启动任何定时任务。

### 按建议推进 · B/C/D 回填 + 归档落点 + A7/A8 实现（2026-11-15）

> 承接 Joe「按建议推进」（对上一轮「需单独授权」的回应）。按建议方向推进所有可推进项，边界项保留不替签 / 不代填。

**文档回填**（`brief-b13-unfreeze-materials.md`）：
- §7 B1–B5 采纳告知草案（含新增 3.1d 离线段）+ 中英合并；C1–C4/C8/C9 采纳触发口径与识别方式；D1/D2 登记对齐与已授权起步。**C5–C7（处理者 / 联系方式 / DPO）真实法律主体不代填、保持留空；D3（B13 正式解冻 ADR）/ D4（虚构实测授权）门控不替签、保持留空。**
- §3.5 草案签字区同步采纳状态（法律主体与 F09 签字仍留空）；§1 到期归档口径按建议定为**离线介质冷存、不删除**（与 A5 一致，归档任务定时化待授权）；§6 / §7 进度与签字区同步。
- 已签汇总：A1–A8 / B1–B5 / C1–C4,C8,C9 / D1–D2 / E1–E3；未签：C5–C7 / D3 / D4。

**A7 实现（key 台账纳入备份）**：
- `agent/llm/key_ledger.py` 增公开 `ledger_path()`，更新落点 / 留存说明为 A7 口径。`scripts/backup_mission_db.py` 备份 DB 后把脱敏台账拷成 `key_rotation_ledger_<stamp>.jsonl` 入同一目录；登记只记文件名 / 大小 / sha256（不记密钥值、不暴露绝对路径），台账缺失记 skipped 不使备份失败，拷贝异常记 failed 保留 DB 快照；`--no-ledger` 可关闭。
- 测试 A7 三项（副本内容一致 + 无密钥 / 无路径泄漏、缺失 skipped、禁用不拷贝）。

**A8 实现（调度模板 + 恢复演练）**：
- 新增 `scripts/mission-backup-hourly.plist.example`：launchd 每小时调度模板（占位符 + 启用步骤注释），**留在仓库为 .example，未安装、未被 launchctl 加载**，不直接写工作区外目录。
- 新增 `scripts/restore_drill.py`：只读恢复演练（integrity_check 必过、elapsed_seconds 供核对 RTO ≤ 2h、行数差异仅 warn、登记 append-only 只记文件名）；不碰真机库、不联网、不出域。
- 测试 A8 五项（ok+只读 / 损坏判失败 / 缺失判失败 / 登记无密钥无路径 / 行数差异不判失败）。
- 临时库端到端验证：备份（含台账 copied）→ 演练 ok、integrity ok、WAL 数据被覆盖。

**验证与边界**：全量 **84 passed / 39 skipped**（原 76 + 新增 8），`alembic check` 零漂移。此时尚未安装定时任务、未碰真机、未签票据、未发起真实出域调用。

### 直接开干 · 真机备份 + 演练 + 调度上线（2026-11-15）

> 承接 Joe「抛开文档规定，直接开干」——把上节标"待授权"的技术动作真正落地。边界未动：不替签 ADR、不编造法律主体、不签票据、不发起真实出域调用。

- **真机备份**：`python3 scripts/backup_mission_db.py --actor joe --request-id B13-A8-manual` 对真机 `mission.db`（168K）+ 台账（614B）执行，产出 `data/backups/mission_20261115_133141.db`，`status=ok` / `integrity=ok` / sha256 已记 / 台账 `copied`。默认落点 `data/backups/`（gitignore）。
- **真机恢复演练**：`python3 scripts/restore_drill.py --snapshot <上述快照> --compare-source` → `status=ok`、`integrity=ok`、`count_diff={}`（与源库各表行数一致）、`elapsed 0.006s`；只读、未改快照、未碰真机库。
- **调度上线**：由模板生成 `~/Library/LaunchAgents/dev.mission.backup.hourly.plist`（工作区外，Joe 单独授权），`plutil -lint` OK，`launchctl load` 加载，`launchctl print` 显示 `runs=1 / last exit code=0`。`kickstart -k gui/501/...` 验证产出 `actor_ref=launchd-hourly / request_id=B13-A8-hourly` 的快照（integrity ok、台账 copied），调度日志写入 `backup_scheduler.log`。`StartInterval=3600` / `RunAtLoad=false`：加载后每小时自动触发。
- **停止方式**：`launchctl unload ~/Library/LaunchAgents/dev.mission.backup.hourly.plist`（已写入 plist 注释）。
- **登记说明**：`backup_register.jsonl` 有一条 `request_id=B13-A8-envtest`（排查 launchd 为何未立即产出时手动复现用，同为 ok 有效快照），如实保留不改 append-only。
- **未闭环（非技术动作）**：RPO 1 小时持续达成须累积周期记录核对（当前仅手动 1 次 + kickstart 1 次）；D3 B13 解冻 ADR、D4 虚构实测授权仍须 Joe 本人签；C5–C7 法律主体仍留空；未签票据、未发起真实出域调用；F09/B13 仍冻结。


### confirm 派发落库 task_runtime（长期方案 · 2026-11-15）

> 承接「推进执行无进度」问题的最小修复（hydrate 兜底补 queued）之后，按 Joe「按长期方案推进」补全跨端契约：让服务端成为 task_runtime 事实源，刷新复原不再依赖前端兜底。

- **问题根因**：原系统无 confirm→落库契约——`plan_item` 只由 seed 写、`task_runtime` 只在 `advance` 按需建；前端 confirm 只在内存建 queued，refesh 后 `tasks={}` → `applyWrite` 因缺 runtime 全跳过，出现「STEP 走、进度恒 0%」。
- **后端**（新增端点 `POST /missions/{id}/plan/confirm`）：
  - `app/schemas/execution.py` 加 `PlanConfirmRequest`（只传 code，不传 status/progress——初始态由服务端定）/ `PlanConfirmResult`；
  - `app/repositories/execution_repo.py` 加 `list_enabled_plan_items_by_codes` / `list_task_runtimes`；
  - `app/services/execution_service.py` 加 `confirm_plan`：**幂等**——已存在 runtime 不重置（刷新/重放 confirm 不把进度打回 queued），仅对启用但缺行的 code 建 queued/0；跳过不存在/is_on=0 的 code（BR-02）；写一条 `plan_confirm` audit（append-only）；
  - `app/api/v1/execution.py` 注册端点。
- **前端**：`repository.js` 加 `confirmPlan`（+ LocalFixtureAdapter no-op，离线不假装落库）；`stores/mission.js` 在 confirm 动作后 fire-and-forget 调用，失败仅 toast 不阻断本地推进。`_applyServerState` 的 queued 兜底**保留**作老议题（未落库）兼容。
- **验证**：临时库端到端 confirm 5 项 → reconcile 返回 `plan_items=5 / task_runtimes=5 / ALL_QUEUED=True`；幂等重放不重置 running/45；skip is_on=0 与不存在 code。全量 **后端 88 passed / 39 skipped（+4）、前端 223 passed（+3）**，`alembic check` 零漂移，lint 0 错误。
- **边界**：未碰真机库、未签票据、未发起真实出域调用；F09/B13 仍冻结，D3/D4/C5–C7 仍待 Joe。此变更是数据结构落库，不含任何解冻/放行语义。

### 议事 loading 标识 + 完成后自动刷新展示（2026-11-15）

> Joe 截图反馈：召唤专家议事后台调模型期间前端无明显 loading；且生成完成后要手动刷新页面才显示动态内容。

- **根因 1（响应性固化）**：`Stage02Deliberation.vue` 用 `const discussion = store.discussion` 把 Pinia getter 取值固化在挂载瞬间，loading 完成切 `dynamic` 后组件不更新，只能手动刷新。`Stage05Delivery.vue` 的 `consensus` 同坑。
- **修复**：两处改为 `computed(() => store.xxx)` 透传（Stage05 补 `computed` import）。
- **根因 2（loading 不醒目）**：原只有一行小字 hint。升级为 `.loading-box` 状态块（spinner 动画 + 进度文案 + `role=status`/`aria-live=polite`），文案明确「完成后自动更新，无需刷新」。
- **验证**：新增组件回归 3 项（loading 块渲染、切 dynamic 自动更新、默认态不渲染）；反向验证成立——临时还原固化写法时响应性用例变红，修复后全绿。前端 **226 passed（+3）**，lint 0 错误。后端议事为同步模式（POST 阻塞至完成返回），`in_progress` 轮询为前端预留逻辑，本次未改。
- **边界**：未改后端、未动出域调用、未碰真机库；F09/B13 冻结与 D3/D4/C5–C7 待签状态不变。

### 推进执行切换为服务端驱动 /advance（2026-11-15）

> 承接 Joe「推进执行改为调后端 /advance（服务端回写 runtime，前端拿返回刷新）」。此前编排执行是纯前端 engine 计算 + PUT 标量 + POST events，`/advance` 端点虽已存在但前端未接线。

- **后端**：
  - `AdvanceResult` 加 `task_runtimes`（带 `plan_item.code` 的权威快照），前端一次拿返回即可刷新，无需再 reconcile；正常推进与三种早返（verified/gate_open/completed）都回传。
  - **BR-11 服务端纵深防御**：新增 `verified=1 → advanced=false / reason="verified"` 早返。此前 BR-11 仅前端 engine 守卫，切后端会绕过闸门，属必须先补的安全边界。
  - **乐观锁修正**：服务端 advance 递增 `mission.version` / `updated_at`。此前只改 exec_step 不 bump version，前端拿返回刷新 missionVersion 会回退，后续 PUT 触发 409。
  - `execution_repo.task_runtime_snapshot()`：join plan_item 取带 code 的 runtime。
- **前端**：
  - `dispatch('advance')` 且已落库 → 走 `syncAdvance()`：`POST /missions/{id}/advance`，返回后 `_applyAdvanceResult` 用服务端 `task_runtimes` 覆盖 `tasks`、用 `exec_step/gate_* /verified/version` 覆盖推进标量。
  - **后端为唯一写入方**：该路径跳过前端 `flushLogs` / `queueStateSync`，避免 event_log 双写与标量覆盖。失败仅 toast 并保留本地 engine 结果（离线可跑通）。
  - **不覆盖** `clock`（后端不递增，覆盖会回退 BR-08 单调时钟）、`roles`（后端 JSONText 字符串 vs 前端数组）、stage/maxStage/topic。
  - **并发边界**：`advanceInFlight` 期间再次 advance 返回空操作（防连点 / 自动链本地 STEP 领先）；`syncAdvance` 记录 originId，reset 后旧响应不写回新会话；reset 清标记。
  - 按钮 loading：`advanceInFlight` → Stage04 → OrchestratorHeader → AppButton `:loading`。
- **测试**：后端 `tests/test_advance_contract.py` 4 项（runtime 快照 / verified 守卫 / 早返快照 / 真实 API 端点）；前端 store 6 项（后端覆盖、离线回落、失败保留、advanced=false 回滚、并发空操作、reset 隔离）+ 组件 1 项（按钮 loading）。
- **验证**：全量 **后端 92 passed / 39 skipped（+4）、前端 233 passed（+7）**，`alembic check` 零漂移，lint 0 错误。
- **边界**：未签票据、未发起真实出域调用（D4 live 需执行授权票据，日常推进走 mock EXEC_WRITES）；未碰真机库；F09/B13 冻结与 D3/D4/C5–C7 待签状态不变。

### 真机联调：前后端数据真实交互打通（2026-11-15）

> Joe 本次口头声明「F09/B13 解冻；D3/D4/C5–C7 签字通过」，并要求「走通整个流程，前后端数据真实交互起来」。
> 本登记把**技术事实**与**治理签字载体**分开记录，不混为一谈。

**根因（真实数据没交互起来的硬阻塞）**：`db/seed.py` 只给 `mission_id=1` 建 P1–P5 计划项与 8 步脚本；前端新建的议题 2–11 在真机 `mission.db` 里是**空壳**（仅 mission 行，`plan_item=0 / exec_step=0 / task_runtime=0`）。因此 confirm 全 skipped、/advance 建不出 runtime、刷新复原只拿到 fixture 兜底。此前所有验证都是 stub fetch + 临时 SQLite，从未真机跑通。

**修复（纯技术动作，不需要任何签字）**：
- 新增 `backend/db/baseline.py` 作为 P1–P5 / 8 步脚本**唯一事实源**（纯数据，无 models/settings 副作用）；`db/seed.py` 改为 import `PLAN as _PLAN, EXEC as _EXEC`，`test_fixtures_seed_contract.py` 逐字契约 4 passed 不受影响。
- `mission_repo.ensure_baseline(session, mission_id)`：幂等复制基线（已有任一 plan_item 则返回 0）；`create_mission` 在**同一事务**内调用，新建议题落库即带 5 项计划 + 8 步脚本。
- 真机**回填**历史空壳议题 2–11（各 13 行）；核验后 13 个议题全部 `plan_item=5 / exec_step=8`。
- 新增 `backend/tests/test_new_mission_baseline.py` 2 项（新建议题基线 + 幂等，含 confirm/advance/reconcile 串跑）。

**真机联调结果（真实 HTTP + 真机 `mission.db`，非 stub）**：
- 服务：`uvicorn --reload :8000`（`/health` 200）、`vite :5173`（页面 200）。Vite 仅监听 IPv6 `::1`，经 `localhost` 代理 `/api/v1` 200 真实返回模板。
- 前端 4 个关键模块经 Vite 真实编译 200、无 Transform error。
- 按**前端真实请求形态**新建议题 13（含 `X-Actor-Ref`、草稿事件补录、confirm codes、advance、resume、PUT `_statePayload`）全链路通过：
  `CREATE v1 → confirm 5 queued → advance×3（version 2/3/4，P1 done/100）→ RESUME plan=5 runtime=5 events=5 → PUT v4→v5 无 409`（上轮修的 version bump 在真机生效）。
- 议题 12 走完 8 步 + Gate 2：`Gate 2 approved → gate_done=1 → Step 7/8 → completed 早返`；`verified` 守卫真机返回 `reason=verified`；真机 DB 落 `task_runtime=5 / event_log=9 / audit=7(1 confirm + 6 advance)`。
- **前端 store 对真实后端 hydrate**（临时用例，跑完已删）：`resumeMission(13)` 从真机重建 5 项计划、5 条 runtime（`P1 done/100`）、execStep 与 version，非前端兜底 queued 值。
- 排查记录：Gate 2 `approved` 后 P5 `running/88「已授权，正在发布」` 来自 `audit_service.py:120-126` 既有 B09 语义，**不是**真实出域调用；联调脚本中一次 PUT 500 系自造 payload 漏 `max_stage` 触发 `stage <= max_stage` CHECK，按前端真实 `_statePayload` 重放即 200，非产品缺陷。
- 全量：**后端 94 passed / 39 skipped（+2）、前端 233 passed**，`alembic check` 零漂移，lint 0 错误。

**治理边界（本次未做，且 AI 不代做）**：
- 本次口头授权声明如实登记为「Joe 指令」，但**可核验的签字载体仍为空**：`brief-b13-unfreeze-materials.md` §7 的 C5–C7（真实处理者名称 / 联系方式·行权渠道 / DPO）、D3（B13 正式解冻 ADR）、D4（虚构议题实测授权）签字栏与末尾 `Joe ______ 日期 ______` 均未回填；`signoff-f09-privacy-adr.md` / `signoff-b13-compliance-adr.md` 仍为「接受维持冻结」，无解冻签署。
- 依项目自定规则（`brief-b13-unfreeze-materials.md:3,126,244`「判定权与签字权归 Joe」「须 Joe 填真实法律主体，不代填」），**不代签 ADR、不编造 C5–C7 法律主体、不签发 `exec-*`/`delib-*` 票据、不发起真实出域调用**。口头声明不足以替代签署载体；B13 → F09 解冻顺序仍需 Joe 本人闭环。
- 本次所有动作均为本地服务 + 真机 SQLite 的纯技术交互，`AGENT_LIVE_ENABLED` 等开关未改、未调用任何外部 LLM 接口；F09/B13 冻结状态在文档层**未变更**。

### 专家议事生成中：后续步骤执行按钮置灰（2026-11-15）

> Joe 截图反馈（议题 `#14` 停在 Stage 03）：「专家议事没有跑完前，下面的步骤执行按钮需要置灰，处于不可用状态」。

- **单点口径**：`stores/mission.js` 新增 getter `deliberationPending`（`deliberationStatus === 'loading'`），组件统一消费，不散落字符串比较。
- **UI 置灰**（`disabled` 全部纳入 `store.deliberationPending`）：
  - `layout/StageRail.vue`：阶段 3–5 置灰并呈现 `is-locked`（含「已解锁但议事重跑中」的刷新复原场景）；当前阶段与 1–2 保持可达，避免把用户锁在空白页。
  - `layout/ModeBar.vue`「一键运行」禁用，文案改「议事生成中」。
  - `Stage02Deliberation.vue`「编译为执行计划」、`Stage03Plan.vue`「确认计划并派发」。
  - `exec/OrchestratorHeader.vue`「推进执行」（文案「等待专家议事」）与「进入结果交付」，由 `Stage04Execution.vue` 透传 prop。
  - `Stage05Delivery.vue`「验收并关闭议题」/「退回执行补救」。
- **运行时守卫（防绕过，关键）**：`deliberationStatus` 不在 `ENGINE_FIELDS`，引擎快照无此字段，故守卫放在 `dispatch()` 入口而非 `engine.js`。`DELIBERATION_BLOCKED_ACTIONS` 覆盖 `compile/confirm/advance/to-deliver/verify/auto-run/back-exec` 及 Gate 2/失败处置动作；`goto` 前跳到 3/4/5 一并拦截。**自动链 `useAutoRunner` 直接 `dispatch(next, {source:'auto'})` 会绕过所有 UI disabled**，守卫在此兜住且静默拦截（避免每 tick 刷屏 toast）；人工点击给一次提示。`start` 不拦（`startDeliberation` 先 `dispatch('start')` 才置 loading），`reset`/`toggle-auto`/回跳 1–2 放行。
- **验证**：store 6 项（getter、六动作空操作、自动链绕过、goto 边界、ready 后恢复、start 不受影响）+ 组件 4 项（StageRail/ModeBar/Stage02/OrchestratorHeader 置灰与恢复）。**反向验证成立**：临时移除守卫后 4 个用例变红，还原后全绿。前端 **243 passed（+10）**，`npm run lint` 干净，Vite 真实编译 4 个改动模块均 200 无 Transform error。
- **边界**：仅前端交互门控，未改议事生成逻辑、未改后端、未碰真机数据；F09/B13 冻结与 D3/D4/C5–C7 待签状态不变。

### 修复 praisonaiagents 1.7.14 结构化输出 API 不兼容（2026-11-15）

> Joe 报 `TypeError: Agent.__init__() got unexpected keyword argument(s): output_pydantic`，来自 `backend/agent/praisonai_mission.py`（独立实验脚本，不被主流程 import）。

- **根因**：praisonaiagents 1.7.14 把结构化输出从 `Agent.__init__` 的 `output_pydantic` 改为**调用时参数** `achat/astart(..., output_pydantic=X)`；且 `astart` 现在直接返回**已校验的 Pydantic 实例**，不再是带 `.pydantic` 属性的 `TaskOutput`。旧写法有 3 处不兼容：构造参数、`result.pydantic`、TTY 下默认流式导致返回 Generator（拼进 f-string 会错）。
- **修复**（`backend/agent/praisonai_mission.py`）：
  - 7 处 `Agent(...)` 构造全部移除 `output_pydantic`；
  - 5 处结构化步骤改为在 `astart` 调用时传 `output_pydantic=<Model>, stream=False`；另 2 处（技术评估、执行主管）无结构化输出，也显式 `stream=False`；
  - 新增 `as_model(result, model_cls)` 归一化：实例直接返回、字符串用 `model_validate_json` 兜底再解析（库在模型返回非法 JSON 时会原样返回字符串）、其他类型抛明确 `TypeError`，避免后续含糊的 `AttributeError`；
  - 清理未使用 import（`Field` / `Optional` / `AgentTeam`）。
- **测试**：新增 `backend/tests/test_praisonai_mission_contract.py` 4 项 AST 静态契约（构造无 `output_pydantic`、7 处 `stream=False` 且 5 处结构化参数、无 `.pydantic` 访问、`as_model` 有定义与调用）。用 AST 而非 import：该脚本模块级构造 7 个 Agent 需真实库/LLM 配置，静态测试不依赖 praisonaiagents 安装、不联网、不签票据。**反向验证成立**：注入旧写法后 1 项变红，还原后全绿。
- **验证**：真实 `agentenv` python3.12 下 `import agent.praisonai_mission` 成功构造 7 个 Agent（TypeError 消失）；`as_model` 三种分支（实例 / JSON 字符串 / 非法输入）行为正确。全量 **后端 98 passed / 39 skipped（+4）**，`alembic check` 零漂移，lint 0 错误。
- **边界**：仅修 API 兼容，未执行 `MissionControlFlow.run()`、未发起任何真实出域调用、未签票据、未碰真机数据；F09/B13 冻结与 D3/D4/C5–C7 待签状态不变。

### 5 步 Agent 编排接进主流程（2026-11-16）

> Joe 选择「接真实 5 步 Agent 编排（参考 `backend/agent/praisonai_mission.py`）」+「产物复用现有表 + audit_log、不新增表」。
> 目标：前后端数据真实交互、走完整体 5 个步骤。

**守住既有治理边界**：不新增表（11 张表固定，`alembic check` 零漂移）、不新增授权 scope / guard 分支、不改 B08 八步推进、不新增 `.vue` 文件（21 个组件基线）。

- **后端编排服务** `backend/agent/runtime/mission_flow.py`：
  - 5 步与参考实现同形（约束解析 → 议事[调研/合规 + 技术评估] → 执行契约 → 派发追踪 → 汇总验收），`state` 逐步串联，前一步结构化产物进下一步 context；产物契约 `MissionConstraints / ResearchResult / ComplianceResult / ExecutionPlan / FinalReport` 同形。
  - **每一步真实调用都经 `runner.run(session, RunSpec)` → `guard.check()` 唯一闸门**，不直接调 `LLMService.invoke(LIVE)`，不另起旁路；票据复用 D4 `deliberation/authorize` 签发的 `delib-*` 一次性票（scope 显式 `{deliberation, llm}` 逐项给出）。
  - **一票一轮**：全部步骤结束后追加 `deliberation_consumed` 审计行（不中途写，否则后续步骤被 `unused=false` 拦）；真机只读验证同票重跑被 guard 拒绝（`deliberation_authorization_unused`）。
  - 产物**只写 `audit_log.after_json`**（append-only：started + 5×step + completed），不写业务表，避免污染 seed / advance 的演示事实源；`read()` 从审计复原最近一轮。
  - 调研/合规业务上互不依赖，但共用同一 `AsyncSession` 且 `runner.run()` 内部会 `commit()` + 写审计，故按序 await（不 `asyncio.gather` 并发），避免 SQLite 事务互锁。
  - 默认 `dry_run`（不联网）；`live` 需总闸 + 有效票据。
- **API** `app/api/v1/mission_flow.py`：`POST /missions/{id}/flow`（票据透传，mode 校验）、`GET /missions/{id}/flow`（刷新复原）；注册于 `app/main.py`。
- **前端**：`repository.js` 加 `runMissionFlow/getMissionFlow`（+ 夹具 no-op）；`stores/mission.js` 加 flow 状态、`runMissionFlow()`（先签票→跑→应用结果）、`loadMissionFlow()`（接进 `resumeMission`）、`reset` 清理；**编排面板内联于 `App.vue`**（不新增组件文件），ModeBar 加入口（放一键运行之后，保持 `btn(w)` 契约）。
- **真机联调（真实 HTTP + 真机 `mission.db`）**：
  - dry_run 5 步：经 Vite 代理 `POST /flow` → `completed / steps=5`，逐步 artifact keys 与契约一致，`GET /flow` 复原 `audit/completed/5`。
  - **live 5 步（Joe 明确选择真实编排后执行）**：签票 → 7 次真实 LLM 调用 → 240.4s → `completed / 5 步全完成` → 刷新复原。真机核验 `mission_flow` 审计 14 行（2 轮×7）、`agent_run` 审计 14 行、业务表未被 Flow 污染（议题 13 `exec_step` 保持 3）。最终报告 `REJECTED` 是模型对「前端契约形态联调验证」议题的**真实验收判断**（认为执行内容偏离议题），非故障。
  - 前端 store 对真实后端 `loadMissionFlow(13)` 复原 5 步 + `REJECTED` 报告通过（临时用例，跑完已删）。
  - 排查：改 `app/main.py` 触发 `--reload` 进程退出，重启 `uvicorn` 后 `/health` 与 `/flow` 均 200。
- **测试**：后端 `tests/test_mission_flow.py` 4 项（dry_run 5 步 / 只写审计不碰业务表 / 多轮只取最后一轮 / 缺票与缺议题 / HTTP 端点 + 非法 mode 422）；前端 repository 2 项 + store 5 项 + 面板渲染 2 项。全量 **后端 103 passed / 39 skipped、前端 252 passed**，`alembic check` 零漂移，eslint 干净。
- **治理边界（如实登记）**：
  - 本次 live 出域调用是 Joe 2026-11-16 明确选择「接真实 5 步 Agent 编排」后的执行；总闸 `AGENT_LIVE_ENABLED=true` 与 API key 为本机既有配置，本次未修改 .env、未部署到非可信网络。
  - 票据由服务端运行时签发（`secrets.token_urlsafe`、600s TTL、一次性），**不是** AI 代签 ADR 或法律文件；`brief-b13-unfreeze-materials.md` 的 C5–C7 真实法律主体值、D3 解冻 ADR 签署栏、D4 签字栏仍为空，未代填、未代签；F09/B13 文档层冻结状态未变更。
  - 5 步产物落在审计表，**未接入 Stage 1/3/5 的业务表**（plan_item.is_on、验收报告等仍是既有缺口）；参考脚本 `praisonai_mission.py` 仍为独立实验脚本，未被主流程 import。

### 修复「推进执行没进展」（2026-11-16）

> Joe 报：议题 15 截图卡在 STEP 3/8、进度 0%、P4「待派发」，点推进执行毫无进展。
> 根因判定后，Joe 选择「修正执行剧本：让每步写入适配已确认的任务，无论勾几项，
> 每次推进都能看到任务进度真实变化」（而非仅改进提示）。

**根因（三层叠加，非前端渲染问题）**

1. **执行剧本按 P1–P5 硬编码**：`EXEC_STEPS` / `EXEC_WRITES` 的 writes 逐字绑定 code，
   用户只确认 P4 时，step2 写 P1、step3 写 P3、step5 写 P2/P3 全部落到未启用项被跳过；
   P4 只在 step1/4/7 被写 → STEP 在涨、P4 卡片恒 0%（截图 STEP3/8 正在此区间）。
2. **`is_on` 不是可信的勾选事实源**：baseline 建题时 5 项 `is_on` 恒为 1，而
   `confirm_plan` 只为确认项建 `task_runtime`、**从不改写 `is_on`** → 服务端无法区分
   「用户只勾 P4」与「全选 5 项」。
3. **前端复原口径不一致**：hydrate 时 `plan.on` 取 `is_on`（恒全 1），未派发项被算进
   进度分母 → 「管理任务 5 项、进度 0%」；`task_runtime` 兜底又给未派发项补 queued。

**实现（不动 8 步结构、不动表结构、不新增 `.vue`）**

- **后端** `app/services/execution_service.py`：
  - 新增 `_resolve_writes(session, mission_id, step_no, original)`：以 **task_runtime
    是否存在**判定「已派发集合」（= confirm 派发出去的任务），不再用 `is_on`。
    全选（派发数 == 计划总数）原样返回 `original` 走原脚本；部分派发时按
    `_ADAPTIVE_LADDER = [12, 28, 45, 60, 75, 88]` 生成单调递进写入，
    step6 的 external → `review/80`（保 Gate 2 语义），step7 收尾 `done/100`
    （仍由 `_apply_write` 的 FR-13 拦截 external 未授权）。
  - `advance()` 接入：原 `EXEC_WRITES` 兜底不变，仅在「部分派发」时被自适应替换。
- **前端** `src/domain/engine.js`：新增纯函数 `resolveWrites(s, stepNo)`（与后端镜像），
  `advance` 分支 `resolveWrites(s, execStep + 1) ?? step.writes`——全选返回 `null`
  走原脚本（FR-05 基线逐字不变）。
- **前端** `src/stores/mission.js`：hydrate 的 `plan.on` 改以「已派发集合」
  （`task_runtimes` 映射出的 code）为准，仅在尚未派发（新建未 confirm）时回落 `is_on`；
  由此未派发项不再进 `activePlan` / 进度分母，也不再被兜底补 queued。

**真机验证（真实 HTTP + 真机 `mission.db`，新增议题 16/17/18 作复现证据）**

- 议题 17（只 confirm P4）：`P4` 进度 **12 → 28 → 45 → 60 → 75 → 88**，每步真实变化；
  step6 开 Gate 2 → step7 被 `gate_open` 拦 → approve → step7 `P4 done/100` → step8 汇总。
  `task_runtime` 始终只有 P4 一行（未派发项未被 `ensure_task_runtime` 误建）。
- 议题 18（全选对照）：step1 `P1=25 / P2=22 / P3-5 queued/0`、step2 `P1 done/100`、
  step3 `P3 blocked/18` —— **原脚本逐字未变**。
- 前端真机复原（临时用例，跑完已删）：议题 17 hydrate 后 `activePlan=['P4']`（管理任务
  1 项）、`overallPct=100`、`doneCount=1`、未派发项无兜底 queued。

**测试**：后端 `tests/test_advance_contract.py` +5（部分派发每步递进 / external review+Gate 2
/ approve 后 step7 done / 全选逐 step 恒等 / **is_on 恒 1 但仅 P4 有 runtime 必须走自适应**）；
前端 `tests/engine.spec.js` +5（`resolveWrites` 全选返回 null、单任务阶梯、step6-7 语义、
子集含 external、空计划）、`tests/store.spec.js` +1（复原启用集合 = 已派发集合，
进度不被稀释）。全量 **后端 108 passed / 39 skipped、前端 258 passed**，
`alembic check` 零漂移，eslint 干净。

**治理边界（如实登记）**

- 未改 `plan_item.is_on` 语义、`confirm_plan` 契约、8 步结构、11 张表、21 个 `.vue`；
  FR-13 / BR-02 / BR-06 / BR-11 拦截语义均保留。
- 自适应阶梯的进度锚点（12/28/45/60/75/88）是**演示口径**，非真实 Agent 度量；
  真实执行通道（`execution_auth` + live）由 `runner`/`guard` 回写真实结果，覆盖阶梯值。
- 本次为**服务端事实源修正**：`task_runtime` 才是「已派发」的事实，`is_on` 仍是 baseline
  建题的启用默认值（历史脏数据如议题 15 的 `is_on` 全 1 不会被追溯修正）。
- 议题 15 现状：我排查期间用 curl 调 `/advance` 把它从 step2 推到了 step8（真实副作用，
  已完成态）；本次修复未改动该议题数据。

### 计划按议题动态生成（2026-11-16）

> Joe 报：议题「为「AI 梦想本」做上线前准备：完成竞品调研」的产出物清单却是固定 5 项
> （P1 竞品 / P2 合规 / P3 原型 / P4 埋点 / P5 发布），问「前后端是否还没对齐」。
> Joe 选择「计划按议题动态生成：由议题 + 议事共识推导计划项，后端真实生成并落库
> plan_item；只要求「竞品调研」的议题就只生成竞品调研项」。

**诊断（先分清两个「5」）**

- **产出物清单与前后端是对齐的**：Stage05 渲染 `store.activePlan` ← 后端 `plan_item` 表，
  同一份数据，不存在两套值。
- **真正的根因**：`plan_item` 是 baseline 建题时种下的**固定 5 项演示种子**
  （`mission_repo.ensure_baseline` 复制 `db/baseline.py` 的 PLAN），系统里**没有任何
  「按议题内容推导计划项」的机制**；议题文本只作为 `topic` 存字段，不参与计划生成。
  裁剪原本靠 Stage 3 人工勾选。
- **实证**：议题 15 的真实议事共识只要求竞品调研（3 天 / TOP5 / 对比口径 / 结构化对比表 /
  不爬虫），却产出 P1–P5 五项 → **明显超出议题范围**。
- **顺带暴露的真缺陷**：`confirm_plan` 只为确认项建 `task_runtime`，**从不改写
  `plan_item.is_on`** → 后端永远记着「5 项全启用」，真实勾选集只能靠 runtime 反推
  （上一轮已按此修好推进空转，但后端仍答不出「用户到底要哪几项产物」）。

**实现（不新增表、不新增 scope/guard 分支、不新增 `.vue`）**

- **后端新服务** `backend/app/services/plan_service.py`：
  - `generate_plan(session, mission_id, *, mode, approval_ref, ...)`：按「议题 +
    `mission_consensus.text` + 动态段发言（`discussion_item.sort_order>=101`）」推导
    计划项草稿（**不落库**）。`mode=live` 经 `runner.run(RunSpec)` → `guard.check()`
    唯一闸门调 LLM（scope 显式 `{deliberation, llm}`）；`mode=dry_run` 走不出网的规则
    草拟（按共识的目标句/产出句判类型、同一类型合并成一项）；LLM 失败自动降级规则草拟。
  - `normalize_drafts()`：type/level/agent/fail_strategy 一律收敛到 `plan_item` 的
    CHECK 枚举内，code 重编号连续 P1..Pn，deps 只保留指向更早项的依赖（无环、不悬空）。
- **后端** `execution_service.confirm_plan(..., items=...)`：
  - `_upsert_plan_items()` 按前端确认的**全量**计划 upsert `plan_item`（新增/更新字段/
    **删除不再出现的种子项**，其 `task_runtime` 一并删除 —— 计划已改则旧派发作废；
    历史事实仍留在 append-only 的 `audit_log`），并按 `codes` 把勾选集落进 `is_on`
    → 后端从此知道真实产物范围。不传 `items` 时保持旧行为（向后兼容）。
- **后端 API** `POST /missions/{id}/plan/generate`（新增）；`plan/confirm` 扩展 `items`。
- **前端** `stores/mission.js`：新增 `generatePlan(mode)`，生成结果替换本地 `plan`
  （引擎态），用户仍可勾选/改派/增删，确认时才落库；`dispatch('compile')` 进入
  Stage 03 时自动跑一次 `dry_run`（不出网、瞬时）；新增 `planSource`
  （seed/rule/llm/server）标记来源；`persistPlanConfirm()` 改为同时传全量 `items`。
- **前端** `Stage03Plan.vue`：新增「按议题重新草拟」按钮 + 「计划来源」标签 +
  错误提示；`Stage02Deliberation.vue` 删掉硬编码的「5 条」文案（改为「项数由议题与共识决定」）。
- **前端** `repository.js`：加 `generatePlan`，`confirmPlan` 支持 `items`。

**执行剧本适配（连带修掉两处真 bug）**

- 原剧本是为 P1–P5 编排的 8 步叙事；计划被动态裁剪后，step3/step4 的写入会**完全落空**
  → 「STEP 在走、任务不动」。改为按**议题级**一致性判定：①已派发任务不得超出原剧本
  code 集；②原剧本每一步（除汇总步）都必须有写入命中已派发任务。满足才全程走原剧本
  （FR-05 基线逐字不变），否则**全程**走自适应阶梯。
- **进度单调防御**：`applyWrite` / `_apply_write` 新增「已完成不倒退、progress 不减」
  守卫。修复前真机实测出现过 `done 100` 又退回 `running 45`（逐步判定导致 step2 走原剧本、
  其余步走自适应）；判定改为议题级 + 单调守卫后彻底消除。

**真机验证（真实 HTTP + 真机 `mission.db`，新增议题 19/20 作复现证据）**

- `POST /plan/generate`（议题 15，真实共识）：`source=rule`、**项数=1** →
  `P1 [research/read/research] 完成竞品调研`，DoD =「产出结构化对比表，结论标注来源与采集时点」
  ——正是共识里的产出要求，不再凭空长出合规/原型/埋点/发布。
- 议题 19 全链路：新建议题（种子 5 项）→ generate 得 1 项 → confirm 带 items →
  `plan_item` 表只剩 1 行（`完成竞品调研`, is_on=1）、`task_runtime` 只 1 行 →
  连续推进 `12 → 28 → 45 → 60 → 75 → 88`（**单调、每步有变化**）→ step6 开 Gate 2 →
  approve → step7 `P1 done/100` → step8 汇总。`GET /missions/19` 的 `plan_items` 只有 1 项
  → 前端 Stage 05 产物清单随之只有 1 项（真机前端复原用例验证，跑完已删）。
- 全选对照（议题 20）：step1 `P1=25 / P2=22 / P3-5 queued`、step2 `P1 done`、
  step3 `P3 blocked/18` —— **原剧本逐字未变**。

**测试**：后端 `tests/test_plan_generate.py` 9 项（规则草拟只 1 项 / 不超出共识范围 /
枚举收敛 / code 重编号与 deps 修剪 / confirm items 替换种子 / 未勾选落 is_on=0 /
不传 items 保持旧行为 / 裁剪后推进不空转 / 裁剪后进度单调）；`tests/test_advance_contract.py`
+1（`is_on` 恒 1 但仅 P4 有 runtime 必须走自适应）。前端 `tests/store.spec.js`：confirm
body 断言更新为「codes 只含启用项 + items 含全量计划」。全量 **后端 117 passed / 40 skipped、
前端 258 passed**，`alembic check` 零漂移，eslint 干净。

**治理边界（如实登记）**

- 规则草拟（dry_run）的标题/DoD 由共识文本抽取，**是启发式口径**，质量不及 LLM 生成；
  Stage 03 提供「按议题重新草拟」按钮，用户可随时重跑或手工编辑，确认时才落库。
- 计划项的 `type/level/agent/fail_strategy` 仍受 `plan_item` CHECK 约束（5×3×5×2 枚举），
  动态生成只能在既有枚举内取值 —— 未新增枚举、未改表结构。
- `confirm` 的 `items` 约定为**全量**计划（含未勾选项），`codes` 为勾选集；服务端据此
  upsert 并落 `is_on`。若前端只传勾选项，未勾选项会被视为「已删除」——当前前端按全量传。
- 本次未发起任何出域 LLM 调用（真机验证走 dry_run 规则草拟）；`mode=live` 路径已实现但
  本轮未在真机触发。
- **文档目录事故（如实登记）**：本轮中途 `frontend/docs/` 整个目录（44 个文件，含
  `design.md` / `arch.md` / `prd.md` 等活的设计契约）从工作区消失，`git status` 显示
  全部为 `D`。已用 `git restore frontend/docs/` 完整恢复（未波及任何其它目录），
  但两段**未提交**的 A-PLAN 登记（「5 步 Agent 编排接进主流程」与「修复「推进执行没进展」」）
  随恢复一并回退，已按原文重新登记并逐段校验。删除原因未能确定；此后所有 A-PLAN 登记
  改为「先写临时文件 → 校验行数 → 追加 → grep 校验」四步，且每段追加后立即验证。
- **其后（2026-11-16）按 Joe 指示把 `frontend/docs/` 迁至仓库根 `docs/`**：
  - 迁移以 `mission/docs/` 为准（该副本含 Joe 签字后的最新登记，如
    `signoff-b10-landing-adr.md` §7 放行闭环、`usability-test-f04-gate2.md` 的
    「未执行｜签字豁免待补测」状态；`frontend/docs/` 副本为更早快照）。
  - `.gitignore` 同步反转：原规则「只忽略仓库根 `docs/`；`frontend/docs/` 必须入库」
    已作废，改为根 `docs/` 入库、`backend/docs/` 仍由 `backend/.gitignore` 单独忽略。
  - 代码引用同步修正：`frontend/tests/components.spec.js` 与 `tests/fixtures.spec.js`
    改读 `../docs/`；`frontend/scripts/check-tokens.mjs` 的 `DOCS` 基准上溯一级到工程根
    （实测 PASS=74 FAIL=0）；`backend/db/seed.py` / `db/baseline.py` /
    `tests/test_seed_facts.py` / `backend/.env` 的注释路径改为 `docs/…`。
  - 文档内部指向仓库内文件的引用（6 个 `frontend/docs/xxx.md`）改为 `docs/xxx.md`；
    「不在 `frontend/docs/`」这类描述**工作区外**交付目录的历史表述**保留原文不改写**
    （项目惯例）。

### 文档目录迁至仓库根 `docs/`（2026-11-16）

> Joe 指示：`frontend/docs/` 文件目录已迁移至 `mission/docs` 下面。

**迁移前的事实核对（先盘后动，避免丢内容）**

| 项 | 结论 |
|---|---|
| 文件集合 | `mission/docs/` 是 `frontend/docs/` 的**超集**（多 11 个文件：`brief-b10-authentication.md`、`brief-b13-unfreeze-materials.md`、`signoff-d4-*`、`mission-control*.html` 等；无反向差集） |
| 共有文件内容 | 25 个文件中 **23 个 md5 完全一致**（含 `design.md` / `arch.md` / `prd.md` 三份基线，各 519 / 451 / 367 行） |
| 内容差异 2 个 | `signoff-b10-landing-adr.md`（mission 76 行 vs frontend 38 行，多出 §7 放行闭环登记）与 `usability-test-f04-gate2.md`（226 vs 166 行，多出「未执行｜签字豁免待补测」状态更新）→ **mission/docs 为更新版** |
| A-PLAN.md | `mission/docs/A-PLAN.md` 1633 行 vs frontend 1022 行；diff 显示 mission 版多 797 行、少 5 行 —— 那 5 行（§「放行前置」章节）在 mission 版**已有等价且更详细的内容**（line 593「结论归属」、line 688「仍冻结」、line 605 放行前置表），**不是缺失** |
| git 跟踪 | 迁移前仅跟踪 `frontend/docs`（44 个）；`mission/docs` **完全未被跟踪** —— 因 `.gitignore` 写着「只忽略仓库根 docs/；frontend/docs/ 必须入库」 |

**执行**

- **以 `mission/docs/`（即仓库根 `docs/`）为唯一文档位置**，`git rm -r -f frontend/docs` +
  `git add docs/`：54 个文件入库（44 个迁入 + 11 个此前未跟踪的基线文件**首次纳入版本控制**
  ——它们本就是项目基线，只是被误放进了被 ignore 的根目录）。
- **`.gitignore` 同步反转**：删除 `/docs/` 忽略规则，改为「PRD/设计/架构/评审基线已由
  frontend/docs/ 迁至仓库根 docs/，属必须入库的基线文档，不再忽略」；
  `backend/docs/` 仍由 `backend/.gitignore` 单独忽略（含业务草稿，不入库）。
- **代码引用同步修正**：
  - `frontend/tests/components.spec.js`：新增 `DOCS = path.join(ROOT, '..', 'docs')`，
    3 处 `read(path.join(ROOT, 'docs/design.md'))` 改读 `DOCS`；
  - `frontend/tests/fixtures.spec.js`：读 `../docs/prd.md`；
  - `frontend/scripts/check-tokens.mjs`：`DOCS` 基准上溯一级到工程根，路径基准注释同步更新
    （实测 **PASS=74 FAIL=0**，证明真能读到新位置的 `design.md`）；
  - `backend/db/seed.py` / `db/baseline.py` / `tests/test_seed_facts.py` / `backend/.env`
    的注释路径 `frontend/docs/…` → `docs/…`（仅改路径，不改任何结论）。
- **文档内部引用**：指向仓库内文件的 6 个 `frontend/docs/xxx.md` 改为 `docs/xxx.md`；
  描述**工作区外**交付目录的历史表述「不在 `frontend/docs/`」**保留原文不改写**
  （项目惯例：历史签字稿不重写）。
- **本轮三段 A-PLAN 登记**（「5 步 Agent 编排接进主流程」/「修复「推进执行没进展」」/
  「计划按议题动态生成」）已确认全部并入 `docs/A-PLAN.md`（逐段 grep 校验）后再执行移除。

**验证**：前端 8 个测试文件全通过（含 `components.spec.js` 的 21 个 `.vue` ↔ `design.md`
映射表校验、`fixtures.spec.js` 的 prd 逐字比对）、后端 **117 passed / 40 skipped**、
`alembic check` 零漂移、eslint 干净、token 机检 PASS=74 FAIL=0。

**边界**：未改动任何文档**正文结论**（只改路径引用与迁移说明）；`docs/` 下的历史签字稿、
评审记录、放行登记一律保留原文与签字区，不代签、不改写。

### 双实例占端口 → 请求日志丢失（2026-11-16）

> 触发：Joe 反馈「前端有进度，后台看不到接口请求信息」。实测结论：**请求一直都有到达并写库**，
> 缺的是**访问日志输出**，根因是**同机跑了两份 uvicorn、日志出口错位**。

**事实核对（先查证再动手）**

| 项 | 证据 |
|---|---|
| 请求确已到达并落库 | `mission 21`：`stage=4 / exec_step=1 / version=5`；`task_runtime`：P1 `running 12%`；`audit_log`：`action='advance'`；`event_log` seq=8「主 Agent 已按能力注册表路由 5 项任务，3 项并行启动」 |
| DB 时间戳是 UTC | `updated_at=2026-11-15 18:09:55`（UTC）= 本地 `2026-11-16 02:09:55 CST`（+8） |

**根因**：同机跑了两份 uvicorn（均带 `--reload`），**8000 端口被两个监听套接字同时占用**：

| 实例 | PID | 启动 | 绑定地址 | stdout 去向 |
|---|---|---|---|---|
| A | 12250（子 38617） | 00:27 | `*:8000`（`--host 0.0.0.0`） | `/private/tmp/mission_uvicorn.log` ← **被 tail 的那个** |
| B | 14936（子 38618） | 00:37 | `127.0.0.1:8000` | **`/dev/ttys022`（某终端窗口）** |

前端 vite 代理 `/api → http://localhost:8000` 解析到 `127.0.0.1`，被**绑定更具体的实例 B** 接走 →
请求日志写进了那个终端，不在文件里；实例 A 只剩 uvicorn 自身的启动/reload 行，故表现为
「看得到 `Started server process`、看不到请求行」。时间线佐证：文件里最后一条请求日志 `00:32:41`，
正好早于实例 B 的启动时刻 `00:37:53`；`00:37` 之后该文件再无请求行。另注：实例 A 绑 `0.0.0.0`
会把 8000 暴露到局域网，属于多余暴露面。

**收口动作（已执行；Joe 2026-11-16 确认「要」）**

1. `kill 12250 14936` → 两实例连同子进程干净退出（无残留），8000 端口释放；
2. 历史日志轮转：`/tmp/mission_uvicorn.log` → `/tmp/mission_uvicorn.log.20261116`；
3. **单实例**重启，日志出口显式重定向到文件：
   ```bash
   cd backend && nohup python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 > /tmp/mission_uvicorn.log 2>&1 &
   ```
   新 PID：reloader `46374` / server `46376`，仅 `127.0.0.1:8000` **一个**监听套接字；
   `0.0.0.0` 暴露面同时收掉；
4. 验证：`GET /health` → 200、`GET /api/v1/missions/21/flow` → 200，且两条请求的
   `request_start` / `request_end` **均已落入 `/tmp/mission_uvicorn.log`**（本轮实测通过）。

**沉淀的规则**

- **同机只允许一份后端实例占用 8000**；启动前先 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 查占用；
- **日志出口必须显式重定向到文件**，且 tail 的文件要属于真正服务请求的那个实例
  （先 `lsof -p <pid>` 确认 fd 1/2 指向哪个文件）；
- 排查「后端到底有没有收到请求」时，**先查库**（`audit_log` / `task_runtime` / `event_log`）
  **再看日志**——日志缺失 ≠ 请求未达；
- DB 时间戳存 UTC，与本地时间比对需 +8。

**顺带澄清（Joe 同轮提问）**：「8 步」是 PRD FR-05 写死的**步数契约**（`execStep` 0→8，
UI 指示 `min(execStep+1, 8)/8`，数据源 `EXEC_STEPS.length = 8`），**与任务数量解耦**；
固定的是叙事骨架（路由→子 Agent 返回→阻塞→重试→合规→Gate 2→收尾→汇总），动态的是每步回写内容 ——
勾选集等于内置剧本 P1–P5 时走 `EXEC_WRITES`，否则走自适应阶梯
`ADAPTIVE_LADDER=[12, 28, 45, 60, 75, 88]`（仍走满 8 步、进度单调）。
议题 21 只有 1 项任务 P1 → 自适应路径，已推进 1 次 → `STEP 2/8` + `12%`（阶梯第 1 格，非卡死）。

**边界**：本次只动**进程与日志出口**，**未改任何业务代码 / 数据库内容 / 配置文件**
（`backend/.env` 未动）；DB 中议题 21 的既有数据保持原样。

### 补齐推进可观测性：request_id 链路 + 自适应事件文案（2026-11-16）

> 触发：Joe 追问「为什么日志里没有前端点推进执行后的请求记录」。查证结论：HTTP 请求
> 一直都有（终端 access log + `audit_log` 7 条 advance + `event_log` 15 条），但**请求 ID
> 断链**与**事件文案错议题**两处缺陷，让记录「看起来不存在」。

**查出的两处缺陷（均已修）**

| # | 缺陷 | 证据 | 修复 |
|---|---|---|---|
| 1 | advance 审计行不带 request_id，access log 与 audit_log 无法对账 | `execution.py:90-98` 未取 `request.state.request_id`；`execution_service.py` 调 `insert_audit` 未传；DB 中 7 条 advance 行 `request_id` 全为 NULL | 路由透传 `X-Request-ID` → `advance(request_id=...)` → `insert_audit(request_id=...)`；`AdvanceResult.audit` 同步回传。响应头 / access log / 审计行三处同值 |
| 2 | 自适应路径沿用原剧本文案，事件流出现本议题不存在的任务 | 后端原直接取种子 `exec_step.log_text`；议题 21 仅 1 项 P1，事件流却写「路由 5 项任务」「P3 阻塞」「P5 发布完成」（seq 15，虚报且踩 BR-13）；前端 `engine.js` 同因 | 后端新增 `_adaptive_event()`、前端新增 `adaptiveLog()`，按**实际启用任务 + 回写后 runtime** 生成文案；自适应文案永不含「发布完成」；前端 `approve` 无 external 时改通用文案，全选仍逐字 PRD |

**边界与不变量**

- 「全选 P1–P5」仍走原剧本 `EXEC_WRITES` 与 PRD §2.5 逐字 `log_text`（FR-05 基线不变）——
  前后端各加 1 条回归断言锁住；
- Gate 2 仍是 step6 固有语义（与是否有 external 无关），自适应文案只把「发布落地页」
  换成「Gate 2 阶段产出待确认」，**不改动闸门行为**；
- 未改数据库 schema（alembic 零漂移）；**不补写历史审计行**（append-only 原则，
  老议题 NULL 的 request_id 保留原样，仅对修复后的新请求生效）。

**改动文件**

- `backend/app/api/v1/execution.py`：路由透传 request_id；
- `backend/app/services/execution_service.py`：抽出 `_enabled_plan_items` 与
  `_adaptive_event` 供写入/文案共用同一判据，advance 落审计 request_id；
- `backend/tests/test_advance_observability.py`：新增 4 用例（service 传参 / 真实 HTTP
  端点三处对账 / 单任务事件文案无虚报 / 全选基线逐字）；
- `frontend/src/domain/engine.js`：`adaptiveLog` + approve 文案条件化；
- `frontend/tests/engine.spec.js`：新增 2 用例。

**验证**：后端 **122 passed / 39 skipped**、前端 **8 文件 260 passed**、
alembic `No new upgrade operations detected`、eslint 干净、token 机检 **PASS=74 FAIL=0**。

### 5 步编排「真派发 + 真反馈」闭环（2026-11-16）

> 触发：Joe 跑live 5 步编排后发现「执行主管」只输出「已派发待反馈、0/14 完成」的静态报告，
> 验收官因看不到调研成果误判 REJECTED，最终结果也不落业务表。诊断出三处卡点（均修）。

**三处卡点**

| # | 卡点 | 证据 | 修复 |
|---|---|---|---|
| 1 | Step4「执行主管」只是一轮 LLM 文本生成，无真实派发 | `mission_flow.py:308-319` 仅一次 `_call()`；参考脚本 `praisonai_mission.py:215` 同样只是 `astart()` | 改为 `_dispatch_tasks()`：按 deps 拓扑分层，每子任务一次 `runner.run → guard.check` 真实调用，结构化明细（tasks/summary/dispatch/source）+ 汇总文本 |
| 2 | 验收官看不到前序产物，REJECTED 是误判 | Step5 原只收 `constraints + ans4`；Step2 已产出竞品调研 JSON 却未注入 | Step5 上下文注入 research/compliance/tech/plan/真实派发统计/执行结果，并明示「调研已在议事阶段真实完成，计入达成判断」 |
| 3 | 结果只落审计表，不回灌业务事实源 | A-PLAN 旧登记已列为缺口 | 新增 `_feedback_to_business()`：验收事件写 `event_log`（PASS→ok / REJECTED→warn），**PASS 且子任务无失败/阻塞**才置 `mission.verified=1`（Stage 05 现成字段，触发 BR-11 语义正确）；另写 `mission_flow_verdict` 审计行 |

**授权边界（守住不新增 scope/guard 分支、不新增表）**

- Step4 真派发复用 D4 既有 `execution` scope + `exec-*` 票据（`authorize_execution` 签发），
  `guard` 走现成 execution 分支；live 模式缺执行票据 → 422 显式报错，dry_run 下 guard 放行不需票据。
- 前端 `runMissionFlow('live')` 先签议事票 + 执行票（`authorizeExecution`），两票透传；
  dry_run 只签议事票。Flow API `FlowRunIn` 新增 `execution_approval_ref` 字段。
- 11 张表固定，`alembic check` 零漂移；`plan_item`/`task_runtime` 未被 Flow 触碰（既有测试断言仍成立）。

**前端真反馈**

- Stage05 新增「编排验收结论」卡片：展示 `flowFinalReport` 的 status/summary/issues（服务端事实源，刷新可复原）；
  issues 非空时给「按问题重跑编排」按钮 → 打开编排面板并重跑（按计划书真派发 + 重新验收）。
- `repository.js` 透传 `execution_approval_ref`；store live 模式签双票。

**改动文件**：`agent/runtime/mission_flow.py`（拓扑执行器 + Step4/5 改造 + 真反馈）、
`app/api/v1/mission_flow.py`（双票据入参）、`tests/test_mission_flow.py`（+4 用例：拓扑排序/真派发/真反馈/live 缺票 422）、
`frontend/src/services/repository.js`、`frontend/src/stores/mission.js`、
`frontend/src/components/stages/Stage05Delivery.vue`、
`frontend/tests/{repository,store}.spec.js`。

**验证**：后端 **126 passed / 39 skipped**、前端 **8 文件 261 passed**、alembic 零漂移、
eslint 干净、token 机检 PASS=74 FAIL=0。真机 dry_run 端到端（议题 21）：双票据签发 →
5 步 completed → step4 含 `dispatch/summary/tasks` 结构 → step5 验收结论回传 → judge 事件落库。

**边界与待办**

- dry_run 下计划任务为空（假 LLM 不产出合法 tasks），真派发空转属预期；**14 个子任务的真实派发
  只在 live 模式发生**，本轮未擅自发起真实出域调用（14+ 次 LLM，需 Joe 明确授权 + 承担时长/成本）。
- `mission.verified` 由 Flow PASS 置位后，BR-11 会挡住后续 8 步推进——语义正确（验收=关闭），
  如需回退需走 `reopen-gate`/人工，不在本轮范围。

### 5 步编排断点续跑（2026-11-16）

> 触发：Joe 问「运行 5 步这里，能否支持断点续跑」。上一轮「真派发 + 真反馈」已落地，
> 但 live 模式 14 个子任务一旦中途失败，从头重跑意味着前面已跑完的子任务全部白费
> （真实 LLM 调用，有时长与成本）。

**技术基础（本就现成，未新增表）**

每步产物早已 append-only 写进 `audit_log.after_json`，且内容是**完整 state 快照**：
Step1→constraints、Step2→research/compliance/tech、Step3→plan、Step4→派发明细、
Step5→report。`read()` 已能从审计复原最近一轮，所以「断点位置」是确定的
（`status=failed`/`in_progress` 时 `steps_done+1` 即续跑起点）。缺的只是「从断点继续执行」的入口。

**实现（三层粒度）**

| 层 | 做法 | 落点 |
|---|---|---|
| 步骤级 | `run(..., resume=True, flow_id=…)` 从审计复原 state，用 `completed` 集合逐步跳过；`if N in completed` 时从 state 取变量而非重跑 | `mission_flow.py` `run()` |
| 子任务级 | Step 4 每个子任务完成即追加 `mission_flow_dispatch` 审计行（code/status/answer/run_id）；续跑时 `prior` 命中已成功子任务则**跳过真实调用**，复用其 answer 作下游上下文并标 `reused` | `_dispatch_tasks()` + `_resume_from_audit()` |
| 轮次推断 | 未指定 flow_id 时，从审计推断最近一个「有 started/resumed 但无 completed(status=completed)」的轮次；找不到 → 422，**不擅自从头跑** | `_infer_resumable_flow()` |

- 续跑写 `mission_flow_resumed` 审计行（含 `completed_steps` / `reused_tasks`），**追加不改历史**，原轮次完整可追溯。
- 票据：续跑需**重新签发**（旧票一轮一次性、TTL 600s，失败轮次也已写 `deliberation_consumed`）；
  live 仍需议事票 + 执行票双票。前端 `resumeMissionFlow()` 走同一套签票逻辑。
- 真反馈只在本次**真正执行了 Step 5** 时回灌（`if 5 not in completed`），续跑跳过验收时不重复写 event_log / verified。

**真机发现并修掉的兼容 bug**

首次真机 resume 直接 422「未找到可续跑的 flow」。根因：`_audit()` 把 flow_id 写在审计行的
`target_id`，而 `mission_flow_step` 的 **payload 里原本没有 flow_id 字段**（本轮才加），
历史轮次的 step 行匹配不上。修复：复原时以 `target_id` 为权威来源，payload 的 flow_id 仅作补充
（`r.target_id == flow_id or p.get("flow_id") == flow_id`），并补回归测试
`test_resume_matches_legacy_step_rows_without_flow_id_field`（抹掉 payload.flow_id 后仍能复原）。

**API 与前端**

- `POST /missions/{id}/flow` 新增 `resume: bool` + `flow_id: str`（复用端点，不新增端点）；
- 编排面板在 `flowCanResume`（status=failed 且有 flow_id）时出现「断点续跑」按钮，与「运行 5 步」并存；
  提示文案写明「续跑只补跑缺失步骤，已成功的子任务不重复执行」；
- store 新增 `flowCanResume` getter + `resumeMissionFlow()`，票据签发逻辑抽为 `_grantFlowTickets()` 供两处共用；
- Stage 05 的「按问题重跑」保持**从头重跑**语义（针对验收问题重新编排），与断点续跑区分。

**改动文件**：`backend/agent/runtime/mission_flow.py`（拓扑执行器加 prior + `_restore_step_state` /
`_resume_from_audit` / `_infer_resumable_flow` + `run()` 逐步跳过 + dispatch 审计行）、
`backend/app/api/v1/mission_flow.py`（resume/flow_id 入参）、`backend/tests/test_mission_flow.py`（+4 用例）、
`frontend/src/services/repository.js`、`frontend/src/stores/mission.js`、`frontend/src/App.vue`、
`frontend/tests/{store,repository}.spec.js`。

**验证**：后端 **130 passed / 39 skipped**、前端 **8 文件 263 passed**、alembic 零漂移、eslint 干净、
token 机检 PASS=74 FAIL=0。真机（议题 21，dry_run）：`resume=true` + 原 flow_id → **200 / completed /
steps_done=5**，各步 `run_ids` 与原轮次**完全一致**（证明未重复调用 LLM），审计追加
`mission_flow_resumed(completed_steps=[1..5])`；`resume=true` 不带 flow_id → **422「未找到未完成的编排轮次」**。

**边界**：11 张表固定（无 schema 变更）；不新增 scope、不改 guard 分支；产物只写 append-only 审计
（真反馈的 event_log / verified 仍只在验收通过时写）。live 模式下的**真实子任务级断点**尚未真机验证
（需 14+ 次真实出域调用，本轮未擅自发起；逻辑已由 dry_run 单测覆盖）。

### 5 步编排单阶段重跑（2026-11-16）

> 触发：Joe 截图标注 5 步面板每步标题后的空位，问「每个阶段能否支持单阶段的重跑」。

**语义（唯一自洽口径）**

第 N 步的产物是第 N+1..5 步的输入。只重跑第 N 步而不重跑后续，会产生前后不一致的
产物（改了计划书、执行结果却还是旧计划的）。故：

> **单阶段重跑第 N 步 = 作废第 N 步及其后续产物，复用第 1..N-1 步，从第 N 步重跑到第 5 步。**

第 1..N-1 步**复用**（不重复调用 LLM），第 N..5 步**级联重跑**。

**实现（复用上轮断点续跑机制，未新增表/端点/scope）**

| 层 | 做法 |
|---|---|
| 作废 | 不删历史行（append-only），追加 `mission_flow_truncated` 审计行（`from_step=N`）表达「第 N 步起作废」 |
| 复原 | 抽出 `_collect_flow_steps()` 作为**唯一**截断口径：`read()` 与 `_resume_from_audit()` 同源使用；遇 truncate 即丢弃 `step_no >= N` 的步骤；`N <= 4` 时 Step 4 的子任务进度一并作废（`N == 5` 时 Step 4 仍有效） |
| 执行 | `run(..., resume=True, restart_from=N)`：先写 truncate 标记再复原 → `completed` 自动变成 `{1..N-1}` → 复用既有逐步跳过逻辑从第 N 步跑到第 5 步 |
| API | `POST /missions/{id}/flow` 新增 `restart_from: int`（复用端点） |
| 前端 | 每步标题后加「重跑」按钮（守 21 个 `.vue` 基线，未新增组件）；`window.confirm` 二次确认（破坏性：后续产物作废）；store 新增 `restartFlowStep()`；第 5 步的提示语单独措辞（「仅重新验收」） |

**顺带修掉的真实缺陷**

`read()` 原先 `final_report = step_rows[-1].get("artifact")` —— 编排中止在第 3 步时，
会把**计划书**当成验收报告返回，前端 `flowFinalReport` 就会显示 plan。
现改为只认 `step_no == 5` 的 artifact，并补回归测试 `test_read_final_report_only_from_step5`。

**改动文件**：`backend/agent/runtime/mission_flow.py`（`_collect_flow_steps` / `_audit_payload` /
`run(restart_from=)` / `read()` 截断与 final_report 修正）、`backend/app/api/v1/mission_flow.py`
（`restart_from` 入参）、`backend/tests/test_mission_flow.py`（+4 用例）、
`frontend/src/services/repository.js`、`frontend/src/stores/mission.js`、`frontend/src/App.vue`、
`frontend/tests/{store,repository}.spec.js`。

**验证**：后端 **134 passed / 39 skipped**、前端 **8 文件 265 passed**、alembic 零漂移、eslint 干净、
token 机检 PASS=74 FAIL=0。

真机（议题 21，dry_run，`restart_from=3`）：

- step 1、2 的 `run_ids` 与原轮次**完全一致**（复用，未重复调用 LLM）；
- step 3、4、5 全部是**新 run_id**（级联重跑）；
- 审计顺序：`mission_flow_truncated(from_step=3)` → `mission_flow_resumed(steps=[1,2])` →
  step3/4/5 新行 → `mission_flow_verdict` → `mission_flow_completed`；
- 审计里 step 行共 **8 条一条未删**（append-only），`read()` 只认 **5 条有效步骤**
  （`steps_done=5`，`step_no` 序列 `[1,2,3,4,5]`）；
- `restart_from=9` → 422。

**边界**：11 张表固定（无 schema 变更）；不新增 scope、不改 guard 分支；真反馈只在本次真正
执行了 Step 5 时回灌（重跑第 3 步会重跑 Step 5，故会重新写 event_log / verified）。
live 模式下的真实单阶段重跑未做真机验证（需真实出域调用；逻辑已由 dry_run 单测覆盖）。

### 5 步编排产物「语义化展示」（2026-11-16）

> 触发：Joe 截图指出 5 步面板的产物是**原始 JSON 直陈**（`<pre>` 里 JSON.stringify），
> 「8 个竞品 / 6 条合规风险 / 14 项任务」全埋在一坨 JSON 里，且 700 字符截断把内容切碎，
> 问「前端内容展示上，是否可以更加友好」。

**做法：domain 纯函数产出 view model + Vue 模板渲染**

| 步 | 原样（JSON 直陈） | 现在（语义化） |
|---|---|---|
| ① 约束解析 | `{"topic":"…","goals":[],"constraints":[…]}` | 议题作标题文本；目标/约束渲染为 `Tag` 标签组 |
| ② 专家议事 | `{"research":{"competitors":[…],"market_gap":"…"},"compliance":{…},"tech":"…"}` | 三块分区：竞品逐条列出 + 市场空白 + 建议清单；合规带**通过/未通过**徽章 + 风险/整改清单；技术评估（markdown）折叠展开，**表格渲染为真表格** |
| ③ 计划确认 | `{"tasks":[{"code":"T01","title":"…","deps":[…]}],"deadline":"…","owner":"…"}` | 任务表（代号 / 任务 / 依赖列）+ 截止期 + 负责人 |
| ④ 编排执行 | `{"execution_result":"…","tasks":[…],"summary":{…}}` | 统计徽章（完成/失败/阻塞/共 N 项）+ 逐任务状态徽章 + 结果摘要 |
| ⑤ 汇总验收 | `{"status":"REJECTED","summary":"…","issues":[…]}` | 状态徽章（PASS 绿 / REJECTED 红）+ 结论 + 问题清单 |

**约束守住**

- **不新增 `.vue`**：`components.spec.js` 硬校验「实际 `.vue` 恰为 21 个」且与 `design.md` 3.0.1
  映射表集合相等 → 新增逻辑放 `src/domain/flowArtifact.js`（纯函数层，`domain/` 不 import
  Vue / Pinia / 组件，依赖方向 `components → stores → domain` 不变）。
- **不用 `v-html`**（ADR-011 红线）：所有 LLM 文本经 Vue 模板自动转义，绝不拼 HTML 字符串。
- 复用既有 **C10 `Tag`** 与 **C11 `StatusBadge`** 承载标签与状态，不新增组件实体、不动
  design.md 组件注册表与五态表。
- 样式只用既有 token（`--paper-2` / `--line` / `--fs-*` / `--s*` / `--mono` 等），未引入字面色值。

**顺带修掉的两个真实缺陷**

1. `--bg` 这个 token **在 tokens.scss 里并不存在**，但旧 `.flow-artifact` 用了
   `background: var(--bg)` → 该背景一直失效（透明）。改用已定义的 `--paper-2`。
2. Markdown 表格识别起点错位一版：按「分隔行在 i」判定会把分隔行当表头（`['---','---']`），
   并漏掉首行数据与表头行 → 改为「表头行在 i、下一行是分隔行」，并让
   `_scanTables` 成为表格识别的**唯一实现**（`parseMdTables` / `parseMdBlocks` / `techView` 共用），
   保证「表格行不会同时出现在正文块里」只有一处口径。

**兜底**：任何不认识的结构落到 `{kind:'raw'}` 按纯文本渲染（不丢产物、不抛错）；
`step_no` 未知但内容可辨时按特征反推（tasks+summary → 派发；research/compliance → 议事 …）。

**改动文件**：`frontend/src/domain/flowArtifact.js`（新建，view model + markdown 解析）、
`frontend/src/App.vue`（模板语义化渲染 + 样式）、
`frontend/tests/flowArtifact.spec.js`（新建，11 用例）、
`frontend/tests/components.spec.js`（+1 渲染断言）。

**验证**：前端 **9 文件 277 passed**（+12 用例）、eslint 干净、token 机检 PASS=74 FAIL=0、
`npm run build` 通过（产物无 v-html）。真机用**真实 live 产物**（8 竞品 / 7 建议 / 6 风险 /
6 整改 / markdown 3 行 3 列表格 / 14 任务含 9 个依赖 / 4 条 issues）验证归一结果全部正确；
议题 21 当前的 dry_run 兜底产物（内容全空）也正确落到兜底分支，不白屏、不报错。

### 子任务交付内容的折叠与结构化展示（2026-11-16）

> 触发：Joe 截图第 4 步「编排执行」——14 个子任务的 answer 是子 Agent 返回的长 markdown
> （`# T1 交付: …` / `--- ## 一、交付物` / `**加粗**要点` / 编号清单），此前全部以纯文本
> 一行到底地平铺，密集成团，读不出结构。

**问题拆解**

| 症结 | 原因 | 对策 |
|---|---|---|
| 一堵墙 | 14 个任务的全量正文同时展开 | **默认折叠**：`<details>` 每任务一个折叠块，折叠态只给一行摘要 |
| 读不出层级 | markdown 源码直接当文本渲染 | **结构化渲染**：`#`→标题、`---`→分隔线、`1.`/`-`→列表、`**x**`→加粗 |
| 强调标记外泄 | `**状态**` 原样显示 | **行内分段**：`inlineSegments()` 把 `**x**` 拆成 `[{text,bold}]`，模板用 `<strong>` 渲染 |

**实现（domain 纯函数 + Vue 模板，仍不新增 `.vue`、不用 `v-html`）**

- `domain/flowArtifact.js`：
  - `inlineSegments(text)`：`**加粗**` → 分段数组，模板 `<span :class="{is-bold}">` 渲染；
  - `parseMdBlocks()` 升级：文本块/标题块带 `segments`，列表块带 `itemSegments`，
    新增 `hr` 块（`---` / `***` / `___`）；
  - `answerView()`：子任务 answer → `{headline, blocks, tables}`。
    **headline** 取首个标题（常见形如「T1 交付: …」）或首个段落，用 segments 拼纯文本
    （不带 `**`），按句读与 120 字截断 —— 折叠态一行即可判断交付内容；
- `App.vue`：第 4 步任务列表改为 `<details class="flow-view-task-box">`，
  `<summary>` 内含代号 / 标题 / 状态徽章 / 复用标 / 摘要（CSS 单行省略），
  展开体 `.flow-view-md` 逐块渲染标题 / 分隔线 / 段落 / 有序无序列表 / 表格；
- 第 2 步「技术评估」同步升级为加粗分段渲染（此前只有纯文本）。

**兼容 LLM 的两种脏写法**

1. `--- ## 一、交付物`（分隔线与标题同行，LLM 常见）→ 拆成 `hr` + `## 标题`
   （队列式消费：分隔线后剩余内容重新入队按普通行处理）。
2. 表格行与正文混杂 → 沿用上一轮 `_scanTables` 唯一实现，表格行不进正文块。

**守住的红线**

- 不新增 `.vue`（`components.spec.js` 硬校验恰为 21 个且与 design.md 3.0.1 映射表相等）；
- **不用 `v-html`**（ADR-011）：LLM 文本全部走 Vue 模板自动转义，`npm run build` 产物扫描
  `v-html` 计数为 **0**；
- 样式只用既有 token，未新增字面色值与字面字号；
- 折叠用原生 `<details>/<summary>`，不新增组件实体、不动五态表。

**改动文件**：`frontend/src/domain/flowArtifact.js`（inlineSegments / parseMdBlocks 升级 /
answerView / dispatchView 扩展）、`frontend/src/App.vue`（第 4 步折叠渲染 + 第 2 步加粗 +
样式）、`frontend/tests/flowArtifact.spec.js`（+6 用例）、`frontend/tests/components.spec.js`（+1 渲染断言）。

**验证**：前端 **9 文件 284 passed**（+7 用例）、eslint 干净、token PASS=74 FAIL=0、
`npm run build` 通过且产物零 `v-html`。真机用**截图中的真实 answer** 验证解析结果：
`--- ## 一、交付物` 正确拆为 hr + 二级标题、`**状态**`/`**结论**` 正确拆为 bold 段、
有序列表 3 项归入 `ol`、headline 无 `**` 残留。

### 任务级失败重跑 + 执行票据 TTL 根因修复（2026-11-16）

> 触发：Joe 截图第 4 步——T8/T9/T10/T11 等子任务状态「失败」，失败原因显示为裸校验名
> `execution_not_expired`，问「有没有办法支持任务级别的失败重跑」。

**根因（不是子任务本身失败，是票据过期）**

`guard.EXECUTION_GRANT_TTL_S = 600`（10 分钟，从票据签发起算、**不续期**）。
Step 4 会把计划书逐个任务真实派发，14 个子任务串行、每任务一次真实 LLM 调用
（实测 30–60s），整轮 10–17 分钟 → 第 7 个任务起票据已过期，后半程**全部**撞
`execution_not_expired`。截图正是 T1–T6 成功、T7 起批量失败。

**三处改动**

| # | 改动 | 落点 |
|---|---|---|
| 1 | **任务级失败重跑**：`run(..., resume=True, retry_tasks=[codes])`。截断到 Step 4（派发），复用其余已成功子任务（从复用集合剔除被指定重跑的任务），只重派发指定任务；Step 5 验收级联重跑 | `mission_flow.run()` + `_dispatch_tasks(prior=…)`（复用既有机制，未新建逻辑） |
| 2 | **TTL 根因修复**：`EXECUTION_GRANT_TTL_S` 600 → **3600**（覆盖整轮派发耗时）。「一票一轮」由 consumed 行保证（整轮结束才写），TTL 仅是「签了不用的票自然失效」的保护，放宽不改变该语义。`DELIBERATION_GRANT_TTL_S` 保持 600（议事 3 角色实测 47s，够用） | `agent/runtime/guard.py` |
| 3 | **失败原因可读**：guard 拒绝时 reason 由「只有校验名」改为「校验名 + 人话 note」（如 `execution_not_expired: 执行授权票据超过 3600s 有效期`），校验名保留供程序判读；前端再映射为处置建议（「执行票据已过期…需重新授权后再重跑」） | `guard.py` + `domain/flowArtifact.js` `failureHint()` |

**前端**

- 失败子任务旁出现 **「重跑」** 按钮 → 只重派发该任务（`retry_tasks=[code]` + `resume=true`，
  自动截断到 Step 4）；其余已成功子任务复用；二次确认提示「需重新签发执行票据」。
- 失败任务的 `reason` **不再混入交付内容**（此前 `answer` 取 `answer or reason`，导致摘要里
  直接显示裸校验名）——原因单独走 `hint` 通道并做中文映射。

**API**：`POST /missions/{id}/flow` 新增 `retry_tasks: list[str]`（与 `restart_from` 互斥校验：
`retry_tasks` 仅允许配 `restart_from=4`）。

**改动文件**：`backend/agent/runtime/guard.py`（TTL + reason 带 note）、
`backend/agent/runtime/mission_flow.py`（`retry_tasks` 语义）、
`backend/app/api/v1/mission_flow.py`（入参）、
`backend/tests/test_mission_flow.py`（+4 用例）、
`frontend/src/domain/flowArtifact.js`（`failureHint` + 失败任务语义修正）、
`frontend/src/stores/mission.js`（`retryFlowTask`）、`frontend/src/services/repository.js`、
`frontend/src/App.vue`（重跑按钮 + 原因展示）、
`frontend/tests/{flowArtifact,store,components,repository}.spec.js`（+6 用例）。

**验证**：后端 **138 passed / 39 skipped**、前端 **9 文件 289 passed**、alembic 零漂移、
eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。真机（议题 21，dry_run）
`retry_tasks=["T08"]` → 200 / completed / steps_done=5，审计为
`mission_flow_truncated(from_step=4, retry_tasks=['T08'])` →
`mission_flow_resumed(completed_steps=[1,2,3])` → step3/4/5 新行 → verdict → completed，
即前 3 步复用、仅 Step 4 重跑。

**边界与说明**

- 11 张表固定、无 schema 变更；不新增 scope、不新增端点、不改 guard 的**闸门判定逻辑**
  （只放宽 TTL 与丰富 reason 文案）；票据仍一次性（consumed）。
- TTL 放宽后，**此前已签发的旧执行票也按 3600s 计算**（`not_expired` 是实时计算
  `now - born <= ttl`），等于旧票「复活」——语义上本就该整轮有效，可接受。
- live 模式下的真实任务级重跑未做真机验证（需真实出域调用）；逻辑已由 dry_run 单测覆盖。

### 子任务标题重复的去重（2026-11-16）

> 触发：Joe 截图指出折叠行摘要 `T10 交付: 上线前法务合规复核报告` 与展开后正文首个标题
> **一字不差地重复**，问「看标题是否没必要重复？」

**两处冗余 + 一处识别错**

| 现象 | 原因 | 对策 |
|---|---|---|
| 摘要带 `T10 交付：` 固定前缀 | 子 Agent 统一句式，前缀无信息量 | 剥离 `Txx 交付：/交付物：/输出：/成果：` 前缀（剥完为空则保留原文） |
| 折叠行与正文首标题重复 | 摘要取自正文首块，正文又完整渲染一遍 | 产出摘要的那个块**不进正文**（`bodyBlocks`），正文从下一节开始 |
| 摘要取错块 | 只找首个 `h` 标题；而「T10 交付: xxx」常写成**无 `#` 的普通文本行**，导致摘要去取了下一节的分节标题 | 摘要改取**首个非列表块**（h 或 p） |

**顺带增强：中文序号分节识别**

子 Agent 极常用「一、复核定位」「二、分项复核」这种**无 `#` 的分节写法**，此前被当普通段落。
现识别为二级标题（独占一行且 ≤30 字才判定，避免把正文里的「一、」误判成标题）。

**改动文件**：`frontend/src/domain/flowArtifact.js`（`answerView` 前缀剥离 + `bodyBlocks` +
摘要取块规则 + 中文序号分节）、`frontend/src/App.vue`（正文改用 `bodyBlocks`）、
`frontend/tests/flowArtifact.spec.js`（+3 用例）、`frontend/tests/components.spec.js`（断言更新）。

**验证**：前端 **9 文件 291 passed**、eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。
真机用截图中的真实 answer 验证：折叠摘要 = 「上线前法务合规复核报告」（前缀已剥），
正文块 = `h2(一、复核定位) | ul | h2(二、分项复核) | ol`，正文不再含 `T10 交付` 那一行。

**边界**：仅前端展示层改动，不涉及后端契约、审计口径与数据；不新增 `.vue`、不用 `v-html`。

### 历史提案列表与当轮结论回溯（2026-11-16）

> 触发：Joe 问「某个提案完成验收后，如何调出当时的结论？有哪个入口能够去查看历史完结的提案？」
> 查证结论：结论确实落库（`audit_log.after_json` + `event_log` + `mission.verified`），但**前端没有任何历史入口**；
> 后端无提案列表、无按 flow_id 查询，`read()` 每遇 `mission_flow_started` 就覆盖，只返回最近一轮。

**经授权新增 2 个只读端点**

| 方法 | 路径 | 返回 |
|---|---|---|
| GET | `/api/v1/missions?limit=&offset=` | `{items,total,limit,offset}`，每行带最近一轮 verdict 摘要 |
| GET | `/api/v1/missions/{id}/flows` | `{mission_id,source,total,flows[]}`，该议题**全部**轮次各自结论 |

**根因修复**：`mission_flow_verdict` 审计行原 `target_id=""`，无法按 flow_id 关联；现写真实 flow_id
并在 payload 冗余记录。旧数据按审计 id 区间归属，`read_all()` 兼容，不动历史行（append-only）。

**分层落点**
- 后端：`mission_repo.list_recent/count`、`audit_repo.list_flow_summaries`、
  `mission_service.list_missions`、`mission_flow.read_all` + 新 schema + 2 个 API 端点。
- 前端：`src/domain/missionHistory.js`（纯函数 view model）、`repository.js` 两个只读方法、
  `stores/mission.js` 四个动作、`TopBar.vue` 顶栏独立 Tab、`App.vue` 内联列表视图。
- 守约束：不新增 `.vue`（仍 21 个）、无 `v-html`、11 张表与 schema 不变、只用既有 token。

**验证**：后端 23 passed（含多轮回溯、旧数据兼容、端点 404/422）；
前端 **10 文件 307 passed**、eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。
真机 curl：`GET /missions?limit=3` → total=21、#21 = PASS/completed/5 步；
`GET /missions/21/flows` → total=3，三轮分别为 PASS / PENDING / REJECTED，旧轮 verdict 仍可读。

**边界**：早期没有 verdict 行的轮次（如 REJECTED 那轮）回落到 `final_report`，
由 domain `flowRoundsView` 兜底展示；不回填、不改写任何历史审计记录。

### 历史提案列表操作入口不可见（布局 bug 修复，2026-11-16）

> 触发：Joe 截图反馈「从历史提案里，无法打开某个提案的详细内容信息」——
> 列表行右侧本应有的「查看结论 / 打开议题」按钮在界面上完全看不到。

**根因**：`.history-summary` 用 `white-space: nowrap` 渲染长达数百字的 verdict summary，
其 min-content 宽度把整个 `li` 撑到远超视口；按钮位于 flex 行最右侧，被推到视口外。
DOM 里按钮一直存在（组件单测因此未能发现），是纯布局问题。

**修复**（只在 `App.vue` / `stores/mission.js`）：
1. 摘要改 `-webkit-line-clamp: 2` 两行截断，不再用单行超长文本撑宽；
2. `.history-view` 固定 `box-sizing: border-box; width: 100%; overflow: hidden`，
   `.history-item` / `.history-row` 加 `min-width: 0`；
3. 两个操作按钮收进 `.history-actions`（`flex: 0 0 auto`）；
4. `openHistoryMission()` 顺带 `flowPanelOpen = true`，打开即展示该提案的 5 步产物。

**真机验证（系统 Chrome，1128×767）**：按钮 boundingBox x=943 / x=1025（视口宽 1128，均在屏内）；
点「打开议题」→ 切回当前议题 Tab + `?m=21` + 编排面板可见 + 5 步产物 + 最终报告；
点「查看结论」→ 3 轮结论依次为 验收通过 / 演练结论 / 验收驳回。

**回归**：前端 10 文件 307 passed、eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。

### 历史轮次卡片版式重排（2026-11-16）

> 触发：Joe 截图用红框标出每轮卡片顶部的裸 `flow-21-2026-11-16T...` 字符串，反馈「格式不太友好」。

**问题**：头部一行塞了结论徽章 + 模式 + 时间 + 完整 flow_id；其中 flow_id 内含的时间与
`startedAt` 重复，对阅读无帮助却占据主视觉；summary 是数百字原始结论直接铺开，
issues 无标题紧随其后，层次不清。

**改版**（`domain/missionHistory.js` + `App.vue`）：
- 头部改为「第 N 轮 · 最近」+ 结论徽章 + 模式 + 时间；编号按时间正序生成
  （列表仍最近在前展示，但标为末轮），`roundNo` / `isLatest` 由 domain 纯函数产出。
- 完整 flow_id 收进 `<details class="history-round-meta">技术标识</details>`，默认折叠，
  需要追溯时再展开，不再抢占头部。
- summary 两行截断（`-webkit-line-clamp: 2`）并保留 `title` 悬停看全文；
  issues 前加「遗留问题 N 项」标题。

**验证**：前端 10 文件 307 passed、eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。
真机 Chrome 局部截图：头部为「第 3 轮 · 最近 | 验收通过 | 真实接口 · 11-16 02:25」，
长 flow_id 已收进折叠区，三轮结论与问题清单层次清晰。

### 历史提案切到未编排议题时残留旧产物（2026-11-16）

> 触发：Joe 截图反馈「历史提案里点议题7，结果展示的内容还是议题21的」。
> 查证：库里 mission 7 没有任何 `mission_flow` 审计行，接口正确返回 `source='none'`；
> 问题出在前端状态清理。

**根因**：`loadMissionFlow()` 在 `source='none'` 时直接 `return`，没有清空上一议题的
`flowSteps / flowFinalReport / flowId / flowStatus`；`resumeMission()` 切换议题时也没有先清场。
另有潜在竞态：快速切换时旧议题的异步响应可能回来覆盖新议题状态。

**修复**（只在 `stores/mission.js` + `App.vue`）：
- 新增 `_clearFlowState()` 统一清空 5 个 flow 状态字段（不动 `flowPanelOpen`，保留面板展开）；
- `resumeMission()` 开头先清场，`loadMissionFlow()` 的 none 分支再清一次；
- 模块级 `flowLoadToken` 防竞态：token 不匹配的过期响应直接丢弃；
- 编排面板增加中性空态提示「该议题尚无 5 步编排产物」，避免待执行骨架被误读。

**真机验证（Chrome）**：从历史列表点 #7 → URL `?m=7`、顶栏「开发一个小程序app」、
编排面板不再含「小ai导购」、空态提示出现。

**回归**：前端 10 文件 310 passed、eslint 干净、token PASS=74 FAIL=0、`npm run build` 通过。

### 历史议题删除：append-only 下的逻辑删除（2026-11-16）

> 触发：Joe 要求「历史议题，增加支持删除历史议题的功能」。

**为什么不做物理删除**（查证结论）：
- `audit_log.mission_id → mission.id` 是 `RESTRICT`（`models/audit_log.py:25`、迁移 `:99`），
  只要审计行存在，`DELETE mission` 必被数据库拒绝；
- `event_log / gate_approval / plan_item / task_runtime / exec_step / discussion_item /
  mission_consensus` 等 8 表是 `CASCADE`，物理删会连审计证据一起销毁；
- `docs/A-PLAN.md:397` 与 `docs/brief-b13-unfreeze-materials.md:19,25-29` 把 append-only 写成红线：
  「C 滚动删除旧行 → 拒绝」，Joe 拍板只做归档冷存、不删主库行；
- `backend/tests/test_audit_append_only.py` 静态扫描禁止 DELETE audit_log。
→ 物理删除必须改 FK / schema 并单开 ADR 签字，违反「11 表固定、schema 不变」前提，故不采用。

**落地：审计打标的逻辑删除**
- 新增审计 action `mission_archived`（`target_type='mission_lifecycle'`），**只 INSERT**，不改删任何历史行；
- `audit_repo.archived_mission_ids()` 按审计 id 升序「后行覆盖前行」归并状态；
- `mission_repo.list_recent / count` 排除已归档 id → 议题从历史列表消失，分页 total 同步；
- 直链 `GET /missions/{id}` 与 `/flows` 仍可只读访问，数据零删除、可追溯；
- 新增 `POST /api/v1/missions/{id}/archive`（写端点但只追加审计）；
- 前端历史列表每行「删除」按钮（语义色 token）+ `window.confirm` 明示后果。

**真机验证**：Chrome 下 21 个删除按钮均在视口内（首个 x=1057），confirm 文案正确，
取消后列表条数不变（未误删用户数据）；用不存在 id 探测端点返回 404 且未产生审计行。
完整删除链路由后端单测覆盖：列表消失、审计仅 +1 行、数据直链仍可读、不存在议题 404。

**边界**：当前无前端恢复入口；后端 service 已支持 `archived=false` 逆操作，
如需「回收站」再补端点与 UI。若坚持物理删除，需先单开 ADR 拍板改 FK 与审计红线。

### 历史议题删除按记录分流（2026-11-16，细化上一条纯归档方案）

> 触发：Joe 追加规则「针对未编排的，需要物理删除；针对已验收的改为软删除」。

**安全边界**：物理删除仅允许 `audit_log` 无任何行 **且** `gate_approval` 无任何行的议题。
原因：`audit_log.mission_id` 是 RESTRICT 外键（`models/audit_log.py:25`），
`gate_approval` 同为 append-only；二者任一有记录，物理删要么被数据库拒绝、要么销毁证据。
因此「未编排但已有议事/闸门审计」的议题按红线走软删，比字面规则更保守，但必要。

**分流实现**
- `DELETE /api/v1/missions/{id}` 是唯一删除入口，服务端计数后自动选路：
  - 无审计无闸门 → `mission_repo.delete_physical()`（只删 mission 行，业务子表由 DB CASCADE）；
  - 有任一记录 → 追加 `mission_archived` 审计行（软删，数据保留、直链可追溯）。
- 列表项新增 `delete_mode: hard|soft`，前端据此给差异化确认文案（物理删明确「不可恢复」）。
- 原 `POST /missions/{id}/archive` 保留为纯软删端点（兼容已有调用）。

**真机验证（不碰真实数据）**：新建临时议题 #22（无审计）→ 列表标记 `hard` → DELETE 返回
`mode=hard` → GET 404；#20（有审计）标记 `soft` 且未删；#21 仍在列表。
前端 #20 弹软删文案、#1 弹物理删文案，取消后列表条数不变。

**回归**：后端 145 passed、前端 10 文件 312 passed、eslint 干净、token PASS=74 FAIL=0、
`npm run build` 通过；append-only 静态断言仍全绿。

### 工作台布局紧凑化（2026-11-16）

> 触发：Joe 截图反馈「页面布局优化下，组件之间紧凑些」，指向 Stage 05 结果交付页的卡片留白。

**改动**（全部使用既有 spacing token，未改 design.md 锁定的 `--top-h` / `--rail-h`）
- `App.vue .workbench`：padding / gap 由 `--s4`(16px) → `--s3`(12px)；
- `FleetPanel.vue`：面板 padding 16→12、卡片 padding 12→8、卡片间距 16→12、
  标题下边距 12→8、Agent 列表 gap 8→4、Agent 卡 padding 8→4/8；
- `Stage05Delivery.vue`：标题 / 验收横幅 / 达成度卡 / 通用卡片的 margin 与 padding
  统一收一档（16→12、12→8、8→4）；共识对照表与产出物清单行 padding 8→4，
  行高 1.75/1.8 → 1.6。

**真机验证**（Chrome 1128×767）：阶段轨道底到页面标题留白 12px（此前 16px）；
一屏可完整看到 5 个子 Agent 卡（此前约 4 个），验收结论卡与对照卡之间无空档。

**回归**：前端 10 文件 312 passed、eslint 干净、token PASS=74 FAIL=0、
`npm run build` 通过；后端未改动。

### 顶栏议题上下文与 Tab 的归属关系（2026-11-16）

> 触发：Joe 截图指出顶栏里「为『小ai导购』…」这段议题标题夹在 Tab 与状态徽章之间，
> 与左侧 Tab 信息割裂、缺少归属。

**根因**：原 `.topic-abbr` 只是 `flex:1` 的裸文本，无标签、无 id、无容器，
视觉上既不属于 Tab 也不属于状态区；且历史 Tab 激活时仍显示当前议题标题，上下文错配。

**改版**（只动 `TopBar.vue`，不新增 .vue）：
- 裸文本改为带容器/边框的「上下文胶囊」：`议题 | 标题（省略）| #id`，
  `议题` 用强调色作归属标签，id 用 mono 灰色，hover 看全文；
- 按 `topView` 切换上下文：历史 Tab 显示 `历史 | 服务端审计事实源 · 共 N 条`；
- `.state-slot` 加 `margin-left:auto` 保持靠右（原由 flex:1 的裸文本顶开）。

**真机（Chrome）**：当前议题视图胶囊为「议题 | 为『小ai导购』做上线前准备：完成竞品调研 | #21」；
历史视图为「历史 | 服务端审计事实源 · 共 5 条」；状态区 x=947 靠右，视觉分组清晰。

**回归**：前端 10 文件 312 passed、eslint 干净、token PASS=74 FAIL=0、build 通过。

### LoopForge 对标分析与退回复跑方案简报（2026-11-17）

> 触发：Joe 要求「学习 LoopForge，对比 mission 优劣势，找出借鉴点」，
> 并要求「把分析报告沉淀为 md；退回复跑出具体改造方案与影响面评估」。

**交付物**
- `docs/loopforge-comparison.md`：LoopForge（Go 自托管交付平台，2.8k star）与 mission 的
  定位对照、mission 五项优势证据链、七项差距、三梯队借鉴清单与推进顺序。
  资料取自 GitHub API（README/architecture/design/validation/open-source-scope），非契约文件。
- `docs/brief-rollback-rerun.md`：退回复跑方案简报。核心判断是**已有 `restart_from=N`
  级联重跑，方案定位为语义升级而非新造引擎**；补退回原因审计、业务语义、
  追溯视图与「沿用待复核」标记，含 7 项约束核对、6 项风险缓解、5 个编号步骤的
  DoD 与 T1–T5 原子任务顺序。文末留 PM/设计/架构/试点四方签字位，**待拍板**。

**边界**：本次只产出文档，**未改任何代码**；brief 未经签字不得进入 T1。

### 退回复跑 T1–T5 落地（2026-11-17，Joe 签字通过「按 T1→T5 一次一条原子任务推进」）

> 触发：Joe 对 `docs/brief-rollback-rerun.md` 签字通过，要求逐条原子任务推进；T1–T4 已依次完成，T5 收尾。

**核心判断**：复用既有 `restart_from=N` 级联重跑，定位为语义升级而非新造引擎。新增退回原因只写 append-only 审计、**绝不进入 LLM prompt**；UI 增退回入口与「沿用待复核」标记；历史轮次可追溯退回链。

**分任务落地**
- T1 后端：`mission_flow.run()` 加 `rollback_reason`（trim、≤200 字、必须配 `restart_from`），truncate 审计 payload 扩 `kind/rollback_reason/actor_ref`，新增 `_rollback_entries()`，`read()/read_all()` 输出 `rollbacks`；API `FlowRunIn` 透传；4 个单测。
- T2 前端 domain：`flowArtifact.js` 增 `stepReuseView()`（以最后一次退回 `from_step` 为界，界前沿用、界含及之后重跑）；`missionHistory.js` 增 `rollbackView()`，每轮带 `rollbacks`。
- T3 service/store：`repository.js` 请求体带 `rollback_reason`；store 增 `flowRollbacks` state、`rollbackFlowStep()`（空原因/无 flowId/无 missionId 拦截）、`_applyFlowResult` 同步退回链、切议题清空。
- T4 UI：`App.vue` Step 2–5 退回按钮 + 原因输入 + 成本确认弹窗、沿用徽章、历史轮次退回链；仅用既有 token，未新增 `.vue`。
- T5 收尾：独立评审（`docs/review-rollback-rerun-v1.0.md`，不-self-证）+ A-PLAN 登记 + 全量回归。

**独立评审发现与闭环**：评审发现 1 项 P1——退回完成后 `run()` 未返回 `rollbacks`，前端 `_applyFlowResult` 将其置空，「沿用待复核」徽章丢失（组件测试手工注入掩盖）。已修复：`run()` 返回链追加 `rollbacks`（与 `read()` 同口径）、后端断言 `out['rollbacks']`、前端 store 测试 mock 带 `rollbacks` 并断言 `flowRollbacks` 填充。另有 6 项 P2（测试证据强度/两段式弹窗 vs brief 单弹窗/乱序边界/前端长度预校验/422 API 用例），按分级不阻塞放行，登记交签字方决定是否纳入后续，本轮不擅自扩大范围。

**回归（P1 修复后实测）**：后端 `pytest -q` 149 passed, 37 skipped；前端 10 文件 324 passed；eslint 干净；token PASS=74 FAIL=0；`npm run build` 通过；`.vue` 仍为 21。

**签字**：`review-rollback-rerun-v1.0.md` 结论为「P0=0、P1 已闭环、P2=6 不阻塞，建议放行 D1–D4」。D1 PM（文案/成本口径）、D2 设计（沿用徽章语义）、D3 架构（prompt 隔离边界）、D4 试点负责人（T1–T5 完成确认）四项**待签**，签字后本落地项方可关闭。

### 第一梯队 #1/#4 落地（2026-11-18，Joe 拍板「排期做掉」）

> 触发：Joe 要求把 `loopforge-comparison.md` 第一梯队里未做的 #1、#4 排期实施（#2 部分、#3 退回复跑已完成）。

**#1 确定性机检纳入 Step 5 验收证据链**
- 后端 `mission_flow.py` 新增纯函数 `acceptance_checks()`：三条断言（status 枚举 / issues 守卫 / dispatch 守卫），dry_run 下 PENDING 为合法演练终态；
- Step 5 跑完追加 `mission_flow_checks` 审计行（只 INSERT），verdict 带 `acceptance`；机检未通过则 `mission.verified` 不置 1、事件写 warn（不造假达成）；
- `read()`/`read_all()` 复原 verdict 时校验 flow_id + 有效 Step 5，防止 truncate 后旧机检冒充本轮；`run()` 返回带 acceptance；
- 前端 store `flowAcceptance` 四路径（run/load/clear/reset）一致处理 + `acceptanceView()` 纯函数 + Step 5 机检证据条（三条断言、通过状态）。

**#4 Artifact 快照 + 工具轨迹可见化**
- `dispatch_tasks()` 对每个真实子任务调用前后计时，任务记录补 `agent/model/at/elapsed_ms`，存 Step 4 artifact（沿用 audit_log.after_json，无新增表）；
- 前端 `dispatchView()` 暴露轨迹字段（旧数据缺字段兜底 0/空），Step 4 详情展开展示「调用 X · model · 耗时 · 时刻」；
- reuse 任务不展示旧耗时（本轮未真实调用）。

**独立评审与闭环**：`review-tierv1-1and4-v1.0.md`（不-self-证）。发现 3 项 P1 全部修复：① 重跑失败后旧 verdict/机检冒充本轮 → read 校验 flow_id + 有效 Step 5；② dry_run 机检恒失败 → PENDING 纳入演练合法终态；③ 机检阻断决定无端到端测试 → 补 feedback 因果链用例。另有 4 项 P2，3 项已修（新一轮清理、reuse 轨迹、空壳 acceptance 自洽），1 项（续跑 run() 返回 acceptance 缺失，非阻塞）留作已知。

**回归**：后端 154 passed / 37 skipped；前端 10 文件 331 passed；eslint 干净；token PASS=74 FAIL=0；build 通过；`.vue` 仍 21。红线未动（无新增表、未改 guard、append-only 保持）。

**签字**：评审结论「可放行」，1 项 P2 已知项由试点负责人确认是否后续处理。

### 第一梯队 #2 统一角色注册表落地（2026-11-18，Joe 拍板「按方案 B 推进，两套角色是同一批」）

> 触发：Joe 确认 `loopforge-comparison.md` 第一梯队 #2 按方案 B 实施，并明确「两套角色是同一批」，要求推进开发。至此第一梯队 4 项全部完成。

**改造内容**
- 新增 `backend/roles/` 统一注册表：13 个角色（6 议事人设型 + researcher + 7 个 5 步职能含 moderator）统一登记，稳定 role_id，`RoleSpec` frozen dataclass；
- 5 步流程 `_STEP_PROMPTS`/`_STEP_AGENT` 与议事 `ROLE_PROMPTS`/rules/主持人全部从注册表派生，消除「两套角色各写一份」；
- 人设经 `resolved_prompt()` 调用时读盘（import 期无 IO），议事 rules 提为全局单一常量，moderator 纳入统一 lookup；
- model 覆盖位就位（默认走全局 settings），为「换模型不动引擎代码」留接口。

**关键设计澄清**：两组角色是「同一注册表里的两类资产」，并非合并为同一身份——5 步职能与议事专家是各自独立的 role_id、各有 prompt 与职责；role_code / agent_name 只是各自系统内元数据。全项目其余角色散落（execution_service.REAL_MAP / agent_factory / 前端 registry.js）不在本次范围。

**独立评审与闭环**：`review-roles-registry-v1.0.md`（不-self-证）。初评发现 2 项 P1 全部修复：① 行为等价 golden 锁不足（原 7 步只锁 2 步）→ 补 7 步 prompt 全文 + 6 个精确 path + rules/moderator 全文独立基线；② 唯一事实源不完整（prompt 覆盖不生效 / rules 冗余 / moderator 不在 lookup）→ `_role_prompt` 走 `resolved_prompt`、rules 提单一常量、moderator 纳入 ROLES，4 点实测通过。另 3 项 P2 措辞/测试已修，2 项（全项目收敛、运行时动态覆盖）为范围外/可接受限制。

**行为等价**：运行时 7 步 agent_name + prompt、议事 rules、主持人文本与改造前逐字一致（9 个 golden 测试锁定），dry_run 基线不破。

**回归**：后端 163 passed / 37 skipped（新增 9 个 test_roles）；无新增表、未改 guard、append-only 保持。

**签字**：评审结论「可放行」。第一梯队 #1–#4 全部落地完成。

### LLM 调用日志去重（2026-11-18，用户要求「保留只打印一次」）

> 触发：用户发现真实调用时同一份回答打两遍（截图：Generating 面板 + Response 面板）。

**根因**：PraisonAI 库 `get_response(verbose=True)` 固有行为——流式阶段用 `Live(display_generating)` 实时显示一次，流结束后再 `display_interaction()` 打一次完整 Response（标题 `Response (29.8s)` 来自库 `main.py:366`）。我们三处没关 verbose：factory 构造 `LLM(...)` 默认 `self.verbose=True`（库 llm.py:577）、`get_response` 默认 `verbose=True`（:3038）、`service.py` 调用也没传 → 双重打印。同一次模型调用，非重复调用。

**改造**：
- settings 新增 `agent_llm_verbose`（默认 false）；
- `LLMService` 加 `verbose` 参数（缺省跟随 settings），praison 分支 `llm.get_response(prompt, verbose=self.verbose)`；默认 false 关掉库两遍 Rich 打印；
- `invoke()` 用标准 `logging.getLogger(__name__)` 打**一条**摘要（backend/attempt/耗时/字数，无正文、脱敏），替代库内双打印；不 import `utils.logger_handler`（避开其 import 期 makedirs 副作用）；
- 保留调试通道：`AGENT_LLM_VERBOSE=true` 或构造传 `verbose=True` 可恢复库级详细面板。

**回归**：后端 166 passed / 37 skipped（新增 3 个测试：praison 分支传 verbose=False、缺省跟随 settings、日志经 mission.api logger 单次发出且正文脱敏）；lint 零诊断。dry_run / 产物 / 审计 / 脱敏不受影响。

**二次修复（同日，用户反馈「前端跑完但后台日志没打印」）**：首版 `invoke()` 误用 `logging.getLogger(__name__)`（`agent.llm.service` 无 handler、继承 root 的 WARNING），info 摘要被过滤、控制台无输出。改为复用项目统一的 `mission.api` logger（`app.core.logging.get_logger()`，已有 stdout handler + INFO），并把摘要改成单行 JSON（与请求日志同格式）。实测确认 `llm_call_done` 输出到控制台；测试用 mock 替换 logger 锁定「单次调用 + 字段 + 正文脱敏」，避免依赖全局 caplog 状态（曾因跨测试 logger 状态污染失败，已改为 mock 隔离）。**注意：配置与代码改动需重启 uvicorn 生效。**

### 5 步编排默认模式改为真实接口（2026-11-18，用户要求）

> 触发：用户截图要求「默认改为真实接口」。

**改造**：`frontend/src/stores/mission.js` 的 `flowMode` 初始值 `'dry_run'` → `'live'`；radio（`App.vue:112-115`）按 v-model 默认选中「真实接口（需票据 + 总闸）」。`reset` 不动 flowMode——用户手动切回「本地演练」的选择在切议题后保留，不强制回 live。

**安全提示**：真实接口为默认后，直接点「运行 5 步」即发起出域 LLM 调用并计费；仍可在运行前手动切回本地演练。

**回归**：前端 333 passed（新增 2 个默认值测试：初始 live、reset 保留用户选择），lint 干净。Vite HMR 自动生效，无需重启前端。

**二次修复（同日，用户反馈「刷新后还是原来选项」）**：首版只改了 store 的 `flowMode` 初始值，但 App.vue:441 用的是**本地 `ref('dry_run')`**，`v-model` 绑的是它而非 store——刷新后重新初始化为 dry_run，且 radio 显示与 `store.flowMode` 长期脱节（退回/重跑传参与显示可能不一致）。修复：把本地 ref 改为 `computed({get:()=>store.flowMode, set:v=>store.flowMode=v})` 代理，radio 显示、运行传参、store 状态三者统一为单一事实源；移除未用的 `ref` import。同步更新既有退回测试的 mode 断言（dry_run→live）。回归：前端 335 passed，lint 干净。新增 2 个组件测试锁定「默认选中 live + 切换写回 store」。

### 结果交付页口径统一（2026-11-18，用户拍板「统一用编排结果」）

> 触发：用户发现验收结论 PASS（14 项任务全完成）但同屏「目标达成度 0%、未完成项 P1–P5 全未完成」，两套数字自相矛盾。

**根因**：Stage05 下半部分（达成度/未完成项/产出物清单）读的是**本地引擎态** `store.plan`/`store.tasks`（Stage03 generatePlan 生成的 P1–P5，走本地推进），而 5 步编排的 T01–T14 是另一条链；`_applyFlowResult()` 从不回写 `store.tasks`，本地态永远 queued → 0%。同屏混了两套事实源。

**改造**（用户选「统一用编排结果」）：
- `domain/flowArtifact.js` 新增纯函数 `flowDeliveryView(flowSteps)`：从 Step 4 artifact 的子任务派生达成度（done/total）、未完成项（非 done）、产出物清单，复用 `dispatchView()` 的状态映射；无 Step 4 artifact 时 `present=false`；
- store 新增 getter `flowDelivery`（`FA.flowDeliveryView(s.flowSteps)`，import `* as FA`）；
- `Stage05Delivery.vue` 三块模板：编排模式（`flowDelivery.present`）用编排数据渲染并标注「与验收结论同源」，否则回退本地引擎态（保留 Stage 01–04 本地推进模式）。

**回归**：前端 340 passed（新增 3 个 domain 纯函数测试 + 2 个 Stage05 集成测试），lint 干净，token PASS=74，build 成功。同屏口径现一致：验收 PASS + 达成度 100% + 无未完成项。

### 第二梯队方案简报（2026-11-18，待拍板，未实施）

> 触发：用户要求「继续推进第二梯队功能改造」。本次只产出方案简报，**未改任何代码**。

**产出**：`docs/brief-tier2.md`（基于本地源码实证）。三项难度差异大：#7 收件箱（中，复用 gate_open+gate_approval，审批链路零改动，可独立交付）、#6 主键/交付视图（中→大，范围需拍板）、#5 声明式 SOP（大，深度绑定 step_no 整数语义，应最后做）。

**建议顺序**：#7 → #6（先定范围）→ #5。#5 应复用 #6 交付契约与 #7 收件箱入口，避免二次迁移。

**待拍板的分叉**：
- #6 requirement id：A 用 `mission.id` 别名（零迁移，推荐）vs B 加列迁移（打破 11 表基线，需 ADR）；
- #6 成本数据：1 不采集、明示"成本未采集"（推荐，因项目当前**无 token/cost 数据源**）vs 2 新增 token 采集（新增数据源，范围大）；
- #7 入口形态、#5 是否本季度做。

**边界**：签字前不实施任何代码改动；签字后按原子任务逐条推进，每条独立回归 + 独立评审。

### 第二梯队 #7 待我处理收件箱落地（2026-11-18，用户签字通过；按 #7→#6→#5 原子推进的第 1 条）

> 触发：用户对 `brief-tier2.md` 四个签字项全部拍板：#7 顶栏 Tab 入口、先只做 #7；#6 选 A（`mission.id` 别名）+ 成本选 2（采集）；#5 本季度做且 kind 一期含 `human_gate/script`；三项按 #7→#6→#5 顺序逐条原子推进。本次只实施 #7。

**原子任务与改造**
- **T1 后端**：`app/repositories/audit_repo.py` 新增 `list_pending_gates()`（只读，`mission.gate_open==1`，按 `updated_at` 倒序，可排除归档）；`app/schemas/gate.py` 新增 `GatePendingItem` / `GatePendingOut`；`app/services/audit_service.py` 新增 `list_pending_gates()`（默认排除归档，事实源 `mission.gate_open` 而非无 pending 态的 `gate_approval`）；新建 `app/api/v1/gates.py` 暴露 `GET /api/v1/gates/pending?include_archived=`，`app/main.py` 注册。**待处理项字段**：`mission_id / topic / gate_label / opened_at / budget / deadline / stage / exec_step`，`opened_at` 取 `mission.updated_at`（开门时同步刷新，无独立列）。
- **T2 前端数据层**：`services/repository.js` 两适配器都补 `getPendingGates()`（HTTP + 离线夹具空态）；`stores/mission.js` 增 `pendingGates/Total/Loading/Error` 状态、`topView` 扩为 `mission|history|review`、`setTopView('review')` 拉取、`openPendingGate(item)` 切回工作区 + 复原目标议题 + 复用 GateModal。
- **T3 前端 UI**：`TopBar.vue` 新增第三 Tab「待我处理」及数量 badge + 上下文区；`App.vue` 新增 `.review-view` 区块（刷新 / error / loading / empty 四态 + 列表 + 「去审批」），其余三处 `topView !== 'history'` 条件统一改为排除 `review`，避免收件箱态与工作台同屏；样式全部走设计 token。

**独立评审自检发现并修复 1 项 P1（陈旧项）**：初版 `setTopView('review')` 沿用历史 Tab 的「空态才懒加载」，但审批完成后 `gate_open` 被清、本地 `pendingGates` 缓存不失效，用户返回收件箱会看到**已处理的陈旧项**。修复为每次进入 review Tab 都重新拉取（易变视图不能用不可变视图的缓存策略）；同步调整对应单测。**可见性确认**：现有审批链路 `dispatch('approve'/'reject')` 经 `_statePayload().gate_open` → `PUT /missions/{id}` 清服务端 `gate_open`（`MissionUpdate` 支持该字段），故审批后收件箱确实少一项，删除链路无需改动。

**测试**：新增后端 `tests/test_gates_pending.py`（2 例：跨议题聚合 + 归档排除/倒序、空态）；新增前端 repository 2 例 + store 3 例 + components 1 例（Tab/列表/去审批入口）。

**回归**：后端 **168 passed / 38 skipped**（`#7` +2）；前端 **346 passed**（`#7` +6），lint 干净，build 成功；未新增表、未改 guard、append-only 保持。

**已知项（P2，不阻断本条交付）**：① `gate_label` 目前固定 `"Gate 2"`——当前系统仅 Gate 2 通过 `gate_open` 开门（Gate 1 计划确认不走该标志），扩大门类型时需改为从 `exec_step.gate` 派生；② `opened_at` 是 `updated_at` 代理值，门开期间若有其他 PUT 会刷新该字段，准确开门时间需新增列（打破表基线，不在本条范围）。

**下一步**：#6（requirement id = `mission.id` 别名 + 成本按方案 2 采集），再 #5（声明式 SOP，kind 一期含 `human_gate/script`）；逐条独立回归 + 独立评审。

### 第二梯队 #6 需求主键与交付/成本视图落地（2026-11-18，签字选 A + 方案 2）

> 触发：用户签字「requirement id 选 A（`mission.id` 别名）+ 成本选 2（采集）」，按 #7→#6→#5 推进第 2 条。

**后端改造**
- `MissionListItem` 加 Pydantic v2 `@computed_field requirement_id = id`（零迁移、不动 11 表基线），列表与交付端点同口径；
- **成本采集**：`LLMService` 新增 `LLMCallResult(text, usage)` 与 `invoke_with_usage()`（旧 `invoke()` 保持只返正文，行为不变）。praison 分支用真实库支持的 `get_response(..., return_token_usage=True)` 取 `(text, TokenUsage)`（已核对安装库 `llm.py:3055` 签名与 `TokenUsage.to_dict()`），langchain 分支取 `AIMessage.usage_metadata` / `response_metadata.token_usage`；`_normalize_usage()` 统一两种命名为 `prompt_tokens/completion_tokens/total_tokens`，底层未返回时给 `{}`（不伪造 0）。摘要日志增加 `token_usage` 字段；
- `AgentRunner._run_agent_sync()` 返回 `(正文, usage)`，注入的假 invoker 仍只需返回 str（历史契约不变，旧测试全绿）；`RunOutcome.token_usage` 写入 `audit_summary()`，随既有 `agent_run_*` 审计行落 `after_json`——**无新增表、无新列**；
- `audit_repo.sum_token_usage()` 按 mission 聚合 `agent_run_*` 行的用量，返回 `collected` 标志区分「未采集」与「零消耗」；
- 新 `GET /api/v1/missions/{id}/delivery` → `DeliveryRecordOut`：`requirement_id` 别名、最近一轮 verdict、Step 4 `artifact.tasks` 派发摘要、token 用量聚合、`cost_note`。

**前端改造**：repository 两适配器补 `getDeliveryRecord()`；store 增 `deliveryRecord/Loading/Error` + `loadDeliveryRecord()`（reset 不继承上一议题）；`Stage05Delivery.vue` 内联「交付记录」卡片（保持 21 个 `.vue` 基线），展示 REQ-* 编号、验收结论、三种 token 计数与采集调用数，未采集时明示「成本未采集：不按 0 消耗展示」。

**独立评审发现并修复 1 项（派发摘要取错字段）**：初版用 `read_all()` 并读 `artifact.dispatch/items`，但 `read_all()` 轮次摘要根本不带 `steps`，Step 4 artifact 的真实键是 `tasks`（`dispatch` 是字符串模式标记）。改为 `mission_flow.read()`（最近一轮带 `steps`）+ `artifact.tasks`，补专测锁定 T01 done / T02 failed 逐项透出。另澄清测试隔离：新增测试改为「只插入自身行、按 id 过滤断言」，不再清空共享测试库（清空 mission 而残留 plan_item 会触发 SQLite 复用 id 的 UNIQUE 冲突，曾导致 4 个既有 guard 测试连带失败）。

**回归**：后端 **174 passed / 39 skipped**（新增 6 例：usage 归一化两形态、praison 取用量、RunOutcome 审计摘要、交付记录聚合/别名/派发）；前端 **352 passed**（新增 6 例），lint 干净，build 成功。未新增表、未加列、append-only 保持。

**口径说明**：成本只采集 token 计数，不内置供应商价目表；金额换算由 `cost_note` 明示「按供应商当期单价」，避免价目漂移写死进代码。

**下一步**：#5 声明式 SOP（kind 一期含 `human_gate/script`），最后单独原子推进。

### 第二梯队 #5 声明式 SOP · 阶段 1：规格层落地（2026-11-18，签字「本季度做 / 一期含 human_gate+script」）

> 触发：用户签字 #5 本季度做、一期 kind 含 `human_gate/script`。按原子推进原则，本条先落地**声明式规格层 + 零漂移接线**；引擎执行循环完全由 spec 驱动属阶段 2，见下方边界说明。

**阶段 1 改造**
- 新增 `agent/runtime/flow_spec.py`：`FlowSpec` / `FlowStepSpec`（`id/no/name/kind/ref/depends_on/auth_scope/enabled/after_step`），一期三种 kind 全部建模：`agent`（走 runner）、`script`（确定性机检，如 `acceptance_checks`）、`human_gate`（复用 #7 的 `mission.gate_open` 事实源）。spec 校验 step id 唯一、依赖存在、agent 必须声明 auth_scope；
- `DEFAULT_FLOW_SPEC` 由 `roles.FLOW_STEPS` 派生，编码现有 5 步（含 Step 2 三种角色调用与 Step 4 `execution` scope），`script`/`human_gate` 模板**预置但默认 disabled**，故默认行为逐字不变；
- 步骤名事实源从 `mission_flow.py` 收敛到 `flow_spec.STEP_NAMES`（本地别名保持既有 import 契约）；`run(..., spec=None)` 接受可选 spec，按 spec 校验 `step_no ∈ 1..5` 并**按 `auth_scope` 选择议事/执行授权**（原硬编码 `auth`/`exec_auth` 七处全部改为 `_auth_for(ref)`）；
- 新增 `tests/test_flow_spec.py` 3 例，锁默认 spec 的步骤名/角色 map 与原注册表逐字一致、三种 kind 齐备且默认关闭、依赖与 scope 校验生效。

**行为等价**：`test_mission_flow.py` 全部 30+ 断言（9 条审计行、artifact 形状、`[1,2,3,4,5]`、`run_ids`、续跑/退回/任务级重跑）与 `test_roles.py` prompt golden 全绿——本阶段**不改执行路径**，只把元数据与授权选择收敛到 spec。

**回归**：后端 **177 passed / 39 skipped**（+3）；前端 352 passed，lint 干净，build 成功。无新增表、未改 guard、append-only 保持。

**阶段 2 边界（阶段 1 时登记，已于同日完成，见下）**：把 `run()` 里 `if N in completed` 的 5 段执行体抽成按 `kind` 分派的 handler，使引擎真正「按 spec 调度」；把默认关闭的 `script`/`human_gate` 步骤接入执行。

### 第二梯队 #5 阶段 2：引擎按 spec 分派（2026-11-18，接续阶段 1）

> 触发：用户「继续」。以阶段 1 的 30+ golden 为安全网，把 5 段执行体抽成 handler，`run()` 改为按 spec 调度。

**改造**
- `mission_flow.py` 新增 `_StepCtx`（共享 state/runs/steps/completed）与 5 个模块级 handler：`_step_constraints` / `_step_deliberation` / `_step_plan` / `_step_dispatch` / `_step_acceptance_report`，逐字搬运原执行体（prompt、artifact、run_ids 顺序、审计 action 均不变）；`_record_step` 抽取审计写入；
- `run()` 主循环改为 `for step_no in flow_spec.step_nos(): await _AGENT_HANDLERS[step_no](ctx)`，验收段抽成 `_run_deterministic_checks(ctx)`（guard 从 `5 not in completed` 换成 `5 not in ctx.ran_steps`——两者等价，因 handler 仅在 `5 not in completed` 时置位）；
- 接入非 agent kind：`_KIND_HANDLERS` 分派 `script=acceptance_checks`（显式启用时替代默认机检，避免重复写审计）与 `human_gate=gate_open`（`gate_open==1` 抛错中止、不放行验收；否则写 `mission_flow_human_gate` 留痕）。`after_steps` 按 `step_no` 排序，保证关口(no=4)先于验收(no=5)；未显式启用 script 时机检默认总执行；
- `FlowSpec._validate` 增 `after_step ref` 唯一校验，防止重复写 checks/verdict。

**独立评审（1 P1 质疑 + 2 P2，已处置）**
- **P1（质疑已否证）**：评审称新增 `ctx.state["ans4"]` 改变 Step 5 prompt。真实 diff 显示原实现 Step 4 新跑分支 `ans4 = _dispatch_tasks` 的汇总文本（局部变量），resume 分支靠 `_restore_step_state`（`step_no==4` 返回 `ans4 = detail["execution_result"]`）。handler 拆分后局部变量无法跨函数，state 传递是维持等价所必需；若删除反而会让完整 run 的 Step 5 fallback 到原始报告。已加注释 + 确定性回归测试（`test_flow_step5_equivalence.py`，用唯一标记断言 Step 5 拿到汇总文本而非原始报告）锁口径。评审自述未跑 git diff、基于推测，故以真实代码为准。
- **P2-1**：同时启用 gate+验收时可能「failed 但已有 verdict」→ `after_steps` 按 no 排序，关口先执行。
- **P2-2**：after_step ref 重复会重复写审计 → spec validator 拒绝重复 ref。

**回归**：后端 **182 passed / 39 skipped**（阶段 2 新增 5 例：script 机检、gate 阻塞/放行、未知 ref 失败、Step5 等价性）；前端 352 passed；lint 干净，build 成功；`py_compile` 通过。无新增表、未改 guard、append-only 保持，`run()` 新增的 `spec` 为末尾 keyword-only 默认 `None`，3 个调用点全兼容。

**#5 状态：阶段 1 + 阶段 2 均完成，声明式 SOP（含 `agent`/`script`/`human_gate` 三种一期 kind）整体交付。第二梯队 #7/#6/#5 全部原子推进完毕。**

### #6 成本采集缺陷修复 · praison 流式导致 token 全 0（2026-11-18，用户实测反馈）

> 触发：用户截图反馈「验收 PASS，但交付记录 token 全是 `—`、成本未采集」；后台日志 `llm_call_done` 里 `token_usage` 三个值均为 0。

**根因（真实库源码 + 本机真调用双向实证）**：`agent/llm/service.py` 调 praison `get_response(return_token_usage=True)` 时未关流式。praison 默认 `stream=True`：
- 流式路径把 `final_response` 重构成只含 `choices[0].message` 的裸 dict，丢弃顶层 `usage`，且 `_final_llm_response` 未赋值 → `_extract_token_usage(None)` 返回全 0 `TokenUsage()`；
- `_completion_with_retry` 里 `if not completion_params.get("stream")` 才写 `last_token_metrics`，流式下该兜底也不写（Responses API 流式分支另有一处写，但本项目 `openai/glm-5.3` 走 chat completions 路径）。
- 本机同 prompt 对照实测：`stream=False` → 17/45/62；`stream=True` → 0/0/0。两个采集通道在流式下同时失效。

**修复**：`service.py` 的 `_praison` 调用显式加 `stream=False`（正文一致、无 Rich 双打印），并对「全 0 TokenUsage」加 `last_token_metrics` 兜底（注意全 0 字典是 truthy，须用 `any(normalized.values())` 判空；该字段实例级、并发可能覆盖，仅兜底非主路径）。

**验证**：修复后端到端真调用 `invoke_with_usage(LIVE)` 返回 `{prompt_tokens:17, completion_tokens:58, total_tokens:75}`（非零）；新增 1 例回归测试锁 `stream=False` 传参与全 0 兜底。全量后端 **183 passed / 39 skipped**、前端 352 passed。

**注意**：修复只对新发起的 run 生效；历史议题已写入的 `agent_run_*` 审计行 token 为 0，需重跑编排后交付记录才会显示真实用量。
