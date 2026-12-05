# A-PLAN.md · mission-web v1 工程迁移执行计划

| 字段 | 值 |
|---|---|
| 版本 / 状态 | **v1.1**（`review-A-PLAN-v1.0.md` 的 3 项 P1 已逐条闭环，复核索引见第 10.1 节）· PLAN 阶段启动条件已具备（三份基线 **v0.9**，2026-11-12 立项授权升版 + `review-v0.8.md`）；**第 9 节 v2 已于 2026-11-12 经立项授权批准、可排期；首批切片 B03+B05+B06+B07 进入排期；2026-11-13 21:31 Joe 拍板 B08/B09 + F01–F08 转入排期（B10–B13 / F09 仍为后续迭代草案，见文末同批拍板登记）**；9.5 十项已按 Joe 2026-11-11 17:39 决策全部按建议默认确认；9.3 已改为「models 同名 py + Alembic autogenerate，无手写建表 DDL」 |
| 上游输入 | `prd.md` v0.9 / `design.md` v0.9 / `arch.md` v2.0 / `review-v0.1.md` … `review-v0.9.md` / `../mission.html`（前端根 `frontend/`，976 行；三份基线的 `../../` 为旧工作区口径，本计划不混用，见第 1 节与第 10.1 节；三层根口径定义见 9.5 ⑤） |
| 判定依据 | 未关闭项清单以 `review-v0.9.md` 为准，不沿用 `review-v0.7.md` 结论；`review-A-PLAN-v1.0.md` 的 3 项 P1 已在 v1.1 逐条闭环（复核索引见第 10.1 节），**关闭状态仍以 Joe 人审判定，本文件不自证放行 CODE**；**第 9 节草案以 Joe 人审与后续独立评审报告判定，本节不自证关闭** |
| 复杂度档位 | **档 2 · 多文件模块化**（不升档） |
| Who builds | 前端 Subagent，**单 Agent**，CODE 阶段一次只投喂一条原子任务 + 相关约束片段 |
| Who decides | Joe（人审、调优、兜底、四条退出条件判定） |
| 签字状态 | 2026-11-11 三项流程签字已逐项完成，见第 0.2 节 |
| 关闭口径 | 本文件是步骤四产物，不自证关闭；CODE 阶段验收以 `arch.md` 第 12 节与本文件第 4 节 DoD 判定 |

---

## 0. 边界与签字记录

### 0.1 范围决策的双层口径（必须写死）

`prd.md:53` / `arch.md` 第 1.4 节的决策表措辞是「**v1** 是否…」。Joe 的逐项签字结果为「D1 是 / D2 是 / D3 否 / D4 是」，经路径拍板**转 v2 生效**，因此登记为两层，不得混读：

| 范围 | D1 只读模板接口 | D2 本地持久化 | D3 多议题归档 | D4 真实 Agent 后端 |
|---|---|---|---|---|
| **v1（本计划，v0.7 基线不动）** | 否 | 否 | 否 | 否 |
| **v2（已批准，立项时生效）** | 是 | 是 | 否 | 是 |

> 实现者以 **v1 行**为唯一执行依据。若 CODE 阶段出现「D1=是」与「v1 不引入 axios」并存的输入，判为事实源冲突，停下来找 Joe，不得自行择一。v2 四项的落地约束见第 6 节，**不属于本计划的原子任务**。

### 0.2 三项流程签字（逐项，未合并）

| 签字项 | 结论 | 依据 |
|---|---|---|
| D1–D4 四项逐项决策 | 已签，按第 0.1 节双层口径登记 | `prd.md:53`、`arch.md` 第 1.4 节 |
| 试点期三角色代签 | **确认 Joe 代签** PM / 设计 / 架构（权责代行，非取消签核）；产品化立项或出现第二个复用需求时补三角色独立签核 | `prd.md:335`、`arch.md` v1 提交前自查段已归档（v2.0 无对应条款） |
| 规范 5.2 增量价值豁免与四条退出条件 | **确认豁免并接受四条退出条件**；本单为工程迁移试点，不回答增量价值问题，不得成为后续需求的默认范式 | `prd.md:331-337` |

**四条退出条件（任一命中即终止本路线并转增量价值立项）**：① CODE 阶段「新增阶段」演练改动处数 `C` 未低于原型对照值 `C₀`；② 14 步自动链 / 拒绝路径 / 授权拦截的 Vitest 断言在 100% 分支覆盖下无法稳定通过；③ 出现第二个需复用三份母版的需求；④ 产品化立项（真实用户或线上流量）时未补用户研究与指标体系。

### 0.3 非目标（Non-goals）

- 不改 `prd.md` / `design.md` / `arch.md` 的任何契约、事实基线、红线与附录表格；`review-v0.7.md` 的 4 项 P2 一律在**本计划或工程配置**中闭环。**v0.8 升版（Joe 2026-11-11 决策）只改三份文档的头部版本字段、评审依据、变更记录与新增的 v2 后端架构登记段，属独立的决策登记，不触碰上述冻结内容、也不是为 4 项 P2 升版**；本条的「不改」指后者，CODE 阶段不得以 v0.8 升版为由引入后端、路由或持久化。
- 不引入 `axios` / `vue-router` / 持久化 / 真实 Agent 后端 / LLM 服务 / 图表库 / 图标包；不产生真实外部副作用。
- 不装依赖、不启动 dev server 或任何常驻进程、不做真机渲染；命令由 Joe 在原生终端执行。
- 不生成前后对照稿、截图对、评审用 mockup 或过程记录文档。
- 不实现第 6 节 v2 需求池与第 9 节 v2 拆解草案的**未排期**条目（第 9 节 v2 已于 2026-11-12 立项授权批准；首批切片 B03+B05+B06+B07 进入排期；**2026-11-13 21:31 Joe 拍板：B08/B09 + F01–F08 转入排期**，B10–B13 / F09 仍为后续迭代草案，详见文末同批拍板登记）。

---

## 1. 输入约束（按 `arch.md` 第 3.1 / 12 节内联摘录）

| 来源 | 摘录范围 | 用途 |
|---|---|---|
| `prd.md` | 第 4 节 **FR-01..FR-13**（P0×10 / P1×3）、第 5 节 **BR-01..BR-13**、第 8 节验收组 **A–G**、第 9 节豁免/代签/退出条件、第 10 节字段索引、第 2 节事实基线 | 功能点、GWT、业务规则、DoD、真实数据 |
| `design.md` | 第 3.0 / **3.0.1** / 3.1 / 4 / 9 / 10 节（C01–C15 五态、L01–L10 容器映射）、V1–V9、**附录 A 26 条 / 附录 A.1 11 条 / 附录 B 18 项**（含 `BROW` / `EXPECT`、`sectionB` 界定） | Token、字阶、组件契约、机检期望值 |
| `arch.md` | **第 2 节技术栈（含精确版本）**、第 3 / 4 / 5 / 7 / 8 / 9 节（目录树、分层、前端状态机、服务与数据访问、数据模型、Agent 运行时）、第 12 节测试与验证、第 13 节 ADR 索引 | 目录结构、依赖、执行者、判据、**T01 取版的唯一事实源** |
| 两份约束基线 | `design.md` / `arch.md` 中所有标注 `【基线】` 的条款集合，按条款 ID 内联摘录；**暂不拆独立母版文件**（试点期豁免，`design.md` 9.1） | A 层签核输入 |
| `design-A.html` | 由 **`../mission.html`** 承担（相对 `docs/` 上溯一级到前端根 `frontend/`），976 行、功能完整；本轮不复制。**三份基线的 `../../` 为旧工作区 `/Users/joe/Documents/workbuddy/2026-09-07-18-23-56/` 口径，本计划以当前工作区实际路径为准，两套基准不混用**；不得误用同目录 `mission.pre-auto.html`（823 行、功能不全） | 可点击原型与事实源 |
| 评审报告链 | `review-v0.1.md` … `review-v0.8.md`，**以 `review-v0.8.md` 的未关闭项清单为准** | 签字判定与 4 项 P2（源自 `review-v0.7.md`，经 v0.8 复核仍成立） |

---

## 2. 原子任务拆解

执行方式：**档 2 单 Agent，一次只投喂一条原子任务 + 该任务相关约束片段**，不整包投喂。编号 `T01`–`T16` 即依赖顺序；标注「可并行」的任务仍按编号串行交付，只是彼此无文件级冲突。

| ID | 原子任务 | 交付文件 | 依赖 | DoD 要点 |
|---|---|---|---|---|
| T01 | 工程骨架与构建配置 | `package.json` / `vite.config.js` / `vitest.config.js` / `.eslintrc.cjs` / `.env` / `.gitignore` / `index.html` / `src/main.js` | — | Vite5 + Vue3.4 + Pinia2 + Element Plus2.7 按需注册单一路径；**精确版本与 devDeps 以 `arch.md` 第 2 节为准，不自行选版**（P1-2 闭环）；`coverage.provider='v8'`、`include=['src/domain/**']`、四项阈值 100%；**P2 #3 落地**：默认方案 ① `engines.node >= 20.11`，本机与 CI 均以此为前提；方案 ② `fileURLToPath` 兼容 Node 18 **仅在 Joe 明确签字 + 另记 ADR 并同步登记 `design.md:438` / `arch.md` 第 5.4 / 12.3 节条款例外后才启用**（P1-3 闭环）；不引入 vue-router / axios / ECharts |
| T02 | 四份样式文件 | `src/styles/tokens.scss` / `tokens-vars.scss` / `global.scss` / `element-overrides.scss` | T01 | 四份职责严格分离：`:root{--*}` 只在 `tokens.scss`；`$*` 只在 `tokens-vars.scss` 且不输出；`global.scss` 只 `@use './tokens.scss'` 一次；`element-overrides.scss` 只做 `--el-* → 自有 token` 映射；`main.js` 只 import `global.scss` + `element-overrides.scss` |
| T03 | 领域常量与真实数据 | `src/domain/registry.js` / `fixtures.js` | T01（可并行 T02） | `ROLES / AGENTS / TYPES / LEVELS / STAGES / STANCE` 与 `prd.md` 第 2 节事实基线逐字一致：议题原文、`¥20,000`、`不做爬虫比价`、DISCUSSION 4 条、P1–P5 契约、EXEC_STEPS 8 条日志；禁止「一个典型议题」式改写 |
| T04 | 状态机与纯函数引擎 | `src/domain/state.js` / `engine.js` / `format.js` | T03 | `nextAction` 正确 **14 步时序**；effects 返回契约 `{state, logs:[{kind,tx}], effects:{toast,focus,modal,runner}}`；`gateDone=false` **仅跳过该任务 `upd` 项**、`execStep++` 不阻断；拒绝 / Escape 路径日志不含「发布完成」；`reopen-gate → approve` 不自动续跑；`reset()` 保留 `auto` 与 `gateManual`；自动开 = 01→05 全自动、自动关 = 每环节人工触发 |
| T05 | 唯一响应式容器 | `src/stores/mission.js` | T04 | state + getters + `dispatch(action,payload)`；**禁止 token / 状态双写**；无持久化 |
| T06 | 调度与仓储 | `src/services/runner.js` / `repository.js` / `src/composables/useAutoRunner.js` | T05 | `runner` 只管 `setTimeout / clearTimeout / autoDelay`；Repository 契约 + `LocalFixtureAdapter`（v1 唯一实现）；`onUnmounted` 清理；不建 HTTP adapter |
| T07 | 通用组件 | `C01 AppButton` / `C10 Tag` / `C11 StatusBadge` / `C12 ProgressBar` / `C13 GateModal` / `C14 ToastHost` / `L04 SvgSymbols` | T02、T05 | C01–C15 五态渲染含显式 `N/A + 原因`；键盘 Space/Enter/Escape；审批取消后恢复控件可达 |
| T08 | 布局组件 | `L02 TopBar` / `C07 StageRail` / `C02 ModeBar` / `L03 FleetPanel` / `C15 EventStream` | T02、T05（可并行 T07） | 五阶段 `done/active/locked` 按 `maxStage` 判定；事件流日志按路径条件化（STEP 7 白名单例外仅在 `gateDone=false` 或 `escalated` 分支生效） |
| T09 | 计划与执行组件 | `C08 PlanRow`（内含 C04）/ `C09 TaskRow` / `L05 OrchestratorHeader` | T02、T05（可并行 T07） | 5 项计划契约字段完整；依赖 / DoD / 权限级别 / 失败三级处置可见；「5 项任务、3 项并行」原文保留 |
| T10 | 五阶段视图与应用根 | `L06 Stage01Intake`（内含 C03/C05/C06）/ `L07` / `L08` / `L09` / `L10` / `src/App.vue`（L01） | T06–T09 | 21 个 `.vue` 与 `design.md` 3.0.1 映射表相等（v1 基线；`arch.md` v2.0 第 3 节已扩至 30 个，不再作为当前门禁）；L01–L10 齐全、C01–C15 各有唯一宿主 |
| T11 | 领域层单元测试 | `tests/engine.spec.js` | T04 | 14 步时序、P1–P5 状态回写、闸门授权/拒绝/Escape、日志层专项（`kind==='warn'` 且含「未获授权，跳过发布」）、`reopen-gate`、reset、依赖与 `escalated` 跳过、`autoTotal=14`；**分支覆盖 100%**，不依赖真实定时器 |
| T12 | 组件冒烟 | `tests/components.spec.js` | T07–T10 | C01–C15 五态（含显式 N/A）+ L01–L10 容器 N/A 与文件↔实体映射、props/emits、键盘全链路、审批取消恢复 |
| T13 | **V8 事实快照比对（独立原子任务）** | `tests/fixtures.spec.js` | T03 | 从 `prd.md` 第 2 节 Markdown 表格提取字段，与 `fixtures.js` 四类常量逐字断言；STEP 7 白名单例外做分支断言（授权通过路径保留原文）；**未列入本 DoD 或执行未全绿，V8 判「未验证」，不得进入交付验收**（`arch.md` 第 12 节） |
| T14 | Token 机检脚本 | `scripts/check-tokens.mjs` | T02、T03 | **P2 #1 落地**：V2 求交范围 = 附录 A 26 条 + 附录 A.1 11 条 + 附录 B **第 1–4、8–18 行（共 15 行）**；第 5–7 行**不作期望值求交**（改列 V4 人工走查）。三组正则文档自检 26/11/18 编号连续、第 5–7 行 span 数与拆分项数 2/2/1 回归；`BROW` 必须扫 `sectionB` **且**必须用收紧后的 `[ \t]*` 正则，两道防线均为强制；`⊆` 越界断言、四份 SCSS 职责断言；按 `path.resolve(import.meta.dirname, '../docs/design.md')` 读取、不依赖 cwd（**T01 默认方案 ①，本脚本固定用 `import.meta.dirname`，与 `design.md:438` / `arch.md` 第 5.4 / 12.3 节逐字一致；仅在 Joe 明确签字 + 另记 ADR 启用方案 ② 时才同步改用 `fileURLToPath`，两种写法择一、不得混用**）；工程根一次性执行，非常驻进程 |
| T15 | V4 / V6 / V9 人工走查 | 走查记录（不生成对照稿、不截图留档） | T10、T14 | **P2 #2 落地**：补「三处取值来源清单」（全局正文 `14px / 1.6` ／ 阶段标题 `25px`、≤640 时 `21px` ／ Stage 05 达成度数字 `44px`）+ **顺序核对记录**（第 6 行 `25px` 与 `21px` 不可对调；此项是 V4 人检判据，`check-tokens.mjs` 不抓）。另含六个临界宽度 1081/1080/901/900/641/640、对比度、键盘全链路、V9 授权拦截与恢复、V6 输入框焦点环例外 |
| T16 | 构建验证与提交前自查 | `npm install` → `npm run test` → `npm run build`（Joe 原生终端执行） | T11–T15 | 全绿；产物扫描零 CDN 引用、无 `v-html`、无集合外 hex；**P2 #4 落地**：升版时全文扫 `v0\.N`，头部跨文档引用同步改为与本文「版本 / 状态」字段同版；**按关键词全文回扫，不按评审报告点名的行号逐条改**；目录树 21 文件 ↔ 3.0.1 映射集合相等；**路径写法 ↔ `design.md:438` / `arch.md` 第 5.4 / 12.3 节逐字一致**（P1-3 闭环自查，见第 10.1 节） |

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
| V2 Token 机检 | `scripts/check-tokens.mjs` | T14 | `arch.md` 第 5.4 / 12.3 节四条断言 + 三组正则文档自检全绿 |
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
| 100% 分支覆盖无法达成 | `npm run test` 阈值失败 | 由 Joe 签字降级阈值并在 ADR 记录，**不得默认忽略失败**（`arch.md` 第 12.4 节） |
| Gate 2 合规红线被绕过 | FR-13 / BR-13 / 验收组 G 断言失败，或日志出现「发布完成」 | 回退到「仅分步确认」，修复后重跑（`arch.md` 第 10.3 / 12.4 节） |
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
| P1 | **D1 只读议题模板接口** | 由上述 FastAPI 服务承载，仍由 D4 的单一 HTTP adapter 吸收，不另建 axios 层（`arch.md` 第 5.1 节已预留） |
| P2 | **D2 本地持久化** | 依赖 D4 的「服务端为事实源 + 刷新对账」语义；补 BR + 验收组 + 用例，处理异步长任务与浏览器状态机的一致性 |
| — | **D3 多议题归档页** | **否决**，v2 亦不做；引入 vue-router 会改变 URL / 刷新语义，与迁移目标无关 |

**后端服务架构登记（Joe 2026-11-11 决策，v0.8 已同步三份基线）**：v2 后端服务技术架构锁定为 `FastAPI` + `SQLite` + `SQLAlchemy`（async / `AsyncSession`） + `aiosqlite` + `Alembic`，详见 `arch.md` 第 13 节（ADR 索引）· **ADR-012**（`prd.md` Out of Scope 1 / `design.md` 第 12 节同步登记）。**接口契约、数据表结构、部署形态、真实副作用清单、鉴权与审计日志方案当时未指定，v2 立项时另定**（v0.9 已改写：数据表结构已在第 9.3 节指定并随三份基线升 v0.9 落地；其余项由 B10 ADR 签字框架覆盖、待 B08–B13 评审）；ORM / 异步驱动 / 迁移三项已随本次决策锁定，不再列为未指定项。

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
| 签字与双层口径 | 第 0.1 / 0.2 节；依据 `prd.md:53`、`arch.md` 第 1.4 节（D1–D4）、第 1 节（档位与边界）、头部版本说明、第 12 节（测试与验证） |
| PLAN 输入清单 | `arch.md` 第 3.1 / 12 节 |
| 4 项 P2 | `review-v0.7.md:45-54` |
| 验证矩阵与执行者 | `arch.md` 第 12 节 |
| 试点期豁免与退出条件 | `prd.md:331-337`；`design.md` 9.1 |
| 放行结论 | `review-v0.7.md:70-80`（历史）；**v0.8 以 `review-v0.8.md` 第五节为准** |
| 目录树（含本文件位置） | `arch.md` 第 3 节（`docs/A-PLAN.md` 见目录树 `docs/` 项） |
| v2 后端服务技术架构 | `arch.md` 第 13 节（ADR 索引）· ADR-012；`prd.md` Out of Scope 1；`design.md` 第 12 节；本文第 6 节；**任务与 DDL 草案见本文第 9 节**；**9.5 决策落地与 3 项 P1 复核索引见本文第 10 节** |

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
> **与 ADR-012 的边界（v0.9 已改写）**：`arch.md` 第 13 节（ADR 索引）· ADR-012 原写「接口契约、数据表结构、部署形态、真实副作用清单、鉴权与审计日志方案均未指定，v2 立项时另定」。**v0.9（2026-11-12）已改写该边界**——数据表结构已在本文第 9.3 节指定（11 张表 + 字段 + 索引约定 `ix`）并随三份基线升 v0.9 落地；其余接口契约细节 / 部署形态 / 真实副作用清单 / 鉴权审计方案由 B10 ADR（`signoff-b10-sideeffects-adr.md`）签字框架覆盖、具体落地待 B08–B13 评审推进。本节草案已转为已批准基线，事实源冲突风险已消解。
>
> **位置说明**：本节置于文末，是为不把插入内容推高第 1–8 节与变更记录第 208–210 行的行号；`review-v0.8.md` 与 `review-A-PLAN-v1.0.md` 引用的既有行号因此全部继续命中。
>
> **事实源**：业务字段取自 `prd.md` 第 2 节事实基线、`arch.md` 第 5 节（状态模型与前端数据边界）；不新增业务能力、不改写任何逐字原文。关闭状态以 Joe 人审及后续独立评审报告判定，本节不自证。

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
| F01 | Repository 第二实现：HTTP adapter | `src/services/repository.js`（扩展，不新建第二套数据层） | B04、B06 | 沿用 `{ code, data, message }` 归一化与 `{ code, message, retryable }` 错误模型（`arch.md` 第 6.2 节）；`baseURL = import.meta.env.VITE_API_BASE`；拦截器只在这一层；**采用原生 `fetch`，不引入 axios、不另建 axios 层**（9.5 ① 已拍板；`arch.md` 第 5.1 节的 v2 豁免登记随 ⑥ 的 v0.9 一并落地，v1 条款不改） | B06 |
| F02 | 开发环境代理与生产反代 | `vite.config.js` / 部署配置 | B12 | `/api` proxy + 生产 Nginx 反代与 history fallback（`arch.md` 第 11.2 节已预留）；`base:'/'` 不变、禁止硬跳路径 | B12 |
| F03 | D2 刷新对账与状态重组 | `src/stores/mission.js` / `useAutoRunner.js` | B07 | 刷新后从服务端重组状态，不落 `localStorage` 快照；处理异步长任务与浏览器状态机一致性；`reset()` 仍保留 `auto` / `gateManual`；**禁止 token / 状态双写** | B07 |
| F04 | Gate 2 真实副作用授权 UI 升级 | `C13 GateModal.vue` / `L09` | B09 | 授权前展示 5 行影响信息不变；新增审计编号回显、撤销入口与撤销后状态恢复；`gateDone=false` 仍不得把 `external` 任务标 `done` | B09 |
| F05 | 事件流接服务端写入 | `src/services/repository.js` / `C15 EventStream.vue` / `src/stores/mission.js` | B07（B09 审计为独立范围，见 :799） | `recordEvent` 由 v1 no-op 改为真实写入（`arch.md` 第 5.1 节）；时钟 `09:02` 起每条 +1 分钟的展示口径不变；写失败按 `retryable` 走失败策略· **已落地（2026-11-14）**：`store.pushLogPersist`/`flushLogs` 经 `MissionRepository.appendEvent` 写 B07 端点；createMission 时先把本地草稿事件按序补录后端使 seq 锁步对齐，刷新对账不丢事件 | B07 |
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
| B04 | 基建 | 11 个同名 ORM model、Pydantic schema 与统一响应 | `models/<表名>.py`（11 个）/ `models/__init__.py` / `schemas/*` | B02 | **每张表一个同名 `.py`**，`__tablename__` 与表名一致（9.3.1）；`__init__.py` 末尾**显式 import 全部 11 个 model**，否则 `Base.metadata` 收不到表；所有 `CheckConstraint` 显式命名（配合 naming_convention）；枚举 / CHECK 在 schema 层复验；统一 `{ code, data, message }` / `{ code, message, retryable }`（`arch.md` 第 6.2 节）；`gateDone` 校验不得只放前端 |
| B05 | 基建 | 独立幂等 seed 脚本与逐字校验 | `db/seed.py`（在 `alembic upgrade head` 之后执行） | B03 | `¥20,000` / `14 天` / `不做爬虫比价` / roles 4 位 / 4 条发言 / 共识 / P1–P5 / 8 条 EXEC_STEPS / 9 类枚举，**与 `prd.md` 第 2 节逐字一致**；STEP 7 白名单例外两条日志都入库；**seed 不写进 migration、不含任何建表语句**，按主键 upsert 幂等可重跑（9.5 ⑩ 已确认） |
| B06 | API | D1 只读议题模板接口 | `app/api/v1/templates.py` | B04、B05 | 仅 `GET /api/v1/templates` 与 `GET /api/v1/templates/{code}`；**不提供任何写入端点**；只读、无副作用；返回统一包裹 · **已落地（2026-11-12）**；`topic_template` 种子已补（2026-11-13，B05 `seed.py` 增 1 条 `default`，四字段逐字取 prd 2.1），接口返回非空，前端模板下拉可用 |
| B07 | API | 议题状态读写与会话重组 | `app/api/v1/mission.py` | B04、B05 | 单议题读写 + 一次拉齐 `mission / plan_item / task_runtime / event_log` 的重组端点；**不建状态快照表**（见 9.4）；`exec_step` 与 `gate_*` 字段语义对齐 `arch.md` 第 5.1 / 8.1 节 · **已落地（2026-11-12）** |
| B08 | API | 执行推进、状态回写与失败处置 | `app/api/v1/execution.py` + `app/services/execution_service.py` + `app/repositories/execution_repo.py` + `app/schemas/execution.py` | B07 | 8 步推进与三级失败处置；**服务端复刻 FR-13 / BR-13 授权拦截**：`level='external'` 且 `gate_done=0` 时只跳过该任务 `upd` 项、`exec_step++` 不阻断，并写 warn 日志；STEP 7 按 9.3.4 的 `exec_step.alt_log_text` 条件化（9.3.5 应用层规则）· **已落地（2026-11-14）**：advance 端点 + 服务 + 仓库 + schema 四件套齐备，临时 SQLite 真实验证三级失败/FR-13 拦截/STEP7 条件化/FR-06 no-op/audit 镜像全过；行为测试固化 `backend/tests/test_b08_b09_behavior.py`（4/4） |
| B09 | API | 事件、授权审计与可撤销 | `app/api/v1/events.py` / `app/services/audit_service.py` / `app/repositories/audit_repo.py` / `app/schemas/gate.py` | B08 | `event_log` 追加、`gate_approval` 记录 approve / reject / cancel / reopen / revoke、`audit_log` **only-append 由应用层保证**（9.3.5：只暴露 INSERT、不暴露 UPDATE/DELETE、B11 断言；**不写数据库触发器**，因 autogenerate 不覆盖）；撤销后回写任务状态与日志，保证可追溯· **已落地（2026-11-14）**：五态决策全实现，revoke 为新增决策行（可追溯）、撤销后 `gate_done=0/gate_open=1`；`GET /missions/{id}/gates` 供 F04 前端 gateAudit 读取；audit_log 只 INSERT 验证通过 |
| B10 | API | D4 真实 Agent 执行 / LLM 服务 | **`backend/agent/` 下细分（Joe 2026-11-14 指定）**：`agent/llm/{__init__,service}.py`（由同目录 `agent/llm/factory.py` 衍生）、`agent/runtime/{__init__,contracts,guard,runner}.py`（由 `agent/agent_factory.py` 衍生）、`agent/__init__.py`（sys.path 引导）；HTTP 薄层 `app/api/v1/agent_runs.py` + `app/schemas/agent_run.py` + `app/main.py`；配置 `settings/__init__.py`；行为测试 `tests/test_b10_agent_runner.py` | B09 | **最高风险项**：任何真实副作用执行前必须校验授权记录 + 写审计 + 提供可撤销路径；**代码骨架已落地（2026-11-14）**：默认 `dry_run`、`AGENT_LIVE_ENABLED` 总闸默认关、live 需逐项 `scope=llm` 显式授权 + Gate 2 基线（授权不连带）、只读 `tools=[]` 不挂联网/发布工具、审计只 INSERT 且不记 prompt 全文与密钥、作废 = 新增 `agent_run_invalidated` 行 + 新 `run_id` 重跑；不新增表（11 张固定）、不改 B08 的 8 步推进与 FR-13；`python -m pytest -q` → 28 passed / 36 skipped（skip 为原有参数化用例），B10 新增 9 例全过。**放行仍冻结**：B10 单独 ADR + 签字、F04 授权 UI 专项可用性测试、ADR-012 鉴权方案逐项拍板三项未闭环，总闸不得打开（详见文末同批拍板登记） |
| B11 | 验证 | 契约测试、schema 漂移检测与事实比对 | `backend/tests/*` | B03、B05、B08、B09 | pytest + httpx AsyncClient；**`alembic check` 零漂移**（model ↔ DB 一致）+ 改一个字段重跑 `--autogenerate` 只产生预期 diff；upgrade/downgrade 往返、外键 / CHECK / 唯一约束断言；`audit_log` 禁改禁删断言；seed ↔ `prd.md` 第 2 节逐字比对；拒绝 / Escape 路径事件流全文断言无「发布完成」 |
| B12 | 集成 | 前后端联调与代理 | `vite.config.js` / 部署配置 / `backend/scripts/smoke_b12.py` | B06–B09、F01–F08 | `/api` proxy、CORS、history fallback；14 步自动链在真实后端下可重放且时序与 v1 一致；错误模型与失败策略联动· **联调契约已验证（2026-11-14）**：前端实际调用的 4 端点（createMission / appendEvent / getMission / GET /gates）经进程内 TestClient 全链路跑通，信封 {code,data,message} 与字段结构（reconcile 用 `data.mission` + `data.event_logs`）对齐；并修复 `resumeMission` 误用复合对象致 `missionId` 丢失的 bug；`smoke_b12.py` 供 Joe 本机一键验；**仅剩本机起 uvicorn+vite+浏览器跑 UI 重放待 Joe 验收**（沙箱起不了后端进程） |
| B13 | 合规运维 | 合规标注、备份与部署形态 | 部署与运维说明（不新增过程文档） | B10、B12 | 个人信息保护法 / GDPR 标注；审计日志留存与 SQLite 单文件备份边界；**部署形态 ⑤ 已落地（`backend/` 单进程 + WAL，见 9.5 ⑤）** |

> 后端不做 `vue-router` 相关路由、不产出任何前端页面；不新增 `backend/` 之外的目录。v1 目录树（v1 阶段不建 `backend/`；`arch.md` v2.0 第 3 节已包含 `backend/`）在 v1 阶段仍不变。

---

### 9.3 表清单与 `models` 映射（建表完全由 Alembic autogenerate）

> **Joe 2026-11-11 决策（覆盖上一版 9.3）**：① 9.3 每张表在 `models/` 下必须有**同名 `.py` 文件**；② SQLite 建表**完全由 `alembic revision --autogenerate` 从 ORM metadata 生成**，不写任何额外 DDL、不手写 `op.create_table`、不调 `Base.metadata.create_all()`；③ Alembic 配置参考 `/Users/joe/Documents/pythonProject/uniStockend/alembic`（**只读参考，不复制文件、不改参考项目**）。
>
> 因此本节**不再提供 `CREATE TABLE` 语句**；9.3.4 的字段契约是 ORM model 的设计输入，实际建表语句由 Alembic 生成并落在 `alembic/versions/`。`alembic_version` 是框架托管表，不需要 model 文件，也不写 DDL。

#### 9.3.1 表 ↔ `models` 同名 py 文件清单（11 张业务表 + 1 张框架托管表）

| # | 表名 | `models/<同名>.py` | ORM 类 | 用途 | 事实源 | 追加-only |
|---|---|---|---|---|---|---|
| 1 | `mission` | `models/mission.py` | `Mission` | 单议题主表：字段、阶段、闸门、运行模式 | `prd.md` 2.1 / `arch.md` 第 5.1 / 8.1 节 | 否 |
| 2 | `registry_item` | `models/registry_item.py` | `RegistryItem` | 9 类枚举字典（角色 / 子 Agent / 类型 / 权限 / 状态 / 立场 / 事件级别 / 阶段 / 闸门） | `prd.md` 2.2 | 否（字典，v2 只读） |
| 3 | `discussion_item` | `models/discussion_item.py` | `DiscussionItem` | 圆桌议事 4 条真实发言 | `prd.md` 2.3 | 否 |
| 4 | `mission_consensus` | `models/mission_consensus.py` | `MissionConsensus` | 共识原文与元数据（1:1 挂 `mission_id`） | `prd.md` 2.3 | 否 |
| 5 | `plan_item` | `models/plan_item.py` | `PlanItem` | P1–P5 契约种子与用户新增项 | `prd.md` 2.4 / FR-04 | 否 |
| 6 | `task_runtime` | `models/task_runtime.py` | `TaskRuntime` | 任务运行时状态、进度、备注、产出物数 | `arch.md` 第 5.1 / 8.1 节 / FR-05 | 否 |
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
3. `alembic revision --autogenerate -m "init mission schema"` → 生成 `alembic/versions/<rev>_init_*.py`。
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
- 不建前端状态快照表：刷新对账由 B07 重组实现，避免 `arch.md` 第 10.3 节「token / 状态双写」教训。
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
| ① | HTTP adapter 用原生 `fetch` 还是 `axios` | v1 非目标明令「不引入 axios」，而 `arch.md` 第 5.1 节只说 D1 通过后新增 HTTP adapter，未指定选型；v2 若不显式豁免会构成事实源冲突 | **原生 `fetch`**，在 `arch.md` 第 5.1 节 登记 v2 豁免，不改 v1 条款 | **已落地**：9.1 F01 行改为原生 `fetch`；`arch.md` 第 5.1 节的 v2 豁免登记随 ⑥ 的 v0.9 一并落地，v1「不引入 axios」条款不改 |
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
| 状态模型与三台状态机 | `arch.md` 第 5.1 / 5.2 节 |
| Repository 契约、响应归一化、错误模型、HTTP adapter 预留 | `arch.md` 第 5.1 / 6.2 节 |
| dev proxy 与 `.env` 预留 | `arch.md` 第 11.2 / 11.3 节 |
| 后端技术架构与「未指定项不得推断」边界 | `arch.md` 第 13 节（ADR 索引）· ADR-012 |
| **Alembic 参考配置（只读参考，不复制）** | `/Users/joe/Documents/pythonProject/uniStockend/alembic/env.py`、`alembic/script.py.mako`；同项目 `alembic.ini` / `models/__init__.py` / `settings/__init__.py` / `requirements.txt` / `alembic/versions/6990f368caf3_init.py` |
| v2 四项决策与 D3 否决 | 本文第 0.1 节 / 第 6 节 |
| Gate 2 合规红线 | `prd.md` FR-13 / BR-13 / 验收组 G；`arch.md` 第 10.3 / 12.4 节 |
| 关闭口径 | 本节不自证；以 Joe 人审与后续独立评审报告判定 |

---

## 10. 9.5 默认建议落地记录（Joe 2026-11-11 17:39 拍板）

> **状态**：本节是**决策落地与复核索引，不是新的评审结论**。9.5 十项由 Joe 一次性按「建议默认」全部确认；第 9 节 v2 已于 2026-11-12 经立项授权批准（首批切片 B03+B05+B06+B07 排期），**本节不自证关闭**，关闭状态以 Joe 人审与 v0.9 独立评审报告判定。三份基线已升 v0.9（2026-11-12 立项授权）。

### 10.1 ⑧ 第一步：3 项 P1 闭环 → v1.1（逐条可复核）

| P1 | `review-A-PLAN-v1.0.md` 指认 | v1.1 落点 | 复核判据 |
|---|---|---|---|
| P1-1 原型路径基准 | `../../mission.html`（相对 `docs/`）解析到 `mission/mission.html`，**不存在**；可用的是 `../mission.html`（frontend 根，976 行）。三份基线的 `../../` 是旧工作区口径 | 头部「上游输入」与第 1 节 `design-A.html` 行同改 `../mission.html`；登记「旧工作区口径不混用」+「不得误用 `mission.pre-auto.html`（823 行）」 | `docs/../mission.html` 存在且 976 行；三份基线 `../../` 逐字未改（0.3 非目标） |
| P1-2 T01 版本事实源 | 第 1 节 `arch.md` 摘录漏**第 2 节技术栈锁定**，T01 拿不到精确版本与 `@vitest/coverage-v8` 等 devDeps，而 DoD 要求 v8 + 100% 阈值 | 第 1 节 `arch.md` 行补「第 2 节技术栈锁定（含精确版本与 devDeps 版本系）」并标为 **T01 取版的唯一事实源**；T01 DoD 补「精确版本与 devDeps 以 `arch.md` 第 2 节为准，不自行选版」 | 输入清单 ↔ T01 DoD 双向可指认；不再出现「只按目录树取约束」的取材口径 |
| P1-3 P2 #3 方案 ② | 方案 ② `fileURLToPath` 与 `design.md:438` / `arch.md` 第 5.4 / 12.3 节/ T14 DoD 写死的 `import.meta.dirname` 冲突；0.3 禁改基线、0.1 要求停下来找 Joe | T01 定 **① `engines.node >= 20.11` 为默认**并写「本机与 CI 均以此为前提」；② 降级为「Joe 明确签字 + 另记 ADR + 同步登记两条基线条款例外」；T14 固定 `import.meta.dirname`；T16 补「路径写法逐字一致」自查 | `design.md:438` / `arch.md` 第 5.4 / 12.3 节/ T14 / T16 四处写法一致；T01 不再有「二选一必做其一」的开放表述 |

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

> **诚实性边界**：本表 23 行与唯一事实源 `backend/pyproject.toml`（按 `v2` / `rag` 两组拆分）**全部取自 conda `agentenv` 实测**，PyPI 查询值与 `uniStockend` 参考值已弃用；已用 `tomllib` + `importlib.metadata` 逐项静态核对，0 项不一致。② 的遗留项 `pytest==9.2.0` / `httpx==0.28.1` / `pytest-asyncio==1.5.0` 已锁定（`pytest-asyncio` 由 Joe 2026-11-14 拍板安装，agentenv 实测 1.5.0，B11/B08/B09 异步用例可执行）。2026-11-12 已按 v2 立项总授权 2.2 执行：`requires-python` 收紧到 `>=3.12`、依赖按 `[project.optional-dependencies]` 拆 `v2` / `rag` 两组、本表同步扩至 24 项、精确版本已写进 ADR-012（`arch.md` 第 13 节 ADR-012）。但**版本一致 ≠ 兼容性验证**：本轮未执行 `pip install`、未跑依赖解析、未跑测试；Joe 在原生终端安装（`.[v2]` / `.[rag]`）时若出现解析冲突，以实际结果为准并回写本表与 ADR-012。

### 10.4 后续执行时点（按 ⑧ / ⑥ 默认建议的顺序，本轮不越位）

1. **第 9 节单独评审**（⑧ 第二步）：需一份独立评审报告，评审对象为 9.1–9.6 全节 + 已落地的 `backend/` 骨架 + 本节 9.5 决策记录；**不由本会话自评自审**。
2. **评审通过后升三份基线 v0.9**（⑥ 已拍板「要升版」）：`prd.md` / `design.md` / `arch.md` 头部与变更记录同版；**改写 ADR-012「数据表结构未指定」边界**、登记 ② 的精确版本与 ③ 的鉴权口径；① 的 `arch.md` 第 5.1 节 v2 `fetch` 豁免登记一并落地；另出针对 v0.9 的独立评审报告。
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

- **T10「21 个 `.vue` 集合相等」未严格闭合**：当前 `src` 实有 **24** 个 `.vue`，比 `design.md` 3.0.1 / `arch.md` v1 第 3 节目录树（当时 21 个 `.vue`）多 `RoleChip.vue`(C03) / `TextInput.vue`(C05) / `Textarea.vue`(C06) 三个首批拆分文件（按基线应内嵌 L06 `Stage01Intake`）。本轮为不破坏已跑通的 Stage01 未回收；是否合并回 L06 或登记文件集合例外，待 Joe 拍板。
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

`engine.js` 剩余 36 个未覆盖分支操作数几乎全为 `|| []` / `?.` 冗余兜底（完整状态下不可达）。**未擅自改四项 100 阈值、未签字降级**；按 `arch.md` 第 12.4 节待 Joe 在「A 补残缺输入用例 / B 签字降级 + ADR / C 保持未通过」三选一。上节「仍须执行 npm install / test / lint / check:tokens / build」已被本段 override；C01–C15 五态现已真实 mount 判定通过（43 用例）；V4–V7/V9 逐项结论、`prd.md §9` 人审点表、签字位四项仍空，**总体仍不放行**。详见 `acceptance-v1-frontend.md §9`。

---

## 正向优化复跑登记（2026-11-13，接上段）

Joe 指令「根据测验结果，重新优化」→ 按**正向优化**处置，上段「branches 86.41 / 待三选一」已被本节 override（历史快照句保留不删）：

- **净化冗余兜底**：`engine.js` 内 `(s.plan || [])` × 12、`(s.roles || [])` × 2 等不可达短路兜底收敛回 `snapshotState` 唯一入口（`applyAction` 首行即调用、字段恒完整；`EXEC_STEPS` 8 步均带 `writes`）。真实业务分支（`|| null` / `|| id` / `|| 'queued'` / `?.` / 三元 / `if`）全部保留，头部注释写入「兜底唯一入口」约束。
- **补真实用例**：`tests/engine.spec.js` 文末追加 9 个边界用例，基于完整状态或合法业务数据变体，不构造残缺 state。
- **五项门禁全绿（真实退出码）**：`test` 155 passed、`test:coverage` **exit=0 · All files 100/100/100/100**（branches 269/269）、`lint` exit=0（0 字节）、`check:tokens` 74/0、`build` 76 modules + 产物三项零命中 + 集合外 hex 0。`coverage/` 与 `dist/` 均已移出工作区。
- **`vitest.config.js` 四项 100 阈值零改动**，无降级、无 ADR；`arch.md` 第 12.4 节的降级情形未发生。V1 自动化判据闭合，退出条件② 由「未测」转为「未命中」。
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
| **P3** | **F08 契约测试与 V8 事实快照扩展** | B11 | 前端 fixture ↔ 服务端 seed 逐字比对、14 步链真实重放；依赖 B11 schema 护栏 · **已落地（2026-11-14）** |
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

### 鉴权方案（`arch.md` 第 13 节 ADR-012「未指定且不得推断」）推进口径

- **先消歧，不新增决策**：`arch.md` 第 6.3 / 9.4 节③ 与本文 9.5 ③ 已把「会话级匿名标识 + 服务端签发，`actor_ref` 占位，不建 `users` / `auth_*` 表，产品化另开 ADR」登记为**已确认**；但 `signoff-b10-sideeffects-adr.md` §4 仍把 ③ 列为「待 Joe 拍板的子决策」。历史签字稿按项目惯例**保留原文不改写**，本登记以 `arch.md` 第 6.3 / 9.4 节 / 9.5 ③ 为准，待 Joe 确认该消歧。
- **仍不得推断、须逐项拍板的子决策**：① B10 三个端点是否要求凭证（本地单机 / 反代暴露面）；② `actor_ref` 的签发方式、生命周期、是否随请求头传入；③ `approval_ref` 是否必须绑定 `gate_approval.id`（防自报伪造）；④ LLM API key 的轮换 / 密钥管理边界；⑤ F09 / B13 的个人信息保护法 / GDPR 告知与留存标注。
- **推进路径**：出一份鉴权决策简报（选项 / 影响 / 建议 / 签字位）→ Joe 逐项拍板 → 回写 `arch.md` 第 13 节 ADR-012 边界与本文 9.5 ③ → 走独立评审（不由本会话自评）。**拍板前代码保持现状**：端点不鉴权、`actor_ref` 为调用方自报的匿名占位；此为已知风险，B10 落地 ADR 须把它列为放行判据，非可信网络部署前不得打开总闸。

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
- **不改写**：`arch.md` 第 13 节 ADR-012「未指定且不得推断」边界、三份基线、§840 的 5 项待拍板子决策及其「拍板前不得自评」路径。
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
- **`actor_ref` 仍为调用方自报**：B09 端点未做服务端签发，属 §840 待拍板 ② 号子决策；本次不拍板、不改后端鉴权、不改写 `arch.md` 第 13 节 ADR-012「未指定且不得推断」边界。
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
- **仍待 Joe 本机的 UI 重放验收**（`A-PLAN.md:283,810` / `acceptance-v1-frontend.md:474`；沙箱起不了后端进程、`arch.md` 第 12 节不擅自启动常驻进程）：
  1. `cd backend && /opt/miniconda3/envs/agentenv/bin/python -m uvicorn app.main:app --port 8000`
  2. `cd frontend && npm run dev`（Vite 5173，`/api` 反代 `http://localhost:8000`，`vite.config.js:36-44`）
  3. 浏览器打开 `http://localhost:5173`，跑 14 步自动链 + 拒绝路径 + 授权拦截 + Escape 恢复（验收组 A–G）
  4. 重点验本次新增链路：Gate 2 授权 → 「撤销授权」→ 决策轨迹出现「已撤销」→ 刷新页面（`?m=<id>` 复原）后轨迹仍在
  5. 一键契约复核：`cd backend && python scripts/smoke_b12.py`
- **验收结论由 Joe 给出**：本会话不代跑、不自证 B12 通过；上述 6 步仅证明 HTTP 契约对齐，不等于 UI 业务闭环验收。

### ② 鉴权决策简报（DRAFT 待拍板）

- 新建 `docs/brief-b10-authentication.md`：`A-PLAN.md` §840 要求的决策输入物，逐项列 5 个子决策的**现状（as-built 代码证据）/ 选项 / 影响 / 产品建议 / 空白签字位**，并登记 §838 的 `arch.md` 第 6.3 / 9.4 节③ 消歧待确认项。
- **未做**：不预填结论、不替 Joe 拍板、不回写 `arch.md` 第 13 节 ADR-012、不改 `settings` 默认值、不出独立评审报告（`A-PLAN.md:591-594` 要求由未参与本会话的独立人出具）。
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
- **D4 状态**：`prd.md:53` / `arch.md` 第 1 节 / ADR-006 要求的「显式重评档位 + 另开 ADR + 四项逐项签字」已闭环，**允许进入 PLAN**；档位维持 2（该条为 v1 时点登记；`arch.md` v2.0 已重评为档 4），按 §7.1 五条受限例外执行，任一失效须回 Joe 重评。
- **唯一豁免**：动态议事模式下 `prd.md:170`「仍是同一组 4 条」不再作为验收判据；离线 / `dry_run` / 调用失败回落 fixtures 时继续适用。其余 Out of Scope 与 V8 逐字断言不变。
- **实施仍被阻塞**：④ A 要求先签 `brief-b10-authentication.md` 的 ① 端点凭证 / ② `actor_ref` / ③ `approval_ref`；2026-11-15 只读核对三项签字位仍全空。本会话**未写任何实现代码、未新增端点、未 import `agent_factory.py`、未改 11 张表结构、未发真实外部 LLM 调用**。
- **只读准备**：`backend/prompts/` 7 份角色文本与 `utils/prompt_loader.py` 7 个加载函数齐备、无 import 期副作用，实施阶段可直接复用为逐角色指令前缀。
- **独立评审**：按 `A-PLAN.md:591-594` 仍须由未参与本会话的独立人出具报告，不由本会话自评。

---

## 鉴权 ①–③ 签字落地登记 · 2026-11-15

> 置于文末，不推高前部行号；`brief-b10-authentication.md` §5 已填入 Joe 结论，**④–⑤ 仍待拍板**。本登记不自证放行、不改写 `arch.md` 第 13 节 ADR-012「未指定且不得推断」边界。

- **Joe 签字原文**：「鉴权 ①C（本机配 token）、②A + 消歧确认（请求级）、③A（不保留可配置关闭）」。
- **① C 端点凭证**：分层 + fail-fast。本机 `backend/.env` 已配置 `AGENT_RUN_TOKEN`（被 `.gitignore` 忽略，值不进版本库、不出现在文档与日志）；`settings` 加启动期自检：`AGENT_LIVE_ENABLED=true` 而凭证为空即拒绝启动。`AGENT_RUN_TOKEN` 只用于后端 HTTP 端点，D4 动态议事走后端薄层端点 → `runner.run()`，前端不持有密钥（9.4 Non-goals 继续成立）。
- **② A `actor_ref`**：**消歧确认**以 `arch.md` 第 6.3 / 9.4 节③「会话级匿名标识 + 服务端签发、不建 users/auth_* 表」为准；生命周期定为**请求级**。B09 `POST /gates` 由服务端按 `request_id` 派生，不再信任请求体自报；B10 端点沿用同一函数。`gate_approval` 历史行 append-only、保留原值。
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
- **边界**：仅修 API 兼容，未执行 `MissionFlow.run()`、未发起任何真实出域调用、未签票据、未碰真机数据；F09/B13 冻结与 D3/D4/C5–C7 待签状态不变。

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
| 文件集合 | `mission/docs/` 是 `frontend/docs/` 的**超集**（多 11 个文件：`brief-b10-authentication.md`、`brief-b13-unfreeze-materials.md`、`signoff-d4-*`、`mission*.html` 等；无反向差集） |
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
| 请求确已到达并落库 | `mission 21`：`stage=4 / exec_step=1 / version=5`；`task_runtime`：P1 `running 12%`；`audit_log`：`action='advance'`；`event_log` seq=8「Mission 已按能力注册表路由 5 项任务，3 项并行启动」 |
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

### Replit Missions 调研 · A1–A3 product brief 产出（2026-11-18，未立项）

> 触发：`docs/research-replit-missions.md` 第 4 节 Now 行动要求产出「Mission 契约可观测性增强」1 页 product brief（不写代码）。

**产出**：新建 `docs/brief-mission-contract-observability.md`（产品提案，签字立项前不动代码/契约）。三项字段口径均取自源码实证：A1 预算=Text 无金额列、token 复用 #6 `sum_token_usage()`（token ≠ 金额）；A2 `event_log.tx` 自由文本、`kind` 四类，Blockers/Evidence 只能推断且须标注；A3 GateModal 实为六行、无端点暴露 `Authorization.scopes`、需新增只读 scope 端点（后端改动）。实施顺序建议 A2→A1→A3，签字位含「是否立项/范围/A1 触顶级别/A3 只读端点」。

**同步修正事实偏差**：`research-replit-missions.md` A1–A3 行更正（预算字段性质、四要素推断边界、Gate 六行+scope 无端点）；第 4 节 Now 行标记 brief 已产出；`frontend/src/domain/engine.js:201` 注释「FR-06 Gate 2 弹层 5 行」更正为 6 行（导致调研误述的源头）。

**状态**：仅文档 + 一行注释改动；前端 352 passed、lint 干净。**未立项、未写代码、未改门控**，等 Joe 拍板。

### A1–A3 契约可观测性增强 · 立项实施（2026-11-18，Joe 四项签字通过）

> 触发：Joe 拍板「立项 / 三项全做 / A1 用 L2 提示+前端软阻断 / A3 只读 scope 端点可接受（不解锁 D4）」。按 brief 第 5 节顺序 A2→A1→A3 原子推进。

**A2 · 进度四要素（纯前端）**：新增 `domain/progressDigest.js`（What changed / What's next / Blockers / Evidence 纯函数聚合 events/plan/tasks/Step4），`EventStream.vue` 顶部默认收起的「进度速览」卡。口径诚实：Blockers 标「推断」、Evidence 标「来自审计·非独立核验」、四格均带来源标签，dry_run 产物说「已执行」不称「已完成」。domain 100% 覆盖。

**A1 · 预算一等契约（L2）**：新增 `domain/budgetGuard.js`（`parseBudget` 仅展示、`budgetMeter` token 计量、`budgetSoftBlock` 触顶判定；token≠金额、不引价目表）；store 加 `tokenLimit`（会话偏好，跨议题保留/刷新丢失，reset 不清）+ `budgetMeter` getter；App.vue 编排面板与 Stage05 交付页各加只读计量条。`runMissionFlow` 与 `startDeliberation` 两个真实 live 出域入口统一经 `_confirmBudgetLive()` 做二次确认——判定前按当前议题主动刷新 `deliveryRecord`（避免陈旧/串行数据），未设上限或议题未落库直接放行。不改 guard、不承诺服务端强制。

**A3 · 审批 scope 只读清单**：`flow_spec.py` 加 `FlowSpec.required_scopes()`（deliberation→{deliberation,llm}、execution→{execution,llm}，publish/notify 硬拒绝不列入）；新增 `GET /missions/{id}/flow/scopes`（只读、只返回 scope 名+步骤号，无 prompt/参数）；`agent_run.py` HTTP `Scope` Literal 补 `execution`；前端 repository/store + GateModal「流程声明的授权范围」块（含「逐项显式·不连带」「publish/notify 硬拒绝」）。**未解锁任何 D4 门控、未改 guard 判定**。

**独立评审（2 P1 + 4 P2，全部处置）**
- **P1-1**：`startDeliberation`（Stage 01 议事）硬编码 live 却绕过软阻断 → 抽 `_confirmBudgetLive()` 统一收口两个 live 入口，且置于 `dispatch('start')` 之前（取消不推进 stage）；补专测。
- **P1-2**：token 用量只在 Stage05 watcher 加载，Stage 01–04 直接跑 live 时 `deliveryRecord=null` → 判定形同虚设；切换议题还串旧值 → 判定前主动 `loadDeliveryRecord(当前议题)`，`_clearFlowState` 切议题时清 `deliveryRecord/flowScopes`；补专测。
- **P2**：A2 四格加来源标签+改误导文案；A3 端点 note/GateModal 标题改「流程声明的授权范围（默认 spec，非票据态）」并设测试；tokenLimit 定位文档化；Stage05 补预算计量条。

**回归**：后端 **185 passed / 39 skipped**（+2：scope 端点/口径）；前端 **379 passed**（+7：2 个新 domain 100% + store/repository/components 各入口）；lint 干净、build 成功。无新增表、alembic 零漂移、三份基线未动、guard 未改。

**# 状态**：A1/A2/A3 全部交付；`brief-mission-contract-observability.md` 三项签字落地闭环。

### 常用议题模板库整合（2026-11-18，用户「收集市面常用议题模板整合到产品」）

> 触发：用户在 Stage 01 截图（议题模板下拉仅 1 项）要求整合市面常用模板。现行链路：seed 1 条 default → GET /templates → store.loadTemplates → Stage01 下拉 → applyTemplate 只填四字段+角色。

**治理边界（零 golden 改动）**：`test_seed_facts.py:19` 用 `(t,) = _topic_template_rows()` 把事实基线模板锁死为 1 条，`prd.md §2` 与 `arch.md` 第 10.3 节红线要求「唯一真实议题逐字节保留」。故**不动那条 default**、不动 fixtures.js 字面量、不动任何既有断言：新增 `_common_template_rows()`（10 条常用模板，id 从 2 起、code 前缀 tpl_），seed 写入与 counts 合并两处。模板只填充表单、不触发 Agent、不承担事实基线。

**模板集（10 类，覆盖调研/研发/合规运营）**：竞品与市场调研、新功能需求评审、技术方案选型、合规与隐私审查、MVP 原型设计、数据指标诊断、线上事故复盘、流程优化提案、供应商选型、季度目标规划。每条字段契约与 default 一致（budget/deadline 文本、forbid 可空、roles 为合法 role_code 数组且 ≥2 位满足 canStart）。

**前后端落地**：后端 seed 增 `_common_template_rows()` 并合并入 groups/counts；前端新增 `domain/topicTemplates.js`（与后端同口径 + `templateGroup()` 分组），LocalFixtureAdapter 从返回 `[]` 改为返回「default + 10 模板」（离线下拉可用），Stage01Intake 下拉改 `<optgroup>` 按「事实基线/调研与规划/研发与质量/合规与运营」分组。

**测试**：新增 `test_topic_templates.py`（4 例：事实基线不变、模板库字段/角色合法、总数 11、GET /templates 返回 11 条且 roles 解析为数组 + 单条 GET/404）与前端 `topicTemplates.spec.js`（5 例：契约/分组/本地适配器）+ components.spec.js 分组下拉断言。全量后端 **189 passed / 39 skipped**、前端 **385 passed**、lint 干净、build 成功；11 表基线未动、无迁移、D1 仍只读。

**落地执行（同日）**：`python3 -m db.seed` 已对 `backend/mission.db` 执行，模板 1→11 条，二次执行新插入 0（幂等）；HTTP `GET /api/v1/templates` 实测返回 11 条。seed 同时按幂等补齐了缺失的 discussion/plan/exec 基线行（只插缺失、不覆盖）。

### Stage02 议事生成期间角色不符修复（2026-11-19，用户截图反馈）

> 触发：用户套用「竞品与市场调研」模板选中 3 位专家（产品经理/法务/数据分析师），Stage 02「正在逐角色调用真实接口生成议事」横幅下却显示 fixtures 默认 4 条剧本（产品经理/法务/工程师/评审员）与默认共识「智能需求解析与选品助手」——角色与人数都与实际选中不符。

**根因**：`store.discussion` getter 仅在 `deliberationSource==='dynamic'` 且动态非空时返回动态结果，否则回退 `fixtures.DISCUSSION`（4 条硬编码）。`deliberationStatus==='loading'` 时 source 仍为 fixture，列表照常渲染默认剧本；该回退被 `deliberation.spec.js:202`（在途期间仍显示离线基线）锁定为 store 契约。

**修复（只改组件展示层，不动 store getter 契约）**：`Stage02Deliberation.vue` 新增 `isGenerating = (status==='loading')`。生成期间：① 发言列表按 `store.roles` 渲染 N 行占位（真实头像色 + 角色名 + 「生成中…」+ 占位文案），不渲染 fixtures 默认剧本；② 头部计数改「N 位专家 · 生成中」；③ 共识区显示「收敛共识将在各角色发言完成后自动生成…」占位，不显示默认共识。动态就绪后原逻辑不变、自动切换。`deliberation.spec.js` 的 store getter 契约未动。

**回归**：新增 components.spec.js 角色一致性回归 1 例（选中 pm/legal/data → 占位恰好 3 位、无工程师/评审员/默认共识）；全量后端 189 passed、前端 **386 passed**、lint 干净、build 成功。

### Stage01 提交议题页补 token 上限设置（2026-11-19，用户截图反馈）

> 触发：用户在 Stage 01 截图指出「提议页没有 token 上限设置」——A1 原只把上限输入放在 5 步编排面板与交付页，提交议题页（预算/周期处）没有。

**改造**：`Stage01Intake.vue`「议题与约束」表单在禁止事项后新增一行：`col-6` token 上限数字输入（`v-model.number=store.tokenLimit`，与编排面板共用同一会话偏好状态），`col-6` 只读用量提示（显示 `store.budgetMeter.note`，level-warn/over 变色）。新增 `.number-input` 样式（与 `.text-input` 共享外观），**不复用 `.text-input` class**——避免破坏 `components.spec.js:475` 锁定的「恰好 3 个 text-input」golden。

**回归**：新增 components.spec.js 断言 1 例（token 上限输入存在、绑定 store、用量提示渲染）；全量前端 **387 passed**、lint 干净、build 成功。后端无改动。

### Stage03 新增计划项「待编辑」无法编辑修复（2026-11-19，用户截图反馈）

> 触发：用户点「增加计划项」后出现「新增任务项（待编辑）」，但卡片只有改派/删除，无编辑入口——「待编辑」是空承诺。

**根因**：`engine.js` 的 `add-plan` 创建标题为「新增任务项（待编辑）」的项，但既无 `edit-plan` action，`PlanRow` 也无编辑 UI。

**改造**
- `engine.js` 新增 `edit-plan` action：白名单字段 `title/dod/type/level`，空值不覆盖、不改 `id/on/deps` 等契约结构；改 `type` 时按 `TYPES` 映射同步 `agent`（避免「合规审查→研究 Agent」错配）；加入 `ADVANCE_ACTIONS`（验收后不可编辑，与增删同类）。
- `PlanRow.vue` 新增「编辑」按钮 + 内联编辑面板（标题/类型/权限级别/DoD 四个字段，打开时预填当前值），保存 emit `edit-plan`、取消不提交；编辑按钮放在改派/删除**之后**，保持既有「.row-ops button[0/1]=改派/删除」golden 不变。
- `Stage03Plan.vue` 转发 `@edit-plan` → `store.dispatch('edit-plan', payload)`。沿用本地 plan 编辑语义（与 add/remove/cycle 一致，不涉及服务端写入）。

**回归**：新增 engine.spec.js 2 例（白名单字段/agent 同步/空值/未知 id）+ components.spec.js 2 例（编辑面板预填与保存 emit、取消不提交）。全量后端 189 passed、前端 **391 passed**、lint 干净、build 成功。

### Stage02 失败回落态角色不符 + 重试入口（2026-11-19，用户截图反馈）

> 触发：选中 3 位专家（产品经理/法务/数据分析师），真实议事失败后「动态议事回落：角色发言正文为空」，页面仍显示 fixtures 默认 4 条剧本（产品经理/法务/工程师/评审员）+ 默认共识——与上次 loading 态同类问题，但发生在 `deliberationStatus==='fallback'`。

**根因两层**：① 展示层——`store.discussion` getter 在 fallback 时回退 fixtures 4 条（契约被 `deliberation.spec.js:202` 锁定，不动）；组件此前只在 loading 态用选中专家占位，fallback 态仍渲染默认剧本。② 真实层——后端 `_clean_text()` 遇模型正文为空抛 `AgentRunError("角色发言正文为空")`（`deliberation.py:122`），逐角色调用失败即整轮回落，非本次改动范围（模型输出质量）。

**修复（只改组件展示，不动 store getter）**：`Stage02Deliberation.vue` 抽出 `isPending = loading || fallback`、`statusWord`（生成中/生成失败）、`pendingTx`/`consensusPendingTx` 文案；fallback 态同样按 `store.roles` 渲染 N 行占位（标注「生成失败」）、共识区显示失败占位、计数改「N 位专家 · 生成失败」，不再冒充默认 4 人剧本。新增「重新生成议事」按钮（`store.startDeliberation()`，fallback 后 `canStart && !verified` 仍可重试真实接口）。错误提示明确「离线基线不再冒充本轮议事结果」。

**回归**：新增 components.spec.js 1 例（fallback 选中 pm/legal/data → 占位 3 位、无工程师/评审员/默认共识、有重试入口）；全量前端 **392 passed**、lint 干净、build 成功。后端无改动。

### Stage04「推进执行」接入真实 Agent 执行（2026-11-19，用户咨询后拍板）

> 触发：用户问「推进执行是否调用后台模型、效果是什么」，了解后要求接入真实执行。查证：后端真实执行链路已完整（`POST /execution-authorize` 签 `exec-*` 票 → `advance` 带 `{actor_ref, approval_ref, mode:'live'}` → guard execution 分支 → `runner.run` → LLM，`REAL_MAP` 覆盖 P1–P5），**缺口全在前端**：`syncAdvance()` 没传 auth、Stage 04 无模式开关、`out.real` 没消费。

**事实基线（不新增后端能力）**：guard 的 `execution` 分支专为 Gate 2 之前设计（不查 gate），gate_open=0/gate_done=0 下合法；票据 3600s、签发时不校验 gate；`execution_auth` 只认 `{actor_ref, approval_ref, mode}`，scopes 由服务端硬编码 `{execution,llm}`；真实失败会**静默回落脚本值**（`real=[]`），P5 只出 draft（`review/80`，FR-13 不持久化）。Gate 2 打开时 `advance` 早返不调模型。

**前端改造**
- store 新增 `advanceMode: 'script'|'live'`（**默认 live 真实 Agent**，用户可在 Stage 04 切到 script 脚本演示）与 `execApprovalRef`（票据按议题缓存，`_clearFlowState` 清空）；
- `syncAdvance()`：live 时先过 A1 `_confirmBudgetLive()` 软阻断，票据缺失才 `authorizeExecution` 签发，再 `advanceMission(originId, {actor_ref:'user:joe', approval_ref, mode:'live'})`；新增 `_reportRealAdvance(out)` 消费 `out.real`——真实执行项数/draft 提示、`real=[]` 明示「已回落脚本进度」、`advanced=false` 区分 gate_open/其它；
- `Stage04Execution.vue` 加「推进模式」单选（脚本演示/真实 Agent）+ 口径提示，真实模式明示需授权+总闸、Gate 2 仍人工批准。

**回归**：新增 store 2 例（live 签票+带 auth 调用+real 反馈、票据缓存+real=[] 回落提示）+ components 1 例（模式开关写回 store）。全量后端 189 passed、前端 **395 passed**、lint 干净、build 成功。后端零改动。

**使用前提**：服务端 `AGENT_LIVE_ENABLED=true` 才真正出域；否则 guard 拒绝 → 回落脚本并提示。真实模式每点一次「推进执行」对当前步命中 REAL_MAP 的任务逐项调用模型，进度/状态以服务端 `task_runtimes` 为事实源覆盖。

**补记（2026-11-19，用户拍板「默认设置 真实Agent」）**：把 `store.advanceMode` 默认值由 `script` 改为 `live`，刷新后 Stage 04 默认选中「真实 Agent」；首次推进自动签发 `exec-*` 票据，服务端总闸未开或真实调用失败时按提示回落脚本进度。相应地把 `store.spec.js` 两个脚本推进回归用例显式置 `s.advanceMode = 'script'`（保持其脚本覆盖/标量回滚语义），components 用例改为断言「默认真实 Agent」。全量前端 **395 passed**、lint 干净、build 成功；后端零改动。

**补记（2026-11-19，用户拍板「STEP 按实际派发任务数动态显示」）**：用户问「为何固定 8 步」。查证 8 = `EXEC_STEPS.length`（prd §2.5 事实基线），后端 `mission.exec_step` 0→8 且 Gate 2 在第 6 步打开、`execFinished` 依赖 `execStep>=execTotal`，故 8 是推进/Gate 逻辑基准，不能改。采用**显示口径与逻辑基准分离**：`OrchestratorHeader.vue` 新增 prop `stepTotal`（显示分母，0 时回退 `execTotal`，兼容独立挂载/空计划），`stepLabel = min(execStep+1, stepTotal)/stepTotal`；`execFinished`/`advanceLabel` 仍用 `execTotal=8`，避免提前判定完成。`Stage04Execution.vue` 传 `:step-total="store.activePlan.length"`，选 3 项即显示 `STEP 1 / 3`。事实基线（`EXEC_STEPS` / seed / `test_fixtures_seed_contract` 的 `==8`）与后端零改动。回归：新增 components 3 例（stepTotal=3 显示 1/3 且推进按钮未提前禁用、未传 stepTotal 回退 1/8、Stage04 传 3 项任务显示 1/3）；全量前端 **398 passed**、lint 干净、build 成功。

### 两套「5 步」合一：flow 为顶部阶段单一事实源（2026-11-19，用户选 B-彻底）

> 触发：用户报「顶部 4 步已完成，编排面板却全待执行」。查证是两套独立状态——顶部轨道读 `mission.stage/max_stage`（engine 的 `unlock` + `PUT /missions/{id}` 写），面板读 `flowSteps`（`POST /flow` 产物，只写 `audit_log`），两者编号 1↔1…5↔5 语义对应但无映射。用户先在 A/B/C 中选 B，再在边界细化中确认 **B-彻底**。

**后端（flow 单一引擎）**
- `mission_flow.run()` 新增 `stop_at:int=0`（0=全跑，N=只跑到第 N 步；越界 422）；step 循环按 `stop_at` break，`stop_at<5` 不跑机检/verdict（验收只在完整跑到 Step 5 时发生）。`FlowRunIn.stop_at` 透传。
- 新增 `_feedback_stage_progress()`：完成到第 N 步 → `mission.stage=min(N+1,5)`、`max_stage` 同步（只前进不回退）；**不写 `verified`**（verified 仍只由 `_feedback_to_business` 在 PASS+clean 时置）。`run()` 返回体加 `stage/max_stage/verified`，供前端同步。
- append-only 约束不变（产物仍只写 `audit_log`），`EXEC_STEPS=8` / Gate 2 / `/advance` 链路原样保留为**离线与历史兼容**路径。

**前端（flow 驱动顶部轨道）**
- `repository.runMissionFlow` / store `runMissionFlow` 透传 `stopAt`；`_applyFlowResult` 把 flow 返回的 `stage/max_stage/verified` 落到本地，顶部轨道与面板同源。
- store 新增 `driveStage(mode)`：落库议题按当前 stage 走 `runMissionFlow(stop_at=stage)`（stage=5 跑完整 flow 才验收），返回是否由 flow 接管；`advanceStage(action)` 包一层，未落库议题回退本地 engine（离线可跑通）。
- Stage 01–05 五个推进按钮改调 `store.advanceStage(...)`：落库议题由 flow 逐段驱动，离线维持原 engine 链路。自动演示模式（`useAutoRunner`）仍走本地 engine（其语义即「内置脚本演示」），不在本次切换范围。

**边界与取舍**：B-彻底只切换**落库议题的人工推进链路**；8 步 `/advance` + Gate 2 + 真实 Agent 执行链路作为离线/历史兼容保留、未删除，故 `engine.spec.js` / `fixtures.spec.js` / `test_advance_contract.py` 等 golden 零改动。这是「单一事实源」与「零破坏既有事实基线」之间的平衡；若后续要物理移除旧链路，属另一次独立重构。

**回归**：后端新增 2 例（stop_at 逐段推进 stage 回灌 + verified 仅完整轮次；越界拒绝）；前端新增 4 例（repository/store 请求体含 stop_at、driveStage 回灌 stage、stage5 完整跑 verified、未落库回退）。全量后端 **191 passed / 39 skipped**、前端 **401 passed**（+3 driveStage +2 请求体），lint 干净、build 成功。

**补记（2026-11-19，历史议题「从第 1 步补齐」显式提示）**：用户报「点推进执行，5 步编排却从第 1 阶段开始」。根因是历史议题（如 `?m=23`）顶部 stage=4 由旧 8 步引擎推进而来、从未跑过 flow（无 flowId/产物），`driveStage` 只能新建 flow 从头补齐前序依赖（步骤间数据依赖决定），stage 回灌只前进不回退故顶部仍显示阶段 4，形成割裂。用户在三方案中选「flow 从头补齐并显式提示」：
- store 新增 getter `flowIsLegacyMismatch`（missionId != null && stage>1 && 无 flowId && 无 flowSteps）与 state `flowBackfillTo`；
- `driveStage` 命中缺口时 `window.confirm`（文案含「从未运行编排引擎」「从第 1 步顺序补齐到阶段 N」「会产生 LLM 调用」），确认才跑并置标记、跑完清标记，**取消返回 `'cancelled'` 不推进也不回退本地引擎**（`advanceStage` 仅在 `===false` 时回退）；
- App.vue 编排面板加两处 `flow-warn`：未跑时说明历史议题将从第 1 步补齐；补齐进行中说明按引擎真实进度显示。
- 回归：store 新增 3 例（确认后补齐并落/清标记、取消不跑 flow 不改 stage、已有 flowId 不弹确认）；前端 **404 passed**、lint 干净、build 成功。后端零改动。

**补记（2026-11-19，切议题后「未找到可续跑的 flow」）**：用户报新议题 #24 流程异常 toast「未找到可续跑的 flow: flow-23-…」。根因：`createMission()` 把 `missionId` 从 #23 切到 #24 时未清 flow 态，`flowId=flow-23` 残留 → `driveStage` 以 `resume=true` 拿旧 flowId 去新议题续跑，后端在 #24 下找不到该 flow。修复：`createMission()` 在拿到新 mission id 后，若 id 与旧值不同则调 `_clearFlowState()`（清 flowId/flowSteps/status/票据/scope/交付记录）；`resumeMission()` 本就先清，两条切议题路径均覆盖。回归：store 新增 1 例（模拟 23→24 创建，断言 flowId/steps/execApprovalRef 清空、flowStatus=idle）；前端 **405 passed**、lint 干净、build 成功。后端零改动。

**补记（2026-11-19，刷新后议题模板选中态丢失）**：用户报重刷后「议题模板」下拉回到「— 选择模板套用 —」。根因：`applyTemplate` 只填四字段+角色、未存 code，select 未绑定值，后端 mission 表也无模板列，刷新 `_applyServerState` 无从回填（模板**内容**在四字段里已落库恢复，丢的只是「选中哪个模板」标识）。用户在三方案中选**后端落库 template_code**。实现：
- 后端：`mission` 表加 nullable `template_code`（Alembic 新版本 `7f3a9c2e1b04`，已在本机 `alembic upgrade head` 应用）；`MissionCreate`/`MissionOut` 加字段，`mission_repo.create` 写入，`mission_service._mission_dict` 带出；模板内容仍以四字段为准，非模板/历史议题为 NULL。
- 前端：store 加 `appliedTemplateCode`，`applyTemplate` 设置、`createMission` 以 `template_code` 落库、`_applyServerState` 回填（null→清空）、reset 清空；`Stage01` 下拉 `:value` 绑定。
- 回归：后端 1 例（template_code 往返 + nullable），前端 store 2 例（create 带 template_code、hydrate 回填/null 清空）+ components 1 例扩展（下拉回填选中项）。全量后端 **192 passed / 39 skipped**、前端 **407 passed**，lint 干净、build 成功。

**补记（2026-11-19，Stage 01「召集专家议事」点击没反应）**：用户报已落库议题（#24，stage 1）点「召集专家议事」无反应。根因：B-彻底 时把该按钮从 `startDeliberation()` 改成 `advanceStage('start')`，落库议题走 `driveStage` → 跑 flow `stop_at=1`（约束解析，非议事），无议事 loading UI、Stage 01 也不显示 flow 状态，前台看不到变化。修正：`onStart` 恢复始终调 `startDeliberation()`——它内部 `dispatch('start')` 推进 stage、按需补建议题、逐角色真实议事（有 loading/回落 UI），对应 flow 的 Step 2；flow 逐段驱动继续由 Stage 02–05 按钮接管。回归：components 新增 1 例（已落库议题点按钮仍调 startDeliberation）；前端 **408 passed**、lint 干净、build 成功。后端零改动。

**补记（2026-11-19，顶部 5 阶段按钮全部回退本地引擎；B-彻底 接线撤销）**：紧接上条，用户再报 Stage 02「编译为执行计划」点击没反应，与 Stage 01 同构。根因不止个别按钮，而是 **B-彻底 把顶部 5 按钮从本地 engine action 改成 `advanceStage → driveStage → flow` 的结构性错误**：
- 每个 stage 按钮都有不可替代的本地副作用（`compile`→`generatePlan` 草拟计划、`confirm`→建 task_runtime+`persistPlanConfirm`、`advance`→`syncAdvance` 真实 Agent、`verify`→验收），flow `stop_at` 无法复现；
- 已落库议题命中 `flowIsLegacyMismatch` 会弹确认框，且 flow Step 1 只做约束解析，不产生对应 UI 反馈 → 连续「没反应」。

**决定**：撤销顶部按钮的 flow 接线，Stage 01–05 全部恢复本地引擎（`startDeliberation` / `dispatch('compile'|'confirm'|'advance'|'to-deliver'|'verify')`）。这是对先前「B-彻底：flow 单一驱动顶部」决策的**回退**——实测证明该口径与既有 stage 语义/Gate/真实 Agent 链路不兼容。保留的部分：flow 引擎 `stop_at` + stage 回灌（后端）、`repository/runMissionFlow` 的 `stopAt`、`_applyFlowResult` 回灌 stage/verified、历史议题补齐确认、切议题清 flowId、template_code 落库、编排面板独立的「运行 5 步」。即 flow 仍是**编排面板的引擎**，但不再是**顶部阶段按钮的驱动源**。`driveStage/advanceStage` 保留为 store API（测试覆盖）但不再被 UI 调用。回归：前端 **408 passed**、lint 干净、build 成功；后端零改动。待与用户确认是否接受此回退口径。

**补记（2026-11-19，编译完成后编排面板仍全「待执行」）**：上一决定（按钮回退本地引擎）的直接后果——顶部 stage 靠本地 engine 推进到阶段 4，但 `App.vue` 的 `flowStepState/Class` 只看 `flowSteps`（flow 产物），未跑编排则全「待执行」，与顶部进度矛盾。用户截图确认。修正为**纯显示层对齐**：顶部 5 阶段与编排 5 步一一对应（`registry.js:52-56` ↔ `App.vue:504-510`），新增 `localStepDone(n)=stage>n` / `localStepRunning(n)=stage===n`；flow 产物优先（is-done/已完成），本地进度走独立态 is-local-done（灰，文案「本地流程已完成」）/ is-local-running（文案「本地流程进行中」），明确来源不同、不冒充编排产物；配套 CSS 与面板提示改写（「按本地进度标记，点运行5步才生成真实编排产物」）。不动按钮/后端/golden。回归：components 新增 1 例（stage=4 无产物 → 1-3 is-local-done、4 is-local-running、5 pending）；前端 **409 passed**、lint 干净、build 成功。

**补记（2026-11-19，编排执行结果未在 5 步面板展示）**：用户截图：Step 4 标「本地流程已完成」但面板里没有执行结果（P1/P2 状态进度），结果只在 Stage 04 页面有。根因：面板 `flow-view` 整块由 `v-if="flowStepOf(n)"` 门控，本地流程无 flow 产物 → 只有状态标签、无内容。修正：新增 domain 纯函数 `localFlowResult.js::localStepResult(n, s)`，从本地引擎状态派生每步结果视图（Step1 议题四字段 / Step2 角色数+共识 / Step3 计划表 / **Step4 子任务 code+标题+状态+进度+note** / Step5 交付进度），有真实 flow 产物时返回 null（产物优先、不冒充）；App.vue 加 `localViews` computed + 面板 `flow-view-local` 展示块（带「本地流程结果（非编排产物）」来源标注）+ CSS。回归：新增 `localFlowResult.spec.js` 7 例（五步 + Step4 子任务字段 + 产物优先 + 兜底）、components 1 例（stage=4 无产物展示任务一/二及 100%/45%）；前端 **417 passed**（14 files）、lint 干净、build 成功。后端零改动。

**补记（2026-11-19，真实 Agent 产出正文持久化并展示）**：用户问「ai返回的内容是否能够展示出来？」，在说明顶部真实 Agent 链路（落 `task_runtime`）与编排面板 flow 产物链路的差异后明确选「要」。查证缺口：① `_run_real_task()` 此前仅保留 P5 的 `draft`、P1–P4 的 `outcome.answer` 全丢弃；② `task_runtime` 表无正文列；③ 前端 `tasks` 不携带正文，`TaskRow` 与编排面板均无展示位。实现：
- 后端：`task_runtime` 加 nullable `answer`（Alembic `9c4d2a7e5f16`，本机已 `upgrade head`、`PRAGMA` 验证列存在）；`_run_real_task()` 对所有真实任务保留 `outcome.answer` 为 `answer`（P5 沿用 draft/answer 同文、status=review/80 不破 FR-13），advance 主循环落 `tr.answer` 并在 `AdvanceResult.real`（含 answer）与 `task_runtimes[].answer` 双通道回执；`task_runtime_snapshot` / `_task_runtime_dict` / `PlanConfirmResult.task_runtimes` / `TaskRuntimeOut` 同步带 answer。
- 前端：`_applyAdvanceResult` 与 `_applyServerState`（刷新复原）都把 `answer` 落到 `tasks[code].answer`（缺失降级空串）；`TaskRow.vue` 新增 `<details>` 折叠区「查看 AI 产出正文」展示 `task.answer`；`localFlowResult.js` Step4 任务携带 answer，`App.vue` 本地结果视图同款折叠展示（仍标注「本地流程结果（非编排产物）」）。
- 边界：`draft` 仍不入 DB（FR-13 / A1，仅 P5 草稿语义），`answer` 是**可持久化**的通用产出正文；`real` 数组由「仅 P5」扩展为「本步全部真实任务」，故 `test_execution_real.py` 断言改为按 code 定位 P5，不再依赖数组顺序/长度。
- 回归：后端测试修 1 例脆弱断言 + 补 answer 落库/回执断言，全量 **192 passed / 39 skipped**；前端 store 2 例（advance 回填 / hydrate 回填）、components 1 例（折叠区有值/无值）、localFlowResult 1 例（answer 透传），全量 **418 passed**（14 files）、lint 干净、build 成功。

**使用前提**：后端服务需重启以识别新增 `answer` 列（本机 Alembic 迁移已应用）。真实端到端出域调用未在本轮发起（需 Joe 授权 + 承担 LLM 成本），验证以注入假 invoker 的集成测试与前端契约测试为准。

### 改回 flow 单一驱动：顶部按钮按语义映射 step（2026-11-19，用户拍板）

> 触发：上一记录末尾就「顶部按钮走本地 engine / flow 仅管面板」的回退口径待确认，用户明确「改回 flow 单一驱动」。此前 B-彻底 失败的直接根因是编号错位 + 副作用缺失 + 失败无提示，本次针对性修正，不是简单回退接线。

**根因（探索确认）**：后端 `_feedback_stage_progress`（`mission_flow.py:590`）按「完成 Step N → stage=N+1」回灌；顶部按钮的语义产物比同号 step 晚一步——「召集议事」= Step2（非 Step1 约束解析）、「编译」= Step3、「推进执行」= Step4、「验收」= Step5。旧 `driveStage` 用 `stop_at=stage`，导致点「编译」只跑 Step2 议事、点「召集议事」只跑 Step1 约束，表现为「点击没反应/内容错位」。

**决定（用户三选一，取「按语义映射」）**：
- store 新增 `ACTION_FLOW_STEP`：`start→2 / compile→3 / advance→4 / verify→5`；`confirm`（Gate1 确认）/ `to-deliver`（进入交付）在 5 步 flow 无独立步骤，保留纯本地 engine（`persistPlanConfirm` / stage 推进 flow 无法复现）。
- `driveStage(mode, {step, allowVerified})`：目标步由 `step` 决定（保留旧签名 `(mode)` 兼容测试），`stop_at = step≥5 ? 0 : step`（Step5 完整跑才有机检/verdict/verified）；返回值扩展 `true / false / 'cancelled' / 'failed'`，不再无脑 true。
- `advanceStage(action)` = **本地副作用兜底 + flow 权威推进**：先本地 `dispatch(action, {skipStateSync:true})` 落地不可替代副作用（D4 议事 UI、草拟计划、task_runtime/Gate、关链），跳过标量 PUT 以免覆盖 flow 回灌；`start` 特判走 `startDeliberation()`（Stage02 UI 事实源，内部已 dispatch('start')）；再跑 flow 产出真实编排产物并回灌 stage/verified。`verify` 传 `allowVerified` 绕过已验收守卫。
- 失败/取消：flow 失败返回 `'failed'` + 明确 toast、保留本地进度；历史补齐被用户取消返回 `'cancelled'` 并**回滚本地 stage/maxStage**，避免又回到「顶部动了、面板没跑」的割裂态。
- 组件接线：Stage01 `onStart`→`advanceStage('start')`、Stage02 编译→`advanceStage('compile')`、Stage04 推进/交付→`advanceStage('advance'|'to-deliver')`、Stage05 验收→`advanceStage('verify')`；Stage03 确认保留 `dispatch('confirm')`。

**边界/取舍**：接受「一次跑多步导致阶段跳跃」（flow 从 Step1 顺序补齐到目标步，回灌 stage=step+1）；本地 /advance（task_runtime / AI 正文权威写入）与 flow Step4（audit_log 编排产物）并存，写不同事实源不冲突。
**回归**：前端 store 6 例（compile→3 / advance→4 / verify→5 完整跑 / confirm 不跑 flow / flow 失败保留进度 / 取消回滚 stage），全量 **424 passed**、lint 干净、build 成功；后端零改动 **192 passed / 39 skipped**。未发起真实出域 LLM 调用。

### 执行页人工重跑入口：「失败 · 重试」标签误导 + 无可点按钮（2026-11-19，用户截图反馈）

> 触发：议题 #25 计划确认页 P1 显示红框「失败 · 重试」，用户指出「失败重试却没有人为能触发的按钮」。查证：该标签是 `PlanRow.vue` 的**失败处置策略预设**（`失败 · ${item.fail}`，值为"重试"），既非当前失败状态、也非可点按钮；真正重跑 `retryFlowTask` 只藏在编排面板 Step4，执行页原「重试」按钮走本地假重试（`dispatch('retry')` 只改状态不跑 LLM）。

**决定（用户三选一，取「加真正可点重试按钮」）**：
- store 新增 `retryTask(code)` 统一入口：有 `flowId` → `retryFlowTask`（真重派发该子任务、复用其他成功任务）；无 `flowId`（纯本地/离线）→ 降级 `dispatch('retry')`。
- `Stage04Execution`：新增 `flowFailed` computed 从 `flowSteps[Step4].artifact.tasks[].status==='failed'` 派生失败 code 集合；`runtimeOf` 对失败任务覆盖为 `blocked`（STATUS_META 无 failed；blocked 走 bad 样式并显示处置区）+ note「编排派发失败，可点『重跑该任务』单独重派发」；`@retry` 由 `on('retry')`（本地假重试）改为 `store.retryTask($event)`。解决「编排产物失败但 runtime 仍是旧 running → 执行页无重跑入口」的跨源缺口。
- `TaskRow.vue` 处置区按钮「重试」→「重跑该任务」+ title「单独重派发该子任务，复用其他成功任务」；`PlanRow.vue` 标签「失败 · X」→「失败策略：X」消除误导（明确是策略预设，非当前状态、非按钮）。

**回归**：前端 store 2 例（retryTask 有 flow→retryFlowTask / 无 flow→本地降级）、components 2 例（PlanRow 失败策略文案 / Stage04 Step4 失败任务显示重跑按钮并触发 retryTask），全量 **428 passed**、lint 干净、build 成功；后端零改动 **192 passed / 39 skipped**。未发起真实出域 LLM 调用。

### 借鉴 TradingAgents：议事引入对立阵营 + 引用反驳 + 多轮博弈（2026-11-20）

> 触发：用户提供 TradingAgents 目录，要求分析「专家团相互博弈」并推进可借鉴点改造。分析结论沉淀于 `docs/tradingagents-comparison.md`（含对比表、成本分层、改造范围）。

**决定（采纳「低成本高收益」1+2+3，不动治理链路/5步flow引擎/DB表结构）**：
- **立场倾向（分配式立场）**：`roles/registry.py` 新增 `DELIBERATION_STANCE_BIAS`（role_code→视角），6 位议事专家分三阵营：机会倡导（pm/design）、风险质疑（review/legal）、务实权衡（eng/data）；`roles/__init__.py` 导出。是 prompt 弱倾向，模型仍自报 support/against/cond/close 标签，前端标签事实源不变。
- **引用反驳（观点交锋）**：`DELIBERATION_RULES` 新增一句「若提供【前序专家发言】，须针对至少一条观点明确支持或反驳再陈述判断，不复述」；`deliberation.py` 构造 prompt 时注入【本轮你的立场视角】+【前序专家发言（须针对性支持或反驳，不要复述）】（含上一轮全部 + 本轮前序 digest，对标 TradingAgents 的 `current_response`/`history`）。首位专家无前序段。
- **多轮博弈**：`DeliberationRunIn.rounds`（1..3，默认 1）；`deliberation.run(rounds=1)` 外层轮循环、内层角色串行，`expected_runs=len(known)*rounds+1`、`_persist(rounds)` 写 `mission_consensus.rounds`（复用已有列，不新增表）、`deliberation_generated` 审计带 rounds；store 新增 `deliberationRounds`（默认 1、reset 清零）并随 `requestDeliberation` 传参；Stage01 加轮数选择器（1/2/3，1 轮默认兼容）。guard 不校验调用次数，多轮不会被票据拒。

**边界/取舍**：默认 rounds=1 与既有行为逐字一致（6 条发言），多轮仅在 UI 显式选择时启用且每轮增加 len(roles) 次真实 LLM 调用（轮数上限 3 防成本失控）；立场是 prompt 倾向非硬标签；未做「专职裁判裁决/共识量化/分阵营记忆/反思/打通 D4 与 flow 链路」（属后续 4/5/6/7 项，另起决策）。
**回归**：后端 D4 3 例（多轮落库 8 条+rounds=2、prompt 含立场视角与前序发言、rounds 边界 422）+ test_roles golden 更新与立场覆盖 1 例，全量 **196 passed / 39 skipped**；前端 store 1 例（rounds 传参）、components 1 例（轮数选择器）、deliberation golden 更新，全量 **430 passed**、lint 干净、build 成功。未发起真实出域 LLM 调用（假 invoker）。落地细节见 `docs/tradingagents-comparison.md` §四。

### 链路打通第一步：flow Step3 消费 D4 圆桌共识（2026-11-20，用户确认继续推进）

> 触发：用户「需要」= 继续推进对比文档后续项，按建议优先处理第 7 项「D4 与 flow 两套议事/计划」割裂。分析见 `docs/tradingagents-comparison.md`「链路打通第一步」。

**决定（最小侵入，只改后端 1 文件）**：
- `mission_flow.py` 新增 `_load_d4_context(session, mission_id)`：口径与 `plan_service._load_context` 一致（`session.get(MissionConsensus, mission_id)` + `select(DiscussionItem).where(mission_id).order_by(sort_order)`，只取 `sort_order>=101` 动态段、seed 1..4 不取，`-role（stance）：text`），共识 500 字/发言前 12 条每条 400 字，无议事返回「（无）」；只读 SELECT，不写业务表、不碰 guard（audit-only 边界不变）。
- `_step_plan` 的 `plan_ctx` 保留原 4 行，尾部追加【议事共识（D4）】【议事发言（D4·动态段）】两段；Step3 artifact 仍是 `ExecutionPlan`，API/DB/前端零改动。

**边界/残留**：这是**输入层打通**——编排面板 Step3 计划会参考圆桌结论；Stage03 的 `store.plan` 仍由 `plan_service` 独立生成，**两份计划产物未统一**（audit_log 的 ExecutionPlan vs plan_item 的 PlanItemDraft）。产物统一需改 flow 契约 + 前端 store + Gate1 落库，侵入大，另起决策。dry_run/未议事走「（无）」兜底；旧 flow Step3 已完成需 `restart_from=3` 重跑。
**回归**：后端 +2 例（`_load_d4_context` 动态段/兜底、Step3 prompt 注入且 state/审计形状不变），全量 **198 passed / 39 skipped**；前端零改动 **430 passed**、lint 干净、build 成功。未发起真实出域 LLM 调用。

### 链路打通第二步：产物统一 A 方案（2026-11-20，用户「按A落地」）

> 触发：用户问「两份计划产物（audit_log 的 ExecutionPlan vs plan_item 的 PlanItemDraft）尚未合一，哪个方案更彻底？」→ 评估 A/B/C 后推荐 A，用户确认「按A落地」。分析见 `docs/tradingagents-comparison.md`「产物统一 A 方案」。

**方案选择**：A（plan_item 唯一事实源、flow Step3 只读消费）最彻底且代价可控——plan_item 字段齐备、Gate/REAL_MAP 门禁都围绕它设计，flow 保持 audit-only 不写业务表；B（flow 为唯一源、Step3 写 plan_item）须推翻 `count(PlanItem.id)==0` 断言、重写 Gate1 全量删除/覆盖语义并重新论证 signoff，风险最高；C（双写对账）只统一结构不统一事实源，属过渡。

**决定（守 audit-only 边界，DB schema / API / guard 零改动）**：
- `mission_flow.py` 新增 `_load_plan_from_items(session, mission_id)`：只读 `SELECT plan_item WHERE is_on=1 ORDER BY seq, id`，`deps_json` 解析为 list（解析失败兜底空），投影成 `ExecutionPlan(tasks=[{code,title,deps,type,dod,level,agent,fail_strategy,is_parallel}])`；无启用项返回 None。
- `_step_plan` 优先消费 plan_item：有启用项 → 投影产物 `source=plan_item`、`run_ids=[]`（不再调 LLM，**消除第二份 LLM 生成的计划**）；无启用项（未 confirm / 离线演示 / 老议题）→ 回退原 LLM + D4 路径，`source=llm_fallback`，离线全链路照常跑通。原 4 行 prompt 与 D4 注入段在兜底路径逐字不变。
- Step4/5 仍读 `ctx.state["plan"].tasks`，形状不变（code/title/deps 必需，额外字段仅供审计）；派发 agent 名仍 `子任务执行官-{code}`。断点续跑 step3 的 `ExecutionPlan.model_validate` 忽略新增 `source`，无需迁移、无 DB 改动。
- 前端展示：`flowArtifact.planView` 透出 `source`；`App.vue` Step3 面板标注「来自已确认计划 / 编排兜底草拟」。不改 API 契约、不改 store 动作语义。

**边界/残留**：
- compile（confirm 前）跑 Step3 时无落库计划项 → `llm_fallback`；不提前落库草稿以守 Gate1「确认才落库」。用户确认计划后需 `restart_from=3` 重跑 Step3，产物才切到 `plan_item` 唯一源（与第二步前的重跑口径一致）。
- 只投影 `is_on=1` 项：Stage03 取消勾选的项不进执行契约，与 Gate1 派发范围一致。
- audit 里的 `ExecutionPlan` 降级为 plan_item 的**投影快照**，不再是独立产物；`test_dry_run_completes_five_steps` 的「不碰业务表」断言保留（新测试另验「flow 前后 plan_item 行数不变」）。

**回归**：后端 +3 例（`_load_plan_from_items` 只取启用项/排序/deps 解析、Step3 跳过 LLM 且 artifact 带 source、完整 flow 消费 plan_item 但不写业务表），全量 **201 passed / 39 skipped**；前端 +1 例（planView source 透出），全量 **431 passed**、lint 干净、build 成功。未发起真实出域 LLM 调用。

### 博弈机制第 5 项：共识度量化（2026-11-20，用户「要」= 继续推进）

> 触发：用户问「三、可借鉴点与改造决策」8 项哪些已完成 → 1/2/3/7 已完成、4/5/6/8 未完成 → 用户选「要」推进性价比最高的第 5 项（纯后端计算、无需改表）。分析见 `docs/tradingagents-comparison.md`。

**决定（不新增表/列，复用 `mission_consensus.agreement_pct`）**：
- `deliberation.py` 新增纯函数 `agreement_pct(speeches)`：口径 = `max(某 stance 票数) / 有效票数 × 100`，四舍五入取整（多数派占比）。全部同立场（含全 cond/close 的有条件共识）=100；3:3=50；2:1=67；非法/缺失 stance 不计数；空输入=0。
- `_persist` 用该函数替换原 `agreement_pct=0`（原注释「动态模式不做人工评分」）；`deliberation_generated` 审计 payload 增加 `agreement_pct`，可追溯。
- 前端零改动：`getDeliberation` 已把 `agreement_pct` 映射成 `degree`（`0→未评估`、`N→N%`），Stage02 原样展示。fixtures 的静态 `86%` 属离线基线，不受影响。

**边界/取舍**：
- 选「多数派占比」而非「极性差 / 有效表态比」：最贴合「一致比例」字面、确定性、易解释；把 cond/close 当作共识票（有条件共识也是共识），不引入额外判断。
- `0` 仍是「未评估」：历史议事行（改造前落的 `agreement_pct=0`）继续显示未评估，不假装算过；真实议事必有有效票，算得 1..100。
- 第 4/6/8 项（专职裁判结构化裁决、分阵营记忆/反思、结构化议事结论契约）仍未动，需改字段/schema，另起决策。

**回归**：后端 +2 例（纯函数多数派/分裂/取整、非法 stance 与空输入），端点断言由「未评估 / agreement_pct==0」改「100% / 100」。全量 **203 passed / 39 skipped**；前端零改动 **431 passed**、lint 干净。未发起真实出域 LLM 调用。

### 博弈机制第 4/6/8 项（2026-11-20，用户「继续推进4、6、8」）

> 触发：用户要求继续推进剩余三项。因给 `mission_consensus` 加 decision/rationale/dissent/stances 四列会违反「11 表固定、alembic check 零漂移」治理边界（A-PLAN.md:2518 明确加列需 ADR），用 ask_followup 让用户在「audit-only / 加列迁移+ADR」中拍板 → 选 **audit-only**。分析见 `docs/tradingagents-comparison.md`。

**决定（守治理边界，零迁移零漂移，实测 `alembic check` = No new upgrade operations）**：
- **第 8 项结构化契约**：`deliberation.py` 新增 Pydantic `DeliberationVerdict(decision/rationale/dissent/stances)` + 纯函数 `parse_verdict(text, fallback_text, stances)`（照搬 `mission_flow.as_model` 的 JSON 提取：去围栏/截首括号，解析失败或空 decision 时把纯文本当 decision 兜底，不中断议事）。
- **第 4 项专职裁判**：`roles/registry.py` moderator prompt 从「150 字纯文本收敛」改为「输出 strict JSON 裁决」（同步 `test_roles.py` golden）。`run()` 解析 verdict → `decision` 作 `mission_consensus.text` 展示正文（复用已有列），完整 verdict 写 `deliberation_generated.after_json`（append-only），`read()` DTO `consensus.verdict` 供刷新复原（旧数据无 verdict → None）。
- **第 6 项事后反思**：`_past_reflections(session, mission_id, topic, limit=3)` 只读历史 `deliberation_generated.after_json`，取最近 20 条含 verdict.dissent 的裁决，按 topic 2-gram 字符 Jaccard 相似度排序，注入裁判 prompt【相似历史议题的分歧教训】段；无历史/无分歧返回空串（裁判 prompt 逐字不变，兼容旧行为）。只读审计、无 RAG 依赖、无新表。
- 前端 `Stage02Deliberation.vue` 条件渲染 `verdict.rationale` / `verdict.dissent`，fixtures/旧数据无 verdict 时回落纯文本共识；`verdict` computed 从 `consensus.verdict` 取，store 无需改（整个 consensus 对象已透传）。

**边界/取舍**：
- verdict 只写 audit after_json、不落业务表列：`mission_consensus.text` 仍是唯一展示正文（=decision），结构化明细以审计为事实源，保证 11 表基线不破、`alembic check` 零漂移；代价是 verdict 不能按列查询（历史反思走审计检索，已够用）。
- 反思是「弱 prompt 注入」而非硬约束：与立场倾向同口径——模型仍自主裁决，历史分歧只作参考，避免业务意见污染产物（`rollback_reason` 同原则）。
- 第 4 项未做 TradingAgents 式「两裁判分裁方向/风险」，本项目用单裁判输出多维结构（decision/rationale/dissent/stances）等价覆盖，成本更低。

**回归**：后端 +4 例（`parse_verdict` JSON/围栏/纯文本兜底、generated 审计带 verdict、历史反思 helper 独立库隔离、端到端注入段）+ roles golden 同步，全量 **207 passed / 39 skipped**；前端 +1 例（Stage02 verdict 展示 + fixture 回落），全量 **432 passed**、lint 干净、build 成功；`alembic check` 零漂移。未发起真实出域 LLM 调用。

#### 修复：多轮议事角色数统计错误（2026-11-20，用户截图反馈）

> 触发：用户截图（3 角色 × 2 轮）显示「圆桌发言 6 条 · 6 位角色参与」，角色数被误报为 6（实为 3）。

**根因**：`_persist` 把 `consensus.role_count` 写成 `len(speeches)`（发言条数）；单轮时发言数恰好等于角色数所以一直没暴露，多轮时 3 角色×2 轮=6 条，DTO 又直接把这个值当 `meta.roles` 返回。

**决定（不动 DB schema）**：`read()` DTO 的 `meta.roles` 改为从动态段发言去重 `role_code` 得到的真实角色数（`distinct_roles or consensus.role_count` 兜底）；`role_count` 列仍存发言条数（`read()` 的 `.limit` 依赖它），语义不变、零迁移。前端展示逻辑不动（`{{ consensus.meta.roles }} 位角色参与` 自动变正确）。测试：多轮断言从 `roles==8` 改为 `roles==4`，新增精确回归「3 角色×2 轮=6 条、roles==3」。

**回归**：后端 **208 passed / 39 skipped**（+1 新回归），前端零改动 **432 passed**；`alembic check` 零漂移。

#### 日志输出格式优化（2026-11-20，用户截图「优化日志输出格式，可利用 logger_handler.py」）

> 触发：用户截图显示应用日志是一大坨嵌套 JSON（`{"level":"info","request_id":...,"event":...}`），可读性差。

**决定（不动 message 结构，只改展示层）**：
- `app/core/logging.py` 的 `mission.api` logger 换用新增 `ReadableJsonFormatter`：format 时浅拷贝 record、把 JSON message 渲染成 `key=value` 摘要（隐藏与前缀重复的 `level`），再借基类套用 `LOG_FORMAT` 前缀。输出形如 `2026-11-20 15:40:53 - mission.api - INFO - logging.py:59 - event=request_end status=200 cost_ms=30`。
- `LOG_FORMAT` 与 `utils.logger_handler.DEFAULT_LOG_FORMAT` **逐字同源**（用户要求"利用 logger_handler.py"），但**不 import 该模块**——守住 D4「议事链路不 import logger_handler（其 import 期 `os.makedirs`）」边界（test_d4:278 锁定）。
- **底层 `record.msg` 仍是原始 JSON**：`agent.llm.service` 的 `llm_call_done`、`test_b10` 的 `json.loads` 断言、`test_advance_observability` 的 request_id 对账全部不受影响；`llm_call_done` 走同一 logger，自动变可读，service.py 零改动。
- uvicorn 自带 access log 不在应用 logger 管辖内，未改（运行配置层，非本次范围）。

**回归**：后端 +2 例（可读摘要 key=value / formatter 不改底层 msg），全量 **210 passed / 39 skipped**；无前端改动；`alembic check` 零漂移、编译与 lint 干净。

#### 修复：执行人设错配「派发·数据 / 产出法务」（2026-11-20，用户截图反馈）

> 触发：用户截图显示任务 P2「数据探索」、标签「派发 · 数据」，但 AI 产出正文是「内部法务工作底稿」。

**根因**：任务卡标签读 `plan_item.agent`（data），但 `/advance` 真实执行的人设按 `REAL_MAP[P<n>]` 硬编码（P2→counsel + senior_counsel.txt）。两条链路互不相通——改了 agent/title 不影响执行人设。法务人设 prompt 又明确要求输出「内部工作底稿」，于是数据任务产出了法务底稿。P1 同类错配（拿产品经理人设）。

**决定（守治理边界，零 schema/API 变更）**：
- `execution_service.py` 新增 `AGENT_PROMPT_MAP`（5 类 agent → 人设：research→researcher、eng→engineer、legal→counsel、content→productor、data→data_analyst）与 `_resolve_agent(agent, code)`（优先 agent，缺失/未知回退 `LEGACY_REAL_MAP[P<n>]`；`REAL_MAP` 保留为别名兼容）。
- `_execution_prompt(mission, code, agent)`、`_run_real_task(..., agent)`、`advance` 循环统一改为按 `pi.agent` 选人设；P5 的「只产 draft / review 80」业务约束仍按 code 保留。
- `advance` 触发条件放宽：有 agent 映射即可执行（不再要求 code ∈ P1–P5），支持非 P<n> code 的新计划。
- 标签来源（plan_item.agent）与执行人设来源统一到同一字段，消除错配。

**边界**：plan_item.agent 有 CHECK 限定 5 枚举且 NOT NULL，DB 层不存在「无 agent」数据；`_resolve_agent` 的缺失/未知兜底是纯防御分支（单测覆盖，不走 DB）。

**回归**：后端 +2 例（P2 agent=data 走 data_analyst 且不含法务、_resolve_agent 五类映射与兜底），全量 **212 passed / 39 skipped**；`alembic check` 零漂移、lint 干净。未发起真实出域调用。

#### 修复：执行中仍可从顶部跳到阶段 5（2026-11-20，用户截图反馈）

> 触发：用户截图显示阶段 4「编排执行」整体进度 12%、已收敛 0/2，但顶部阶段轨道的阶段 5「结果交付」仍呈可点状态。用户要求「第四阶段还在执行中，不要着急跳至第五阶段」。

**根因**：`StageRail` 按钮与 `engine.applyAction('goto')` 的门禁只看 `n <= maxStage`。截图 `maxStage=5`（曾到达过），所以阶段 5 可点——`maxStage` 表示「曾到达」而非「已收敛」。正常路径的「进入结果交付」按钮（OrchestratorHeader）已有 `allSettled` 门禁且 `to-deliver` 动作也有守卫，但顶部 `goto` 绕过了这两道关。

**决定（纯前端，零后端/DB 变更）**：
- `engine.js` 新增统一守卫 `canEnterDelivery(s) = allSettled(s) && !gateOpen`；`to-deliver` 与 `goto(5)` 共用，杜绝口径分叉。`goto` 前跳 5 未通过时不再改 stage，并回 toast「执行尚未完成（或 Gate 2 待审批），请先完成全部任务再进入结果交付」（程序化 dispatch 也被挡，不只是 UI 置灰）。
- `StageRail.vue`：阶段 5 在 `s.id !== store.stage` 且 `(!allSettled || gateOpen)` 时 disabled + `is-locked`（视觉与议事门禁一致）。当前正处于阶段 5 时不受此限（允许停留）。
- 收敛完成（allSettled=true 且 gate 关闭）后阶段 5 自动解锁，无需重跑。

**回归**：前端 +4 例（engine：执行中 goto 5 被拦且 toast、Gate 待批被拦、收敛后放行；StageRail：12% 时阶段 5 禁用且 locked、Gate 待批锁定），全量 **436 passed**、lint 干净、build 成功；后端零改动。

#### 修复：产出物清单与实际计划不符（2026-11-20，用户截图反馈）

> 触发：用户截图（Stage05 结果交付页）显示右侧「议题概览·保留计划 2 项」，但「产出物清单」列了 5 项（原始 P1–P5），顶部达成度「100% 5/5 完成」，且每项右侧是一大段未格式化的原始 JSON。

**根因**：`flowDeliveryView` 读 `flowSteps[4].artifact`（Step4 按 `plan_item.is_on=1` 全量派发的 5 项，且可能是 confirm 前的旧产物），而「保留计划 2 项」读 `store.activePlan`（按已确认 `task_runtime` 的 `on` 集）。两个事实源口径错位：`is_on=1` 全量 vs 已确认派发。产出物右侧原始 JSON 是 `answerView` 把整段 JSON 当 markdown 文本块的 headline。

**决定（纯前端展示层，零后端/DB 变更）**：
- `flowDeliveryView(flowSteps, confirmedCodes)` 新增第二参：store getter `flowDelivery` 传 `E.activePlan(s).map(p => p.id)`（已确认 2 项），对 Step4 tasks 过滤后**重算** `total/doneCount/achievement/unfinished/deliverables`（不能用旧 summary 的 5/5）。不传 codes 时保持旧行为（兼容测试）；code 体系不一致（plan 用 P<n>、artifact 用 T<n>）导致过滤为空时回退全量，避免误显示 0 项。
- `answerView` 识别整段 JSON（`/^\s*[{[]/` + `JSON.parse`），提取 `title/decision/summary/headline/conclusion/result` 等人话字段做 headline，不再展示带转义的原始 JSON；`deliverables.headline` 兜底用 `statusLabel`，避免与 title 重合被清空后右侧空白。
- 不重跑 Step4：直接从展示层按已确认 codes 对齐，历史议题（旧 artifact 5 项）刷新即正确。

**回归**：前端 +3 例（按 codes 过滤产出物/达成度、code 不一致回退、JSON answer 提取 title 且不含 task_id），全量 **439 passed**、lint 干净、build 成功；后端零改动。

##### 追加：嵌套 JSON answer 的友好展示（同日，用户「内容展示要友好些」）

> 触发：产出物清单过滤修正后用户截图仍显示右侧一大段原始 JSON（`{"task": {"id":"P1","title":...,"status":...,"mode":...}}`）——上一轮 JSON 识别只查顶层字段，对 `{task:{...}}` 嵌套结构失效。

**决定**：`answerView` 的 JSON 分支增强：
- 识别常见容器 key（`task/result/output/data/answer`），深入一层取字段。
- `status` 仅在描述性长文本（>=8 字、含中文/标点、非 `^[a-z0-9_]+$` 技术值、非 done/failed 等枚举）时优先——截图里取到「完成初稿调研，但产品化受合规边界未通过限制」；否则按 `decision/summary/conclusion/headline/result/title` 顺序取（跳过 `read_only_analysis` 这类技术值）。
- 解析成功但无合适字段时用占位「结构化产出」，**绝不把 JSON 原文当 headline**。

**回归**：前端 +1 例（嵌套 `{task:{...}}` 取 status 描述、不含 `{`/`task`、枚举 status 不显示），全量 **440 passed**、lint 干净、build 成功；后端零改动。

#### 链路打通第三步：Step2 议事同源前置（2026-11-20，用户「5 步编排内容为何跟顶部不一样」→ 选「同源并前置」）

> 触发：用户截图发现编排面板 Step2 展开是「竞品调研 5 要点」，与顶部「专家议事」页内容不同。根因：两处从生成到存储到展示完全独立——顶部读 `deliberation.run()` 写的 `discussion_item`/`mission_consensus` 表；Step2 是 `_step_deliberation()` 另起 3 次 LLM（调研/合规/技术）、只写 `audit_log` artifact，压根没有议事字段。「语义映射 start→2」把调研步叫成议事，标签误导。前两步打通只做了 Step3 prompt 注入 D4、plan_item 统一，均未让 Step2 携带议事内容。

**决定（守 audit-only / 零 schema，用户选「同源并前置」）**：
- `mission_flow.py` 新增 `_load_d4_deliberation(session, mission_id)`：**复用 `deliberation.read()`** 读取 D4 结构化议事（discussion/consensus/verdict），不重写解析；`source != 'dynamic'`（无真实议事）返回 None。读取失败静默回退，不阻断编排。
- `_step_deliberation` 的 artifact 增 `"deliberation": {source, discussion, consensus}`，与 research/compliance/tech 并存；无 D4 时不追加（旧行为不变）。Step3 仍消费 state 里的 research/compliance（本改动不动其输入）。
- 前端 `deliberationView` 增 `hasDeliberation/discussion/consensus`（字段口径与 `deliberation.read()` DTO 逐字一致），无议事时回退调研展示；`App.vue` Step2 模板把「圆桌议事」（发言 stance、共识、裁决理由/分歧）**置顶**，「调研/合规/技术评估」折叠为 `<details>`。引入 `roleName` 让角色显示中文名。

**边界**：history 议题（无 D4 数据）Step2 不追加 deliberation、前端回退旧展示，不白屏；两处同源是「D4 表 → Step2 artifact → 编排面板」单向读取，不写业务表、`alembic check` 零漂移。

**回归**：后端 +1 例（Step2 有/无 D4 时 artifact 的 deliberation 字段），全量 **213 passed / 39 skipped**；前端 +2 例（deliberationView 读议事字段、无议事回退），全量 **442 passed**、lint 干净、build 成功。未发起真实出域 LLM 调用。

#### 修复：Step4 编排执行卡片裸显截断 JSON（2026-11-20，用户「展示内容要优化友好些」）

> 触发：用户截图 Step4「Mission 派发追踪」卡片，P1/P2 摘要行直接显示一大段 `{"task_id":...,"decision":...}` 原始 JSON（末尾带 `…` 截断）。

**根因**：后端 `mission_flow.py` 把子任务 answer 截断到 `[:500]` 写 audit artifact——截断点常在 JSON 值中间，导致 JSON **不合法**（无闭合引号）。`answerView` 的 `JSON.parse` 失败后回落 markdown 解析，整段 JSON 成了 headline；即使 JSON 分支的兜底也已覆盖，但截断 JSON 走的是 catch。

**决定（纯前端展示层，零后端/DB 变更）**：`answerView` 的 JSON catch 分支不再回落 markdown，改用宽松正则 `/"([a-zA-Z_]+)"\s*:\s*"([^",}]{2,})/g` 从残缺 JSON 抠字段（**不要求尾部闭合引号**，遇到 `,`/`}`/字符串末尾即止）：
- headline 按 `decision/summary/conclusion/status/title` 优先取人话字段；抠不到用占位「结构化产出」。
- bodyBlocks 按字段逐行呈现（排除已作 headline 的字段，避免重复），展开态不再空白。
- 绝不把 JSON 原文当 headline（`:384` 模板的 `v-else-if="t.answer"` 兜底也不再被触发）。

**边界**：合法 JSON 仍走 `JSON.parse` 分支（嵌套容器/字段智能提取，见上一条登记），不受影响；非 JSON 的 markdown answer 照旧走 parseMdBlocks。

**回归**：前端 +1 例（截断 JSON 取 decision 做 headline、不含 `{`/`task_id`、正文按字段呈现），全量 **443 passed**、lint 干净、build 成功；后端零改动。

#### 修复：执行页「查看 AI 产出正文」裸显 markdown/JSON（2026-11-20，用户「同理这部分的内容展示，也需要优化」）

> 触发：用户截图执行页 `TaskRow` 展开「查看 AI 产出正文」，直接 `<pre>{{ task.answer }}</pre>` 倾倒子 Agent 原文：`##` 标题、`|---|` 表格分隔线、`**加粗**` 与 JSON 转义串一览无余。

**根因**：执行页与 Step4 编排面板是两条展示链路；Step4 已通过 `answerView` 归一为 headline/blocks/tables，TaskRow 仍直绑原始字符串，没有复用展示模型。

**决定（纯前端展示层，零后端/DB 变更）**：
- `answerView` 导出并新增 `isJson` 标记：合法 JSON / 截断 JSON 都给人话 headline，截断 JSON 另按字段给可读块；markdown 仍由 `parseMdBlocks`/`_scanTables` 拆块。
- `TaskRow.vue` 用 `computed(() => answerView(task.answer))` 替代 `<pre>`，按 `h/p/hr/ul/ol/table` 渲染；JSON 摘要用 `.answer-lead` 与字段块并存，markdown 首块按原层级渲染不重复。
- `markdownView` 作为通用 markdown 入口（技术评估与执行页共用），保留 `max-height:220px` 滚动与插值转义（禁 v-html）。

**边界**：不写业务表、不改 schema、不篡改 audit/answer 原文；旧数据（纯文本/无 answer）继续可用。

**回归**：前端 +4 例（markdown 标题/加粗/表格不裸显、JSON 抽字段、截断 JSON headline+字段、`markdownView` 通用入口），全量 **447 passed**、lint 干净（0 error / 0 warning）、build 成功；后端零改动。

#### 修复：5 步编排面板「本地流程结果」仍裸显 markdown（2026-11-20，用户「5步执行里的内容展示还未优化」）

> 触发：用户截图 5 步编排面板 Step4「本地流程结果（非编排产物）」，`P1 查看 AI 产出正文` 展开后仍是 `## 0、一句话结论`、`| 结论 | 数据依据 |` 原文。

**根因**：编排面板里存在**第三处**正文展示——`App.vue` 的 `localViews[n].kind === 'dispatch'` 用 `<pre>{{ t.answer }}</pre>` 直绑本地 `task_runtime.answer`。上一轮只改了执行页 `TaskRow.vue` 与 Step4 编排产物卡片，未覆盖这条「本地引擎结果」链路（截图明确标注「非编排产物」）。

**决定（纯前端展示层，零后端/DB 变更）**：
- `localFlowResult.js` 在派生 Step4 任务时调用同一个 `answerView`，给每个任务补 `headline/blocks/bodyBlocks/tables/isJson`，原始 `answer` 字段保留兼容。
- `App.vue` 本地执行正文把 `<pre>` 换成 `.local-answer-body` + 标题/段落/加粗/列表/表格结构化渲染；JSON 摘要与字段块并存，markdown 首块按原层级展示。沿用 `.flow-view-md-*` / `.flow-view-table` 既有样式，保留 `max-height:220px` 滚动。

**边界**：flow 产物仍优先（`localStepResult` 对已有产物的步返回 null），本地视图只补展示模型；不写业务表、不改 schema、不改状态机与 guard 边界。

**回归**：前端 +3 例（本地视图 markdown 块/表格/加粗归一、JSON headline、App 面板 DOM 不含 `##`/`|---|`），全量 **449 passed**、lint 干净（0 error / 0 warning）、build 成功；后端零改动。

#### 可行性评估：Mission（PraisonAI）接管议题对话与全流程编排（2026-11-21，用户提出改造设想）

> 触发：用户设想“Mission 与用户多轮聊议题（grill-me）→ 用户确认 → 拉专家圆桌（可行性/风险/成本）→ 二次确认 → 规划 plan.md 并分派执行 → 专家汇报 → 汇总反馈”，要求先做技术方案分析并沉淀报告。

**产出**：`docs/feasibility-main-agent-chat-orchestration.md`（评估稿，非 ADR）。

**核心判断**：可行，但不能替换式改造。底座已具备约 60%（PraisonAI 多轮对话、`Discussion` 圆桌、D4 授权票据、`plan_item` 事实源、执行分派与验收）；缺口集中在会话层、两轮确认语义、`plan.md` 投影、专家汇报回灌。建议坚持六条边界：5 阶段不变、11 表不变、零列变更、audit-only 载体、guard 不绕过、`plan_item` 唯一事实源。

**待拍板**：会话是否跨刷新复原（建议走 `audit_log`）、grill-me 是否可插拔、是否新增成本角色码（建议复用既有角色）、`plan.md` 是否落真实文件（建议审计投影为准）、两轮确认是否复用 `gate_approval`（建议不复用避免 CHECK 迁移）、一期用 `Discussion` 还是 hierarchical `AgentTeam`（建议前者）、D4 是否继续写业务表（沿用现状需确认）。

**边界**：本次只产出分析报告，未改任何代码/配置/schema；`alembic check` 与全量测试不受影响。

#### 安装：workbuddy grill-me 技能接入 PraisonAI（2026-11-21，用户「把 skill grill-me 安装过来供 praisonai 调用」）

> 触发：用户提供 `agent/tools/wechat_publisher.py` 作为适配范式，要求把 workbuddy 下的 `grill-me` 技能安装进项目供 PraisonAI 调用。

**发现**：`~/.workbuddy/skills/grill-me` 只是入口别名（SKILL.md 仅一行 `Call the Skill tool with "grilling"`），真正访谈引擎是同级 `grilling` 技能；两者均为纯提示词，无脚本。PraisonAI 没有 Skill 工具，不能原样执行那行调用。

**决定（参照 wechat_publisher 的 callable 适配范式，零 schema/零迁移）**：
- 原样 vendored 到 `backend/agent/skills/grill-me/` 与 `backend/agent/skills/grilling/`（SKILL.md + agents/openai.yaml），保留来源可追溯。
- 新增 `backend/agent/tools/grill_me.py`：`load_grill_me_skill()` 把 alias 解析为内置 grilling 引擎（不透出失效的 Skill 调用），可作Mission instructions；`grill_me_round(topic, settled, last_answers, round_index)` 返回本轮 design tree / frontier 状态包，由Mission 自己生成问题。**工具不额外发起 LLM、不跑子进程**，保持 dry_run 总闸与逐项授权边界。
- `agent_factory.py` 挂载 `main_agent`：instructions 注入技能协议，tools = `grill_me_round / rag_summarize / web_search`（后两者供技能“事实自己查”）。未接入 chat 会话层，本轮只完成“技能可调用”。
- 同步更新 `docs/feasibility-main-agent-chat-orchestration.md`：grill-me 从缺口改为已安装，纠正“每轮只问一个问题”的旧描述（引擎要求一次问完整个 frontier）。

**边界**：不新增表/列、不改 guard/gate、`audit_log` 与授权口径不变；未发起真实出域 LLM 调用。

**回归**：新增 `backend/tests/test_grill_me_tool.py` +5 例；后端全量 **218 passed / 39 skipped**（+5），`py_compile` 通过。冒烟 `import agent.factory` 因当前系统 Python 未安装可选依赖 `praisonaiagents` 无法执行，改用 AST 静态确认 `main_agent` 已定义、`grill_me_round` 已挂载、协议已注入；依赖齐备的环境可直接导入。

#### 拍板：Mission 改造 7 项决策中的 1–6 项（2026-11-21，用户「前面6个问题按建议来」）

> 触发：用户对 `docs/feasibility-main-agent-chat-orchestration.md` 第 9 节 7 个待拍板问题答复“前面 6 个按建议来，最后一个没看懂”。

**已定（1–6）**：
1. 会话必须跨刷新/重启复原 → 走 `audit_log` 回放。
2. grill-me 一期保持 vendored 技能 + callable 工具适配器，不做技能注册中心。
3. 不新增“成本管控官”角色码 → 可行性/风险/成本由既有 `engineer` / `counsel` / `data_analyst`（或 `pm`）经 prompt 注入承载。
4. `plan.md` 以审计投影为事实，真实文件仅作版本化快照。
5. 两轮确认不复用 `gate_approval`（避免 CHECK 迁移）→ `audit_log` + `event_log` 派生状态。
6. 专家组织一期用 `Discussion` 保审计，hierarchical `AgentTeam` 二期再评估。

**第 7 项**：已向用户解释“问的是圆桌发言/共识是否沿用 D4 现有 `discussion_item` / `mission_consensus` 业务表，还是严格只写审计”，建议沿用现状（这两表是既有先例，verdict 与两轮确认仍写 `audit_log`；严格只写审计需改写 `deliberation.read()` 与 Stage02，放二期）。报告第 9 节已标“待确认”，未擅自替用户拍板。

**边界**：本次仅登记决策，不改代码/配置/schema；`alembic check` 与全量测试不受影响。

#### 拍板：第 7 项——圆桌业务表写入口径（2026-11-21，用户「圆桌继续写 discussion_item / mission_consensus 业务表」）

> 触发：用户确认第 7 项决策，7 项待拍板问题至此全部闭环。

**决定**：Mission 圆桌沿用现有 D4 写入口径——发言写 `discussion_item`、共识写 `mission_consensus`；结构化裁决 verdict 与两轮确认事件写 `audit_log`，进度事件写 `event_log`。不新增表/列，`alembic check` 零漂移不变。

**理由**：这是已有先例而非新开写业务表的口子；前端 Stage02、编排 Step2 artifact、`plan_service` 上下文都依赖 `deliberation.read()`，沿用可保住同源链；“严格只写审计”需改写读取链与前端，放二期评估。

**边界**：本次仅登记决策，不改代码/配置/schema；改造方案 7 项决策全部确定，可进入 P1 详细设计。

#### 产出：P1 详细设计文档（2026-11-21，用户「推进方案设计」）

**产出**：`docs/design-main-agent-chat-orchestration.md`；可行性报告第 10 节已加互链。

**核心设计决定**：
- **生产链路与实验入口分层**：`agent_factory.main_agent` 仅作 CLI/评测挂载（含联网/发布工具与默认模型），生产新增 `agent/runtime/chat_agent.py`，只依赖 `contracts / guard / llm.service` 与 `grill_me` 工具，沿用 `RunSpec → guard.check → LLMService.invoke_with_usage` 单一出域。`grill_me_round()` 由 Python 直接调用并把状态包拼进 prompt，不让Mission 获得额外 tool-calling 出域路径。
- **chat 专用授权 scope**：新增 `SideEffect.CHAT`（Python 枚举，零 DB 变更）与 `guard.check()` 对称分支；`chat_authorized / consumed / revoked` 全落现有 `audit_log(target_type='mission_chat')`，TTL 1800s，不连带 deliberation/execution/publish/notify；live 放行仍按 B10 同规格签字，dry_run 默认。
- **状态全派生不新增列**：两轮确认、plan 版本由 audit 事件现算；`plan_item` 唯一事实源，`plan.md` 为审计投影（hash 去重、版本化，文件仅可选快照）。
- **D4 最小扩展**：`DeliberationRunIn.context` + `run(context=...)` 注入 TopicBrief 与可行性/风险/成本三维度；不传时旧行为逐字不变；沿用第 7 项已定的业务表写入口径。
- **汇报事件双路径**：`execution_service.advance` 与 `mission_flow._dispatch_tasks` 都写 `progress_report`，全收敛后复用 runner 出 `execution_summary`。

**边界**：本轮只出设计文档，未改任何代码/配置/schema，`alembic check` 与全量测试基线不受影响；实施按 P1.1–P1.7 拆分（估算 21–29 人日）。

#### 决策变更：去掉“不能出域”约束（2026-11-21，用户「把不能出域的约束去掉」）

> 触发：用户要求去掉 P1 设计里对Mission 对话链路的“不能真实出域”限制。本条**覆盖**前面登记中的 chat 票据 / B10 live 签字 / dry_run 默认口径（历史登记不改写，按 append-only 决策流水处理）。

**新决定**：
- Mission 对话、圆桌结论摘要、执行汇总等 LLM 调用**默认 `RunMode.LIVE` 真实出域**；不再新增 `SideEffect.CHAT`、不再签发 `chat_authorized / consumed / revoked` 票据、不再等待 B10 live 签字，`AGENT_LIVE_ENABLED` 不作为本链路前置。
- 仍然统一走 `agent/llm/service.py` 的 `LLMService.invoke_with_usage()`，保留 token 采集、单次摘要日志、错误脱敏与重试；不新开第二条出域路径。
- 仅放开 LLM 推理。`publish` / `notify` / `execution` 副作用仍走既有 guard / gate 票据；D4 议事与任务执行授权口径不变。
- `dry_run` 保留为可选测试模式（`ChatTurnIn.mode` 默认 `live`），用于 E2E 重放，不再是默认值。

**文档同步**：`design-main-agent-chat-orchestration.md` 第 1.2 / 2 / 3 / 4.2 / 4.3 / 6 / 7 / 8 / 9 节已按新口径改写；`feasibility-main-agent-chat-orchestration.md` 第 4.3 / 8 / 非功能验收已同步；`agent/tools/grill_me.py` 文档串已同步。

**边界**：本轮只改文档与工具注释，不改运行时代码/配置/schema；`alembic check` 与全量测试基线不受影响。真实出域费用从“另计”变默认发生，需在 P1.1 评估轮次/token 护栏。

#### 落地：P1 Mission 对话与全流程编排（2026-11-21，用户「开始落地开发」）

> 触发：按 `docs/design-main-agent-chat-orchestration.md` 实施 P1.1–P1.5，零新增表/列。

**后端**：新增 `app/schemas/chat.py`、`app/repositories/chat_repo.py`、`agent/runtime/chat_agent.py`、`app/services/chat_service.py`、`app/services/plan_projection_service.py`、`app/services/progress_report_service.py`、`app/api/v1/chat.py`（chat/GET chat/intake confirm/deliberation summary+confirm/plan.md GET+generate/execution summary 共 7 路由），并在 `app/main.py` 注册。`chat_agent` 默认 `RunMode.LIVE` 经 LLMService 出域，不 import `agent_factory`、不新增 guard 授权分支。`execution_service.advance` 与 `mission_flow._dispatch_tasks` 双路径接入 `progress_report`。

**前端**：新增 `components/chat/AgentChat.vue`；`services/repository.js` 加 8 个方法（含 LocalFixtureAdapter 空态）；`stores/mission.js` 加展示层 state/getters/actions 与两轮派生门（仅在已有会话时生效，旧离线链路兼容）；Stage01/02/03/05 分别接入需求访谈、结论确认、plan.md 只读结构化查看、Mission 最终汇总。

**审计口径**：会话/确认/汇报/汇总/plan.md 全部落既有 `audit_log`（只 INSERT）与 `event_log`；确认状态由事件派生，`plan_item` 仍是计划唯一事实源；圆桌沿用 `discussion_item` / `mission_consensus` 业务表（第 7 项决策）。

**回归**：后端全量 **229 passed / 42 skipped**（+11 新例：`test_chat_api` 6、`test_progress_report` 2、`test_grill_me_tool` 5 中含历史）；前端全量 **453 passed**（+4 `chat.spec.js`），`lint` 0 error / 0 warning，`build` 成功；`alembic check` 无新升级操作（零漂移）。同步更新 `docs/design.md` 组件映射 21→22、`components.spec.js` 组件清单断言；修正审计 `target_type` 误写入 `after_json` 的问题（plan/confirm/progress 三类）。

**边界**：真实出域费用默认发生；第 9 节 5 个开放项仍待评估（token 护栏 / 压缩策略 / 文件快照 / 事件展开 / 失败提示）。本次无 schema 变更。

#### 优化：Mission 访谈窗口按 uni-stockweb chat 范式重做（2026-11-21，用户提供截图与参考文件）

> 触发：用户截图当前对话区内容被截断、输入区与气泡样式不佳，要求参考 `/Users/joe/Documents/HBuilderProjects/uni-stockweb/src/views/chat/Index.vue` 实现。

**决定（纯前端展示层，零 schema）**：`AgentChat.vue` 按参考页范式重写——欢迎页 + 快捷提问、左右气泡与头像、markdown 结构化正文、消息变化自动滚底、自适应 textarea + 圆形发送按钮、loading 三点、复制动作、需求简报确认卡内嵌消息流。仍复用 `answerView` 与 store 的 `sendChat / confirmIntake` 接口，不改后端契约。

**回归**：新增 1 例组件测试（欢迎页/快捷提问/左右气泡/markdown 块），前端全量 **454 passed**，`lint` 0 error / 0 warning，`build` 成功；后端不受影响。

#### 搬入：uni-stockweb chat 完整三段式工作区（2026-11-21，用户「把对话框和整体样式都搬到 mission 项目里来」）

> 触发：用户给出 uni-stockweb `/chat` 页面截图，要求把对话框与整体样式完整搬到 mission，而非只改聊天卡片。

**决定（纯前端，零 schema）**：通过顶栏新增「AI 助手」Tab（`topView='chat'`）进入独立工作区，不引入 vue-router，不改动五阶段工作台：
- 新增 `components/chat/ChatWorkspace.vue`：深色工作栏（复用顶栏视图切换：当前议题/历史提案/待我处理/AI 助手）+ 会话列表（单条当前议题会话，显示话题与末条预览）+ 聊天主区（面包屑 + `AgentChat workspace`）。
- `AgentChat.vue` 加 `workspace` prop：工作区模式下铺满高度、隐去卡片头、使用参考页的浅灰底 / 绿色品牌气泡 / 红色发送按钮；非工作区（Stage01 内嵌）样式保持不变。
- `TopBar.vue` 加第 4 个 Tab 与助手态上下文；`App.vue` 在 `chat` 视图渲染工作区并从原 `workbench` 条件中排除；`setTopView` 允许 `chat` 且进入时回放会话。

**边界**：会话事实源仍是服务端 `audit_log`；没有伪造多会话/历史消息，会话列表只映射当前议题；五阶段工作台与其他顶栏视图不受影响。

**回归**：新增 1 例 App 工作区布局测试；更新组件清单 22→23（design.md 映射同步）；前端全量 **455 passed**，`lint` 0 error / 0 warning，`build` 成功；后端不受影响。

#### 页面布局：App 级深色左侧栏（2026-11-21，用户「页面布局参考左侧栏排布」）

> 触发：用户给出 uni-stockweb `/chat` 截图，要求 mission 的整体页面布局也采用左侧深色栏排布，而非只在聊天工作区内出现。

**决定（纯前端，零 schema）**：新增 `components/layout/AppSidebar.vue` 作为 App 级主导航，深色栏宽 176px、品牌头 + 7 项菜单 + 版本脚，参照截图排布；菜单映射真实动作：当前议题（topView=mission）、需求访谈/专家议事/计划确认/执行落地/结果交付（dispatch goto 对应 stage）、AI 助手（topView=chat）。`App.vue` 结构改为 `app-body > AppSidebar + app-main`，原有 TopBar/阶段轨道/工作台/编排面板全部移入 `app-main`；顶栏品牌在 App 作用域隐藏，避免与侧栏重复；`ChatWorkspace.vue` 删除自身重复的深色栏，只保留会话列表 + 聊天主区。

**边界**：不引入路由、不改五阶段状态机与 gate；历史提案/待我处理仍在顶栏 Tab；侧栏阶段跳转仍走 `dispatch('goto')` 原门禁。

**回归**：更新组件清单 23→24（design.md 映射同步）、聊天视图测试改为断言全局 `.app-sidebar`；前端全量 **455 passed**，`lint` 0 error / 0 warning，`build` 成功；后端不受影响。

#### AI 助手视图功能补齐：红框隐藏 + 图片 + 侧栏折叠（2026-11-21，用户「红框内容的去掉，同时复刻 uni-stockweb chat 页的所有功能包括发送，支持图片，支持侧边栏隐藏等」）

> 触发：用户给出截图，要求去掉 AI 助手视图顶部的阶段轨道 / 模式控件 / 编排面板（红框区），并补齐 uni-stockweb `/chat` 的发送、图片、侧栏隐藏等能力。

**决定（零新增表/列）**：
- `App.vue`：`chat` 视图不再渲染 `StageRail` / `ModeBar` / `flow-panel`（与 history/review 用同一排除列表）。
- 图片：`backend/app/schemas/chat.py` 的 `ChatTurnIn` / `ChatMessage` 增加 `image`（data URL，≤ 4,000,000 字符）；`chat_service` 写入 `audit_log.after_json.image` 并在回放时带回，prompt 只透传 `has_image` 标记、不把图像内容送模型。前端 `AgentChat.vue` 增加图片上传 / 预览 / 移除、消息内图片与点击放大；`sendChat(message, image, signal)` 经 repository 传后端。图片上限对齐后端：文件 ≤ 2MB、data URL ≤ 4,000,000 字符双重校验（原 5MB 会产生约 700 万字符 data URL，触发后端 422）。
- 侧栏折叠：`AppSidebar.vue`（全局主导航）与 `ChatWorkspace.vue`（会话栏）各自支持收起 / 展开。
- `AgentChat.vue` 另补：停止（AbortController）、错误重试、复制 / 有用 / 无用反馈与点踩原因弹窗、`0 / 2000` 字数限制；`repository.js` 的 `sendChat(id, payload, signal)` 支持中止信号。

**边界**：图片仍只落既有 `audit_log.after_json`，不新增表 / 列；不改 `plan_item` 唯一事实源及其他副作用门禁；默认 live 真实出域口径不变，`dry_run` 仍仅测试开关。

**回归**：后端 **230 passed, 42 skipped**（新增 1 例图片持久化测试）；前端 **456 passed**（新增图片渲染 / 预览、红框隐藏、侧栏折叠断言；修复折叠测试点击后未 `await` 的时序问题）；`lint` 0 error / 0 warning；`build` 成功。

#### 对话发送即时反馈：用户消息乐观上屏 + 等待态（2026-11-21，用户「对话时，用户发出去，立马有显示，等待回答」）

> 触发：当前发送后要等后端返回、用户消息才随 `chatMessages` 出现，期间停留欢迎页，缺少即时反馈。

**决定（纯前端展示层，零 schema）**：`AgentChat.vue` 新增 `pendingMessages` 与 `visibleMessages = [...chatMessages, ...pendingMessages]`；`submit()` 在调用 `store.sendChat` 前先把用户气泡入列并滚底，左侧等待气泡补「正在思考…」文案；后端回放成功到达后清空乐观消息、由真实消息接管，失败 / 中止时保留用户气泡供重试。欢迎页与消息列表判定统一改用 `visibleMessages`，避免首条发送时仍停在欢迎页。

**边界**：乐观消息仅在组件展示层，事实源仍是服务端 `audit_log`；成功回放整体覆盖，不会出现重复气泡；不改 store 契约与后端接口。

**回归**：前端 **457 passed**（新增 1 例「即时上屏 → 等待态 → 后端接管」测试）；`lint` 0 error / 0 warning；`build` 成功；后端不受影响。

#### 修复：聊天发送快捷键范围异常（2026-11-21，用户要求对照 uni-stockweb 复核）

> 触发：对照 `uni-stockweb/src/views/chat/Index.vue` 的 `@keydown.enter.prevent="handleEnter"` 复核，发现 mission 用 `@keydown="handleEnter"` 监听全部按键，`handleEnter` 内又无条件 `e.preventDefault()`。

**问题**：任意非 Shift 按键（含普通字符、方向键、退格、Tab）都被阻止默认行为，导致输入框难以正常打字编辑；且只要有正文，敲任意键都会误触发 `submit()` 发送。

**决定（纯前端）**：模板改为 `@keydown.enter="handleEnter"`，仅 Enter 进入处理；`handleEnter` 中 Shift+Enter 与输入法合成态（`e.isComposing`）直接 return 放行换行、不误发，普通 Enter 才 `preventDefault()` 并发送。比参考页更稳妥：参考页的 `.prevent` 会连 Shift+Enter 一并阻止，mission 让换行真正可用。

**回归**：前端 **458 passed**（新增快捷键用例：Shift+Enter / 合成态 / 普通键不发送、Enter 发送且 `defaultPrevented=true`）；`lint` 0 error / 0 warning；`build` 成功；后端不受影响。

#### 修复：需求未聊透就弹出确认卡（2026-11-21，用户「需求尚未聊完，为什么就有确认卡片了？」）

> 触发：截图显示Mission 仍在追问 Q1/Q2/Q3，却同时出现「需求简报 · 待你确认」卡，且 goals 为空。

**根因**：模型过早输出带 `readiness:true` 的 `<<TOPIC_BRIEF>>` 标记；后端 `parse_brief()` 只校验 `topic` + `readiness`，把空壳简报落为 `intake_brief` 审计；前端确认卡只看 `chatBrief` 是否存在。

**决定**：
- 后端：`chat_agent.brief_is_ready()` 增加完成度硬校验——`open_questions` 必须为空、`goals` 至少一条非空；`parse_brief()` 与 `confirm_intake()` 复用该规则（后者拒绝返回 422），避免绕过 API 确认空壳简报。prompt 同步写明仅在 frontier 为空、目标明确时才允许输出简报标记。
- 前端：store 新增 `canConfirmIntake` getter（同规则）；确认卡渲染与 `confirmIntake()` 均改用它，旧审计里的空壳简报即使回放出来也不再显示卡片。

**边界**：不满足条件的简报只丢弃结构化标记、保留模型人话正文继续追问；不改审计 append-only 与既有 schema。

**回归**：后端 **235 passed / 42 skipped**，前端 **459 passed**，`lint` 0 error / 0 warning，`build` 成功。

#### 修复：元问题答非所问（2026-11-21，用户「对话模型是否有异常，答非所问的」）

> 触发：用户问「你是什么模型？」，Mission 却继续输出 Q6/Q7 的 frontier 追问。

**根因**：不是模型能力异常，而是 prompt 协议设计缺陷（与空壳 brief 同源）。`build_prompt` 输出约定强制「每轮都按 grill-me 输出 frontier 问题」，没有分支判断本轮消息是否在配合访谈；元问题/跑题被机械当成"对上一轮的回答"，模型于是重算 frontier 继续追问。grilling 技能协议也无离题处理条款，且 prompt 无身份口径。

**决定（后端 prompt 层）**：
- `build_prompt` 新增 `model_name` 参数与「最高优先级 · 先判别本轮消息意图」前置段：先区分 A 配合访谈 / B 非访谈（身份、模型、能力、闲聊、跑题、求助等）；B 类必须先直接回答本轮消息本身，本轮严禁输出 frontier 问题与 `<<TOPIC_BRIEF>>`，身份类如实说明。输出约定改为"仅 A 类适用"。
- `chat_service.chat()` 用 `llm_service.describe().get("model")` 注入真实模型名（当前 `.env.example` 为 `deepseek-v4-pro-0813`），拿不到时留空由模型如实作答、不编造；整段 try/except 不阻断对话。
- 如实登记：底层 `invoke_with_usage` 把整段 prompt 作为单一字符串传入（无 system/user 分离），故采用"最高优先级前置段 + 明确禁用"的写法，未改调用链。

**边界**：不改模型、不改调用链、不改审计；仅补 prompt 意图判别指令与身份口径。模型对指令的遵从度依赖底层模型，本次为提示词层修正。

**回归**：后端 **236 passed / 42 skipped**（新增 build_prompt 意图判别与模型名注入用例）；前端未改代码，`lint` 0 error / 0 warning、`build` 成功。

#### 修复 v2：元问题仍答非所问且泄露判别过程 → 程序化拦截（2026-11-21，用户「还是不对？」）

> 触发：实测用户问「你用的是什么模型？」，模型把元问题判成「A) 配合访谈」，继续输出 Q11 追问，并把内部判别过程（『判断：…属于 A) 配合访谈』）当作正文输出给用户。

**根因（上一版方案失败）**：让模型自己判别意图不可靠——单一 prompt 字符串调用下，模型会执行判别指令却判错，还把分析过程写出来；身份问题也仍未真正作答。

**决定（改为程序化拦截，零 schema 变更）**：
- `chat_agent.is_offtopic()`：正则识别身份/模型/能力/闲聊等元问题；访谈回答（选 A、补预算、继续等）不误判。
- `chat_agent.build_offtopic_prompt()`：离题专用 prompt，**完全不含 grill-me 协议、frontier、简报标记、分类字样**，只要求如实简短作答（身份按注入的模型名，拿不到则不编造），并显式禁止输出判断/分析过程。
- `chat_service.chat()`：先跑 `is_offtopic`，命中则走专用 prompt、强制 `new_brief=None`、轮次不推进；未命中才走原访谈 prompt。
- 从 `build_prompt` 删除上一版的「意图判别」段（它正是过程泄露的源头），输出约定改为「上层已判定为访谈回应，只输出问题」。

**边界**：判错风险仅在极少数表述，访谈回答不误伤；审计仍 append-only；不改模型与调用链。属于提示词 + 规则层修正，非模型能力问题。

**回归**：后端 **249 passed / 42 skipped**（新增离题识别正/反例、离题 prompt 无协议字样、元问题不产 brief/不推进轮次、访谈 prompt 无判别泄露等用例）；前端未改代码，`lint` 0 error / 0 warning、`build` 成功。

#### 架构调整：技能按需唤起，普通聊天不加载技能（2026-11-21，用户「模型正常聊天时不用调用技能，只有唤起技能时才调用」）

> 触发：用户指出 grill-me 不应是默认链路——普通聊天不该追问/出简报，只有显式唤起技能（如 `/grill-me`）才进入访谈。这是前几轮"答非所问/过早确认卡"的根源性修复。

**用户拍板口径**：① 技能按单条消息生效（每条带 `/grill-me` 才走技能）；② 未唤起时纯自然问答，不追问、不出简报、不推进访谈轮次；③ 前端提供斜杠命令菜单 + 快捷按钮。

**决定（零新增表/列）**：
- 契约：`ChatTurnIn` 加 `skill`（技能名，空=普通聊天）；`sendChat` 链路（repository → store → API）逐层透传。
- 后端：`chat_agent.build_plain_chat_prompt()` 普通聊天 prompt（无 grill-me 协议/追问/简报/分析字样，仅注入身份口径与近期对话）；`run(allow_brief=...)` 普通模式不解析简报并 `strip_brief_markers()` 清理误吐标记。`chat_service.chat()` 按 `body.skill=="grill-me"` 分流：技能态走原访谈 prompt、可产简报、推进轮次；普通态走 plain prompt、强制不产简报、轮次不推进。审计 `after_json.skill` 记录本次是否用技能，事件文本区分「grill-me 访谈 / 普通聊天」。
- 前端：`AgentChat.vue` 输入栏加技能按钮（闪电图标）+ 输入 `/` 弹出技能菜单（grill-me 条目，参考截图文案），点击插入 `/grill-me `；`submit()` 解析 `/<skill>` 前缀、剥离后作正文、显式传 skill；欢迎页快捷提问按 grill-me 意图发送；`/grill-me` 单独发送时空正文显示 `[grill-me]` 气泡。
- 删除上一版 `is_offtopic` / `build_offtopic_prompt`（被"显式 skill 分流"取代）。

**边界**：技能仅单条生效，不跨消息记忆；`grill-me` 的完整访谈/简报/确认语义不变；审计 append-only；未改模型与调用链。

**回归**：后端 **240 passed / 42 skipped**，前端 **461 passed**，`lint` 0 error / 0 warning，`build` 成功。

#### AI 助手「＋新建」改为真正新建对话会话（2026-11-21，用户「这里的新建是指新建对话框session，参考 uni-stockweb」）

> 触发：截图红框「＋ 新建」此前只是跳回议题表单；uni-stockweb 里 `+ 新建` 是追加一条 `新对话N` 并切换。用户确认落地口径：前端会话索引 + 复用当前议题 id；会话列表只展示 AI 助手对话。

**决定（零新增表/列）**：
- store 新增会话索引 `aiSessions` / `currentChatSessionId`：每条 `{id, name, missionId, messages, brief, preview, createdAt}`；索引+消息快照落独立 localStorage key `mission_ai_sessions_<missionId>`（仅展示数据，非引擎/token 状态）。
- actions：`loadChatSessions()`（首次以当前回放为默认会话基线）、`newChatSession()`（`新对话N`、空消息、切换）、`switchChatSession()`（stash 当前→装载目标）、`_persistChatSessions()`；进入 `chat` 视图自动初始化。
- `ChatWorkspace.vue` 会话列表由单条改为遍历 `aiSessions`，点击切换、高亮当前；「＋新建」真正建会话，不再跳议题表单。
- sendChat 隔离：后端返回的是该议题全量 audit（含其他会话消息），当前会话只保留「自身快照 + 本轮最后两条增量」，避免会话间消息串味（仍复用同一议题 id，符合用户选择）。
- 会话列表数据与「当前议题/历史提案」Tab 解耦，只展示 AI 助手对话。

**边界**：所有会话共用同一服务端议题 id（用户拍板），消息事实源仍是服务端 audit；localStorage 仅缓存展示快照；审计/后端 schema 未改。

**回归**：前端 **464 passed**（新增多会话初始化、新建/切换隔离、localStorage 复原、＋新建按钮切换用例）；`lint` 0 error / 0 warning、`build` 成功；后端未改代码。

#### AI 助手会话左滑删除（2026-11-22，用户「session窗口支持左滑删除功能」）

> 触发：uni-stockweb 是下拉菜单删除；用户要求 mission 会话列表支持左滑手势删除。

**决定（纯前端）**：
- store 新增 `deleteChatSession(id)`：移除目标会话并持久化；删的是当前会话则切到相邻（下一条或上一条），删空则自动新建 `新对话1`，保证 AI 助手始终可用（对齐参考页语义）。
- `ChatWorkspace.vue` 会话项包一层 `session-swipe`：底层红色「删除」按钮 + 上层可滑动 `session-item`；用 pointer 事件实现左滑（范围 [-76,0]，位移 <-36 吸附展开露出删除、否则回弹），拖动中禁 transition、松开恢复；滑动后抑制 click 避免误切换；点击删除弹自定义二次确认框（「删除后聊天记录将清空」），确认才删除、取消不动。
- 会话区改为可滚动 `session-scroll`，底部提示「左滑会话可删除」。

**边界**：只删前端会话索引与消息快照（localStorage），不动服务端 audit（消息仍在审计，零新增表/列、不改后端）；确认弹层覆盖工作区，点遮罩或「取消」关闭。

**回归**：前端 **466 passed**（新增 store 删除三场景、左滑吸附+确认/取消删除用例）；`lint` 0 error / 0 warning、`build` 成功；后端未改代码。

#### 修复：确认框点「删除」无反应（2026-11-22，用户「点删除没反应」）

> 触发：截图显示删除二次确认框已弹出，点击红框「删除」按钮后无删除、无关闭。

**根因（代码审查，测试未复现）**：确认框遮罩原嵌在 `<aside>` 内、且用 `@click="pendingDelete = null"`（非 `.self`）；真实浏览器点击「删除」时事件冒泡到遮罩先把 `pendingDelete` 清空，`doDelete` 读到 null 直接 return。此外遮罩嵌在侧栏内，层叠/点击命中受侧栏布局上下文影响；`doDelete` 无异常保护，store 若抛错会静默卡住遮罩。

**决定（纯前端）**：确认框移到 `.chat-workspace` 根级（最后一个子元素、z-index:20 盖住全部）；遮罩改 `@click.self="cancelDelete"`、删除按钮加 `@click.stop`；抽出 `cancelDelete()`；`doDelete` 改为先取 id、try/catch/finally（失败 toast、最终一定清理 pendingDelete/openId/swipeX）。回归测试补「点确认框内部不关闭遮罩」断言锁住 `.self` 行为。

**边界**：不改删除语义与后端；只修确认框层叠与事件链。

**回归**：前端 **466 passed**、`lint` 0 error / 0 warning、`build` 成功；后端未改代码。注：原有用例在修复前后均通过（未能复现浏览器冒泡差异），本次基于代码审查加固事件链，建议实机再点一次确认。

#### Mission 对话链路接入联网 tool-calling（2026-11-22，用户「主agent已配备web_search，为什么说没有联网能力」）

> 触发：普通聊天时模型回答「没有联网能力、没有可调用工具」。诊断发现两套Mission 分裂：`agent_factory.main_agent` 挂了 `tools=[grill_me_round, web_search]`，但 P1 对话链路 `chat_agent.run` 走 `llm_service.invoke_with_usage(prompt, mode)`——纯文本单次调用、无任何工具，模型自然无联网能力。

**用户拍板**：给 P1 链路接入 tool-calling 挂 web_search，由模型自主判断何时联网（普通聊天与 grill-me 访谈均可）。

**决定（零新增表/列）**：
- 新工具 `agent/tools/web_search_tool.py`：封装 `praisonaiagents.tools.tavily_search`（本机 TAVILY_API_KEY 已配），把结果压成精简文本；无 key/失败优雅降级返回说明、不中断对话；暴露 `WEB_SEARCH_TOOL`（callable，docstring 即描述）与 `dispatch_web_tool`（execute_tool_fn 回调，按函数名路由）。
- `LLMService.invoke_with_tools(prompt, mode, tools, dispatcher)`：praison 分支调 `llm.get_response(prompt, tools=..., execute_tool_fn=..., stream=False, return_token_usage=True)`，底层自动执行多轮工具循环并回灌结果；复用现有重试/日志/脱敏；token 采集保留；工具调用记录随结果返回。新增 `tools_invoker` 注入点便于测试；langchain 分支暂退化为纯文本（不谎称有工具）；dry_run 不联网不触发工具。
- `chat_agent.run(use_tools=True)`：追加「可用工具」提示，挂载 web_search，工具调用记录写入 `usage["tool_calls"]` 供审计追溯；三元组契约不变。`chat_service.chat()` 两种模式均传 `use_tools=True`。
- `describe()` 中 `readonly` 文案如实更新：D4/D8 只读链路仍空工具集，P1 对话单独挂 web_search；发布工具始终不加载。
- 依赖均已具备：praisonaiagents 1.7.14（get_response 原生支持 tools + execute_tool_fn）、tavily-python、langchain-openai。

**验证（含真实端到端）**：用 agentenv 真实调用改造后链路，模型主动发起 3 次 web_search 并基于结果作答，工具记录与 token（14543）采集正确。测试：新增 `test_web_search_tool.py`（7 例：无 key 降级、结果格式化、错误字典、dispatcher 路由、tools 透传/记录、dry_run 不触发、chat_agent 挂载）；既有 chat API 测试通过 autouse fixture 桥接 `invoke_with_tools→invoke_with_usage` 保持全绿。后端全量 **247 passed / 42 skipped**；前端未改，lint/build 通过。

**边界/风险**：模型层是否稳定接受 tools 由底层模型决定（本机 glm-5.3 实测支持）；联网结果质量与事实性取决于搜索引擎与模型，工程侧只保证链路贯通与可追溯；联网仅在 P1 对话链路启用，其它只读链路不受影响。

#### 修复：会话栏收缩时面包屑被覆盖（2026-11-22，用户「侧边栏收缩时，有内容被覆盖了」）

> 触发：截图红框显示「› 首页 / AI 助手」——会话列表收缩后的展开按钮（`.session-expand`，绝对定位 top:14 left:8）压住了聊天主区的面包屑 `.chat-crumb`（padding:12px 24px）。

**决定（纯前端样式）**：`ChatWorkspace.vue` 给 `.chat-main` 在 `sessionCollapsed` 时加 `with-expand` class，对应 `.chat-main.with-expand .chat-crumb { padding-left: 44px }`，让面包屑文字从 44px 起、避开 8–32px 的展开按钮，水平不再重叠。

**回归**：前端 **466 passed**（侧栏折叠用例补 `with-expand` class 与展开按钮存在性断言）；lint 0 error / 0 warning、build 成功；后端未改代码。

- 样式微调（同日）：会话栏展开态的收起按钮「‹」与收缩态的展开按钮「›」共用圆圈样式（24px 圆形、白底、边框、阴影），两者视觉一致。前端 466 passed / lint / build 通过。

#### 迁移 uni-stockweb 会话设置：重命名 / 置顶 / 删除菜单（2026-11-22，用户「参考 uni-stockweb，新建的 session 有这几个设置，功能也迁移过来」）

> 触发：参考页会话项有「⋯」菜单（重命名 / 置顶·取消置顶 / 删除），置顶项显示图钉、排序置顶优先。mission 此前只有左滑删除。

**决定（纯前端，零新增表/列）**：
- store 新增 `renameChatSession(id,name)`（非空校验）、`togglePinChatSession(id)`（切换 `pinned`），持久化到会话索引。
- `ChatWorkspace.vue` 会话项加「⋯」按钮（`@click.stop` 避免误切换/滑动）；点击弹出根级定位菜单（fixed + 点击坐标，边界收敛），含重命名 / 置顶·取消置顶 / 删除三项；删除复用既有确认框；重命名用弹窗输入（非空校验、Enter 提交）。
- 置顶项显示 📌 图钉；`sortedSessions` computed 置顶优先、其次按创建时间排序。
- 菜单与重命名弹窗置于工作区根级，避免侧栏层叠影响点击（沿用删正确认框的修复经验）。

**回归**：前端 **468 passed**（新增 store 重命名/置顶 与 ⋯ 菜单弹层操作用例）；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 失败消息气泡内「点击重试」（2026-11-22，用户「失败有点击重试功能」）

> 触发：参考页在 AI 响应失败时，于失败消息气泡内显示「AI 响应超时，请稍后重试」+「点击重试」按钮，会话预览显示「[发送失败]」。mission 此前只在输入栏底部有文字链重试。

**决定（纯前端，零新增表/列）**：
- store：`sendChat` 成功分支清 `cur.failed`/`cur.failedTurn`；失败分支记录 `cur.failed=true`、`cur.failedTurn={message,image,skill}`、`preview='[发送失败]'` 并持久化；`_adoptCurrentChatSession` 按会话 failed 恢复/清除 `chatError`（切会话不留残留、失败会话可重试）；`_stashCurrentChatSession` 失败态保留预览标记。
- `AgentChat.vue`：消息列表在 loading 气泡后以 `v-else-if="store.chatError"` 渲染失败气泡（文案取 chatError + 「点击重试」按钮）；`retry()` 优先用 store 当前会话的 `failedTurn`（切会话/刷新后仍可重试），无则回退组件 `lastPayload`，重试前清 chatError。底部输入栏重试链保留（双入口）。

**回归**：前端 **469 passed**（新增失败气泡、预览标记、点击重试成功清除用例）；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 发送图标对齐 uni-stockweb（2026-11-22，用户「发送图标也按web的来」）

> 触发：参考页发送按钮用 Element Plus `Promotion` 纸飞机图标 + 36px 圆形主色按钮；mission 此前是另一款纸飞机 SVG + 34px 按钮。

**决定（纯前端，零新增表/列）**：
- `AgentChat.vue`：发送图标换成 Element Plus `Promotion` 官方 SVG path（`viewBox="0 0 1024 1024"`，16x16），与 web 端 `el-icon <Promotion />` 同款；发送/停止按钮尺寸统一由 34px 调至 36px 圆形，两者切换不跳动。
- 配色补齐（用户追加「请照搬，为什么还是没有原来的效果」）：放大两张截图确认颜色差异——参考页按钮主色 `#409EFF`（Element Plus primary），mission 却是 `--chat-send: #F07272` 红。`ChatWorkspace.vue` 把 `--chat-send` 改为 `#409EFF` 并新增 `--chat-stop: #F56C6C`；`AgentChat.vue` 发送按钮用 `--chat-send`、停止按钮改用 `--chat-stop`，与 web 的 primary / danger 按钮一一对应。
- 形状对齐（用户追加「直接形状也照搬，不仅是颜色」）：根因是**图标库版本不一致**——参考项目 `package.json` 写 `@element-plus/icons-vue@^2.3.1`，但实际打包产物 `dist/assets/element-plus-BG6WpQTm.js` 头部标注 `Element Plus Icons Vue v2.3.2`，其 Promotion path 与 2.3.1 完全不同（2.3.1 为带小数的多段路径 + 底座竖线，2.3.2 为 `m64 448 832-320…zm256 512V657.024L512 768z`）。此前从 CDN 取的 2.3.1 path 导致形状不符；现直接从参考项目打包产物提取 2.3.2 真实 path 写入 `AgentChat.vue`，viewBox 同为 `0 0 1024 1024`。
- 执行中状态同步（用户追加「执行中的状态也一并同步」）：对齐参考页 `msg.loading` 语义——① `AgentChat.vue` 机器人头像由文本「M」换成参考页同款 `ChatDotSquare` 图标（v2.3.2 双 path，20×20 白），三处（正常/等待/失败）统一；② 等待气泡去掉「正在思考…」文案，只保留 `.loading-dots` 三点动画（7px、交错 bounce），与参考页 `msg.loading` 气泡一致；③ 停止按钮由文本「■」换成参考页 `VideoPause` 图标（v2.3.2 path，红底白图标）；④ `ChatWorkspace.vue` 会话列表当前会话加载中预览显示「正在回复...」（展示层判断 `currentChatSessionId` + `chatLoading`，不写进持久化 preview）。`chat.spec.js` 等待态断言由 `.waiting-text` 文案改为 `.loading-dots` 存在性。

- 技能菜单「0 匹配」修复（用户「为什么无技能匹配了？」）：根因是 `AgentChat.vue` 的 `filteredSkills` 只做 `draft.replace(/^\//,'')`，而 `selectSkill()` 写入的 draft 是 `/grill-me `（带尾空格，测试已断言），`'grill-me'.includes('grill-me ')` 为 false → 选中后再打开菜单显示「技能 (0)/无匹配技能」。修复为去 `/` 后 `.trim().split(/\s+/)[0]` 按首个 token 匹配，同时覆盖「技能名 + 正文」场景。`chat.spec.js` 新增复现用例（选中后再次打开菜单仍列出 grill-me）。

**回归**：前端 **470 passed**；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 全局记忆 + 多形态交付物（2026-11-23，对标 Teamily AI 分析的第 1/3 项优化）

> 来源：`docs/teamily-vs-mission` 对比结论中「mission 可借鉴 Teamily」的①全局记忆、③产物形态。用户明确只推进这两项（②多模型自动路由暂缓）。**硬约束：11 张表固定、alembic 零漂移**——两项均走 `audit_log` 投影，零新增表/列/迁移。

**① 跨议题全局记忆（偏好/术语/历史决策摘要）**
- 事实源：`audit_log` 中 `mission_id=NULL, target_type='app_config', action='global_memory'` 的 append-only 配置行；后行覆盖前行（读最新一条），历史不删。
- 后端：`chat_repo.latest_global_memory()/insert_global_memory()`；`memory_service.get/save`；`schemas/memory.py`（`GlobalMemoryIn/Out`，上限 4000 字）；`GET/PUT /api/v1/memory`（`api/v1/memory.py`，main.py 注册）。
- 注入：`chat_service.load_memory_text()` 容错读取（失败不影响主链路），注入普通聊天 / grill-me / 圆桌摘要三类 prompt；`deliberation._global_memory_context()` 把记忆追加到议事共享 context（专家与裁判均可见）。`global_memory` 参数均可选、空记忆时 prompt 逐字不变（向后兼容）。
- 前端：会话列表头新增 🧠 入口 + 记忆管理弹窗（`ChatWorkspace.vue`，展示版本、编辑、保存）；`repository.js` get/saveGlobalMemory（含离线空态）；store `globalMemory` state + `load/saveGlobalMemory` actions。记忆是**全用户跨议题**数据，切换/重放议题不重置。

**② Stage05 多形态交付物（doc/ppt/dashboard/site）**
- 事实源：已确认 `plan_item` + 圆桌 `consensus` + 议题字段；投影结果存 `audit_log`（`mission_id=议题, target_type='mission_delivery', action='delivery_artifacts'`），版本行 append-only，内容 hash（排除时间戳）相同时幂等短路；显式 generate 加 `force=True` 强制升版本。
- 后端：`delivery_artifact_service.generate/get_latest/get_or_generate`；`schemas/delivery.py` 新增 `DeliveryArtifactOut/DeliveryArtifactsOut`，`DeliveryRecordOut.artifacts=[]` 默认空（兼容旧测试）；`GET/POST /api/v1/missions/{id}/delivery/artifacts`（chat.py）；`get_delivery_record` 只读带出已生成 artifacts（不触发生成，保持只读语义）。形态内容为**结构化 markdown 大纲/规格**（doc 可直接渲染；ppt/dashboard/site 为可粘入外部工具的规格），**不伪造 PPTX/HTML 下载链接**。
- 前端：`Stage05Delivery.vue` 新增交付物卡片（4 个 tab + markdownView 渲染 blocks/tables + 生成/重新生成按钮 + 空态）；store `deliveryArtifacts` state + `load/generateDeliveryArtifacts`，切换/重放时清空；repository 含离线空态。

**回归**：
- 后端 **255 passed / 42 skipped**（新增 `test_memory_and_artifacts.py` 4 例：记忆 GET/PUT 版本递增、prompt 注入空/非空、四形态幂等与强制升版、交付记录带出）。
- 前端 **473 passed**（新增全局记忆 UI 1 例 + Stage05 交付物 2 例）；lint 0 error / 0 warning、build 成功。
- **真实 E2E**：live 后端 GET/PUT memory（版本 0→1，回读一致）；mission 26 的 artifacts 端点自动生成 4 形态（markdown 长 376–475 字）；delivery 记录带出 4 artifacts。E2E 写入的记忆脏数据已从 `mission.db` 清除。
- 未新增表/列、无 alembic 迁移；后端新增 2 个 service + 1 个 schema + 1 个 API 模块，前端新增 2 个弹窗/卡片区。

#### 智能体目录 / AI 团队 / 群聊 @agent（2026-11-24，对标 Teamily 截图的功能迁移）

> 来源：用户给出 Teamily「智能体 / AI 团队」发现页截图，要求迁移。经问卷确认：① 智能体仅暴露现有 15 个真实角色（零虚构）；② 创建 AI 团队 → 进入微信群聊式对话，群内 @agent 说话；③ 做完整自定义（智能体 + 团队选成员）。**硬约束仍是 11 表固定、alembic 零漂移**——全部走 `audit_log` 投影。

**数据契约（零新增表）**
- 自定义智能体 / 团队：`app_config` + `action='catalog_snapshot'`，`target_id='custom_agent'|'custom_team'`，每次写全量列表快照（后行覆盖前行），历史 append-only。
- 群聊消息：`mission_id=None` + `target_type='group_chat'` + `after.group_id/agent_id/agent_name`，与单聊审计彻底隔离（不混入 mission chat）。

**后端**
- `schemas/agent_catalog.py`（AgentOut/TeamOut/CustomAgentIn/CustomTeamIn/AgentChatIn/Out）；`services/agent_catalog_service.py`（15 内置角色来自 `roles/registry.py`，分类 deliberation/flow/research/moderator；2 预设团队圆桌议事团+5步执行团；自定义 CRUD）；`services/agent_chat_service.py`（无状态单轮：@角色注入人设、无@走Mission、写 group_chat 审计）。
- `agent/runtime/chat_agent.py` 新增 `build_agent_chat_prompt()`；群聊人设用 `resolved_prompt()`（裸人设），**不附加议事立场标签规则**（避免误吐 support/against）。
- `api/v1/agents.py`：`GET /agents`、`POST/DELETE /agents/custom`、`GET /agents/teams`、`POST/DELETE /agents/teams/custom`、`POST /agents/chat`，main.py 注册。

**前端**
- 顶栏新增「智能体 / AI 团队 / 群聊」3 个 Tab（`TopBar.vue`）；`App.vue` 挂载两视图，`setTopView` 白名单扩展。
- `components/agents/AgentDiscover.vue`（L11）：搜索 + 分类筛选 + 卡片网格 + 自定义创建弹窗（团队成员多选）；智能体「聊天」= 建单成员群聊。
- `components/agents/GroupChat.vue`（L12）：微信群式（群列表 + 成员条点选 @ + 角色气泡 + 输入发送）；消息按 `group_id` 前端隔离，localStorage 持久化会话。
- store：目录加载/自定义 CRUD/群聊会话（createGroupFromTeam/startAgentChat/sendGroupMessage）actions；repository 8 个 API 方法（含离线空态）。
- **组件契约同步**：新增 2 个 .vue（24→26），`design.md` 3.0.1 映射表登记 L11/L12，`components.spec.js` 期望数 24→26、顶栏 tab 断言 4→7。

**回归**：
- 后端 **264 passed / 43 skipped**（新增 `test_agent_catalog.py` 6 例：目录/预设团队/自定义 CRUD/@人设注入/无@Mission/审计隔离）。
- 前端 **473 passed**、lint 0 error / 0 warning、build 成功。
- **真实 E2E**：agents 端点 15 个角色、teams 端点 2 个预设团队；自定义智能体创建成功；群聊 dry_run + live 两种模式 @data_analyst 均以对应人设回复（live 回复「我是资深数据分析师…」）；E2E 写入的自定义智能体与群聊审计已清理，目录回读无残留。

**后续打磨（2026-11-24，用户「回答不够优雅；当@时需要 agent list 供选择」）**：
- 裸 JSON 修复：职能角色（market_researcher 等 7 个 + moderator）的 registry prompt 含「只输出 JSON」输出契约，注入群聊人设后模型照契约吐裸 JSON。新增 `_CHAT_PERSONA` 自然人设映射（职责来自 registry 原 prompt，不虚构能力，剥离输出格式要求）；`resolve_agent_prompt()` 对任务型角色改用群聊人设、议事专家仍用裸人设；`build_agent_chat_prompt()` 追加强约束「严禁裸 JSON/代码块/结构化数据，即便人设提到 JSON 也改成人话」。
- @ 候选列表：`GroupChat.vue` 输入 `@` 弹出成员候选（Mission + 群成员），支持输入过滤、↑↓/Tab/Enter 选择、Esc 关闭、点击插入 `@名称 `；@ 检测取最后一个 @ 到末尾的查询段（不依赖光标位置，兼容中文「帮我看看@竞品」）。保留原「点成员条」快捷方式。
- 回归：后端 **265 passed / 43 skipped**（新增职能角色群聊人设无 JSON 契约 1 例）；前端 **475 passed**（新增 @ 候选列表 2 例）；lint 0 error、build 成功。真实 E2E：@market_researcher live 返回自然语言竞品分析（无裸 JSON，含「图书带货赛道竞争激烈…建议关注…」），E2E 审计已清理。
- 去冗余 chip（用户「这里是否可以不出现」）：输入框文本已有 `@名称`，上方「已 @ xxx ×」chip 冗余，删除。`GroupChat.vue` 改为**以输入框文本为唯一 @ 事实源**：新增 `mentionedAgent` computed 从 draft 匹配 `@成员名`（长名优先）解析目标；点成员条改为往文本插入/移除 `@名称 `，点Mission 移除所有 @；发送时 `agentId = mentionedAgent.id`（无 @ 则Mission）；成员高亮跟随文本。同步更新 2 例前端测试。
- **输入法组词误发修复**（用户「还未写完信息就提前发出」）：根因是中文输入法组词时按 Enter 选字触发了 `keydown` → send()，而 `v-model` 在 composition 期间还拿着旧值，导致发出截断文本（如「帮我调研下关于」缺「teamily的产品」），compositionend 又把完整文本 commit 回输入框。修复三重保险：① textarea 加 `@compositionstart/@compositionend` 维护 `isComposing`；② `onKeydown` 在 `isComposing || e.isComposing || keyCode===229` 时直接 return（组词中的 Enter 不发送、不触发 @ 候选导航）；③ `send()` 改从 `inputEl.value.value`（DOM 实时值）读文本并解析 @ 目标，不再依赖可能未同步的 `draft`。新增 1 例前端测试覆盖组词 Enter 不发送 + 完整文本发送。回归：前端 **476 passed**、lint 0 error、build 成功。

#### 群聊输入区布局对齐 AI 助手页（2026-11-24，用户「该聊天框和发送按钮的布局，请参考AI助手页里的」）

> 纯前端视觉/结构对齐，零新增表/列、无后端改动。

- `GroupChat.vue`：输入区从 `gm-input-row + AppButton` 改为 `AgentChat.vue` 同款 `.input-wrap` 圆角容器——左侧 `@` 工具按钮（点一下往文本末尾插入 `@` 并立即弹出成员候选）、`rows="1"` 透明无边框 textarea、`x / 2000` 字数、36×36 圆形纸飞机发送按钮（与 AI 助手页同一 SVG path），下方补 Enter / Shift+Enter 提示。
- 样式照搬参考页 token：`.input-wrap` 的 `var(--paper-2)` + `var(--line)` + `var(--r-lg)` + `focus-within` 光圈；textarea 的 `flex:1 / resize:none / transparent`；`.send-btn` 的 `var(--accent)` + `var(--r-full)` + 禁用态透明度。@ 候选菜单改为相对 `.input-wrap` 绝对定位，宽度与输入框对齐。
- 交互不回归：保留 `compositionstart/compositionend` 与 `isComposing / e.isComposing / keyCode===229` 三重防误发；`send()` 仍从 DOM 实时值读文本并解析 @ 目标；仅删除旧 `AppButton` 导入与被取代的旧布局样式。
- 测试：`components.spec.js` 两处发送按钮选择器 `.app-btn` → `.send-btn`，新增 1 例布局用例（容器 / @按钮 / 字数 / maxlength / 禁用态 / @候选唤起）。

**回归**：前端 **477 passed**（原 476 + 1）；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊支持添加 agent 入群（2026-11-24，用户「群聊天里支持，增加支持添加 agent入群的功能」）

- 边界：群会话本体是 localStorage 投影，成员管理沿用同一事实源——**零新增表/列、无后端接口改动**。入群后 @ 的人设解析仍由后端按 `agent_id` 完成（内置角色 + 自定义 agent 均可用）。
- store：`addGroupMembers(agentIds)` 从 `agentCatalog.agents` 解析成员（去重、跳过无效 id，`roleCode` 取 `role_code || category`）；`removeGroupMember(agentId)` 过滤成员；两者均触发 `_persistGroupSessions()`，刷新后仍在群。
- `GroupChat.vue`：成员条新增「＋ 添加成员」入口 + 每个成员的 `×` 移出按钮（hover 显示）；弹窗列出智能体目录，支持关键词搜索、多选、已在群禁用，确认即时生效。目录为空时打开弹窗自动 `loadCatalogs()`（群聊页本身不预加载目录）。移出成员时同步清理草稿里的 `@成员名`，避免留下幽灵 @ 目标。
- 测试：`components.spec.js` 新增 2 例（搜索过滤 + 已在群禁用 + 入群后 @ 候选 + localStorage 持久化 + 移出清理草稿；目录懒加载）。

**回归**：前端 **479 passed**（原 477 + 2）；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊会话列表支持收缩（2026-11-24，用户截图红框标注「左侧栏支持收缩」）

- `GroupChat.vue`：红框中的群会话列表对齐 `ChatWorkspace.vue` 会话列表的收缩模式——头部加 `‹` 收起按钮，收起后 `.group-list` 宽度归零、列表内容不渲染，主区左侧出现 `›` 展开按钮并留 28px 避让，聊天区自动占满剩余宽度。
- 收缩状态存 `localStorage('mission_group_list_collapsed')`，切换 tab 离开再回来、刷新页面均保持；localStorage 不可用时静默降级为组件内状态。
- 纯前端视觉/状态改动，无后端接口、无表结构变更；不影响群消息、`@` 候选与成员管理。
- 测试：`components.spec.js` 新增 1 例（收起 → 列表隐藏 + 展开按钮出现 + 写入 localStorage → 重新挂载保持 → 展开恢复）。

**回归**：前端 **480 passed**（原 479 + 1）；lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊绿色 + 按钮支持上传图片/文件（2026-11-24，用户「把 @ 按钮改为绿色 +，点开后支持上传文件、上传图」）

> 用户截图：把输入区左侧 `@` 按钮换成绿色圆形 `+`，点开可上传。硬约束仍是 11 表固定、alembic 零漂移——附件走 `audit_log` 审计载荷，零新增表/列。

- **前端** `GroupChat.vue`：左侧工具按钮由 `@` 换成绿色圆形 `+`（展开时旋转 45°），点击弹出上传菜单「上传图片 / 上传文件」；两个隐藏 `<input type=file>`，用 FileReader 读为 data URL（≤2MB、data URL ≤4,000,000），图片/文件二选一，输入框上方预览缩略图/文件名可移除，发送时一并带上、发送后清空；切换群聊也清空。消息气泡渲染 `<img>` 缩略图与文件下载链接（`download=文件名`）。有附件时允许空文本发送（文本兜底 `[图片]`/`[文件]`）。@ 候选仍由输入框输入 `@` 触发（不再依赖按钮）。
- **store/repository**：`sendGroupMessage(text, agentId, attachments)` 第三参 `{image?, file?}`，落到本地消息对象并随 `/agents/chat` payload 透传；仍是 localStorage 群会话 + 后端无状态问答。
- **后端**：`schemas/chat.py` 新增 `ChatFile`（name/type/size/url data URL）；`schemas/agent_catalog.py` 的 `AgentChatIn` 加 `image`/`file`；`agent_chat_service` 把附件写进用户侧 `group_chat` 审计行（agent 行不带），并只在 prompt 附一句「本条消息附带图片/文件，你无法看到内容，不要声称已查看」——data URL 内容不送模型。
- **测试**：
  - 后端新增 1 例（`test_group_chat_attachments_in_audit_and_prompt`）：prompt 带附件标记不含 data URL、审计用户行带 image+file、agent 行不带。
  - 前端新增 2 例（`群聊附件上传`）：+ 按钮菜单、图片预览与空文本发送携带 image、文件预览携带 file、气泡渲染图片/文件；同步更新旧断言第三参 `null`。

**回归**：后端 **266 passed / 43 skipped**（原 265/43 + 1）；前端 **482 passed**（原 480 + 2）；lint 0 error / 0 warning、build 成功。未新增表/列、无 alembic 迁移。

#### 群聊发出消息及时滚动（2026-11-24，用户「发出的内容要及时滚动对话框，把用户发的内容展示出来」）

> 现象：用户发消息后，消息区停在旧位置，自己发的内容要等 LLM 回复完才出现。

- 根因：① `send()` 里 `await store.sendGroupMessage()` 要等整轮 LLM 回复 resolve 后才 `scrollBottom()`；② `watch(messages.length, scrollBottom)` 用默认 `flush:'pre'`，在 DOM 更新前读 `scrollHeight`，拿到的是旧值。
- 修复 `GroupChat.vue`：
  - `send()` 先发起 `store.sendGroupMessage()`（store 在首个 await 前已同步 push 用户消息），`await nextTick()` 后立即滚动，让用户内容马上可见；回复 resolve 后再滚一次。
  - 消息数量 watch 改 `{ flush: 'post' }`，等新消息 DOM 渲染完再滚；新增对 `groupSending`（"正在输入"气泡）的 watch，气泡出现/消失也跟随滚动；切群切换也改 `nextTick` 后滚。
- 测试：新增 2 例（`群聊消息滚动`）——用户消息入列后不等回复 Promise resolve 即滚到底；新消息 DOM 更新后滚到底。前端 **484 passed**。

**回归**：前端 **484 passed**（原 482 + 2）、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊竖向图标栏 + hover tooltip 折叠会话列表（2026-11-24，用户给 Teamily 截图「鼠标移到聊天图标可折叠/展开会话列表」）

> 来源：Teamily 截图——最左侧竖向图标栏的「聊天」图标，hover 显示「折叠会话列表」tooltip，点击切换会话列表。

- `GroupChat.vue`：`group-view` 内、会话列表左侧新增 48px 竖向图标栏 `.group-rail`，含一个聊天气泡图标按钮 `.rail-btn`：
  - hover / focus-visible 时通过 `.rail-tooltip` 显示自定义 tooltip（深色气泡），文案随状态切换「折叠会话列表」/「展开会话列表」，带 `aria-label` 同步。
  - 点击复用现有 `setListCollapsed(!listCollapsed)`，与列表头部 ‹ / 折叠后 › 按钮共用同一份状态与 localStorage（`mission_group_list_collapsed`），三处入口保持一致。
  - 纯前端视觉改动，无后端改动。
- 测试：新增 1 例（rail 存在、tooltip 文案随折叠态切换、点击切换会话列表、localStorage 同步）。前端 **485 passed**。

**回归**：前端 **485 passed**（原 484 + 1）、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 左侧主导航嵌入群聊入口（2026-11-24，用户「把群聊的入口图标嵌入左侧菜单栏，做类似 Teamily 图标栏的改动」）

- `AppSidebar.vue`：主导航 items 末尾新增 `{ key:'group', label:'群聊', icon:'💬', view:'group' }`，点它走既有 `activate → store.setTopView('group')`，与顶栏群聊 tab 共用同一视图状态；`isActive` 通用化为 `if (item.view) return store.topView === item.view`，群聊视图下该入口高亮。
- 对标 Teamily 图标栏的 hover tooltip：每个 `.side-item` 加 `.side-tip`（标签文本），在导航收起态（48px 纯图标）hover 时右侧弹出即时 tooltip，比原生 `title` 更快、样式统一；展开态仍显示文字标签，tooltip 不显示。
- 纯前端视觉/导航改动，无后端改动、零表变更。
- 测试：新增 1 例（群聊入口存在、图标/tooltip 文案、点击进入群聊并高亮、收起态 tooltip）。前端 **486 passed**。

**回归**：前端 **486 passed**（原 485 + 1）、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊去掉议题顶栏与竖向 rail（2026-11-24，用户截图「群聊里红框2块内容取掉」）

> 红框1=顶部议题 TopBar，红框2=上一轮加的竖向图标栏。群聊改为独立全屏布局（对标 Teamily 的干净聊天页）。

- `App.vue`：`TopBar` 改 `v-if="store.topView !== 'group'"`，群聊视图不渲染议题顶栏（tabs / 议题进度 / 重放），切回其他视图自动恢复。
- `GroupChat.vue`：删除 `.group-rail` 整块（聊天气泡图标 + hover tooltip + 折叠切换按钮）及其样式；列表头部的 ‹ / 折叠后 › 仍保留，继续控制会话列表折叠（功能不丢）。`.group-view` 高度从 `calc(100vh - 150px)` 改为 `100vh`，占满隐藏顶栏后的空间。
- `AppSidebar.vue`：顶栏隐藏后「智能体 / AI 团队」失去唯一入口，左侧栏补 `{key:'agents'}`、`{key:'teams'}` 两项，连同上一轮的「群聊」入口，左侧栏现可直达全部独立视图。
- 测试：删除过时的「群聊竖向图标栏」1 例，新增「群聊独立布局」1 例（群聊下无 top-bar/rail、有 group-view；切回议题 top-bar 恢复）。前端 **486 passed**（总数不变，增删各 1）。

**回归**：前端 **486 passed**、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 智能体/AI 团队页也去掉议题顶栏（2026-11-24，用户「智能体和AI团队里的红框顶部去掉」）

- `App.vue`：`TopBar` 的显示条件由 `v-if="store.topView !== 'group'"` 扩展为 `v-if="!['group', 'agents', 'teams'].includes(store.topView)"`，智能体与 AI 团队页同样走独立全屏布局，不显示议题 tabs / 进度 / 重放。
- 左侧栏已有「智能体 / AI 团队」入口（上一轮补），顶栏隐藏后仍可导航与其他视图互切；`AgentDiscover.vue` 用自然流布局，顶栏去掉后内容自动上移，无需额外高度修正。
- 测试：新增 1 例（agents/teams 视图无 top-bar 且有 discover-view、切回 mission 恢复 top-bar）。前端 **487 passed**。

**回归**：前端 **487 passed**（原 486 + 1）、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊输入区三按钮排布（2026-11-24，用户「聊天输入窗口红框处排列 上传附件、技能和连接的按钮」）

- `GroupChat.vue` 输入区左下角从单个绿色 + 改为三个横排工具按钮（对标 Teamily）：
  - **上传附件**（绿色实心 +）：弹出「上传图片 / 上传文件」面板，功能沿用既有 FileReader→data URL 审计链路。
  - **技能**（✨）：弹出技能列表，当前列出真实存在的 `grill-me`（深度需求访谈），点击把 `/grill-me ` 插入输入框（与 AI 助手页 slash 指令一致），用户确认后再发送。
  - **连接**（🔗）：只读展示当前真实挂载的能力「联网搜索 web_search · Mission 按需自动调用 · 已连接」，不虚构可开关的连接器。
  - 三个面板互斥（`closeToolMenus`/`toggleToolMenu`），发送与切群时统一收起。
- 更新旧测试菜单选择器 `.gm-attach-menu`→`.gm-tool-menu`，布局断言改为三按钮；新增 2 例（技能插入 slash、连接展示与面板互斥）。前端 **489 passed**。

**回归**：前端 **489 passed**（原 487 + 2）、lint 0 error / 0 warning、build 成功；后端未改代码、零表变更。

#### 群聊输入区两行布局（2026-11-24，用户「去掉红框提示行，放大输入框，功能按钮另起一行」）

- `GroupChat.vue`：删除底部 `.gm-input-tip`（Enter 发送 · Shift+Enter 换行 · 输入 @ 指定成员）整行及样式。
- `.input-wrap` 从单行 flex（`align-items:flex-end`，textarea 与三按钮/字数/发送挤在一行）改为 `flex-direction:column` 两行结构：
  - 第一行 `.gm-input`：textarea `rows=3`、`min-height:84px / max-height:200px`、`resize:vertical`、字号提到 `var(--fs-13)`，专用于输入内容。
  - 第二行 `.gm-input-actions`：左侧三工具按钮（上传/技能/连接）+ 右侧字数与圆形发送按钮，互不影响。
- `@` 候选菜单仍相对 `.input-wrap` 绝对定位，弹出位置不受两行布局影响；IME 防误发与发送读取 DOM 实时值逻辑不变。
- 测试：布局用例补充「无 gm-input-tip、rows=3、gm-input-actions 存在且含 3 个工具按钮」断言。前端 **489 passed**（总数不变）。

**回归**：前端 **489 passed**、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 群聊 @多人各自发表意见（2026-11-24，用户「当群聊@多人时，每个人都应该发表意见」）

> 现象：@producer @engineer @counsel 时只有其中一人回复（旧 `detectMentionFromText` 只取第一个匹配）。

- `GroupChat.vue`：`detectMentionsFromText(text)` 解析**所有** `@成员名`——按名字长度降序匹配并记录消费区间，避免短名前缀误判；同一成员多次 @ 去重；结果按文本出现顺序返回。成员高亮改为「任一被 @ 即高亮」，正在输入气泡显示所有被 @ 名字（顿号连接）；`send()` 把全部 `agentIds` 传给 store。
- `mission.js`：`sendGroupMessage(text, agentId, attachments, agentIds)` 新增第 4 参 `agentIds`。目标列表 `agentIds → [agentId] → ['']`（Mission）；用户消息只 push 一次，随后**逐位**调用 `/agents/chat`，每人各追加一条带 `agentId/agentName` 的 agent 回复；某位失败只记该位的「发送失败」行，不影响其余；单目标仍返回单个结果对象，保持旧契约。
- 后端零改动：每次调用仍是原来的无状态单轮问答 + 审计写入，`agent_id` 决定人设，因此每位被 @ 角色用各自 persona 回答。
- 测试：新增 4 例（store 多人逐个请求按序追加回复 / 单目标契约兼容；组件多 @ 全高亮+按文本顺序传参 / 同一成员重复 @ 去重），并更新原有发送断言补第 4 参。前端 **493 passed**。

**回归**：前端 **493 passed**（原 489 + 4）、lint 0 error / 0 warning、build 成功；后端未改代码、零表变更。

#### 多人评判去雷同：各角色视角锚点（2026-11-24，用户「三个角色回答过于雷同，能否各自视角评判同一议题」）

> 根因：旧 `build_agent_chat_prompt` 只说「按人设语气答」，三位角色收到的是同一份 window（互相看不到对方发言）、同一句用户消息，只差人设文本，模型自然收敛到同一套通用建议。

- **后端**：
  - `schemas/agent_catalog.py`：`AgentChatIn` 加 `roundtable: bool = False`。
  - `agent_catalog_service.py`：新增 `_ROUNDTABLE_LENS`（15 个内置角色各自的视角锚点，只浓缩 registry 既有职责，不虚构能力）+ `resolve_agent_lens()`；自定义角色返回空串，由人设自述视角。
  - `chat_agent.py`：新增 `build_roundtable_prompt()`——注入「多人同题评判」语境 + 该角色专属视角锚点 + 「必须针对群内他人至少一条发言做补充/质疑/不同侧重、点名对方角色、不附和不复述」+「给出明确立场与一条关键理由」+ 120~200 字自然中文。
  - `agent_chat_service.py`：`roundtable=True` 且有 persona 时改用该 prompt；单角色/Mission 链路完全不变。
- **前端** `mission.js`：多人发送时对每位目标各自重建 `window`（后发言者能看到前面成员已发表的意见），payload 带 `roundtable: true`；单目标契约不变。
- **测试**：后端 1 例（三角色 lens 各不相同、含他人发言引用、prompt 互不相同）；前端 store 2 例补断言（roundtable 标记、后发言 window 递增含前序意见）。后端 **267 passed / 43 skipped**、前端 **493 passed**、lint 0 error、build 成功。零新增表/列。

**回归**：后端 **267 passed / 43 skipped**（原 266 + 1）；前端 **493 passed**；lint 0 error / 0 warning、build 成功。

#### typing 气泡显示当前发言角色（2026-11-24，用户「为什么输出的时候默认还是主 agent？」）

> 现象：@producer @engineer @counsel 后，「正在输入…」气泡仍显示「Mission」。

- 根因：`typingName` 从 `draft`（输入框草稿）解析被 @ 名单，但 `send()` 在发起请求前就把 `draft.value = ''` 清空，导致名单丢失、回退成「Mission」。
- 修复：
  - `mission.js` 新增 state `groupSpeakingName`；`sendGroupMessage` 的逐位回复循环里，每次请求前按当前 target 从群成员解析显示名（Mission 空 id 显示「Mission」），`finally` 清空。
  - `GroupChat.vue` typing 气泡改为 `store.groupSpeakingName || typingName`，草稿解析只作兜底（手动设 groupSending 的场景仍显示多 @ 名字）。
- 测试：组件 1 例（typing 跟随 groupSpeakingName 在 producer/engineer 间切换、不含「Mission」）、store 1 例（三个 target 依次记录发言名、结束清空）。前端 **494 passed**。

**回归**：前端 **494 passed**（原 493 + 1）、lint 0 error / 0 warning、build 成功；后端未改代码。

#### 多人评判上下文隔离：别把旧轮观点当本轮前提（2026-11-24，用户「这里并未提规模化问题，上下文信息是否有误？」）

> 用户实测：本轮只说「请针对个人介入图书带货分别发表意见和建议」，三位角色却都围绕「难以规模化」展开，counsel 还输出乱码 `(productor инженеры)`。核实后确认上下文确有误。

- 根因：
  - `mission.js` 的 `window = group.messages.slice(-12)` 把**上一轮同议题的旧回复**带进本轮。截图最上面那条 counsel 旧回复里正好有「时间和精力成本高且难以规模化」，三位角色看到后当成用户关切继承、反复复述。
  - `build_roundtable_prompt` 要求「点名对方角色」却没给规范名单，模型硬拼角色名时混入俄语 `инженеры`。
- 修复：
  - `mission.js`：多人评判时记录 `roundStart = group.messages.length`（push 用户消息前），window 只取**本轮**消息（用户消息 + 本轮已发言成员），后发言者仍能看到本轮前序意见；单目标保持原 `slice(-12)` 不变。
  - `chat_agent.py` 的 `build_roundtable_prompt`：新增第 3 条「本轮议题只以【用户消息】为准，不要假设用户认同对话里的任何观点，用户没提过的概念（成本/规模化）不要凭空当成共识」；引用他人必须原样照抄对话里出现的完整角色名，不得翻译/改写/拼接其他语言词。条目顺延到 7 条。
- 测试：store 用例种入带「旧回复：难以规模化」的历史消息，断言三份 window 均不含它、仍含本轮前序意见；后端用例断言新 prompt 含议题隔离与角色名规范。后端 **267 passed / 43 skipped**、前端 **494 passed**、lint 0 error、build 成功。零新增表。

**回归**：后端 **267 passed / 43 skipped**；前端 **494 passed**；lint 0 error / 0 warning、build 成功。

#### 移植 TradingAgents 股票投资 Agent 团队（2026-11-24，用户「从 TradingAgents 抽象股票投资 agent，形成 AI 团队纳入 mission」）

> 来源项目：`/Users/joe/Documents/pythonProject/TradingAgents`（LangGraph 12 角色，双辩论闭环）。硬约束仍是 11 表固定、alembic 零漂移。

- **移植边界**：12 个角色里抽 8 个**纯 prompt 角色**（多头/空头研究员、研究经理、交易员、激进/保守/中性风控、组合经理），它们本来不调外部数据 API；4 位分析师强依赖 yfinance 行情，暂不纳入，避免空转。人设逐条浓缩自各 `create_*.py` 的 system prompt，不虚构能力。
- **后端 `roles/registry.py`**：`ROLES` 新增 8 个任务型角色（14→23，无 prompt 文件、无新增表）；新增 `STOCK_INVESTMENT_ROLES` 顺序常量：多头→空头→研究经理→交易员→激进→保守→中性→组合经理（对齐 TradingAgents 的双辩论拓扑）。5 步流程 / 圆桌议事角色表不变，不污染既有链路。
- **后端 `agent_catalog_service.py`**：新增 `investment` 分类「股票投资」；补齐 `_BUILTIN_META`（头像/职责）、`_CHAT_PERSONA`（群聊自然人设，防吐 JSON）、`_ROUNDTABLE_LENS`（8 个专属视角锚点）；新增预设团队 `preset_stock_investment`「股票投资团」（8 成员，从团队卡片一键建群即可 @ 辩论）。
- **测试**：`test_agent_catalog.py` 角色数 15→23、分类含 investment、新增预设团队断言（成员 agent_id 顺序）、新增 1 例验证 3 个投资角色可经 `/agents/chat` 各自发言且 roundtable 人设/视角注入生效。
- **回归**：后端 **268 passed / 43 skipped**（原 267 + 1）、前端 **494 passed**、lint 0 error / 0 warning、build 成功；零新增表/列/迁移。已在前端智能体与 AI 团队页自动可见（目录数据驱动，无硬编码角色数）。

**备注**：8 位角色是「分析辩论人设」，不自带行情抓取；群里 @ 它们时需由用户提供股票代码/财报/新闻材料，或未来接数据源工具。这正是原项目 4 位分析师的角色边界，未越界虚构行情能力。

#### 群聊 @all 唤起全体成员（2026-11-24，用户「增加一个 @all 唤起所有人【默认排除主agent】的功能」）

> 需求：@all 等价于把当前群内所有成员都 @ 一遍，触发每人对本轮议题各回一条；Mission 默认不在被唤起之列。

- **前端 `GroupChat.vue`（纯前端实现，后端/store 零改动）**：
  - `mentionCandidates` 首位新增入口 `{ id: '__all__', name: 'all', avatar: '📢', roleCode: '全体成员' }`；点选（或键盘 Enter/Tab）经既有 `pickMention` 插入 `@all `，`@ 候选` 下拉里显示「全体成员」。
  - `detectMentionsFromText` 开头加正则 `/(^|[^\w])@all(?=$|[^\w])/`：命中即返回 `group.members` 全部具名成员。Mission 本就不是 `group.members` 成员（候选项 `__main__` 仅作展示/切回用），因此天然排除；`__all__`/`__main__` 不会被当成 agentId 传下去。
  - 边界保护：`@allen`（后接 `\w`）不触发全体，只按普通成员名匹配；多成员逐条 fan-out / roundtable / typing 发言名等既有逻辑全部复用。
- **测试**：组件新增 2 例（@all 全员高亮且 agentIds = 全体成员、候选 @all 入口插入文本且 @allen 不误触发）+ 修正 2 处候选数断言（3→4：Mission + @all + 2 成员）。前端 **496 passed**（原 494 + 2）、lint 0 error / 0 warning、build 成功；后端未改代码。零新增表/列。

#### 阶段一·股票数据检索技能接入（2026-11-24，用户「把 TradingAgents 相关的技能也迁入 mission」→ 选「分阶段：先轻量后完整」）

> 探索结论（决定范围的前提）：TradingAgents 没有 skill 概念，只有 9 个 LangChain `@tool` 数据工具（`get_stock_data/get_indicators/get_fundamentals/get_balance_sheet/get_cashflow/get_income_statement/get_news/get_global_news/get_insider_transactions`），经 `route_to_vendor()` 路由到 yfinance / Alpha Vantage，全强依赖外网；**8 个已迁移角色全是纯 prompt 综合者，原项目里 0 个持有工具**，工具只绑在当初未纳入的 4 个分析师上。mission 侧已有 `invoke_with_tools` function-calling 框架，但只挂了 `web_search`；群聊 `@` 链路本就 `use_tools=True`，接入点现成。

- **决定（阶段一：零新增依赖打通链路）**：不引入 yfinance/pandas/stockstats（避免破坏「23 项 pin 依赖 + 需 signoff」治理口径），先把「股票数据可获取」这条链路跑通，阶段二视效果再引入结构化行情源。
- **后端**：
  - 新增 `agent/tools/stock_data_tool.py`：`stock_data_search` callable，`build_query()` 按 aspect（quote/financials/news/all）拼定向检索词；复用 `web_search_tool.search_web`（Tavily）出结果，返回带「来源：公开网页检索，非实时行情终端」标注的精简文本；无 key 自动降级不抛异常；暴露 `dispatch_stock_data`。
  - 新增 `agent/tools/chat_tools.py`：`CHAT_TOOLS = [WEB_SEARCH_TOOL, STOCK_DATA_TOOL]` + `dispatch_chat_tool()` 按名路由。新增工具只在此登记，不改 `chat_agent.run`。
  - `chat_agent.run()`：`use_tools=True` 分支改挂 `CHAT_TOOLS`，工具提示同时说明两个工具的适用场景与「网页检索≠实时行情」边界。主聊 + 群聊 `@` 全链路自动可用，单目标/多目标 roundtable 契约不变。
- **前端** `GroupChat.vue` 的「连接」面板新增「股票数据检索 · stock_data_search · 网页检索非实时行情」条目（展示已挂载能力，非可点技能；不新增 slash 技能，避免群聊里 `/grill-me` 那种「只插入不解析」的假功能）。
- **测试**：新增 `backend/tests/test_stock_data_tool.py` 7 例（query 模板/缺 symbol 报错/无 key 降级/来源标注+传参/dispatcher 路由/双工具路由/chat_agent 挂载双工具）；改 `test_web_search_tool.py` 1 处断言（精确单工具 → 包含断言）；前端连接面板断言 +2。
- **回归**：后端 **275 passed / 43 skipped**（原 268 + 7）、前端 **496 passed**、lint 0 error / 0 warning、build 成功；`py_compile` 通过。零新增表/列/依赖。

**阶段二待办（未做，需用户验证阶段一效果后再定）**：视使用效果决定是否引入 yfinance/Alpha Vantage 拿结构化行情与财报（需新增依赖 + signoff），并补齐 4 个数据分析师角色形成完整股票团；若只是偶尔查个股，现有网页检索已够用，可不做。

#### 修复：股票角色回答无数据佐证——服务端预取注入（2026-11-24，用户截图「回答都没涉及数据佐证，是否联网没用起来？」）

> 用户实测：@all 股票投资团问「英伟达股票怎么看」，8 位成员回答全是 CUDA 生态/华为竞争等定性记忆，零数字零来源。

- **实机诊断（真实 agentenv + 真实 LLM + Tavily，临时脚本跑完即删）**：
  - ① 环境自检：`TAVILY_API_KEY` 存在、backend=praison、`CHAT_TOOLS=[search_web, search_stock_data]`、model=`openai/THUDM/GLM-4-9B-0414`、后端进程启动晚于工具代码修改（已加载）。
  - ② 工具单独调用 `stock_data_search('英伟达', quote)`：**正常返回真实数据**（股价 125.53、52周区间 124.50~243.37、市盈率 13.37、45 位分析师买入、目标价 244.18 等），证明工具与 key 都没问题。
  - ③ 真实 LLM 带工具调用（复现群聊提问）：日志 `tool_calls=[]`，回答是凭记忆的定性判断——**根因确认：GLM-4-9B 小模型没有自主发起 function calling**，prompt 末尾的「可用工具」软提示对它无效。
  - ④ 对照实验（把②的真实数据块拼进 prompt 再调 LLM）：回答立刻变成「143.72 美元、市盈率 13.37、45 名分析师买入、看涨 94.52%」等带数字的实证分析——证明「服务端注入数据块」方案有效。
- **决定（对症修复：不指望模型 function calling，服务端先检索再注入）**：
  - `agent_chat_service.py` 新增 `_stock_data_block()`：`live` 模式 + 股票投资团角色（`STOCK_INVESTMENT_ROLES` 8 位）时，服务端先调 `search_stock_data(message, "all", 4)`，把结果作为【实时数据参考（系统联网检索…务必据此作答）】块拼到 `user_message`，并强制「引用具体数字、不要只凭记忆」。三类 prompt 分支（roundtable/persona/plain）自动继承。
  - 短 TTL 缓存 `_STOCK_DATA_CACHE`（45s，按消息文本 key）：@all 时 8 位成员同议题只联网一次，避免 8 倍 Tavily 调用。
  - 三重降级：`dry_run` 不联网、非股票角色不预取、检索失败/无 key 返回空块，均不中断对话；单聊/其他角色行为逐字不变。
- **测试**：`test_agent_catalog.py` 新增 4 例（live 股票角色注入数字+来源+佐证指令、TTL 缓存同议题只联网一次、非股票/dry_run 跳过预取、检索失败降级）+ autouse 清缓存 fixture。
- **回归**：后端 **279 passed / 43 skipped**（原 275 + 4）、`py_compile` 通过；前端零改动（阶段一已验证 496 passed）。零新增表/列/依赖。
- **效果验证**：服务端注入脚本实测 prompt 含数据块标题、真实股价数字、来源链接、强制佐证指令，四项全 True。

**备注**：此修复不依赖模型是否发起 tool_call，故对 GLM-4-9B 等不会 function calling 的小模型同样生效；工具调用链（`invoke_with_tools` + `CHAT_TOOLS`）仍保留，供未来换用支持 function calling 的模型时自动恢复模型自主调用。

#### 修复：群聊发送中重进视图导致「我发的消息消失」（2026-11-24，用户截图「我发的消息怎么没有显示了？」）

> 现象：@all 股票团后，界面只剩若干 agent 回复 + typing 气泡，用户刚发的那条消息凭空消失。

- **根因（临时复现脚本实测，跑完即删）**：`sendGroupMessage` 持有 `group` 对象引用并持续 push 用户消息与各成员回复；但 `setTopView('group')` → `loadGroupSessions()` 会用 localStorage 的「发送前快照」**整体替换 `this.groupSessions`**。在途 send 继续 push 到被孤立的旧对象，实时数组里没有用户消息，而 `groupSending` 是独立 state 仍为 true，于是只剩 typing 气泡。复现脚本实测 `is-user` 数由 1→0，与截图一致。
- **修复** `frontend/src/stores/mission.js`：
  - `loadGroupSessions()` 开头 `if (this.groupSending) return`——发送中禁止用快照覆盖在途会话；
  - `sendGroupMessage` 在 push 用户消息后立即 `this._persistGroupSessions()`——即便整页刷新，重载后仍能看见自己发的那条（回复可重新等待）。
- **测试** `store.spec.js` +1 例：慢 fetch 占位期间断言用户消息已 push 且已落盘、`loadGroupSessions()` 不覆盖、放行后两条 agent 回复齐全。
- **回归**：前端 **497 passed**（原 496 + 1）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 澄清：多角色回复本就逐条即时显示（2026-11-24，用户「一个角色回答完就发出来，不要等全部完成才一起回复」）

> 用户看截图以为回复是「等所有角色完成才一起显示」。实测确认现有实现已是逐条即时渲染，无需改逻辑；补回归用例锁定行为。

- **实测（临时错峰脚本，跑完即删）**：两位成员 a/b，a 的 fetch 40ms 返回、b 600ms 返回。DOM 在 200ms 已是 `[我、a 回复、⏳b 正在输入]`，b 回复 600ms 到达后才追加——证明第一位回复时第二位仍在 typing，逐条即时显示成立。
- **现有机制**：`sendGroupMessage` 的 `for` 循环里每次 `await` 拿到回复就立即 `group.messages.push`，不攒批；`GroupChat.vue` 有 `watch(() => group.value?.messages?.length, scrollBottom, { flush:'post' })`，每追加一条就滚到底部，无需等循环结束。
- 用户看到的「一起出现」实为上一问题（发送中 `loadGroupSessions` 覆盖在途数组）导致消息消失、重载后集中显现的连带现象，已随上一条修复解决。
- **测试**：`components.spec.js` +1 例（错峰 fetch：a 回复时 b 仍 typing、b 到达后追加且 typing 消失）。
- **回归**：前端 **498 passed**（原 497 + 1）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 群聊消息显示发送时间（2026-11-24，用户截图「这些回复的时间给添加上去」）

> 消息数据本就带 `at: Date.now()`（用户消息与各成员回复 push 时均有），只缺渲染层展示。

- **前端 `GroupChat.vue`**：`gm-msg-meta` 角色名旁新增 `<time v-if="m.at">{{ formatTime(m.at) }}</time>`；`formatTime()` 输出本地 `YYYY-MM-DD HH:mm:ss`（年月日 + 时分秒均补零、`tabular-nums` 对齐），无效时间戳返回空。`v-if="m.at"` 兼容旧持久化消息（无 `at` 则不显示）。用户消息右对齐，时间用 flex 布局跟在名字后。
- **测试** `components.spec.js` +1 例：两条带 `at` 的消息显示 `2026-01-02 09:05:07`、一条无 `at` 的旧消息不显示 `<time>`。
- **回归**：前端 **499 passed**（原 498 + 1）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 加固：切走再切回时陈旧快照不再抹掉已发消息（2026-11-24，用户「发消息后切到 AI 团队再切回，消息显示不出来」）

> 现象与 22:03 已修问题同类，但根因是 `loadGroupSessions()` 无条件用 localStorage 快照整体替换内存会话：只要快照早于最近一次发送（竞态/旧标签页写入/时序偏差），切回群聊时就会把内存里已显示的消息抹掉。

- **排查**：临时脚本复现了发送中切走、切回、创建团队群、陈旧快照覆盖等多条路径（跑完即删）。带 22:03 修复的当前代码在新建上下文里均通过；vite（16:47 启动）提供的模块也含两处修复。但用户浏览器标签页可能持有修复前的 store 实例；且现有「发送中 return + 即时落盘」无法防御「快照本身陈旧」这一情形。
- **修复** `stores/mission.js` 的 `loadGroupSessions()`：按会话 id 对齐内存与快照，**每条会话取 `messages` 更长的一侧**（内存消息多于快照即保留内存的，反之取快照），再把合并结果 `_persistGroupSessions()` 回写，避免下次再读旧短列表。`currentGroupId` 仍以快照为准（若存在）。此为幂等自愈，任何重载顺序都不丢消息。
- **测试** `store.spec.js` +1 例：localStorage 为发送前快照、内存为发送后完整会话，`setTopView('teams')`→`setTopView('group')` 后消息仍在且快照已回写完整列表。
- **回归**：前端 **500 passed**（原 499 + 1）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

**备注**：用户需刷新浏览器标签页（Cmd+Shift+R）加载 22:03 及本次修复后的 store 模块；合并保护只在修复后的代码里生效。

#### 群聊发送失败重试机制（2026-11-25，用户截图多条「[发送失败] 服务器内部错误」→「针对失败的，能否有重试触发的机制？」）

- **store `mission.js`**：
  - `sendGroupMessage` 失败分支 push 的失败气泡现在携带 `failed: true` + `retry` 上下文（原文 `message`、`agentId`、`window`、`roundtable`、图片/文件附件），供原样重发，避免用户手输、也避免重试时 window 与首次不一致。
  - 新增 `retryFailedMessage(index)`：复用 `MissionRepository.sendGroupMessage` 原样重发（live + roundtable/附件透传），成功则把该失败气泡**原地替换**为正常回复并更新 preview、落盘；再失败则更新失败文案时间、保留重试上下文；用 `groupSending` 互斥避免并发。
  - 新增 `retryAllFailedMessages()`：从后往前遍历失败消息逐条重试（避免 splice 改变前面下标）。
- **前端 `GroupChat.vue`**：失败气泡内加「⟳ 重试」单条按钮；群头部在存在失败时显示「⟳ 重试全部失败（N）」批量入口；两者发送中禁用。失败气泡用 `--bad-bg/--bad-line` 样式区分。
- **测试**：`store.spec.js` +2 例（失败上下文保存 + 单条成功替换；批量从后往前）、`components.spec.js` +2 例（按钮渲染与点击调用、无失败时不显示入口）。
- **回归**：前端 **504 passed**（原 500 + 4）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 兼容历史失败消息的重试（2026-11-25，用户「前端没有重试按钮，是什么原因？」）

> 用户截图里 6 条 `[发送失败] 服务器内部错误` 时间戳是 09:47，早于重试机制上线。核实 vite 提供的模块已含按钮与 action（非代码未加载）。真正原因：这些历史失败气泡是旧代码 push 的，只有 `text`，没有 `failed`/`retry` 字段，按钮 `v-if="m.failed && m.retry"` 与 `failedCount` 都判不出来。

- **修复**：
  - store 新增 `_isFailedMessage(m)`：`m.failed || /^\[发送失败\]/.test(m.text)`，新格式与历史格式统一识别；`retryAllFailedMessages` 改用它。
  - store 新增 `_retryContextFor(group, index, failed)`：历史消息无 `retry` 时从上下文重建——向前找最近一条用户消息作原文、`agentId` 用气泡自身、window 取该用户消息之后到当前之间（剔除失败气泡）、同轮多条失败指向多位目标则推断 `roundtable: true`。重试再失败时把重建的上下文写回消息（下次直接复用）。
  - 组件 `GroupChat.vue` 加同款 `isFailed(m)`，失败气泡样式、单条按钮、批量入口计数全部改用它。
- **测试**：`store.spec.js` +1 例（历史格式重建参数：原文/agentId/roundtable 推断）、`components.spec.js` +1 例（历史格式也显示按钮与批量入口）。
- **回归**：前端 **506 passed**（原 504 + 2）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

**备注**：用户需硬刷新浏览器加载本次代码；历史失败气泡刷新后即出现「⟳ 重试」按钮。

#### 阶段一最小试点：分层记忆 + 相关性召回（2026-11-25，用户「把阶段一的最小试点做出来」）

> 选型结论：TencentDB Agent Memory 为主方向，Hy-Memory 2.0 只借鉴分层/版本化思想。阶段一坚持零新增表/依赖，事实源仍是 `audit_log` 的 `global_memory` 配置行（append-only）。

- **分层存储**：`after_json` 可选带 `entries`（四层 `identity`/`preference`/`fact`/`episode`，每条含 id/layer/text/tags/at/supersedes），物理仍只有 `audit_log` 一张表。写入只 INSERT 新快照（version 递增，历史行保留），`upsert_entry()` 同 id 覆盖。
- **召回**：新增 `app/services/memory_recall.py`，纯 Python 字符 bigram Jaccard × 层级权重 × 时间衰减 + 4000 字符预算（identity 层无条件入选、上限 600），不引入向量库。老格式（只有 text）原样返回，空记忆返回空串，prompt 逐字不变。
- **接入**：单聊 `load_memory_text(session, query)`、圆桌摘要、群聊 `agent_chat_service.chat` 均改用 `memory_service.recall_text(query)`；PUT `/api/v1/memory` 支持 entries，空 entries 时不输出该字段以保持老响应逐字兼容。
- **测试**：新增 `tests/test_memory_recall.py`（11 例：身份层常驻、相关性排序、字符预算、时间衰减、脏数据过滤、append-only 版本、upsert 覆盖、老格式降级、API entries、prompt 注入）；`test_memory_and_artifacts.py` 沿用不改。
- **回归**：后端全量 **290 passed / 43 skipped**（原 279 passed，+11），0 失败。零新增表/列/依赖。

#### 统一日志格式（2026-11-25，用户截图「该日志格式不一致，请统一」）

> 现象：同一事件 `llm_tool_call_done` 既输出 `2026-... - mission.api - INFO - service.py:351 - event=...`（key=value），又输出 `[15:16:00] service.py:351 INFO {json}`（uvicorn 默认）；request_start/end 同样混排，还夹着 `WARNING: Watchfiles...` / access 默认行。

- **根因**：`app/core/logging.py` 的 `mission.api` 挂了 `ReadableJsonFormatter`，但 `propagate=True`；`app/main.py` 注释声称把 dictConfig 喂给 uvicorn，实际 `uvicorn.run(...)` 没传 `log_config`，于是 uvicorn 给 `uvicorn.*` 配自己的默认 formatter（`[HH:MM:SS] ...`），两套格式混排。
- **修复**：
  - `app/core/logging.py` 新增 `LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"` 与 `build_log_config()`：一条 dictConfig 覆盖 `mission.api`/`uvicorn`/`uvicorn.error`/`uvicorn.access`/root，全部共用 `ReadableJsonFormatter` + `LOG_FORMAT` + `LOG_DATEFMT`，`propagate=False` 防重复输出。
  - 模块级 `_logger` 的 handler 同样带 `datefmt`，并关闭 propagate。
  - `app/main.py` 的 `uvicorn.run(..., log_config=build_log_config())` 落实注释。
- **测试** `test_b10_agent_runner.py` +1 例：断言 config 结构、各 logger 的 formatter `_fmt`/`datefmt` 一致、propagate 关闭。
- **回归**：后端全量 **291 passed / 43 skipped**（原 290 +1），0 失败。零新增表/列/依赖。

#### 发现页改为 Teamily Discover 风格双 tab + 横向卡片（2026-11-25，用户「智能体和AI团队按照teamily这样排列」）

> 截图红框标注 Teamily 顶部的「智能体 / AI 团队」双 tab。此前 mission 这两个视图各自独立且无页面内切换，卡片为纵向堆叠。

- **`AgentDiscover.vue`**：
  - 顶部新增 `.view-tabs` 双 tab（智能体 / AI 团队），点击走 `store.setTopView(target)`，与左侧导航高亮同步；`aria-selected` + active 样式（绿色下划线）。
  - 卡片从纵向改为 Teamily 式横向：左头像（40px 圆角）、中间 `.card-main`（标题 + 两行截断描述 + 成员/标签）、右侧 `.card-foot`（聊天/创建按钮）。
  - 分类 pill 改为带边框圆角、hover/active 变色；卡片 hover 加描边与阴影。
- **测试** `components.spec.js` +1 例：断言两个 tab 文案、active 状态、横向卡片结构（`.card-main`/`.card-desc`/`.card-foot`），点击 tab 后 `store.topView` 切换。
- **回归**：前端 **507 passed**（原 506 +1）、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 去掉重复的「AI 团队」入口（2026-11-25，用户「『AI 团队』入口去掉」）

- 保留 Teamily 式发现页顶部双 tab 作为唯一团队页入口；从 `AppSidebar.vue:41-52` 的 items 与 `TopBar.vue` 的 tab 列表里移除 `AI 团队` 项（左侧栏 10→9 项、TopBar 7→6 tab）。
- `components.spec.js` 对应把 TopBar tab 断言从 7 项改为 6 项。
- **回归**：前端 507 passed、lint 0 error / 0 warning、build 成功；后端零改动。零新增表/列/依赖。

#### 通用工作流编排落地：左侧「工作流」入口 + 完整执行语义 + 五步流程桥接（2026-11-25）

> 用户「左侧菜单栏增加工作流，完整引入执行语义，然后现有的五步流程用通用工作流重构」。按治理要求先落 `docs/ADR-workflow-orchestration.md`（状态 implemented），零新增表/依赖。

- **后端**：
  - `app/repositories/chat_repo.py` 新增 `latest_workflow/insert_workflow/latest_workflow_run/list_workflow_runs/insert_workflow_run`：定义与 run 状态均写 `audit_log`（`target_type=workflow|workflow_run`，append-only 最新投影）。
  - `app/schemas/workflow.py`：`WorkflowNode/Edge/Definition/SaveIn/RunIn/RunState/ApproveIn`，节点 kind `agent|script|human_gate|echo`；`depends_on` 校验、边端点校验。
  - `agent/runtime/workflow_engine.py`：DAG 拓扑波次调度、重试、`human_gate` 等待/审批、`on_failure=skip|abort`、`script` 模板替换（无 eval）；状态快照写 audit_log。
  - `agent/runtime/workflow_bridge.py`：`DEFAULT_FLOW_SPEC` ↔ `WorkflowDefinition` 双向映射（9 节点/10 边、坐标布局），`is_five_step_compatible()` 守住既有引擎契约。
  - `app/api/v1/workflow.py`：`/workflows` CRUD、run 启动/继续/查询、gate 审批、SSE `/runs/{id}/stream`；`app/main.py` 注册路由并修 `handle_validation` 的 JSON 序列化（default=str）。
  - 测试 `tests/test_workflow.py` 7 例：拓扑/环检测/DAG 重试/审批/失败策略/桥接/schema 契约。
- **前端**：
  - `repository.js` +8 API；`stores/mission.js` +工作流 state/actions、`setTopView` 白名单加 workflow。
  - 新组件 `WorkflowCanvas.vue`（自研 DOM 节点 + SVG 贝塞尔连线 + 端口拖拽建边 + 平移/缩放/适配 + 缩略图 + 撤销重做 + 节点配置面板，零新依赖）与 `WorkflowView.vue`（运行控制、节点状态、事件流 SSE、审批、历史运行）。
  - `App.vue` 挂载视图并隐藏 TopBar/workbench；`AppSidebar.vue` 加「工作流」入口（⌗）。
  - `docs/design.md` 3.0.1 注册 L13/L14；`components.spec.js` 文件数 26→28、+3 例工作流测试。
- **回归**：后端 **300 passed / 43 skipped**、前端 **510 passed**、lint 0 error/0 warning、build 成功。零新增表/列/依赖。

#### 工作流通用化：五步只是预置实例（2026-11-26，用户「工作流是通用的，允许用户建其他工作流，5步编排只是其中一个工作流实例」）

- **后端**：
  - `chat_repo.list_workflows()` 列出所有已存定义（按 workflow_id 取最新投影）；API `GET /workflows` 返回全部（含预置 default-five-step，去重）。
  - `POST /{id}/runs` 去掉 `is_five_step_compatible` 门禁，改为通用校验 `topological_waves(definition)`（仅要求 DAG 无环）；`workflow_bridge.is_five_step_compatible` 保留但不再被 API 调用。
  - `workflow_engine` 默认注册 `agent` handler（`meta.template` 的 `{{node}}` 替换或 `meta.output`，确定性摘要、不发 LLM 调用，避免无 guard 票据出域）；任意 DAG 的 agent 节点都能跑通。
- **前端**：`WorkflowView.vue` 新增「＋ 新建」——`window.prompt` 取名，生成 `wf-<ts>` id 与单节点空白定义并保存，下拉列出所有工作流；文案改为「五步流程只是预置实例之一」。
- **测试**：后端 `test_workflow.py` +2 例（任意 DAG 三节点链、agent handler 确定性输出；五步非门禁）、前端 +1 例（新建非五步工作流并保存）。
- **回归**：后端 **302 passed / 43 skipped**、前端 **511 passed**、lint 0 error/0 warning、build 成功。零新增表/列/依赖。

#### 通用工作流 agent 节点真实调用（2026-11-26，用户「要」= 上一轮 signoff 追问）

> 上一轮边界说明「画布 agent 节点是占位执行；要真实调用需接 guard 票据 + 人设解析」，用户回复「要」。按 opt-in 实现，五步 golden 与默认占位语义不变。

- **后端**：
  - `schemas/workflow.py`：`WorkflowRunIn` +`approval_ref`/`execution_approval_ref`；`WorkflowRunState` +`mode`/两票据（持久化，续跑恢复授权上下文）；`WorkflowNodeState.error` 现正确写入失败原因（修既有缺陷）。
  - `workflow_engine.py`：`start()` 保存 mode/票据；`run()` 把 `session/mission_id/mode/actor_ref/票据/emit` 回调注入 handler 的 `meta._ctx` 副本（不改持久化定义）；新增 `_real_agent_handler`——仅 `meta.use_llm=true` 生效，复用 `resolve_agent_prompt()` + `RunSpec` + `runner.run()` 过 guard；`meta.auth_scope` 映射 deliberation/execution scope；live 缺 mission_id/票据则本地返回 error 不触网，dry_run 无票走 `RunMode.DRY_RUN`；token usage 以 `llm_usage` 事件回写 SSE。
  - `api/v1/workflow.py`：`start_run` 透传 mode + 票据到引擎。
- **前端**：
  - `WorkflowView.vue`：「运行设置」折叠区（dry_run/live、议题 ID、议事票、执行票）；`start()` 透传；`stores/mission.js` 的 `startWorkflowRun(id, mode, opts)` 支持票据参数。
  - `WorkflowCanvas.vue`：agent 节点配置面板加「真实调用」勾选、agent_id、授权 scope、任务 prompt。
- **测试**：后端 +2（live 缺执行票被拒且 runner 未被调用、dry_run 无票放行且 auth=None），前端沿用既有 511 例（新增配置由 lint/build 覆盖）。
- **回归**：后端 **304 passed / 43 skipped**、前端 **511 passed**、lint 0 error/0 warning、build 成功。零新增表/列/依赖。

#### 修复工作流画布无法拉线（2026-11-26，用户截图「工作流无法拉线？」）

- **根因**：`onPortOutDown` 用 `stage.setPointerCapture()` 捕获指针，导致 `pointerup` 被派发到 stage 而非目标输入端口，`onPortUp` 永不触发；`onStageUp` 直接清空 linking，线丢失。
- **修复** `WorkflowCanvas.vue`：节点 DOM 加 `data-node-id`；`onStageUp` 在 linking 时用 `document.elementFromPoint(clientX, clientY)` 取落点元素的 `.closest('.wf-node')` 反查目标 id；抽出 `addEdge(source, target)` 供 stage 落点与端口 pointerup 共用（去重 + 同步 `depends_on`）。现在拖到目标节点任意位置或输入端口都能建边，不要求精确命中端口。
- **测试** `components.spec.js` +1：stub `document.elementFromPoint` 返回目标节点，从输出端口 pointerdown → pointermove → stage pointerup，断言生成 1 条边且发 `change`。
- **回归**：前端 **512 passed**（原 511 +1）、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复画布无法点中其他节点（2026-11-26，用户截图「没法点中其他节点」）

- **根因**：与拉线失效同源——`onNodeDown` 的 `setPointerCapture` 让 `pointerup` 落在 stage，节点上的 `@click` 不生成，选中状态不切换；且纯点击也会触发 `commit()` 污染撤销栈。
- **修复** `WorkflowCanvas.vue`：`onStageUp` 用 `elementFromPoint` 落点反查节点 id，非拉线状态下直接 `selected = targetId`；`drag` 增加 `moved` 标记（在 `onStageMove` 中真实位移才置 true），`onStageUp` 仅在 `drag.moved || linking` 时 `commit()`。
- **测试** `components.spec.js` +1：点节点甲后落点在节点乙，断言乙 `.selected` 且配置面板显示乙名称、未触发 `change`。
- **回归**：前端 **513 passed**（原 512 +1）、lint 0 error/0 warning、build 成功；后端零改动。

#### 画布点空白关闭节点配置（2026-11-26，用户截图「点在画布上时，该节点的信息能否关闭？」）

- `WorkflowCanvas.vue`：节点配置面板加 `✕` 关闭按钮（`.wf-props-close`）；`onStageUp` 在落点非节点、非拉线、非拖拽节点时清空 `selected`，点画布空白即关闭面板。
- 测试：扩展「点击节点可切换选中」用例，追加点空白关闭与点击 ✕ 关闭两段断言。
- 回归：前端 **513 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复节点配置面板内交互误关（2026-11-26，用户截图「为什么点红框的这里也会消失呢？」）

- **根因**：配置面板（`.wf-props`）里的复选框/输入框/下拉框的 `pointerup` 冒泡到 stage，`onStageUp` 用 `elementFromPoint` 取到的是面板元素而非节点，被当成「点画布空白」清空 `selected`，面板误关闭。
- **修复** `WorkflowCanvas.vue`：`onStageUp` 开头若 `e.target.closest('.wf-props, .wf-toolbar, .wf-minimap')` 则直接 return，不执行落点判定；工具栏与缩略图同样豁免。
- **测试**：扩展「点击节点可切换选中」用例，追加在面板内勾选「真实调用」后面板仍打开且勾选生效。
- **回归**：前端 **513 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 允许删除自定义工作流（2026-11-26，用户「只允许新增工作流，还要允许删除」）

- **后端（append-only，零新增表）**：`chat_repo.insert_workflow_deleted()` 写 `action=workflow_deleted` 的 tombstone 审计行；`list_workflows()` 按 workflow_id 取最新一行并过滤 tombstone；`latest_workflow()` 遇 tombstone 返回 None（删除后 get/save/run 不再复活）；物理历史行保留。`DELETE /api/v1/workflows/{id}` 拒绝 `default-five-step`（422），其余删除后返回成功。
- **前端**：`repository.deleteWorkflow()`、`store.deleteWorkflow()`（本地过滤列表）；`WorkflowView.vue` 下拉旁加「删除」按钮（默认工作流禁用），`window.confirm` 确认后删除并切回默认工作流。
- **测试**：后端 +1（保存→列表可见→默认删除 422→删除→列表消失→get 404）；前端扩展新建用例，+删除调用与默认禁用断言。
- **回归**：后端 **305 passed / 43 skipped**、前端 **513 passed**、lint 0 error/0 warning、build 成功。

#### 工作流页面去掉顶部五步步骤条（2026-11-26，用户截图「工作流页面，红框的内容去掉」）

- `App.vue`：`rail-row`（StageRail 五步阶段轨 + ModeBar 分步开关/一键运行/5步编排）与 `flow-panel` 的 v-if 排除列表补上 `workflow`；此前只排除了 TopBar/workbench，导致工作流页仍残留五步控件。
- 测试 `components.spec.js` +1：工作流视图下 `.rail-row`/`.stage-rail`/`.mode-bar`/`.top-bar` 均不存在，`.wf-view` 存在。
- 回归：前端 **514 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复点击运行后节点一直 pending（2026-11-26，用户截图「为什么点了运行之后，一直没有进展？」）

- **根因**：`POST /workflows/{id}/runs` 只调 `engine.start()` 写入初始状态（仅 `run_started` 事件、所有节点 pending），从不调用 `engine.run()`；进度只能靠用户再手动点「继续运行」才推进。
- **修复** `api/v1/workflow.py`：`start_run` 在 `engine.start()` 后立即 `engine.run()` 推进一次；`run()` 遇 `human_gate` 自然停在 waiting 并返回，不会一直 pending。前端无需改动（启动响应已是推进后状态，SSE 重放 + 去重）。
- **测试** +1：启动响应 status 为 waiting/succeeded、节点不再全 pending、含 node_succeeded 事件，GET 查询与启动响应状态一致。
- **回归**：后端 **306 passed / 43 skipped**、前端 **514 passed**、lint 0 error/0 warning、build 成功。

#### 修复 waiting 状态点「继续运行」无效 + gate_waiting 事件刷屏（2026-11-26，用户截图「点继续运行没什么用？」）

- **根因**：`human_gate` 节点处于 waiting 时必须先审批（`engine.approve` 记入 state.approved），单纯 `run()` 只会再次撞同一 gate；前端却在 waiting 时同时显示「继续运行」，误导用户反复点击。且每次 `run()` 都追加一条 `gate_waiting` 事件，事件流刷屏。
- **修复**：
  - 前端 `WorkflowView.vue`：waiting 时隐藏「继续运行」，改为紫色提示「需先在顶部点通过/驳回完成人工审批，再点通过自动推进」；顶部「通过」按钮已内含 approve+continue 完整链路。failed 才显示「继续运行」。
  - 后端 `workflow_engine.py`：`gate_waiting` 事件幂等——节点已是 waiting 时不重复追加。
- **测试**：后端扩展 gate 测试（重复 run 不重复事件、审批后 succeeded）；前端 +1（waiting 显示提示、无继续运行按钮）。
- **回归**：后端 **306 passed / 43 skipped**、前端 **515 passed**、lint 0 error/0 warning、build 成功。

#### 人工审批关口节点上直接提供通过/驳回按钮（2026-11-26，用户截图「这个没有人工确认的弹窗或者其他按钮」）

- **根因**：waiting 的 `human_gate` 只能在页面顶部点「通过/驳回」，画布节点本身无确认入口，用户误以为没有人工确认机制。
- **修复**：`WorkflowCanvas.vue` 对 `kind==='human_gate' && status==='waiting'` 的节点渲染「通过 / 驳回」小按钮（`pointerdown.stop` + `click.stop` 避免触发拖拽/选中），emit `decide({nodeId, decision})`；`WorkflowView.vue` 抽象 `decideNode()` 供顶部按钮与节点按钮共用（审批后自动 continue）。按钮样式与主题一致。
- **测试** `components.spec.js` +1：waiting gate 节点显示两按钮，点「通过」emit 带正确 nodeId/decision。
- **回归**：前端 **515 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复节点审批按钮误弹节点配置面板（2026-11-26，用户截图「点通过时，同步触发了弹窗」）

- **根因**：节点内「通过/驳回」按钮只 `.stop` 了 `pointerdown` 和 `click`，`pointerup` 仍冒泡到 stage 的 `onStageUp`；落点在 gate 节点内 → 被当成点节点 → `selected = nodeId`，弹出配置面板。
- **修复** `WorkflowCanvas.vue`：两个审批按钮加 `@pointerup.stop`；`onStageUp` 豁免列表补 `.wf-gate-actions` 作兜底。
- **测试**：扩展审批按钮用例——stub `elementFromPoint` 返回 gate 节点，点「通过」后 emit 正确 decide 且 `.wf-props` 不存在（证明未误选中）。
- **回归**：前端 **515 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复画布「适配」后内容被工具栏遮挡（2026-11-26，用户截图「点击适配，内容被遮挡」）

- **根因**：`fit()` 只按画布外框算缩放，顶部仅留 30px，而浮动工具栏在 top:10px、高约 30px，适配后最上排节点被工具栏盖住；且内容贴左上角、未利用可用区居中。
- **修复** `WorkflowCanvas.vue` 的 `fit()`：设 `padL=48, padR=24, padT=64, padB=26`，可用区 = 画布尺寸减去这些边距（工具栏/缩略图），缩放按可用区计算，并在可用区内居中（`tx/ty` 加居中偏移）。
- **测试** +1：stub clientWidth/Height=800×500，点适配后断言 viewport transform 的 tx≥48、ty≥64。
- **回归**：前端 **516 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 默认加载视图也避免内容遮挡（2026-11-26，用户截图「默认设置时，是否也不应该有内容遮挡呢？」）

- **根因**：上一轮只修了手动点「适配」的 `fit()`，但画布初始 `tx=40, ty=30, scale=1`，且定义异步加载后没有自动调用 fit——默认视图仍被工具栏/侧栏遮挡。
- **修复** `WorkflowCanvas.vue`：默认 `tx=48, ty=64`（工具栏安全边距）；`onMounted` 后 `nextTick` 自动 `fit()`；`watch(props.definition)` 在父组件替换定义（首次加载/切换工作流）后自动 `fit()`。用户手动平移/缩放不被覆盖（编辑 graph 不改 props.definition）。
- **测试**：扩展适配用例，断言挂载后 viewport transform 的 tx≥48、ty≥64（无需点按钮）。
- **回归**：前端 **516 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 修复点保存「没反应」（2026-11-26，用户截图「点保存，没反应」）

- **排查**：临时复现脚本确认勾选「真实调用」后 dirty 正确置位、保存按钮解除 disabled、change 事件发出，按钮本身无 bug。真实问题是**保存成功无任何反馈**：无 toast、服务端新版本未同步回本地、Canvas 的 dirty 未清（按钮外观不变），用户误以为没执行。
- **修复** `WorkflowView.vue` 的 `save()`：保存成功后用服务端返回的 definition 覆盖本地 `definition.value`（version 变化触发 Canvas watch，dirty 清零、按钮变灰作为完成信号）+ `store.showToast('工作流「X」已保存（vN）')`；失败时 toast 显示具体错误。
- **测试** +1：mock saveWorkflow 返回 v2 快照，emit save 后断言调用一次且出现「已保存」toast。
- **回归**：前端 **517 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 澄清「改了真实调用配置，节点为何没真实执行」（2026-11-26，用户截图「为什么这里没有真实执行」）

- **原因**：S2-research 在本次 run 启动时（06:40:32）已按旧定义执行完并写 succeeded；用户是运行后才勾选「真实调用 / agent_id / 执行票 scope」——改的是工作流定义快照，不回灌已完成的 run 状态。且默认运行设置是 dry_run，即使新 run 也走 `RunMode.DRY_RUN`，不真实出域。
- **改进（纯提示，零逻辑改动）**：`WorkflowCanvas.vue` 在勾选「真实调用」下显示橙色提示「仅对重新运行生效；需在运行时选 live 并填对应票据，dry_run 不会真实出域」；`WorkflowView.vue` 运行按钮加 title「按当前定义启动新运行」；保存 toast 追加「改动需点运行开新运行才生效」。
- **测试**：扩展保存反馈用例，断言 toast 含「新运行」。
- **回归**：前端 **517 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 运行失败时显示具体报错信息（2026-11-26，用户截图「报错了，看不到具体报错信息」）

- **排查**：截图中 `c5b59550207044ed` 这次 run 的后端状态已包含 `node_failed.reason` 与 `node_states[].error`：`live 模式缺少 approval_ref（deliberation scope）`。front 端事件流模板只渲染事件名和 node_id，未渲染 `reason/error`，运行面板也未使用节点 `error`，所以用户只看到 `node_failed: S2-compliance`。
- **修复** `WorkflowView.vue`：顶部新增红色失败详情条（优先取失败节点 `error`，回退到最近 `node_failed.reason`）；失败节点行下方直接显示 `error`；事件流在事件名下方显示 `reason/error/message` 并支持换行，长报错不溢出。
- **测试**：前端 +1（失败原因在顶部、节点、事件流三处可见）；后端扩展失败用例，断言 reason 同时写入 `node_states[].error` 与 `node_failed.reason`。
- **回归**：前端 **518 passed**、lint 0 error/0 warning、build 成功；后端 **306 passed / 43 skipped**。

#### 工作流运行设置支持一键签发票据（2026-11-26，用户截图「需要填什么？」）

- **原因**：用户在 live 模式被 guard 拒绝后，不知道 `approval_ref/execution_approval_ref` 应填什么；占位符 `delib-... / exec-...` 看起来像要手填的样例，实际需要服务端签发的一次性票据。
- **修复**：`stores/mission.js` 新增 `issueWorkflowGrant(kind, missionId, roles)`，复用 D4 `authorizeDeliberation` / `authorizeExecution` 签发接口；`WorkflowView.vue` 两个票据输入右侧加「签发议事票 / 签发执行票」按钮，签发后自动填入输入框并 toast 提示有效期，未填议题 ID 时按钮禁用；提示补充「票据一次性、议事票 10 分钟有效」。
- **测试**：前端 +1（两按钮按 26 号议题签发并把 `delib-test/exec-test` 写入对应输入）。
- **回归**：前端 **519 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 精简工作流设置项（2026-11-26，用户截图「这么多设置，是否功能都是雷同，可否建设设置项？」）

- **梳理**：运行设置里的模式/议题 ID/两张票据不是重复功能（guard 强制要求），但手动票据不适合作为首屏；节点配置里 `ref` 与 `agent_id` 实质重复，`auth_scope` 多数可由节点身份推导，重试/失败策略/prompt 属于低频项。
- **修复** `WorkflowView.vue`：运行设置首屏只保留「运行模式 / 议题 ID / 一键签发两票」，手动票据输入折叠到「高级：手动填写 / 查看票据」；一键签发复用 `issueWorkflowGrant()`，自动填入两张票据并给出统一 toast。
- **修复** `WorkflowCanvas.vue`：agent 节点把「引用 / agent_id」合并为一个「Agent / 引用」输入，写入时同步 `ref/meta.agent_id` 并按显式引用推导 `auth_scope`；基础区显示自动识别出的票据类型，重试/失败策略/授权 scope 覆盖/任务 prompt 折叠到「高级设置」。非 agent 节点仍保留普通引用输入。
- **测试** +2：一键签发两票并确认手动区默认折叠；agent 节点合并引用、`S4 → 2_research` 后票据类型自动从执行票切到议事票、高级区默认折叠。
- **回归**：前端 **521 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 解释票据错误并修正事件流时间口径（2026-11-26，用户截图「报的什么错，日志时间也不对」）

- **报错**：run `2c33703e62344554` 的 `S2-research` 失败原因是 `deliberation_authorization_bound`（授权引用须指向本议题的 `deliberation_authorized` 审计行）与 `deliberation_not_expired`（议事票超过 600s）。该 run 的 `mission_id=25`，但票据 `delib-Nm9...` 是此前议题 26 签发并已使用/过期的票；guard 按议题隔离查询，因此不存在且被判过期。
- **时间根因**：后端 `_now()` 写 UTC 时间（如 `2026-11-26 07:15:27`），前端原来直接 `slice(11,19)` 显示，用户看到的是 UTC，比北京时间慢 8 小时，不是事件写入顺序错。
- **修复** `WorkflowView.vue`：新增 `eventTime()`，把 `YYYY-MM-DD HH:mm:ss` 按 UTC 解析后用 `Asia/Shanghai` 格式化为北京时间；hover `title` 保留后端原始 UTC 串；事件区标题标注「北京时间」。
- **测试**：扩展失败详情用例，断言 `07:15:27` 显示为 `15:15:27` 且 title 保留原值。
- **回归**：前端 **521 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 避免误看旧失败运行（2026-11-26，用户截图「为什么还跑不通？」）

- **排查**：截图显示的是旧失败 run `2c33703e62344554`（票据串议题）。后端实际已有用新票启动的 run `d00b785332e74f1d`，状态为 `waiting`：`S1~S5` 全部 succeeded，并有 `llm_usage` 真实调用事件，停在 `publish-gate` 人工审批关口。不是跑不通，而是历史列表保留了旧失败记录且用户选中了它。
- **修复** `WorkflowView.vue`：新增 `sortedRuns`，按 `run_started` 时间倒序排列历史运行（无事件时按后端顺序的末尾为最新）；历史列表改为最新在最前并加「最新」徽标；`load()` 默认选中最新 run；启动新 run 后 toast 明确提示「当前显示最新运行」。
- **测试** +1：旧失败 run 与新 waiting run 同列表时，最新项排第一、带「最新」标记，且默认调用 `loadWorkflowRun(new-waiting)`。
- **回归**：前端 **522 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 工作流运行面板增加节点产出查看（2026-11-27，用户截图「llm调度后的成果物在哪能查看？」）

- **排查**：LLM 调度结果其实已写入 run 快照的 `node_states[].output`；例如成功 run `60b58df696704537` 的 `S2-research.output` 已有完整 Markdown 结论，其他节点为空是因为未勾选真实调用，走确定性 handler 不产生 LLM 正文。前端运行面板此前只显示节点状态与事件，用户看不到 output。
- **修复** `WorkflowView.vue`：运行状态里的节点行改为可点击按钮；有 `output` 的节点显示「产出」小标；点击展开 `<pre>` 原文（保留换行、可滚动、长文本自动换行），再点收起；切换 run 时自动收起上次展开。
- **测试** +1：有产出的节点显示「产出」标记，点击展开后可见 LLM 正文，再点收起。
- **回归**：前端 **523 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 产出展示改为宽幅结构化预览（2026-11-27，用户截图「展示内容不够友好」）

- **原因**：上一版在 240px 侧栏里直接展开 `<pre>` 原文，Markdown 标题、列表、表格都退化成带 `#`/`|` 的文本，横向空间不足、需要反复滚动。
- **修复** `WorkflowView.vue`：复用 `domain/flowArtifact.js` 的 `markdownView`，点击「产出」改为打开宽幅预览弹层（遮罩点击/✕ 关闭）；正文按标题、段落、有序/无序列表、表格结构化渲染，顶部提取首个标题为摘要，底部显示全文字数并提供「复制全文」。
- **测试**：扩展产出用例，断言弹层标题、正文、表格均可见且关闭按钮生效。
- **回归**：前端 **523 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 工作流首个节点输入向下游传递（2026-11-27，用户截图「首个节点输入信息如何传递，没有内容给到第二个节点」）

- **根因**：前端 `startWorkflowRun()` 一直传空 `input: {}`；后端 `_agent_handler` 在没有 `meta.output/template` 时返回空串，导致 `S1` 无输出。引擎虽有 `inputs[node.id] = output` 的向下游传递机制，但首个节点没有内容可传，`S2-research` 只能看到「无 input / 无 materials」。
- **修复** `WorkflowView.vue`：运行设置增加「本轮输入 / 研究主题」与「补充材料 / 约束」两个文本域，默认带出当前议题 topic；点「运行」时把 `{ input, materials }` 写入 `startWorkflowRun` 的 `input`。
- **修复** `workflow_engine.py`：`_agent_handler` 未配置 `template/output` 时，回退为 `input` + `materials`，首个确定性 agent 节点因此能把输入作为自己的输出，后续节点通过 `inputs['S1']` 看到上下文。
- **测试**：后端 +1（首个 agent 输出为输入拼接，下游 handler 同时看到 `input/materials/S1`）；前端 +1（两个文本域内容写入启动参数 `opts.input`）。
- **回归**：前端 **524 passed**、后端 **307 passed / 43 skipped**、lint 0 error/0 warning、build 成功。

#### 点击运行缺少启动反馈（2026-11-27，用户截图「点击运行后，没有反应，也不知道点成功没有」）

- **根因**：`POST /workflows/{id}/runs` 会同步推进整条 run，live LLM 调用可能耗时数十秒；但 `startWorkflowRun()` 没有设置 `workflowLoading`，页面也没有本地启动中状态，按钮外观和提示都不变，用户无法判断是否点击成功。
- **修复**：
  - `stores/mission.js`：`startWorkflowRun()` 全程持有 `workflowLoading`，结束后在 `finally` 释放。
  - `WorkflowView.vue`：新增 `starting` 本地状态；点击运行立即 toast「正在启动运行…」并显示页面顶部橙色提示「正在启动并推进运行… live 真实调用可能需要几十秒」，按钮进入 loading 防重复点击；成功后提示新 run_id，失败则显示「启动失败：具体原因」。
- **测试** +1：deferred promise 模拟在途请求，断言启动中提示、toast、按钮 loading 与防重复点击，请求完成后提示消失并出现成功 toast。
- **回归**：前端 **525 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 智能体支持配置提示词、工具与技能（2026-11-27，用户截图「点开agent支持配置agent提示词和配置工具、技能等」）

- **新增契约**：`AgentOut` 增加 `prompt/tools/skills/configured`，`CustomAgentIn` 增加 `tools/skills`，新增 `AgentConfigIn`。配置仍零新增表，作为 `audit_log` 的 `agent_config` 快照按 agent_id 覆盖。
- **后端**：`GET/PUT /agents/{agent_id}/config`；`agent_catalog_service` 合并内置 registry 人设与用户覆盖，`resolve_agent_prompt()` 优先使用覆盖的人设，并把工具和技能以「可用工具/可用技能」段落注入群聊与工作流真实调用的 prompt；删除自定义 agent 时清理其覆盖配置。
- **前端**：仓库/Store 新增 `getAgentConfig/updateAgentConfig`；`AgentDiscover.vue` 每张智能体卡片增加「配置」入口，弹窗可编辑系统提示词、勾选工具（`web_search/stock_data_search/rag_summarize/http_fetch`）与技能（`grill-me`），打开时拉取服务端最新值，保存后刷新目录并 toast。
- **测试** +2：后端验证内置 researcher 覆盖配置持久化并注入群聊 prompt；前端验证弹窗回填、勾选与保存参数。
- **回归**：前端 **526 passed**、后端 **308 passed / 43 skipped**、lint 0 error/0 warning、build 成功。
- **补充**（2026-11-27，用户要求「把目前 agent 角色的提示词填入到配置里」）：配置弹窗自动预填当前生效提示词，并明确标注来源为「角色默认配置」或「用户覆盖配置」；目录与 `GET /agents/{id}/config` 均返回当前 prompt，用户可直接修改并保存。

#### 智能体配置保存失败卡在 loading（2026-11-27，用户截图「保存配置一直在转圈」）

- **排查**：后端 `PUT /agents/researcher/config` 实测返回 200；前端 `submitConfig()` 没有 `try/catch/finally`，只要保存请求或后续 `loadCatalogs()` 抛错，`savingConfig` 就一直为 true，按钮永久转圈且用户看不到原因。
- **修复** `AgentDiscover.vue`：保存流程整体包 `try/catch/finally`；异常时把 `err.message` 写入弹窗内错误提示，并始终在 `finally` 释放 loading；`out` 为空时回退显示 `store.catalogError`。
- **测试** +1：模拟保存抛错，断言弹窗保留、错误原因可见、保存按钮不再 loading。
- **回归**：前端 **527 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 创建智能体支持工具与技能选择（2026-11-27，用户截图「创建智能体时，增加技能和工具的选择，或者默认几个值」）

- **修复** `AgentDiscover.vue`：创建智能体弹窗在头像下增加工具与技能多选区，复用配置弹窗的选项网格；打开创建弹窗时默认勾选 `web_search`，技能默认空；提交 `addAgent` 时把 `tools/skills` 一并写入自定义 agent 快照。
- **测试** +1：断言创建弹窗默认勾选 `web_search`，勾选 `grill-me` 后提交参数包含 `tools: ['web_search']` 与 `skills: ['grill-me']`。
- **回归**：前端 **528 passed**、lint 0 error/0 warning、build 成功；后端零改动（create API 已支持 tools/skills）。

#### 工作流终态后 SSE 仍反复请求（2026-11-27，用户截图「前端已经完结；为什么后端请求还一直在？」）

- **根因**：`load()` 在 `selectRun()` 内部已订阅后又调用了一次 `subscribe()`，同一 run 建立两条 SSE；后端流在发出 `run_end` 后正常结束，但 EventSource 会自动重连，而前端 `onmessage` 收到 `run_end` 时没有关闭连接；终态 run 再次打开页面也会无条件订阅。
- **修复** `WorkflowView.vue`：终态 `succeeded/failed/cancelled/rejected` 直接跳过订阅；收到 `run_end` 后立即 `closeStream()` 再刷新 run 状态；`load()` 移除重复订阅，无 run 时主动关闭旧连接。
- **测试** +1：断言终态 run 不创建 EventSource、运行中 run 只创建一条连接、收到 `run_end` 后连接被关闭。
- **回归**：前端 **529 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### AgentTeams vs mission 对比文档（2026-11-27，用户要求「分析对比优劣势并沉淀对比文档」）

- **产出**：新增 `docs/agentteams-comparison.md`，系统对比两个项目的定位、运行模型、幂等/一致性、扩展机制、安全治理与工程化；给出双方优劣势、分层借鉴清单（P0/P1/P2）、不照搬清单与四阶段路线图。
- **核心结论**：mission 保持「低门槛 + 强人工治理 + 可回放」内核，借鉴 AgentTeams 的显式状态机、原子票据占用、幂等键、artifact 引用、工具/技能 manifest、outbox/租约与审计检索，不照搬 K8s/Matrix/Higress/多 Harness 平台外壳。
- **说明**：AgentTeams 的 `worker/hermes/deepseek-harness` 子模块未 checkout，文档已标注分析边界；本次仅新增文档，无代码改动与测试变更。

#### 阶段 1：治理加固落地（2026-11-27，用户要求「按落地路线图推进改造」）

- **状态机**：`app/schemas/workflow.py` 新增 `RUN_TRANSITIONS` 与 `WorkflowRunState.transition()`，`WorkflowEngine` 所有 run/status 变更统一走该入口并写 `history`；非法迁移（如 succeeded→running）直接拒绝。
- **原子票据占用**：`contracts.Authorization` 增加 `claim_key`；`chat_repo.claim_grant()` 以 append-only `*_claimed` 审计行实现票据占用，同 run/round 幂等、不同 run 互斥；`guard._grant_check()` 接入占用校验，工作流真实调用以 `run_id` 作为 claim_key。
- **幂等键**：`WorkflowRunIn/WorkflowApproveIn` 支持 `idempotency_key`，API 也接受 `X-Idempotency-Key`；`chat_repo.get/save_idempotency()` 以 audit snapshot 缓存结果；start/continue/decide 三个入口均支持重放；前端 repository/store 同步发送幂等键，并修复自定义 headers 覆盖默认 headers 的问题。
- **审批回执**：decide 接口固定回执字段 `{run_id, workflow_id, node_id, decision, context_id, actor_ref, request_id}`，写入 `workflow_gate_decision` 审计行；前端 store 兼容 `{state, receipt}` 响应。
- **SSE**：补断线重放事件去重测试；终态不订阅、`run_end` 主动关闭、同一 run 单连接的规则已固化。
- **测试**：后端 +4（状态 history/非法迁移、票据互斥占用、启动幂等、审批回执幂等）；前端 SSE 用例补重放去重断言。
- **回归**：后端 **312 passed / 43 skipped**、前端 **529 passed**、lint 0 error/0 warning、build 成功。

#### 阶段 2：工具/技能插件化落地（2026-11-27，用户要求「继续推进阶段 2」）

- **Manifest**：`app/schemas/agent_catalog.py` 新增 `CapabilityManifest`（name/kind/version/permissions/enabled/executor_binding/timeout_s/retry/sha256）；`agent/runtime/tool_registry.py` 内置 `web_search`、`stock_data_search`、`grill-me` 三个 manifest，并提供校验、版本化 prompt 描述与受控调用入口。
- **能力闸门**：`guard.check_capability()` 统一拒绝未声明、已禁用、缺 live 总闸的能力；`chat_agent.run()` 按 agent 声明过滤工具并改用 guarded dispatcher，群聊 `agent_chat_service` 从 agent 配置解析工具清单。
- **审计与策略**：`chat_repo.insert_tool_call_audit()` 追加 `agent_tool_call` 审计，含 `agent_id + tool_name + version + request_id + invocation_id + status + duration_ms`；`tool_registry.invoke_tool()` 实现 dry_run 不出行、live 超时/重试与失败降级。
- **API/前端**：`GET /agents/capabilities` 返回 manifest；保存 agent 配置/创建 agent 时校验工具与技能引用；前端 repository/store 拉取 manifest，`AgentDiscover` 选项改为 manifest 驱动并保留离线 fallback。
- **测试**：后端 +4（manifest API/非法引用、能力闸门、受控调用、旧断言更新）；前端保持 529 passed（manifest fallback 不破坏现有配置用例）。
- **回归**：后端 **315 passed / 43 skipped**、前端 **529 passed**、lint 0 error/0 warning、build 成功。

#### 阶段 3：可靠执行落地（2026-11-27，用户要求「继续推进阶段 3」）

- **Outbox**：新增 `app/services/outbox_service.py`，以 `outbox_task_state` 审计快照实现零新增表的单机 durable queue；支持 `enqueue/claim/complete/fail/cancel/list`，lease 60s、最大 5 次、指数退避 2/4/8/16/32s、dead-letter 与进程重启恢复。
- **接入**：工作流启动时写入 `workflow_advance` 任务，完成后关闭；异常按退避重新可用；新增 `POST /runtime/outbox/drain`、`GET /runtime/outbox/tasks`、`POST /workflows/{id}/runs/{run_id}/cancel`，取消运行同时取消对应 outbox 任务。
- **Artifact**：新增 `chat_repo.save/get/list_artifact` 与 audit 快照；节点非空输出生成 `art-{run_id}-{node_id}`、`sha256`、version 1，写入 `node_states[].artifact_id` 并把 `artifact:{node_id}` 引用传给下游；前端产出预览显示 artifact id。
- **指标/tracing**：新增 `agent/runtime/metrics.py` 轻量计数器/耗时统计；覆盖 `workflow.node_succeeded/failed`、`workflow.node_duration_ms`、`workflow.gate_waiting`、`tool.call_total/failed/duration_ms`、`guard.capability_allowed/denied`；`WorkflowRunState.trace_id` 贯通 request_id，`GET /runtime/metrics` 暴露快照；新增 `GET /runtime/artifacts[/...]`。
- **测试**：新增 `tests/test_runtime_ops.py` 3 项（outbox 幂等/租约恢复/退避、artifact 下游引用与 sha256、runtime API/metrics/cancel）；前端仅增加 artifact 徽标展示，测试保持 529 passed。
- **回归**：后端 **319 passed / 44 skipped**（含 aiosqlite 关闭事件循环警告）、前端 **529 passed**、lint 0 error/0 warning、build 成功。路线图三个阶段全部完成。

#### 画布动态展示执行进度（2026-11-27，用户截图「画布上有没有办法把执行动态显示出来」）

- **修复** `WorkflowCanvas.vue`：画布工具栏下新增运行状态条，实时显示 `run.status`、`完成数/总数`、进度条与「当前：节点（运行中/待审批）」；有运行时自动适配顶部预留从 64px 提到 96px，避免状态条遮挡节点。
- **节点/连线/缩略图**：节点状态图标旁增加中文状态标签（未运行/运行中/待审批/已完成/失败/已跳过/已驳回）；运行中节点脉冲高亮；上游已完成且下游运行/等待的连线使用流动虚线；缩略图节点按状态着色。
- **测试** +1：断言状态条进度与当前节点、节点中文状态、流动连线与缩略图高亮。
- **回归**：前端 **530 passed**、lint 0 error/0 warning、build 成功；后端零改动。
- **调整**（2026-11-27，用户反馈「文字占用太大了」）：节点状态由文字标签改为 13px 彩色圆点，hover 显示中文状态；节点使用左色条 + 浅色背景区分红色失败 / 橙色运行中 / 绿色已完成 / 蓝紫待审批，缩略图沿用同色；顶部运行状态条保留简短当前节点信息。

#### Agent 引用改为智能体下拉（2026-11-27，用户截图「agent引用改为下拉列表，值是智能体list里面来」）

- **修复** `WorkflowCanvas.vue`：节点配置的「Agent / 引用」由自由输入框改为 `<select>`，选项来自 `store.agentCatalog.agents`，显示 `名称 · ID`；画布挂载时若目录为空会自动 `loadCatalogs()`。
- **兼容**：若当前节点的引用不在目录中，仍作为「当前值」置顶保留，避免历史工作流打开后丢失引用；选择后继续按既有逻辑同步写入 `ref/meta.agent_id` 并推导 `auth_scope`。
- **测试**：扩展 agent 节点配置用例，断言下拉选项来自智能体目录、切换 `4 → 2_research` 后 scope 自动由执行票切到议事票。
- **回归**：前端 **530 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 节点配置面板支持拖动（2026-11-27，用户截图「这个可否支持移动？」）

- **修复** `WorkflowCanvas.vue`：节点配置面板的标题栏成为拖拽手柄，按住标题可移动面板；使用 Pointer Capture，拖动时限制在画布边界内，关闭按钮不会触发拖动。
- **行为**：未拖动前保持右上角默认位置；拖动后的位置在当前组件实例内保留，切换选中节点不重置。
- **测试** +1：模拟标题栏 pointerdown/move/up，断言面板 style 更新到指定坐标。
- **回归**：前端 **531 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### live 模式全局启用 agent 真实调用（2026-11-27，用户截图「当选中运行模式为live时，是否节点的guard就应该是选中态，而不是每个节点单独再去选」）

- **后端** `workflow_engine.py`：运行态 `mode=live` 时所有 `agent` 节点自动走 `_real_agent_handler`，无需节点 `meta.use_llm` opt-in；`dry_run` 保留原逐节点 opt-in（仍由 `RunSpec.DRY_RUN` 保证不出域）。
- **默认工作流**：`workflow_bridge.py` 为五步节点补 `meta.agent_id=role_id`（由 `FLOW_STEPS` 映射），避免 live 全局真实调用把步骤编号 `1/3/4/5` 当成 agent_id 导致「未知 agent」；`ref` 仍保留五步兼容键。
- **guard 不变**：live 仍强制 `mission_id` + 执行票/议事票（按 `meta.auth_scope`）+ `scope=llm`，缺票节点失败且不触网；全局开关只免去逐节点勾选，不放宽任何授权校验。
- **前端** `WorkflowView.vue` 把 `runMode` 传入 `WorkflowCanvas`；节点配置里的「真实调用」在 live 下自动选中、禁用手动切换，提示改为「live 模式已全局启用」，高级区仍显示票据 scope 与任务 prompt。
- **测试** +2：后端验证未勾选节点在 live 缺票时失败 / 带票时真实调用且 scope 仍为 `execution+llm`；前端验证 live 勾选框选中且禁用、`dry_run` 仍可手动勾选并提交。
- **回归**：后端 **320 passed / 44 skipped**（含 1 条 alembic DeprecationWarning）、前端 **532 passed**、lint 0 error/0 warning、build 成功。

#### 同列节点连线被节点挡住（2026-11-27，用户截图「这条线被遮挡了？」）

- **排查**：线上默认定义的 `S5 → acceptance` 边一直存在；用户把「确定性验收机检」拖到「结果交付」上方后，两节点同列但目标在源上方。原 `edgePath()` 固定「源右端口 → 目标左端口」，贝塞尔会绕到节点背后/右侧，看起来像线消失或被遮挡，并非浮层盖住。
- **修复** `WorkflowCanvas.vue`：按相对位置选端口——同列且上下间距 ≥24px 时走「底 → 顶」（目标在下）或「顶 → 底」（目标在上），控制点沿纵向；横向布局仍保留原右出左入，避免改变既有连线观感。
- **测试** +1：断言同列向下连线的 path 从 `(64,58)` 到 `(64,120)`、目标拖到上方后从 `(64,120)` 到 `(64,58)`，均落在两节点之间。
- **回归**：前端 **533 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 连线仍被裁剪的真正原因：SVG 只覆盖正坐标（2026-11-27，用户再次截图「线被遮挡，还没解决」）

- **复盘**：上一轮只改了端口路由（纵向堆叠走顶/底端口），能解释「绕到节点背后」，但没有解决用户图里整排连线在数据 `y=0` 处齐刷刷断掉的现象；该现象说明不是路径形状问题，而是**绘制区域被裁剪**。
- **根因** `WorkflowCanvas.vue`：`<svg class="wf-edges" width="4000" height="3000">` 的坐标系只覆盖 `0..4000 × 0..3000`，根 `<svg>` 默认 `overflow: hidden`。节点拖到原点上方/左侧后 `position.y/x` 为负，连线的 path 坐标也为负，整段落在 SVG 可视区外被裁剪；节点本身是普通 `div`，不受该 SVG 边界约束，所以出现「节点在、线断在原点线」的错觉。
- **修复**：给连线 SVG 加 `style="overflow: visible"`，并在 `.wf-edges` 样式层同步 `overflow: visible`，允许负值坐标路径绘制；上一轮的纵向端口路由保留，两者互补（一个管路径走向，一个管绘制边界）。
- **测试** +1：节点位于 `y=-120` 时断言 SVG 带 `overflow: visible`，且连线 path 保留负坐标 `M 64 0 C 64 -31, 64 -31, 64 -62`。
- **回归**：前端 **534 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 方案 A 落地 · 群聊与 AI 助手页面合并（2026-11-27，用户「先做方案A落地」）

- **页面壳**：新增 `ChatHub.vue` 作为唯一聊天入口，顶部内部 Tab 切换「AI 助手 / 群聊」；`AppSidebar` / `TopBar` 把两个入口合并为一个「聊天」，旧的 `topView='group'` 保留为兼容别名，统一落到 `chat` + `chatScope='group'`。
- **共用列表**：新增 `ConversationList.vue`，以 `kind=assistant|group` 适配两套 store 状态、会话切换/新建/重命名/置顶/删除/全局记忆/左滑、群聊折叠持久化；`ChatWorkspace.vue` 与 `GroupChat.vue` 新增 `embedded` 模式，嵌入时不再重复渲染自己的列表，只保留各自聊天核心（AgentChat / 多人发言、工具、重试）。
- **数据层零迁移**：`chatMessages / aiSessions` 与 `groupSessions` 仍各自独立，后端仍是 `/missions/{id}/chat` 与 `/agents/chat`；`store.chatScope` 仅做作用域选择并落到 `localStorage`，`startAgentChat` 从团队入口进入时直接选中群聊子作用域。
- **文档映射**：`docs/design.md` 3.0.1 新增 L15 `ChatHub.vue`、L16 `ConversationList.vue`，V3 文件数断言 28 → 30；相关顶栏/侧栏/群聊布局断言同步改为合并后语义。
- **测试** +1：统一聊天页内部 Tab 切换时共用列表只渲染一份、作用域写入 localStorage；既有 `chat.spec.js` / `components.spec.js` 断言同步更新为合并后的选择器与入口。
- **回归**：前端 **535 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### live 下部分节点仍走确定性占位的原因：uvicorn reload 未监听 backend/agent（2026-11-27，用户「为什么这些节点没有真正调用模型」）

- **现象**：run `241086f112b84fb6` 的 `mode=live`、`mission_id=26`、两种 guard 票据均存在；但只有 `S2-research`（保存的定义里 `meta.use_llm=true`）产出长篇真实回答，其余 agent 节点仍是「对图书带货赛道做竞品与市场调研…」这类确定性摘要。
- **根因**：后端进程 `python main.py` 以 `cwd=backend/app` 启动，`uvicorn.run(reload=True)` 默认只监听 cwd；`agent/runtime/workflow_engine.py` 位于平级目录 `backend/agent`，本次「live 全局真实调用」改动未被热加载，旧 worker 仍按 `bool(meta.use_llm)` 判断是否真实调用，因此只有显式勾选过的 S2-research 走模型。
- **修复** `backend/app/main.py`：`uvicorn.run(..., reload_dirs=[str(_BACKEND_ROOT)])`，让 reload 监听整个 `backend/`，覆盖 `agent/`、`models/` 等平级包；修改后已触发 reload（新 worker PID 74939，23:37:15 启动），磁盘上的新引擎逻辑已生效。
- **注意**：已经结束的旧 run 不会回溯补跑，需要在界面重新点「运行」生成一个新 run；默认工作流引用的 `analyst/researcher/senior_counsel/senior_engineer/planner/moderator/qa_reviewer` 均存在于智能体目录，票据齐全时 live 下应全部真实调用。
- **边界**：真实模型调用 ≠ 真实调研数据。S2-research 之所以回答保守，是因为输入没有可核验的检索材料；若需要事实性竞品/市场结论，仍需给节点接 `web_search` 工具或在输入里提供材料。
- **验证**：`python3 -m py_compile` 通过；后端 **320 passed / 44 skipped**（含 1 条既有 alembic DeprecationWarning）；前端零改动。

#### 工作流运行状态支持手动刷新（2026-11-27，用户「可否增加一个手动刷新工作流状态的功能」）

- **入口**：`WorkflowView.vue` 右侧「运行状态」标题旁新增「刷新」按钮；无 runId、刷新中、启动中均禁用，按钮显示「刷新中…」防止重复点击。
- **行为** `refreshRun()`：重新调用 `store.loadWorkflowRun(workflowId, runId)` 与 `store.loadWorkflowRuns(workflowId)`，完整替换运行状态/事件/历史，避免 SSE 增量回放重复；随后按最新状态重接 SSE——运行中补上断开的流，终态则由 `subscribe()` 主动关闭。成功后 toast 提示，失败提示重试。
- **测试** +1：断言点击刷新会用同一 `workflowId/runId` 重新拉取状态与历史，界面 status badge 与历史运行项同步更新。
- **回归**：前端 **536 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 停止运行中任务 / 失败重跑（2026-11-27，用户「如何停止运行中的任务；针对failed，如何重跑？」）

- **停止** `WorkflowView.vue`：顶部操作区在 `running/waiting` 时显示「停止」；历史运行列表每条活动运行也带「停止」。走后端已有的 `POST /workflows/{id}/runs/{runId}/cancel`；新增 `repository.cancelWorkflowRun()` 与 `store.cancelWorkflowRun()`，取消后同步状态、事件、历史并重接/关闭 SSE。
- **失败重跑**：右侧 failed 按钮改为「重跑失败节点 →」，历史列表每条 failed 运行带「重跑」。走 `continue` 接口；`store.continueWorkflowRun()` 改为每次生成新的幂等键，避免固定键回放旧结果。
- **后端引擎** `workflow_engine.py`：`run()` 入口对 `failed` 状态合法迁移到 `running` 并写 `run_rerun` 事件；节点重跑成功时清空上一轮 `error`。此前 failed 续跑会卡在 `failed`，终态迁移时抛非法迁移。
- **注意**：`reload_dirs` 的改动只对**新启动的 uvicorn reloader 父进程**生效；当前已运行的父进程仍是旧 watcher，`agent/runtime/workflow_engine.py` 的本次改动需要重启后端进程后才会进入运行进程（前端停止功能用的 cancel API 原本已存在，不受影响）。
- **测试** +3：前端验证顶部停止同步 cancelled 状态/历史、历史条目逐条重跑；后端验证 failed→running 迁移、`run_rerun` 事件、旧 error 清除。
- **回归**：后端 **321 passed / 44 skipped**（含 1 条既有 alembic DeprecationWarning）、前端 **538 passed**、lint 0 error/0 warning、build 成功。

#### 失败节点重跑时刷新 guard 票据（2026-11-28，用户「如何重跑该失败节点？」截图 `deliberation_not_expired` + `deliberation_claimed_exclusively`）

- **现象**：S5 失败原因是议事票超过 600s 有效期且已被另一运行独占占用；仅点「重跑失败节点」会继续沿用 run 快照里的旧票据，必然再次失败。
- **后端** `schemas/workflow.py` 新增 `WorkflowContinueIn(approval_ref, execution_approval_ref)`；`workflow.py::continue_run` 接收请求体并用新票据覆盖 `state.approval_ref / execution_approval_ref` 后再推进引擎。
- **前端** `repository.continueWorkflowRun()` / `store.continueWorkflowRun()` 支持透传 payload；`WorkflowView.rerunRun()` 把运行设置中当前填写的两张票据随 continue 请求提交；失败态新增提示「票据过期或被占用时，先在上方切到 live 并重新签发两票，再点重跑」。
- **操作路径**：运行设置选 `live` → 议题 ID 填 26 → 「一键签发两票」→ 右侧「重跑失败节点 →」（或历史失败条目「重跑」）；新票会随重跑请求写回该 run 状态，后续节点沿用。
- **测试** +2：后端验证 continue 请求体中的新票据覆盖旧票据；前端验证重跑时提交 `{approval_ref, execution_approval_ref}`。
- **注意**：本次后端 schema / API / 引擎改动同样需要重启后端进程后才会被当前 uvicorn 父进程加载（旧 watcher 只覆盖 `backend/app`，`reload_dirs` 修复只对新父进程生效）。
- **回归**：后端 **322 passed / 44 skipped**（含 1 条既有 alembic DeprecationWarning）、前端 **538 passed**、lint 0 error/0 warning、build 成功。

#### 失败节点一键「重新签发并重跑」（2026-11-28，用户「该原因无法重跑成功」）

- **复盘**：run `6aeb6a745a5f4a68` 重跑仍失败，审计显示议事票 `delib-Q_8P...` 在 `15:42:28` 签发、`15:42:37` 被该 run 占用；用户约 `16:05` 才重跑，已远超 600s TTL。手动签发与重跑之间的等待导致票据再次过期；仅靠提示文案不够。
- **新增入口** `WorkflowView.vue`：failed 状态新增主操作「重新签发并重跑」，在同一次点击里：自动切 `live` → 即时签发议事票 + 执行票 → 立即以新票调用 continue；原「仅重跑（沿用当前票据）」保留给短期重试用。`configureLiveGrants()` 改为返回 bool，签发失败时不重跑。
- **操作**：失败后直接点右侧「重新签发并重跑」即可，无需再手动填票或在 600s 内抢时间；票据即时写入运行设置并随 continue 提交。
- **状态**：后端进程已于 `00:04:30` 重启，`reload_dirs` 与 continue 新票据接口均已生效，不再需要额外重启。
- **测试** +1：验证一键点击后 `issueWorkflowGrant` 依次签发 deliberation/execution，并以新票调用 `continueWorkflowRun`。
- **回归**：前端 **539 passed**、lint 0 error/0 warning、build 成功；后端零改动。

#### 工作流拆分为「工作流管理」与「工作流实例」（2026-11-28，用户截图「工作流里分开为工作流管理、工作流实例」）

- **页面拆分** `WorkflowView.vue`：顶部新增两个子页签。`工作流管理`保留工作流选择、新建、删除、画布编辑与保存（CRUD）；`工作流实例`独占运行状态、事件流、历史运行、停止/审批/重跑，并新增「定义版本」下拉（最新版本 + 历史版本），按版本过滤实例。启动运行后自动切到实例页；保存后刷新版本列表并回到最新版本。
- **版本化后端**：`WorkflowRunState` 新增 `workflow_version`；`WorkflowEngine.start()` 固化定义版本；`chat_repo` 新增 `list_workflow_versions/get_workflow_version`，`list_workflow_runs` 支持版本过滤；API 新增 `GET /workflows/{id}/versions`，`GET /workflows/{id}?version=n`，`GET /workflows/{id}/runs?workflow_version=n`；start 支持 `workflow_version`，continue 与 outbox 恢复按 run 绑定版本读定义（旧 run 回落最新版），并补 URL workflow_id 校验。
- **零新增表**：版本仍来自 `audit_log.workflow_definition` 历史快照，实例仍来自 `workflow_run_state` 审计投影。
- **前后端链路**：`repository.getWorkflow(id, version)` / `getWorkflowVersions(id)` / `listWorkflowRuns(id, version)`；store `workflowVersions` 状态与 `loadWorkflowVersions`；`startWorkflowRun` 透传 `workflow_version`。
- **测试** +4：后端验证版本列表倒序、按版本读取定义、实例绑定版本并按版本过滤；前端验证子页切换、版本选择、按版本启动。
- **注意**：后端 API/schema/引擎有改动，当前运行中的 uvicorn 父进程需要重启一次才会加载新版本接口；前端可通过 Vite HMR 直接生效。
- **回归**：后端 **323 passed / 44 skipped**（含 1 条既有 alembic DeprecationWarning）、前端 **540 passed**、lint 0 error/0 warning、build 成功。

#### LoopX 与 mission 对比文档（2026-11-28，用户「分析对比loopx和mission，沉淀一份文档」）

- **来源**：LoopX GitHub README / 官网文档首页（2026-11-28 获取）+ mission 本地源码只读盘点；新增 `docs/loopx-comparison.md`。
- **结论**：两者不是同类替代关系——LoopX 是 24/7 always-on agents 的通用控制平面，mission 是单机单议题五阶段决策控制台；mission 不应整体改造成 LoopX，但应借鉴长期状态、证据、配额、上下文交付机制。
- **文档内容**：项目概览、11 维架构对比、双方优劣势、10 项可借鉴能力及 mission 落地形态、4 阶段路线（证据/预算 → 续跑/租约 → 目标层 → 暂缓项）、6 条风险边界。
- **优先建议**：Review Packet → Quota/Should-run → Progressive Context → Typed Continuation → Goal/Todo → Lease/Heartbeat；peer agent、隔离执行、多租户先冻结。
- **回归**：纯文档新增，代码零改动。

#### 工作流管理页新增工作流列表与完整 CRUD（2026-11-28，用户「工作流管理里，首先要有工作流列表，支持工作流的增、删、改、查。工作流名称、工作流id等」）

- **页面** `WorkflowView.vue`：管理子页左侧新增独立「工作流列表」，按名称/ID 搜索、刷新列表、点击切换，条目展示名称、工作流 ID、版本与更新时间；顶部下拉与列表双向同步。
- **增删改查**：增（列表顶部＋新建，生成 `wf-<time36>` ID 并 toast 提示）、删（列表项/顶部删除，预置默认工作流禁删、历史实例保留）、改（列表项改名 + 画布保存节点定义）、查（列表 + 搜索 + ID 复制）。工作流 ID 创建后只读（实例按 ID 绑定），UI 只允许复制不允许修改。
- **后端改名** `PUT /workflows/{id}/rename`（schema `WorkflowRenameIn`）：沿用最新节点定义、只覆盖 `definition.name`，以 append-only 新版本快照落库；旧版本与已绑定实例的节点定义不变。`_persist_definition()` 抽出保存/改名共用的版本递增逻辑。
- **路由注意**：当前 FastAPI 版本的 included router 对新出现的 PATCH 方法会返回 405，改名接口统一使用 PUT；`main.py` CORS `allow_methods` 仍补入 PATCH 以兼容通用跨域调用。
- **前后端链路**：`repository.renameWorkflow(id, name)`、store `renameWorkflow` action（同步 `workflowList` 与当前 `workflow`）；切换工作流时清理旧运行快照与 SSE，避免显示上一个工作流的运行状态。
- **测试** +3：后端验证改名后列表/最新定义更新、历史版本名不变、空名 422、未知 ID 404；前端验证列表渲染/搜索/切换，以及改名/删除/新建交互；子页可见性断言改为 `.wf-manage-wrap`。
- **回归**：后端 **324 passed / 44 skipped**（含 1 条既有 alembic DeprecationWarning）、前端 **542 passed**、lint 0 error/0 warning。零新增表/列/依赖；后端新增接口需重启一次 uvicorn 父进程加载。

##### 新建/删除/运行按钮移入工作流列表（2026-11-28，用户截图「把按钮移到红框区域」）

- **位置调整**：顶部 `wf-actions` 仅保留工作流下拉与运行态操作（停止/通过/驳回）；「＋新建」移到列表头部，「删除」「▶运行」移到每个列表项的工具行（红框区域），与「改名/复制ID」并列。默认工作流不渲染删除入口。
- **运行语义**：列表项运行按钮走 `runWorkflow(wf)`，若目标不是当前工作流先 `selectWorkflow()` 切换并加载定义，再调用 `start()`；启动中按钮 disabled 防重复点击。
- **测试** +1：验证按钮已移出顶部、列表项含运行入口、点非当前项运行会先加载该定义再启动；同步更新 loading 与默认项删除入口断言。

##### 工作流列表更新时间带日期（2026-11-28，用户截图「这里的时间把日期信息带上」）

- **显示**：`wf-list-meta` 从只显示北京时间 `HH:MM:SS` 改为 `YYYY-MM-DD HH:MM:SS`（`Asia/Shanghai`），`title` 保留原始 UTC 值；新增 `formatUpdatedAt()`，解析 ISO/UTC 字符串后按 `en-GB` 的 `formatToParts` 拼接，避免 `Intl` 中文格式输出斜杠。
- **验证** +1：列表测试断言更新时间包含 `2026-11-28`；前端 `components.spec.js 169 passed`、lint 0 error。

##### 工作流实例页只保留完成记录与当时版本配置（2026-11-28，用户截图「工作流实例里只显示每次工作流的完整跑完记录及当时的那个工作流版本的配置信息」）

- **去运行设置**：`wf-run-settings` 与运行错误/启动提示只在管理页显示（`v-show/v-if` 限定 `page === 'manage'`），实例页不再出现红框中的运行配置区。
- **完成记录** `WorkflowView.vue`：实例页主体改为记录列表，仅保留终态（`succeeded/failed/cancelled/rejected`）；每条显示 run_id、状态、开始时间、绑定版本，失败项保留「重跑」，展开后显示「当时的版本配置」（名称/版本/节点/边）与「本次运行节点与产出」。`versionConfigOf()` 按 `run.workflow_version` 从版本快照解析，旧 run 未绑定版本时回落到当前定义并标注。
- **筛选与侧栏**：版本下拉文案改为「全部版本」；侧栏历史同步只列完成记录；运行中任务仍默认选中供顶部停止/审批操作，`selectRun()` 保持同步以免 SSE 订阅时序错位。
- **测试** +1 并更新既有：新增实例页隐藏运行设置、只列完成记录、展开显示版本配置的用例；状态断言改为读取 `.wf-side .wf-status`，完成记录过滤与版本文案断言同步调整。
- **回归**：前端 **544 passed**、lint 0 error、build 成功。

##### 画布连线支持选中与删除（2026-11-28，用户截图「这条线无法删除？」）

- **根因**：`svg.wf-edges` 与 `.wf-edge` 均为 `pointer-events: none`，连线既不能点选，也没有任何删除入口（只有节点面板的「删除节点」）。
- **修复** `WorkflowCanvas.vue`：每条边叠加一条透明命中路径 `.wf-edge-hit`（`pointer-events: stroke`、`stroke-width: 14`），点击选中并高亮可见路径；新增「连线配置」面板（连线 ID / 起点 / 终点 / 触发条件）与「删除连线」按钮。节点与连线选中互斥，点空白同时关闭两种面板。
- **一致性**：`removeEdge()` 删除边的同时从目标节点的 `depends_on` 中移除该来源，避免画布边已删但引擎依赖仍在；删除走 `commit()` 进入撤销栈与保存流程。
- **测试** +1：验证命中路径可点选、面板展示连线、删除后边消失且 `change` 事件中目标节点依赖清空。
- **回归**：前端 **545 passed**、lint 0 error、build 成功。

##### 启动新运行时不再并存旧失败提示（2026-11-28，用户截图「为什么重新生成的2个信息同时存在」）

- **原因**：`failureDetail` 未检查当前运行状态，成功运行的事件流里残留的历史 `node_failed` 仍被倒序翻出；同时 `start()` 没有清理上一次运行快照，导致旧「运行失败」与新「正在启动」两条信息并存。
- **修复** `WorkflowView.vue`：`failureDetail` 仅在 `runStatus === 'failed'` 且非 `starting` 时计算；`start()` 开头调用 `resetRunSnapshot()` 清空旧运行/事件与 SSE 订阅。
- **测试** +1：成功运行含历史 `node_failed` 不显示失败条；启动中只显示启动提示、不显示旧失败。
- **回归**：前端 **546 passed**、lint 0 error、build 成功。

##### 隐藏管理工作流页顶部下拉与版本标签（2026-11-28，用户截图「去掉红框内容信息」）

- **变更** `WorkflowView.vue`：顶部工作流下拉改为 `v-show="page === 'instances'"`，管理页不再显示（切换由左侧工作流列表承担）；移除 `wf-version-tag`（`v18 · 最新 · 18 个节点`）。实例页仍保留下拉以切换待查看的工作流，版本信息由列表项与实例栏承担。
- **测试**：列表测试断言管理页下拉 `display: none` 且版本标签不存在。
- **回归**：前端 **546 passed**、lint 0 error、build 成功。

##### 排查 live 模式下节点真实调用勾选（2026-11-28，用户截图「选中运行模式为 live 后，节点上的真实调用为什么没有同步勾选上？」）

- **设计**：live 是全局强制启用，`WorkflowCanvas.selectedUseLlm = kind === 'agent' && (liveMode || meta.use_llm)`；live 时复选框 `:checked=true` 且 disabled，文案变为「live 自动启用」，无需逐节点勾选。dry_run 下才显示「需 guard 票据」并允许勾选。
- **验证** +2：`WorkflowCanvas` 传 `runMode='live'` 的组件级测试；`WorkflowView` 端到端切换运行设置 select 为 live 后画布复选框自动勾选。两项均通过。
- **判断**：截图中文案为「需 guard 票据」且未勾选，说明画布当时拿到的仍是 `dry_run`，属于页面状态未刷新（HMR/缓存）或截图来自旧版本；重新加载页面后应按上述联动显示。
- **回归**：前端 **548 passed**、lint 0 error、build 成功。

##### 区分「本次运行模式」与「下次运行设置」（2026-11-28，用户截图「为什么运行中的工作流，又没有被勾上？」）

- **根因**：画布上的「真实调用」复选框绑定的是当前运行设置（`runMode`，下次启动生效），不反映运行中实例的模式；后端 `WorkflowRunState.mode` 其实已记录本次模式，但前端没展示。运行中的 run 在启动时模式已固定，之后改设置不影响它。
- **调整** `WorkflowCanvas.vue`：运行状态条新增「本次模式 live/dry_run」标签（live 高亮）；节点复选框文案改为「真实调用（下次运行：…）」，明确它只影响下次运行。
- **测试** +1：验证状态条随 `runState.mode` 切换显示并更新样式；同步更新既有 live 文案断言。
- **回归**：前端 **549 passed**、lint 0 error、build 成功。

##### 节点级重跑与下游级联（2026-11-28，用户确认「需要」后落地）

- **状态机**：`WorkflowRunState.transition` 增加受限迁移——终态可以 `node_rerun:*` 原因回到 `running`，普通 `continue` 仍不能翻转终态。
- **引擎** `workflow_engine.rerun_node()`：按 `depends_on` 求「目标节点 + 全部下游」的传递闭包，把这些节点状态重置为 `pending` 并清空 output/error/attempts/artifact_id，`human_gate` 同时清 approved/rejected；写 `node_rerun`（含下游清单）事件后调用 `run()` 按拓扑波次重推；未重跑的上游输出作为 inputs 带入。
- **API**：`POST /workflows/{id}/runs/{run_id}/nodes/{node_id}/rerun`，schema `WorkflowNodeRerunIn` 支持同时刷新 guard 票据；幂等键限定 `run+node`，未知节点返回 422。
- **前端**：节点配置面板新增「↻ 重跑此节点及下游」按钮（有实例才可用）；`repository.rerunWorkflowNode` → store action（每次新幂等键）→ `WorkflowView.rerunNodeAt` 串联，重跑后更新运行快照/事件并重建 SSE。
- **测试** +4：引擎验证旁支不重跑、上游产出保留；API 验证终态实例可重跑与未知节点 422；前端验证按钮入口与端到端调用。
- **回归**：后端 **326 passed / 44 skipped**、前端 **551 passed**、lint 0 error、build 成功。零新增表/列/依赖；新增接口需重启一次 uvicorn 父进程加载。

##### 聊天技能唤醒工作流执行（2026-11-28，用户「在聊天窗口内通过调用技能唤醒工作流执行任务」）

- **入口**：群聊技能面板与 AI 助手 slash 菜单新增 `workflow`（`/workflow <需求>`）；点击插入到输入框，发送即执行。
- **链路**：`GroupChat.send` / `AgentChat.submit` 识别 `/workflow` 后**不发 LLM 聊天**，改调 store `launchWorkflowFromChat()`：取工作流列表首个定义以 `live` 启动（mission_id 沿用当前议题），`input.input` 为用户填的需求/共识，`input.materials` 自动携带最近 12 条群聊/私聊消息作为上下文。
- **反馈**：启动成功切到工作流页并 toast run_id；群聊内追加用户指令与「工作流已启动」本地消息并持久化，便于回溯。空需求只提示不启动。
- **测试** +4：群聊技能菜单含 workflow 并可插入、`/workflow` 不触发 `sendGroupMessage`、私聊技能列表与直接启动、store 携带上下文与会话写回。
- **回归**：前端 **555 passed**、lint 0 error、build 成功。纯前端链路，复用现有 `POST /workflows/{id}/runs`，后端零改动。

##### live 票据自动签发 + 执行中超时自愈（2026-11-28，用户「live 默认签票，超时再重发重跑」）

- **启动前自动签发** `workflow_engine.py`：新增 `_issue_grant()` / `_ensure_live_grants()`，`engine.start()` 在 `mode=live` 且有 `mission_id` 时，对缺失的议事票/执行票由服务端签发（复用 `deliberation.authorize` / `execution_service.authorize_execution`，仍写 append-only `audit_log`，零新增表），并记 `grants_auto_issued` 事件。前端/聊天技能启动 live 无需再手动传票；显式传入的票据优先。
- **执行中超时自愈**：`_real_agent_handler` 返回 guard 失败（含 `not_expired` / `claimed_exclusively` / `authorization_bound` 等标记）时，引擎按 `_grant_scope_from_error()` 判定 scope，自动重签对应票、更新 `state.approval_ref` / `execution_approval_ref`、写 `grant_reissued` 事件，并用新票立即重试该节点。票据自愈与业务 `node.retry` 是独立预算（最多 2 轮），自愈不消耗节点重试次数；重签后的新票随 `finish()` 落库，后续续跑/节点重跑沿用新票。
- **测试** +2：验证 live 启动自动签发两票且 dry_run 不签发；验证节点首次因 `deliberation_not_expired` 失败后自动重签并用新票重试成功、事件与状态正确。
- **回归**：后端 **328 passed / 44 skipped**、前端 **555 passed**。零新增表/列/依赖；引擎改动需重启一次 uvicorn 父进程加载。

##### 从 TradingAgents 提取股票投资工作流（2026-11-28，用户「从 TradingAgents 提取工作流，在 mission 构建股票投资工作流」）

- **提取**：TradingAgents 用 LangGraph（`graph/setup.py` `GraphSetup.setup_graph()`）编排双辩论闭环：分析师团 → 多头⇄空头辩论 → 研究经理 → 交易员 → 激进/保守/中性风控辩论 → 组合经理终裁；共享 `AgentState`，辩论轮数由 `count` 阈值控制，无人工审批节点。强依赖行情 API 的 4 位分析师在 mission 侧已抽象为 prompt 角色（`roles/registry.py:153` 注释）。
- **落地** `workflow_bridge.py::stock_investment_workflow()`：预置 `stock-investment` 工作流（9 节点 / 8 边），8 个 agent 节点复用 mission 已有 8 个股票投资角色（`bull_researcher` … `portfolio_manager`，均已注册，无需 DB 迁移），末尾新增 `human_gate`「人工确认决策」比原项目多一道人工门禁。每节点 `meta` 带 `agent_id`/`auth_scope`/`prompt`，并配 `template` 让 dry_run 也能串接上下游产出。
- **预置接入** `api/v1/workflow.py`：新增 `_BUILTIN` 映射（`default-five-step` + `stock-investment`），`_resolve_definition` / 列表 / 版本列表统一回落内置定义；两个预置均不可删除（后端校验 + 前端不渲染删除按钮）。
- **通用增强** `workflow_engine._real_agent_handler`：新增「【本轮输入】」段，让每个 agent 节点都能看到工作流 `input`（此前只有 `materials` 与上游输出可见）。
- **测试** +4：节点顺序/角色注册/边依赖、预置在 list/get/versions 可见、dry_run 跑到 human_gate 且 8 节点有产出、预置不可删。
- **回归**：后端 **331 passed / 44 skipped**、前端 **555 passed**、lint 0 error、build 成功。零新增表/列/依赖；后端改动需重启一次 uvicorn 父进程加载。

##### 按 TradingAgents 架构图优化股票投资工作流（2026-11-28，用户附图「参考这张图，优化下股票投资工作流」）

- **对照图重构** `workflow_bridge.py::stock_investment_workflow()`：从 9 节点扩为 **14 节点 / 20 边**，布局与阶段贴合架构图：
  - 左侧四路并列数据源 `market-data / social-data / news-data / fundamentals-data`（script 节点，`{{input}}` 占位，对应图中 Market/Social/News/Fundamentals）；
  - Bullish/Bearish 双辩论（bear 同时依赖四路数据 + bull，体现反驳）；研究经理裁决 → 交易员提案；
  - 风控从串行改为**三路并列** `aggressive-risk / neutral-risk / conservative-risk`（对应图中 Risk Management Team 三人并列），共同汇入组合经理终裁；
  - 末尾新增 `execution`（script）+ 保留 `human_gate` 人工确认，对应图中 Manager → Execution。
- **测试**：结构断言更新为新 14 节点/20 边与并列依赖；端到端验证 dry_run 跑到人工门、审批后 `execution` 产出「执行清单」并整链 `succeeded`；预置 API 节点数断言同步。
- **回归**：后端 **331 passed / 44 skipped**、前端 **555 passed**、lint 0 error、build 成功。

##### 聊天唤起工作流改为参数化指定（2026-11-28，用户「/workflow -name stock-investment -text \"用户需求\" 是否更合理？」）

- **判断**：多条工作流并存后，固定取列表第一条不可控；参数化指定工作流 ID（或名称片段）更合理，故按该格式改造，并保留旧 `/workflow <需求>` 兼容（仍默认第一条）。
- **解析** `mission.js::parseWorkflowCommand()`：支持 `/workflow -name <id> -text "<需求>"`、省略 `/workflow` 前缀的纯参数串、旧格式 `/workflow <需求>`；`-text` 支持单/双引号包裹，缺 `-text` 或两者皆空时给出用法提示。`launchWorkflowFromChat()` 优先用 `opts.workflowId/opts.text`，否则取解析结果；按 `workflow_id` 精确匹配或名称模糊匹配，找不到时提示可选 ID 并中止。显式传 `groupId/context` 的旧调用方传纯正文也视为技能启动。
- **接入** `GroupChat.vue` / `AgentChat.vue`：技能面板与输入提示更新为新格式；发送时把完整 `/workflow ...` 命令原样交给 store（不再在组件内剥前缀），群聊回显仍是标准化命令。
- **测试** +6：参数解析四种情形、指定 `stock-investment` 以 live 启动、未知工作流提示且不启动、旧格式默认第一条；群聊/私聊组件完整命令透传各 1。修正旧群聊回显断言为校验 run_id + 已启动。
- **回归**：前端 **561 passed**、lint 0 error、build 成功。纯前端改动，后端零改动。

##### 修复聊天唤起 live 工作流 S1 失败（2026-11-29，用户「/workflow -name default-five-step -text "调研与辉同行" 并没有成功」）

- **根因**：后端 `_real_agent_handler` 在 `mode=live` 时强制要求 `mission_id`，否则首个 agent 节点 S1 直接失败（`live 模式必须指定 mission_id`）。聊天窗口常处于「无当前议题」状态，`launchWorkflowFromChat` 把 `mission_id: null` 传给后端，运行直接 `failed`；前端只 toast run_id、未把该失败原因透出，用户只看到「没成功」。
- **定位**：直接 POST `.../workflows/default-five-step/runs` 复现——无 mission_id 时 HTTP 200 但 `status=failed`、`node_states[0].error="live 模式必须指定 mission_id"`；先建一个最小议题（topic=需求、budget/deadline 空、roles=[]）再发同一命令，运行进入 `running`，说明 `_ensure_live_grants` 自动签票链路正常（签票用 `roles=[]`，不依赖角色）。
- **修复** `mission.js::launchWorkflowFromChat()`：live 且 `missionId` 为空时，用 `MissionRepository.createMission` 以需求文本自动建最小议题（沿用当前 budget/deadline/roles），写回 `missionId/mission/missionVersion` 并同步 URL `?m=`，再以该议题 ID 启动；建题失败给出明确 toast 并中止。dry_run 不建题，仍沿用原语义。
- **测试** +1：无当前议题时自动建题并把 `mission_id` 传给 `startWorkflowRun`；既有 3 个用例补 `missionId` 以隔离新分支。
- **回归**：前端 **562 passed**、lint 0 error、build 成功。后端零改动；排查用 live run 已取消，测试议题 #27 留在历史列表中。

##### 工作流指令在聊天窗口内回显（2026-11-29，用户截图「通过聊天发送发出时，应该在消息窗口里发出消息」）

- **问题**：`GroupChat` / `AgentChat` 发送 `/workflow` 后只清空输入框并调 store，聊天窗口看不到刚发出的指令；原 store 仅在启动成功后向群聊补两条本地消息，私聊完全没有，且文案是「已启动，正在推进落地」，不符合要求的口径。
- **调整** `mission.js` 新增 `appendWorkflowChatMessages(groupId, entries)`：群聊写 `group.messages`，私聊写 `chatMessages` + 当前 aiSession 快照并持久化。`launchWorkflowFromChat()` 解析完成后**立即**回显用户原始指令，随后追加智能体消息——成功为「工作流启动中，请到工作流里查看最新进展。」，失败为具体原因；移除原群聊成功后的重复回显。两个组件对空 `/workflow` 也回显用户消息 + 填写提示，避免「点了发送却什么都没发生」。
- **测试** +4：群聊/私聊空命令回显各 1、私聊成功回显 1、群聊新文案 1（旧断言同步更新）。
- **回归**：前端 **565 passed**、lint 0 error、build 成功。纯前端改动，后端零改动。

##### 核心事件处理引擎 Event inbox 化（2026-12-03，用户「参考 Event inbox → Worker → Run 架构推进改造」）

- **判断**：当前是同步请求内编排（`mission_flow.run` / `execution_service.advance`），有 outbox 数据层雏形但无后台 worker。照图重写会丢 B10 授权闸门等安全资产，改为**渐进式四步演进**，全程保留既有契约与测试。
- **① Inbox 化**：新增 alembic `c1e2f3a4b5d6`，`event_log` 加 `event_id/status/session_id/attempts/available_at`（全部 nullable/defaulted，旧写入零改动）。`mission_repo.append_event` 按 `(mission_id,event_id)` 幂等：重复投递返回 `status='dropped'` 哨兵（不入库、不占 seq）；新增 `claim_pending_events` 供 Worker 扫描。
- **② Worker 化**：新增 `app/services/event_worker.py`——topic 注册表（`workflow_advance` / `event_inbox`）、写即唤醒（`asyncio.Event.notify()`）、常驻 `run_forever`（5s 轮询兜底）、`drain_once`。FastAPI lifespan 启停，`EVENT_WORKER_ENABLED` 默认 False 灰度。`runtime_ops.drain` 与 Worker 共用 `dispatch`，未知 topic 直接 dead-letter（保持旧语义）；`outbox.enqueue` / pending 事件写入后唤醒。
- **③ Run 化**：`WorkflowRunIn.background` 开关（默认 False 保持同步语义）：True 时 HTTP 只登记 run + outbox 立即返回 running，推进交给 Worker/drain。新增 `GET /workflows/{id}/runs/{run_id}/wait`（轮询到终态，超时返回当前态 + `timed_out`）。租约/心跳复用 outbox 状态投影，不新增表。
- **④ 前端解耦**：新增 `repository.waitWorkflowRun` 与 store `startWorkflowRunAsync`（background 启动）；聊天唤起改走后台启动，HTTP 不再等待整轮 LLM，进展由工作流页既有 SSE `/stream` + `/wait` 跟进。保留 `useAutoRunner`——它服务的是老 5 步编排 auto 模式，与工作流 Run 是两套机制，删除会破坏老链路。
- **测试** +12：Event inbox 幂等/去重/pending 扫描/worker 分发/未知 topic dead-letter/通知无副作用、background 启动与 wait 终态/超时/404、前端 background 参数透传。
- **回归**：后端 **345 passed / 44 skipped**、前端 **566 passed**、lint 0 error、build 成功。零新增业务表（仅给 `event_log` 加列）；新增迁移需执行一次 alembic upgrade head，Worker 默认关闭，开启需配 `EVENT_WORKER_ENABLED=true` 并重启 uvicorn 父进程。

##### 修复节点重跑按钮「点了没效果」（2026-12-03，用户截图「为什么点击该重跑按钮没有效果？」）

- **根因**：节点重跑接口 `POST /nodes/{id}/rerun` 是同步的——重置节点后直接在请求内跑 `engine.run()`。live 模式下重跑会真实调用 LLM，整轮耗时数十秒甚至超时；前端 `await` 一直挂起，没有 toast、没有状态刷新，用户看到的就是「点了没效果」。实测：直接 curl 该接口 10s 超时（HTTP 000），但随后 `node_rerun` 事件已落库、run 已推进——证明重跑其实执行了，只是 HTTP 响应没回来。
- **修复**：节点重跑纳入 Run 化。`workflow_engine.prepare_node_rerun()` 抽出纯重置逻辑（求下游闭包 + 清状态 + 写 node_rerun 事件 + 返回上游输入），不触发 LLM；`rerun_node()` 仍保留同步实现供旧调用。`WorkflowNodeRerunIn.background` 开关（默认 False 兼容）：True 时 API 只重置 + 落库 + 登记独立 outbox 任务（`node-rerun-{run}-{node}-{reqid}`，避免与启动任务的 `run:{id}` 幂等键冲突）+ 唤醒 Worker，立即返回 `running`。前端 `WorkflowView.rerunNodeAt` 传 `background:true`，返回后 toast + 重建 SSE，进展由 Worker/SSE 推送。
- **测试** +1：后台节点重跑立即返回 running、写 node_rerun 事件、登记独立 outbox 任务。
- **回归**：后端 **346 passed / 44 skipped**、前端 **566 passed**、lint 0 error、build 成功。后端改动需重启一次 uvicorn 父进程加载。

##### 引入持续运行 Agent 记忆架构（2026-12-03，用户「学习微信文章，看记忆架构是否可引入」）

- **判断**：文章五大组件（Event Inbox / Timers / Memory / Permissions / Outbox）中，我们已具备 Inbox（前次改造）、Permissions（B10 guard + human_gate）、Outbox（durable outbox + worker）。本次补齐 Memory 与 Timers，全程零新增业务表（复用 audit_log / event_log / outbox）。
- **① 记忆写入闭环**：新增 `agent/tools/memory_tool.py`——同步 `remember()` 工具把写入意图捕获到 contextvars 缓冲（任务隔离），注册 manifest `memory_write` 并挂入 `CHAT_TOOLS` / guard 闸门；`chat_agent.run` 在 `use_tools` 下 drain 到 `usage['memory_writes']`；`chat_service` 用 AsyncSession 经 `memory_service.upsert_entry` 真正落库（单条失败降级不中断）。Agent 现在能在对话中自主写回用户纠正/偏好/决策，同 id 覆盖 + supersedes 指针。
- **② 记忆索引 + dreaming**：新增 `app/services/memory_dreaming.py`：同层 bigram≥0.8 合并、episode 30 天/fact 180 天淘汰、生成 `layer#id: 摘要` 轻量索引（identity 不过期、不改历史）。`memory_service.save_memory` / `chat_repo.insert_global_memory` 支持 index 字段；`recall_text` 无 query 时返回索引、有 query 时按相关性取细节。Worker 新增 `memory_dreaming` topic；API `POST /memory/dream` 手动触发。
- **③ Timers**：新增 `app/services/timer_service.py`——follow_up（一次性）/ schedule（周期）通过 audit_log 的 `timer_set`/`timer_cancel` append-only 投影；`dispatch_due_timers()` 把到期项转成 `event_log` inbox 事件（event_id 幂等）+ `outbox(timer_fired)` task；Worker 每轮扫描 + `timer_fired` handler（一次性取消、周期推进 next_due_at）。API `POST/GET/DELETE /timers` 与 `POST /timers/scan`。新增 `app/api/v1/timers.py` 并注册路由。
- **④ 前端 API 封装**：repository 增加 `dreamMemory/listTimers/createTimer/cancelTimer`（离线夹具同步补空实现），暂不做新 UI 页面（按需接入）。
- **测试** +12：记忆工具捕获/路由/manifest/agent 写回、dreaming 合并淘汰/索引/API、定时器 CRUD/校验/到期入队/触发取消/周期推进。
- **回归**：后端 **359 passed / 46 skipped**、前端 **566 passed**、lint 0 error、build 成功。零新增表/依赖；后端改动需重启一次 uvicorn 父进程加载。Worker 默认关闭，开启需 `EVENT_WORKER_ENABLED=true`。

##### 前端自动化页面（2026-12-03，用户「参考 Teamily 自动化页做一个出来」）

- **接入**：新增 `components/automation/AutomationView.vue`，`topView='automation'` 加入 store 白名单并在 `setTopView` 懒加载 timers；`App.vue` 四处独立视图排除数组（TopBar / StageRail / flowPanel / workbench）同步加入，`AppSidebar` 加「自动化 ⏱」导航。design.md 3.0.1 映射加 L15。
- **页面**：参考截图的「搜索 + 分类 pill（工作/生活）+ 卡片网格」布局。内置 11 个自动化模板（会议提醒、每日简报、竞品监测、收件箱跟进等），每张模板标注一次性/周期；「我的自动化」切换展示已创建 timers（从 `store.timers` 渲染，可取消）；创建弹窗选择类型/触发时间/间隔（分钟）/内容，提交映射到 `createTimer`（周期自动换算 interval_s = 分钟×60）。
- **store/repository**：`mission.js` 新增 timers state + `loadTimers/createTimer/removeTimer`；`repository.js` 早前已加 `listTimers/createTimer/cancelTimer`（离线夹具补空实现）。
- **测试** +7：模板渲染/分类搜索筛选/创建弹窗与提交/周期间隔换算/我的自动化与取消/loadTimers 错误降级/setTopView 触发加载；同步更新 `.vue` 文件数与 design 映射行断言 30→31。
- **回归**：前端 **573 passed**、lint 0 error、build 成功。纯前端改动，后端零改动。

##### 精简左侧导航（2026-12-03，用户截图「去掉前端红框的模块内容」）

- **改动** `components/layout/AppSidebar.vue`：移除 `items` 中的「当前议题」及 5 个阶段项（需求访谈/专家议事/计划确认/执行落地/结果交付），仅保留聊天、智能体、工作流、自动化四个独立视图入口；`isActive`/`activate` 简化为直接按 `view` 切换（不再需要 stage 分支）。议题主页面仍可通过顶栏 Tab 与阶段栏进入，功能未删。
- **测试** +1：断言侧边栏仅 4 项且不含被删的阶段导航。
- **回归**：前端 **574 passed**、lint 0 error、build 成功。纯前端改动。

##### 侧边栏折叠按钮移至顶部（2026-12-03，用户截图「把左侧导航栏的隐藏按钮移到红框的位置」）

- **改动** `components/layout/AppSidebar.vue`：把 `.side-toggle` 从 `.side-foot` 移到 `.side-brand`（Mission 标题右侧），用 `margin-left:auto` 靠右；收起态品牌栏改为纵向排列、按钮取消水平外边距，保持在 logo 下方。底部仅保留版本号。
- **回归**：前端 **574 passed**、lint 0 error、build 成功。纯前端改动。

##### 修复自动化卡片空标签「划痕」（2026-12-03，用户截图「这里为什么有一个划痕」）

- **根因** `AutomationView.vue` 模板卡片写 `tpl.categoryLabel`，但 templates 数据只有 `category` 字段，导致渲染空的 `<span class="tag">`，其边框/内边距显示为一条短横线。
- **修复**：改为 `CATEGORY_LABELS[tpl.category]`，正确显示「工作/生活」；测试增加每张卡片标签非空断言。
- **回归**：前端 **574 passed**、lint 0 error、build 成功。

##### 下线 5 步编排（阶段 1：前端，2026-12-03，用户「遗留 v1 五个文件保留，其他按建议推进下线」）

- **边界**：`agent_factory.py` / `praisonai_mission.py` / `agent_discussion.py` / `agent_pm_ui.py` / `app_rag.py` 五个 v1 遗留文件保留不动；股票投资工作流、live 票据、审批收件箱共用表保留。本阶段仅下线前端 5 步编排视图与自动 runner。
- **删除文件**（12 个 .vue + 2 个 js）：`Stage01Intake` ~ `Stage05Delivery`、`StageRail`、`ModeBar`、`FleetPanel`、`EventStream`、`OrchestratorHeader`、`TaskRow`、`PlanRow`、`composables/useAutoRunner.js`、`services/runner.js`。
- **宿主清理** `App.vue`：删除 rail-row（阶段轨/模式栏）、flow-panel（编排面板）、workbench（五步工作台）模板块与相关 import/helper，补回 `ChatHub` 视图出口；`TopBar.vue` 删「当前议题」Tab 与重放按钮，chip 收敛为待审批数/Mission；`AppSidebar.vue` 仅保留聊天/智能体/工作流/自动化 4 项。
- **文档/测试**：design.md 删 12 行已下线组件映射（剩 19 行，与剩余 .vue 数一致）；components.spec.js 删编排测试块、清理 4 个失效 import、Tab 断言 5→4 并改用 `.chat-hub` 校验切回聊天；历史提案/待我处理切回改点 tabs[2]。
- **回归**：前端 **507 passed / 16 files**、lint 0 warning / 0 error、build 成功（71 模块）。纯前端改动，后端零改动。

##### 下线 5 步编排（阶段 2/3：后端与数据，2026-12-03，接阶段 1）

- **API 层**：删除 `app/api/v1/mission_flow.py`（3 路由全专属）；`execution.py` 仅留 execution-authorize/revoke；`chat.py` 仅留 chat GET/POST + intake/confirm（删 summary/confirm、plan.md、交付物投影、execution/summary）；`mission.py` 保留 `/flows`（历史提案「查看结论」仍从 audit_log 读旧轮次，故 `mission_flow.read_all` 只读投影与相关 schema 一并保留）；`main.py` 摘除 mission_flow router。
- **runtime/service**：`agent/runtime/mission_flow.py` 收窄为只读历史投影（`read`/`read_all`，不触发 LLM）；`flow_spec.py`、`plan_service.py`、`plan_projection_service.py`、`db/baseline.py` 删除；`execution_service.py` 仅留票据签发/撤销。`workflow_bridge.py` 去 `flow_spec` 依赖，`default_workflow` 改为自包含示例定义（保留 `default-five-step` 作为通用工作流引擎回归夹具），股票投资工作流原样保留。
- **数据层**：删除 `exec_step` 表模型 + 新增迁移 `d4f6a8b0c2e3_drop_exec_step_table.py`（mission.exec_step 标量列保留供审批/进度快照）；`deliberation` 的 `authorize/revoke/read` 与 `discussion_item`/`mission_consensus` 按用户约束保留；`seed.py` 只保留 mission/topic_template/registry_item 共享种子。迁移已应用到本地 dev DB，`alembic check` 零漂移。
- **前端残留**：`repository.js` 删 13 个指向已下线端点的方法（真实 + 离线夹具各一套）；`store` 删 26 个无调用方的编排 action 与 2 个死常量，保留 `_clearFlowState` 供跨议题状态隔离；`dispatch`/`resumeMission` 摘除对已下线动作的钩子。历史提案 `/flows` 读取链保持可用。
- **测试**：后端删 8 个专属测试文件并裁剪 9 个混合文件（359→254 passed / 46→43 skipped）；前端删/裁编排测试块（507→453 passed）。保留股票工作流、live 票据、审批收件箱、事件/timer、记忆等全部回归。
- **约束核验**：v1 五文件（agent_factory / praisonai_mission / agent_discussion / agent_pm_ui / app_rag）未动；股票投资工作流与 live 票据链路完整；审批共用表（mission/audit_log/event_log/registry_item/gate_approval/plan_item/task_runtime）全部保留。
- **回归**：后端 **254 passed / 43 skipped** + `alembic check` 零漂移；前端 **453 passed**、lint 0 warning / 0 error、build 成功。

##### 顶栏（TopBar）下线（2026-12-03，接 5 步编排下线）

- **背景**：侧边栏已承载聊天 / 智能体 / 工作流 / 自动化全部导航，顶栏的「历史提案 / 待我处理 / 聊天 / 智能体」Tab 与上下文 chip 属重复入口，按界面截图红框整体移除。
- **改动**：删除 `components/layout/TopBar.vue`；`App.vue` 摘除 `<TopBar>` 渲染与 import，并清掉残留的 `.top-bar .brand` 深选样式；`design.md` 3.0.1 去掉 L02 映射行。
- **测试**：`components.spec.js` 的历史提案 / 待我处理用例改为直接 `setTopView()` 切换（不再依赖顶栏 Tab），群聊与智能体视图断言顶栏恒不存在；`.vue` 数量基线 19→18。
- **回归**：前端 **453 passed**、lint 0 error / 0 warning、build 成功；后端未改动（254 passed / 43 skipped）。

##### 群聊与单聊融合为统一会话列表（2026-12-03）

- **背景**：参考 Teamily 聊天页，将原先「AI 助手 / 群聊」双 Tab 拆分的两个会话列表合并为一个混排列表，点会话直接切换右侧主区。
- **改动**：新增 `components/chat/UnifiedConversationList.vue`（搜索 / 置顶与对话分组 / 单聊+群聊混排 / 头像与日期 / ⋯ 菜单重命名-置顶-删除 / 全局记忆入口 / 折叠）；`ChatHub.vue` 去掉 `hub-tabs`，只渲染一份统一列表，右侧按 `chatScope` 切 `ChatWorkspace` 或 `GroupChat` 的 embedded 主区；`ChatWorkspace` 面包屑改为当前会话名，与群聊头部展示口径一致。
- **兼容**：`ChatWorkspace` / `GroupChat` 的独立（非 embedded）用法不变，原有会话列表交互测试继续通过；store 的 `chatScope` / `switchGroup` / `switchChatSession` 未改，仅由统一列表代为调用。
- **测试**：`chat.spec.js` 选择器适配统一列表类名，双 Tab 用例改为「混排 + 点选切换 + 搜索过滤」用例；删除用例由左滑改为 ⋯ 菜单；`design.md` 新增 L16，`.vue` 基线 18→19。
- **回归**：前端 **453 passed**、lint 0 error / 0 warning、build 成功；后端未改动。

##### 单聊功能与群聊对齐（2026-12-03）

- **背景**：统一会话列表落地后，单聊仍保留若干群聊没有的交互，按「群聊没有的功能从单聊删去」对齐两者。
- **AgentChat 删除**：消息复制 / 有用 / 无用反馈与点踩弹窗、需求简报确认卡、停止生成按钮、欢迎页快捷提问；发送按钮在生成期间禁用（对齐群聊）。
- **UnifiedConversationList 删除**：搜索框、置顶与重命名菜单、全局记忆入口、置顶分组；会话项只保留删除（对齐群聊 ⋯/× 仅删除）；列表仍按时间排序、单聊与群聊混排。
- **测试**：删除覆盖已删功能的 3 个用例，改写欢迎页 / 删除 / 混排用例断言；前端 **450 passed**、lint 0 error / 0 warning、build 成功。
- **兼容**：store 侧 `renameChatSession` / `togglePinChatSession` / 全局记忆服务保留（历史数据与 API 不变），仅 UI 不再暴露；旧 `ConversationList.vue` 的 assistant 分支在 App 中不可达（App 仅挂载 `ChatHub` embedded）。

##### 智能体「聊天」改为开启单聊（2026-12-03）

- **背景**：智能体卡片「聊天」原先建一个只含该智能体的 solo 群聊（group scope），与单聊融合后的体验不一致；按截图红框诉求改为开启单聊模式。
- **改动**：
  - `store.startAgentChat(agent)`：不再建群，改为创建带 `agentId` 的单聊会话（`aiSessions`），切 `chatScope='assistant'` + `topView='chat'`；同一智能体重复点击复用既有会话。
  - `store.sendChat`：当前会话带 `agentId` 时走 `MissionRepository.sendGroupMessage`（`/agents/chat`，带 `agent_id` 指定人设，window 由会话消息组装），落回复到会话 messages；不带 `agentId` 时保持Mission 访谈链路不变。
  - `AgentChat`：识别 `agentMode`（当前会话绑定智能体），头部/欢迎页/输入提示改为一对一文案；智能体单聊不承载 grill-me / workflow 技能（按普通文本处理）。
- **测试**：新增 store 层（建单聊不走群、发送指定 agent_id、复用会话）与组件层（卡片「聊天」按钮断言 assistant scope）各 1 例；前端 **452 passed**、lint 0 error / 0 warning、build 成功；后端智能体测试 16 passed（未改动）。

##### 单聊与群聊窗口风格/功能统一（2026-12-03）

- **色板统一**：`ChatHub` 集中定义 `--chat-brand/--chat-bg/--chat-line/--chat-send/--chat-stop`；单聊与群聊发送按钮统一蓝色 `--chat-send`，消息区统一灰底 `--chat-bg`，用户气泡统一绿色 `--chat-brand`，AI 气泡白底。
- **消息展示统一**：单聊补齐发送者名 + 时间元信息（`.msg-meta/.msg-time`），头像改 emoji 圆底（😀/🤖），气泡圆角 10px、间距 `--s3`，与群聊一致；群聊补上图片点击放大预览（`.gm-image-modal`）。
- **输入区统一**：单聊由「2 内联按钮 + 斜杠菜单」改为与群聊一致的「三工具按钮（附件/技能/连接）+ 弹出面板 + 两行输入 + 字数 + 圆形发送」，textarea rows=3；新增连接面板（联网搜索/股票数据检索）。
- **文件附件对齐**：后端 `ChatTurnIn`/`ChatMessage` 增加 `file: ChatFile`（data URL 存审计载荷，零新增表），`chat_service` 落库/回放；前端 `store.sendChat` 增加第 5 参 `file`，`AgentChat` 支持图片/文件二选一上传、预览与消息内下载卡。
- **测试**：新增输入区一致性、文件透传、图片放大等用例；前端 **454 passed**、lint 0 error / 0 warning、build 成功；后端 **254 passed / 43 skipped**。
- **保留差异**：群聊成员条 / @提及 / 逐条与批量重试仍为群聊特有；单聊的 markdown 渲染与 grill-me/workflow 技能保留（Mission 访谈链路）。

##### 单聊与群聊窗口残留差异复核（2026-12-03，用户再次要求「风格和功能保持统一」）

- **背景**：上一轮统一后复查发现仍有多处用户可见差异：单聊「+」直接弹文件选择（`imageInputRef` 无 UI 入口，图片无法上传）、技能/连接面板结构样式与群聊不同、textarea 尺寸字体与附件预览不一致、群聊消息未做 markdown 渲染、loading 与失败态展示不同。
- **输入区彻底对齐**：单聊三工具按钮改为群聊同款互斥面板（`.gm-tool-menu`/`.gam-head`/`.gam-item`/`.gam-static`），「+」弹出「上传图片 / 上传文件」两个入口（修复图片入口死代码）；技能改为固定列表 + 追加插入（不再按 `/` 过滤覆盖正文）；textarea 的 min-height 84px、font-size 13px、resize 与输入区 padding 全部对齐群聊；附件预览统一为 `.gm-attach-preview`/`.gm-preview-thumb`/`.gm-preview-file`（含文件大小）。
- **消息展示对齐**：`GroupChat` 复用 `answerView` 补齐 markdown 渲染（标题/列表/分割线/表格/加粗），与单聊同款 `.md-*` 样式；两边 loading 统一为点状动画 +「正在输入…」文案；失败气泡统一 `--bad-line/--bad-bg` 与「⟳ 重试」；单聊文件卡片补文件大小。
- **交互细节对齐**：单聊补输入法三重保险（`isComposing` ref + `e.isComposing` + `keyCode 229`）与发送时读 DOM 实时值；`retry` 补传 `file`，避免文件附件重试丢失。
- **测试**：`chat.spec.js` 面板选择器同步、技能用例改为固定列表追加插入、新增附件菜单与互斥用例；前端 **455 passed**、lint 0 error / 0 warning、build 成功。
- **保留差异**：群聊成员条 / @提及 / Mission 选择 / 逐条与批量重试仍为群聊特有；单聊的智能体人设头部、grill-me/workflow 技能与Mission 访谈状态仍为单聊特有（业务语义不同，非样式差异）。

##### 打通「确认中文议题 → 建/绑议题 id → 工作流落地」（2026-12-03）

- **背景**：用户澄清后续场景——与智能体聊天时确认议题中文信息后，引用它调起工作流落地，议题 id 在后台绑定；URL 上的 `?m=` 正是该绑定 id 的刷新复原载体（非冗余），故不清 URL，改为打通链路。
- **新增 `store.bindChatTopic()`**：当 `chatBrief` ready（grill-me 产出、中文议题信息）时，用 brief 的 `topic/budget/deadline/forbid/roles` 调 `createMission` 建题（roles 不足 2 位回落 `ROLES_DEFAULT`），再调 `confirmIntake` 让后端把中文信息投影到议题标量并落确认审计；把 id 绑定到当前会话 `aiSessions[].missionId` + 全局 `missionId` + `syncMissionUrl`。
- **首轮聊天建题对齐**：`sendChat` 在无议题时，优先用 `bindChatTopic()`（中文议题信息）建题，无 brief 才回落当前表单 `createMission()`。
- **工作流固定 id**：`launchWorkflowFromChat` 的 `mission_id` 取数改为「显式传入 > 当前单聊会话绑定 id > 全局议题」；无议题时先走 `bindChatTopic()`，群聊仍用全局议题。解决了此前工作流用 URL 残留旧 id、与聊天确认议题不一致的问题。
- **零 schema 改动**：复用既有 `POST /missions`、`POST /missions/{id}/intake/confirm`、`POST /workflows/{id}/runs` 的 `mission_id` 字段，未新增表 / 列 / 端点。
- **测试**：新增 3 例（中文 brief 建题绑定并供工作流用、会话绑定 id 复用不重建、首轮聊天用 brief 建题）；前端 **458 passed**、lint 0 error / 0 warning、build 成功。

##### 默认定位到聊天页（2026-12-03，用户截图「打开应用右侧空白」）

- **根因**：`store.topView` 默认 `'mission'`，但 `App.vue` 早已移除 mission 视图的渲染分支（侧栏也只留聊天/智能体/工作流/自动化），导致打开应用时右侧主区空白。
- **改动**：`topView` 默认值改为 `'chat'`；`App.vue` 让 `mission` 兼容别名（`openHistoryMission` / `openPendingGate` 打开议题时落入）也渲染 `ChatHub`，避免这些路径再次空白；`AppSidebar.isActive` 让 `mission` 同样高亮聊天入口。
- **测试**：新增默认定位与 mission 别名不空白用例；前端 **459 passed**、lint 0 error / 0 warning、build 成功。

##### 补齐五组件持续运行闭环（2026-12-03，架构图核查后落地）

- **核查结论**：五组件（Timers / Event inbox / A run / Memory / Permissions / Outbox）均有实现，但 8 条连线中 3 断（用户回答回流、Outbox→用户、run 自设 follow-up）、2 半通（timer→run、run↔Memory）。
- **连线 8「The answer, as an event」**：`ChatTurnIn` 增可选 `session_id`；`chat_service` 每次回复追加 `status=pending` 的 answer 事件（正文仍只在 chat_turn 审计，事件只存索引）；新增 `event_worker.scan_pending_events_once()` 扫描 pending 事件→路由到该议题 waiting 的 workflow run→enqueue `workflow_advance`，处理状态写 `audit_log(event_inbox_processed)` 幂等投影（event_log 永不 UPDATE）；新增手动入口 `POST /api/v1/runtime/inbox/scan`。
- **连线 2+3「Timer ↔ A run」**：`timer_service.set_timer` / API 支持可选 `run_id`+`workflow_id`（存审计、随 timer_fired 任务透传）；`timer_fired_handler` 有绑定时 enqueue `workflow_advance`，run 到期自动恢复。
- **连线 7「Outbox → The user」**：新增 `notify_delivery` outbox topic，`workflow_advance_handler` 在 run 终态投递通知；handler 把通知写成用户可见 `event_log`（前端 reconcile 已展示），零新增表、不触碰 B10 guard 授权约束。
- **连线 4「A run ↔ Memory」**：`workflow_engine._real_agent_handler` 执行前 `recall_text` 注入【长期记忆】；节点显式 `meta.memory_write=true` 时把输出以 `layer=fact` 增量写入全局记忆，失败降级不阻断主链路。
- **Worker 默认开启**：`EVENT_WORKER_ENABLED` 默认改 `true`（`.env.example` 同步），lifespan 常驻驱动；测试中关闭常驻循环避免污染共享库。
- **零 schema 变更**：全部复用既有 `audit_log` / `event_log` / `outbox_task_state` / `global_memory` 投影，未新增表或列（仅 `ChatTurnIn` 增可选传输字段）。
- **测试**：新增 `tests/test_closed_loop.py`（4 例：回答写 pending 事件、inbox 路由 waiting run、notify 用户可见事件、timer 到期驱动 workflow_advance）；后端 **258 passed / 43 skipped**，前端 **459 passed**，lint 0 error / 0 warning，build 成功。

##### 分层插件化 · 第一层 Outbox 通道插件 + payload schema（2026-12-03，对标 agent-autoloop）

- **背景**：结合文章「内核极轻 + 万物皆插件」对比 autoloop 代码后落地。mission 五组件功能已闭环，但架构仍内聚；选最低风险的 Outbox 通道作为首个插件化切口。
- **契约**：新增 `backend/app/channels/base.py` 定义 `ChannelAdapter` Protocol + `ChannelMessage` / `DeliveryResult`，内核只依赖契约，不 import 具体通道、不联网（对应 autoloop 的 purity 边界）。
- **内置适配器**：`local_event`（默认，写 event_log 站内事件，零新增表）、`webhook`（HTTP POST，url/token 由配置注入，未配置安全跳过）；新增通道只需实现 `ChannelAdapter` 并 `register_channel()`，无需改 `event_worker`。
- **配置驱动**：`settings.notification_channels` 读 `NOTIFICATION_CHANNELS` JSON（键=通道名，值=参数），空配置回落 `local_event`；`.env.example` 补充样例与扩展说明。
- **内核改造**：`notify_delivery_handler` 改为「构造通道无关消息 → `registry.deliver()` → 投递结果写 append-only 审计」，不再自己写 event_log；`event_worker` 通过 `app.channels` 门面访问通道。
- **payload schema**：新增 `app/schemas/outbox.py`（各 topic 的 Pydantic payload + `TOPIC_PAYLOADS`）；`dispatch()` 在 handler 前校验，非法 payload 抛 `ValueError` 走 dead-letter（对标 autoloop 的 protocol/schema.json）。
- **测试**：新增 `tests/test_channel_plugins.py`（注册表/配置驱动/自定义适配器/webhook mock/payload 校验 6 例）；后端 **264 passed / 49 skipped**，前端 **459 passed**，新增 Python 文件 py_compile 通过。
- **后续层**：第二层事件源插件（chat/timer/webhook 归一化为 Source 插件）、第三层 Memory/Permissions 抽 Protocol + DI；核心 workflow 状态机 / guard 票据 / 审计投影保持内核不插件化。

##### 分层插件化 · 第二层事件源插件 + 第三层 provider 注入（2026-12-03）

- **第二层事件源插件**：新增 `backend/app/sources/`（`base.py` 定义 `EventSource` Protocol + `NormalizedEvent`；`builtin_webhook.py` 通用 webhook 归一化，含 X-Webhook-Token 校验与内容 hash 幂等 id；`registry.py` 配置驱动 + `register_source()` 扩展）；入站端点 `POST /api/v1/sources/{source}/ingest?mission_id=` 挂载于 `main.py`；归一化事件写 `event_log`（append-only，复用 `append_event` 幂等），由 Event inbox Worker 路由到 waiting run。配置 `EVENT_SOURCES` JSON（默认启用 webhook）。
- **第三层 provider 注入**：新增 `backend/app/contracts.py` 定义 `MemoryProvider` / `PermissionProvider` Protocol + `set_*_provider()` / `get_*_provider()`；默认 provider 指向现有 `memory_service` / `guard`，零行为变化。生产调用点改为从契约取 provider：Memory（chat_service×2、agent_chat_service、event_worker memory_dreaming、api/memory×2）、Permissions（runner、tool_registry、chat_agent）。替换实现只需一次 `set_*_provider()`，无需逐个改 import。
- **边界不变**：核心 workflow 状态机、`guard.check()` 内部票据逻辑、审计 append-only 投影仍为确定性内核，未插件化。
- **测试**：新增 `tests/test_layer2_plugins.py`（事件源归一化/token 校验/自定义源/入站端点/provider 注入/默认实现 8 例）；后端 **272 passed / 55 skipped**，新增 Python 文件 py_compile 通过。

##### 补齐 session 状态延续（2026-12-03，对标持续运行 Agent 的休眠/运行周期）

- **背景**：截图指出「session 保存消息与工具调用完整记录，一个 session 跨多次 run；run 是 session 中的一段工作」。核查发现此前跨 run 连续性靠复用 run_id + audit 投影近似，缺 session 实体与映射。
- **① run 引用 session_id**：`WorkflowRunState` / `WorkflowRunIn` 加 `session_id`；`engine.start()` 与 `POST /workflows/{id}/runs` 透传；`insert_workflow_run()` 把 session_id 落在 after_json 顶层+state 内；`event_inbox_handler` 改用 `state.session_id` 精确路由（旧行空串兼容，仍可路由），回答只唤醒同一会话的 waiting run。
- **② 消息按会话回放**：chat_turn 审计与 `ChatMessage` 带 `session_id`；`get_chat`/`derive_state` 与 `GET /missions/{id}/chat?session_id=` 支持按会话过滤（旧行按空串兼容）；前端 `getChat(id, sessionId)` 与 `loadChat` 按当前会话 id 回放，避免多会话串味。
- **③ 显式 session 时间线**：新增 `app/repositories/session_repo.py`（append-only，零新增表），把 message / tool / run / event 挂到同一 session 时间线；chat_service 在每轮写入消息与 `usage.tool_calls`，workflow_engine._persist 在每次 run 状态迁移时追加；只读 API `GET /api/v1/runtime/sessions/{sid}/timeline`。
- **闭环对齐**：事件到达(①) → 按 session_id 恢复会话/等待 run(②) → run 在会话中执行 → 写回 append-only 投影并休眠(③)，与截图四步一致；旧数据空 session_id 全程兼容。
- **测试**：新增 `tests/test_session_continuity.py` 5 例（消息带 sid、会话隔离回放、时间线、按 sid 精确唤醒、run 投影持久化）；新增前端 1 例（loadChat 传 sid）；后端 **278 passed / 55 skipped**，前端 **460 passed**，lint 0 error / 0 warning，build 成功。

##### Agent 插件化 MVP · 通用 CLI 适配器 + 管理 API（2026-12-03，对标 agent-autoloop Agent Adapter）

- **背景**：用户要求参考 autoloop 的 Agent 插件化接入 CodeBuddy。autoloop 的边界是「进程即 Agent」：`command(turn)/read(stdout,code,stderr)/check/link`，stdout 最后一条 `agent-autoloop` 结构块承载 `ask/notice/resolve/later/events`；其 README 确认 `codebuddy -p {prompt}`，但没有 Web 管理界面。mission 此前只有 PraisonAI / LangChain 两条 SDK 内嵌路径。
- **契约**：新增 `backend/agent/adapters/`（`base.py` 定义 `AgentTurn`/`AgentReading`/`AgentAdapter` Protocol；`command.py` 通用 CLI 适配器；`receipt.py` 回执白名单解析；`registry.py` 配置驱动注册 + 进程执行）。命令模板用字面占位符替换 + `shlex.split`，不经 shell，prompt 中的花括号不会被误解析，杜绝命令注入。
- **CodeBuddy 预设**：内置 `command` / `codebuddy` 两个 preset，`codebuddy` 默认命令 `codebuddy -p {prompt}`；`resume` 模板留空，待核对本机 CLI 参数后启用。新增后端只需实现 Protocol 并 `register_agent_adapter()` / `register_factory()`，无需改内核。
- **零行为变化**：未绑定 agent 时 `chat_agent.run()` / `AgentRunner` / `workflow_engine` 仍走原 SDK 调用链；`RunSpec` 仅新增可选 `adapter_id`/`adapter_config`/`session_id`，`meta.adapter_id` 可指定真实 agent 节点使用 CLI 后端。
- **配置与 API**：`AGENT_ADAPTERS` / `AGENT_ADAPTER_BINDINGS` JSON 配置 + audit_log append-only 快照覆盖（零新增表）；新增 `GET/POST/PUT/DELETE /api/v1/agent-adapters`、`GET/PUT /bindings`、`POST /check/{name}`、`POST /preview`。dry_run 只渲染命令不启动进程；结构回执写入 `usage["agent_receipt"]` 供审计，outbox/event inbox 消费留待第二阶段。
- **安全边界**：`access` 为声明式（read/edit/full），MVP 不做沙箱；CLI 内部文件/命令操作不受 mission guard 约束，生产默认 read 且走人工审批。超时统一收敛为 `AgentRunError`，不持有数据库事务跨进程调用。
- **后续**：前端管理界面（运行后端类型、命令模板、程序检测、试运行、agent 绑定）为第二阶段；session/resume 参数与回执到闭环事件的映射依本机 CodeBuddy CLI 实测再落地。
- **测试**：新增 `tests/test_agent_adapters.py` 9 例（回执白名单、非法回执降级、argv 防注入、preset/程序检测、dry_run 零进程、stdout 回执解析、聊天路由、管理 API CRUD/绑定/试运行、默认 SDK 回退）；后端 **290 passed / 55 skipped**，py_compile 全通过，零回归。

##### Agent 插件化 · 第二阶段前端管理界面（2026-12-03）

- **背景**：autoloop 只靠 `rules.json` + CLI 管理 Agent，没有 Web 界面；mission 已有智能体目录前端，补齐可视化配置即可让 CodeBuddy 等 CLI 后端不需手改配置。
- **API 封装**：`frontend/src/services/repository.js` 新增 `listAgentAdapters/saveAgentAdapter/deleteAgentAdapter/bindAgentAdapter/checkAgentAdapter/previewAgentAdapter` 六个方法，沿用统一 `{code,data,message}` 信封与错误模型。
- **Store**：`stores/mission.js` 增 `agentAdapters / adapterBindings / adapterError` 状态与对应 actions；`loadAgentAdapters()` 内部吞掉后端不可达错误，不阻断智能体目录其余功能。
- **界面**：`AgentDiscover.vue` 配置弹窗新增「运行后端」分区：后端下拉（SDK / 已注册 CLI）、命令模板、程序名、超时、工作目录、`access` 只读/可写/完全、`resume` 续接模板；「检测可用性」调 `/check`，「保存并试运行（dry_run）」先存草稿再调 `/preview`，只渲染命令不启动进程；智能体卡片显示当前绑定后端徽标。
- **零行为变化**：默认 SDK 时不写适配器配置、不改绑定；仅当后端选择发生变化才调绑定接口。既有提示词/工具/技能保存流程完全不变。
- **测试**：`repository.spec.js` +5 例（六个端点的方法与路径）、`components.spec.js` +2 例（CodeBuddy 切换后检测/试运行/绑定、SDK 默认零写入）；前端 **467 passed**，lint 0 error / 0 warning，build 成功；后端仍 290 passed / 55 skipped。
- **待实测**：结构回执到 outbox / event inbox 的映射，需以本机 CodeBuddy 实际 stdout / JSON 字段确认后再接。

##### 按本机 `codebuddy --help` 接通 session 续接与结构化输出（2026-12-03）

- **实测参数**：`-p/--print` 非交互输出；`-r/--resume [sessionId]` 续接；`--resume-create-missing` 在目标会话不存在时按同 id 新建（help 明示为 worker 恢复路径）；`--session-id` 支持字母/数字/连字符/下划线/冒号且须以字母或数字开头——mission 的 `mission:7` 形态合法。
- **resume 落地**：`codebuddy` preset 的 `resume` 模板改为 `codebuddy -p {prompt} --resume {session} --resume-create-missing`；有 session_id 即走 resume 模板，首次运行也因 create-missing 不失败，无需区分新建/续接两条命令。前端默认值同步，并在界面注明会话 id 规则。
- **结构化输出**：新增可选 `codebuddy-json` preset，用 `--output-format json --json-schema {schema}` 强制结构化；`{schema}` 为内置回执 schema（text 必填 + ask/notice/resolve/later/events 白名单），经 `shlex.quote` 作为单个 argv 传入。`receipt.parse_cli_json()` 容错解析 result/text/output/content 与 session_id/sessionId，并把 usage 归一到三个规范 token 字段；非 JSON 输出仍走原 agent-autoloop 文本块，零回归。
- **测试**：后端 +3 例（resume 文档参数、schema 单 argv、JSON 输出优先解析），**293 passed / 55 skipped**；前端 **467 passed**，lint 0 error / 0 warning，build 成功。
- **仍待实测**：JSON wrapper 的具体字段名与 `--json-schema` 的实际约束效果，需以本机一次真实 `codebuddy -p` 输出核验；回执到 outbox / event inbox 的映射随后接。

##### 修复 CodeBuddy 429 被误报为「服务器内部错误」（2026-12-03）

- **现象**：ui_designer 绑定 codebuddy 后，首轮对话正常，次轮报「服务器内部错误」。本机复现 `codebuddy -p`：**exit code 0、stdout 为空、stderr 仅有 `429 您的使用量已超出频率限制，将在 19:57:12 重置`**，被通用失败分支当成 500。
- **根因**：CLI 把限流写在 stderr 且退出码为 0；适配器只按「有 stderr 且无正文」统一抛 `AgentRunError`，FastAPI 兜底成 500，用户看不到重置时间。这正对应 autoloop `Reading.limitedUntil` 的语义。
- **修复**：`contracts.py` 新增 `AgentRateLimitError(limited_until=...)`；`command.detect_rate_limit()` 识别 429 / 频率限制 / quota 文案并提取重置时间；`registry.invoke()` 抛专用异常（错误文案不包含原始 stderr 中的会话 id）；`main.py` 注册 429 handler 返回 `{code:42900, message, data.limited_until}`，前端沿用 `e.message` 直接展示，无需改前端。
- **验证**：后端 **295 passed / 55 skipped**（+2 例：限流转专用异常、preview 返回 429 而非 500）；真实运行的服务实测 `POST /agent-adapters/preview(mode=live)` 返回 HTTP 429 与「使用量已达上限，2026-12-03 19:57:12 后重试」。

##### 聊天输入区支持直接粘贴图片（2026-12-03）

- **现状**：单聊 / 群聊已有「＋」按钮选图片并随消息发送（`image` dataURL 走 `/chat`、`/agents/chat`，后端审计保留），但不支持剪贴板直接粘贴。
- **实现**：`AgentChat.vue` 与 `GroupChat.vue` 的 textarea 增加 `@paste="onPaste"`：只拦截 `clipboardData.items` 中 `image/*` 项，`getAsFile()` 后复用既有 `readAsDataURL()` 生成预览缩略图；纯文本粘贴不拦截，行为不变。粘贴图片会替换当前待发附件，并提示「已添加剪贴板图片」。placeholder 增加可粘贴图片提示。
- **边界**：沿用既有 4MB 附件上限；后端当前只在 prompt 中附加「本条消息附带一张图片」提示，模型侧尚不做图像内容理解，若要真正识图需后续多模态接入。
- **测试**：`chat.spec.js` +1 例（模拟 clipboard 图片项 → 预览出现 → 发送携带 dataURL）；前端 **468 passed**，lint 0 error / 0 warning，build 成功。

##### 打通 CLI Agent 的图片读取与命令执行（2026-12-03）

- **现象**：ui_designer 绑定 codebuddy 后，贴截图要求「提取图中文字」被以「OCR 不归我经手、无法确认图里内容」拒绝。核查为三层未打通，不是工具缺失。
- **根因**：① `_attachment_hint()` 只写「附带一张图片；你无法看到其具体内容」，data URL 仅存审计，CLI 没有可读取的输入；② `build_agent_chat_prompt()` 要求严格按人设职责作答，ui_designer 人设有「不臆造/不越权」红线，故主动拒绝跨界任务；③ `access` 原本只是声明式字段，未映射 CLI 参数，而 CodeBuddy headless 工具使用需预授权（help 明示需 `-y` 等），所以「执行力」默认没打开；mission 的联网工具也只在 SDK 链路生效。
- **落地**：
  - 新增 `app/services/attachment_service.py`：data URL 校验（MIME 白名单 / 4MB / base64 strict）→ 写入 0700 临时目录，轮次结束 `remove()`，并按 24h TTL 兜底清理；SDK 链路行为不变。
  - `agent_chat_service.chat()` 先 resolve adapter：仅 CLI + live + 有图片时落盘，`_attachment_hint()` 改为给出本地绝对路径并要求用工具读取；CLI 场景在 prompt 末尾追加「工具执行许可」，允许用户点名的图片/命令/联网任务直接执行，但不得编造结果。
  - `command.py` 的 `CommandAgentAdapter` 增 `permission_args`，`registry` 预设映射：`read→--permission-mode plan`、`edit→--permission-mode acceptEdits`、`full→-y`；`codebuddy` 与 `codebuddy-json` 均生效，前端权限下拉补映射说明。默认仍为 `read`（安全），需执行命令时切 `full`。
- **测试**：后端 +3 例（权限参数映射、附件落盘/清理、CLI 聊天 prompt 带路径与执行许可且临时文件已删），**298 passed / 56 skipped**；前端 **468 passed**，lint 0 error / 0 warning，build 成功。

##### 修复 full 权限下仍无法读图：附件目录越界（2026-12-03）

- **现象**：ui_designer 已绑定 codebuddy 且 `access=full`，命令确实带 `-y`，但仍回复「看图、读附件、跑命令都被卡在权限审批上，非交互模式弹不出确认框」。
- **根因**：图片落盘在 `/tmp/mission-attachments`，超出 CodeBuddy 默认可访问的 cwd 范围；尝试读取被判为越界访问并触发审批，headless 模式无法确认。`-y` 只跳过常规提示，不解决路径越界。
- **修复**：`attachment_service` 目录改为后端 cwd 下的 `.mission-attachments`（0700，仍按轮次删除 + 24h TTL），并暴露 `directory()`；`CommandAgentAdapter` 新增独立于命令模板的 `dir_args`，预设注入 `--add-dir {attachment_dir}`。由于用户已保存的自定义 `command/resume` 会覆盖预设，目录授权改为在 `command()` 里按配置独立追加，保证旧配置也立即生效。
- **实测命令**：`['codebuddy','-p','读图','--resume','mission:7','--resume-create-missing','-y','--add-dir','.../mission/backend/.mission-attachments']`。
- **测试**：+1 例（覆盖模板后仍自动注入 `--add-dir`）；后端 **299 passed / 56 skipped**，前端仍 468 passed。

##### 全量统一主 Agent 名称为 Mission（2026-12-03）

- **范围**：后端运行时文案 / prompt / 审计角色名、前端界面与执行日志、测试断言与文档基线（docs/*.md、docs/*.html）中的「主 Agent / 主Agent / 主 Agent（Mission）」统一改为「Mission」；`agent_chat_service` 的无 @ 回复身份由「主 Agent（Mission）」改为「Mission」。
- **历史兼容**：已落库审计与 localStorage 历史会话不改写（append-only）；两个聊天组件增加显示层归一化，把旧值「主 Agent（Mission）/ 主 Agent / 主Agent」渲染为 Mission。
- **未改**：数据库备份、`docs/.backup/` 历史归档保持不变。
- **验证**：后端 **299 passed / 56 skipped**；前端 **468 passed**，lint 0 error / 0 warning，build 成功。
