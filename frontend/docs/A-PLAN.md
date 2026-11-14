# A-PLAN.md · mission-control-web v1 工程迁移执行计划

| 字段 | 值 |
|---|---|
| 版本 / 状态 | **v1.1**（`review-A-PLAN-v1.0.md` 的 3 项 P1 已逐条闭环，复核索引见第 10.1 节）· PLAN 阶段启动条件已具备（三份基线 **v0.9**，2026-11-12 立项授权升版 + `review-v0.8.md`）；**第 9 节 v2 已于 2026-11-12 经立项授权批准、可排期；首批切片 B03+B05+B06+B07 进入排期；2026-11-13 21:31 Joe 拍板 B08/B09 + F01–F08 转入排期（B10–B13 / F09 仍为后续迭代草案，见文末同批拍板登记）**；9.5 十项已按 Joe 2026-11-11 17:39 决策全部按建议默认确认；9.3 已改为「models 同名 py + Alembic autogenerate，无手写建表 DDL」 |
| 上游输入 | `prd.md` v0.8 / `design.md` v0.8 / `arch.md` v0.8 / `review-v0.1.md` … `review-v0.8.md` / `../mission-control.html`（前端根 `frontend/`，976 行；三份基线的 `../../` 为旧工作区口径，本计划不混用，见第 1 节与第 10.1 节；三层根口径定义见 9.5 ⑤） |
| 判定依据 | 未关闭项清单以 `review-v0.8.md` 为准，不沿用 `review-v0.7.md` 结论；`review-A-PLAN-v1.0.md` 的 3 项 P1 已在 v1.1 逐条闭环（复核索引见第 10.1 节），**关闭状态仍以 Joe 人审判定，本文件不自证放行 CODE**；**第 9 节草案以 Joe 人审与后续独立评审报告判定，本节不自证关闭** |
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
- **结论归属**：v0.9 已于 2026-11-12 经独立评审（`review-v0.9.md`）**附条件通过**，可关闭；条件 1（修正 `signoff-b10-sideeffects-adr.md:48` 陈旧 note）已落实，条件 2（seed 重跑实证）为 Joe 原生终端建议项，非阻塞。三份基线头部「待 v0.9 独立评审」相应消解。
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

> 同样置于文末，不推高前部变更记录与第 9 / 10 节行号。仅登记修复与复验状态；**不自证放行 CODE 或交付验收**，关闭口径仍按第 4 节由 Joe 判定。证据详见 `frontend/docs/acceptance-v1-frontend.md` §8（复验结论登记在原报告文末，未新建对照稿）。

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
| ① | **保留 `fileURLToPath`，由你签字 + ADR 登记方案 ②** | 新增 `frontend/docs/signoff-check-tokens-path-adr.md`（背景、三选项、五条可执行结论、签字区）。`scripts/check-tokens.mjs` 零代码改动；三份基线正文零改动，执行口径以 ADR 为准；T16「路径写法逐字一致」按 ADR 判定为满足；待下次升版同步三处文字并修正 `design.md:438`→`439` 引用 |
| ② | **B08/B09 + F01–F08 转排期** | §0.3 非目标、§9.1.2 / §9.2 标题、§10.4 第 4 项已同步口径。B08（8 步推进 / 状态回写 / 服务端复刻 FR-13 拦截）、B09（事件、授权审计、可撤销）、F01–F08（HTTP adapter / dev proxy / 刷新重组 / Gate 2 审计 UI / 事件流真实写入 / 错误模型联动 / 契约测试）由草案转入排期 |
| ③ | **真机走查时点：已测通 demo** | 走查时点定为当前窗口，不再挂起；`acceptance-v1-frontend.md` §8.4 第 3 项已同步。**「demo 测通」不判 V4–V7/V9 通过**：六临界宽度 1081/1080/901/900/641/640、对比度 ≥4.5:1、Tab/Space/Enter/Escape 与 C05/C06 输入框焦点环例外、R1–R12、V9 恢复控件键盘可达与移动端不折叠、验收组 F 的**逐项判定结论仍待 Joe 给出** |

### 范围边界（不擅自扩大）

- **仍冻结**：B10（真实 Agent / LLM，最高风险，须单独 ADR + F04 可用性测试前置）、B13（合规运维）、F09（合规标注）；B11（契约测试 / schema 漂移，P0 已启动、`pytest-asyncio` 已装 1.5.0）、B12（前后端联调与代理，P2 已排期）已由 Joe 2026-11-14 排期转 active，不在冻结列；`review-v0.9.md` 第 4 项「首批切片未连带放行 B08+」为历史评审证据，保留原文不改写，本次放行来自 Joe 新指令。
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

### 放行前置（仍未闭环，总闸保持关闭）

1. **B10 单独 ADR + Joe 签字**：`signoff-b10-sideeffects-adr.md` 只签了「四类副作用的授权/审计/撤销框架作为 **v2 立项前置**」，不是 B10 落地 ADR。需另出落地 ADR，逐项写清本次代码的副作用边界、endpoint / 数据出域 / 超时重试登记、撤销路径、已知风险与验收判据，并留逐项签字位；由 Joe 人审，代码与本文均不自证放行。
2. **F04 授权 UI 专项可用性测试**（`review-v2-backend-v1.0.md` P1-2 / `signoff-b10-sideeffects-adr.md` §5）：须用真实用户验证「用户是否理解自己正在授权什么副作用」与「撤销后状态恢复」的可发现性；**不得由本会话代跑或编造用户结论**（9.4 / 产品研究边界）。
3. **live 真实链路原生终端验证**：内嵌 shell 单独 `import agent.llm.factory` 被 SIGTERM(137) 终止，rag 重依赖加载未端到端验证；`importlib.util.find_spec` 已核对全部衍生模块路径无误。
4. 三项闭环后，才由 Joe 明确指令打开 `AGENT_LIVE_ENABLED` 并在此登记。**代码落地 ≠ B10 解冻**，§0.3 / §9.2 排期表 / 本文件前部「B10 仍冻结」口径不变。

### 鉴权方案（`arch.md` ADR-012「未指定且不得推断」）推进口径

- **先消歧，不新增决策**：`arch.md:451` ③ 与本文 9.5 ③ 已把「会话级匿名标识 + 服务端签发，`actor_ref` 占位，不建 `users` / `auth_*` 表，产品化另开 ADR」登记为**已确认**；但 `signoff-b10-sideeffects-adr.md` §4 仍把 ③ 列为「待 Joe 拍板的子决策」。历史签字稿按项目惯例**保留原文不改写**，本登记以 `arch.md:451` / 9.5 ③ 为准，待 Joe 确认该消歧。
- **仍不得推断、须逐项拍板的子决策**：① B10 三个端点是否要求凭证（本地单机 / 反代暴露面）；② `actor_ref` 的签发方式、生命周期、是否随请求头传入；③ `approval_ref` 是否必须绑定 `gate_approval.id`（防自报伪造）；④ LLM API key 的轮换 / 密钥管理边界；⑤ F09 / B13 的个人信息保护法 / GDPR 告知与留存标注。
- **推进路径**：出一份鉴权决策简报（选项 / 影响 / 建议 / 签字位）→ Joe 逐项拍板 → 回写 `arch.md` ADR-012 边界与本文 9.5 ③ → 走独立评审（不由本会话自评）。**拍板前代码保持现状**：端点不鉴权、`actor_ref` 为调用方自报的匿名占位；此为已知风险，B10 落地 ADR 须把它列为放行判据，非可信网络部署前不得打开总闸。

