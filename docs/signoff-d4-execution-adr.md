# D4 扩展 ADR · Stage 04 真实任务派发 / 执行接入（草稿 · 待 Joe 逐项签字）

> **文档性质**：ADR 草稿，对应 `prd.md:53` 的 **D4** 决策「是否接真实 Agent 执行后端 / LLM 服务」中**尚未落地的「执行」半边**。D4 ADR（已生效）§4 只落了 Stage 02（动态议事），Stage 04 在 `signoff-d4-dynamic-deliberation-adr.md` §5「本稿不做的事」与 §8 末段被明确列为 **non_goal**（「不改动 B08 的 8 步推进与 FR-13 拦截」）。本稿即把该 non_goal 重新开启为待决策项，沿用 D4 的档位重评 + 逐项签字机制。
> **启动依据**：Joe 2026-11-15 确认「要」起草 Stage 04 接真实 Agent 的方案。
> **判定权**：归 Joe。本稿由 AI 协助起草，只提供证据、选项、影响与建议；**不自证放行、不自行放宽闸门、不自行新增业务能力、不自行突破档位 B 例外、不自行登记流程豁免**（`prd.md:329`、`acceptance-v1-frontend.md:157`）。
> **日期**：2026-11-15。
> **状态**：草稿，§6 签字区空白，未生效、未实施。

---

## 1. 为什么必须先有这份 ADR（阻断证据）

本次需求命中与 D4 **同一类**决策，但引入 D4 没有的新冲突：

| 条款 | 原文要点 |
|---|---|
| `prd.md:44` | Out of Scope 1：「**不接真实多智能体后端 / LLM / 任务执行服务**…v1 的「子 Agent」是前端状态机内的模拟执行器，数据来自本地 fixture」 |
| `prd.md:53` | D4：「是否接真实 Agent 执行后端 / LLM 服务，默认不做；若开启必须**显式重评复杂度档位并另开 ADR**，不得由 D1 顺带引入。**四项均需 Joe 逐项签字**」 |
| `arch.md:30` | 「需**显式重评档位**并另开 ADR，**不得顺手加服务层把档 2 撑成档 4**」 |
| `A-PLAN.md:41-42` | 「不改契约 / 事实基线 / 红线」「**不引入**真实 Agent 后端 / LLM 服务」 |
| `signoff-d4-dynamic-deliberation-adr.md` §5/§8 | Stage 04 被列为 non_goal：「不改动 B08 的 8 步推进与 FR-13 拦截」 |

**与 D4 的本质新增风险**：D4 的议事是**只读生成**（`tools=[]`，无副作用，`signoff-b10-landing-adr.md` §7.3）。Stage 04 的真实执行要**「做事情」**：

- `PLAN_SEED`（`fixtures.js:49-75`）5 项任务按 `level` 分三级：`read`（P1 调研、P2 合规）、`sandbox`（P3 构建、P4 埋点）、`external`（P5 发布落地页，`fixtures.js:71-74`）。
- 其中 **P5 是 `external` 级别**（`prd.md:80` 定义为「发布 / 通知 / 写库，须人工授权」）。其**真实发布**直接命中三道防线：
  1. `signoff-d4-dynamic-deliberation-adr.md` §7.1 档位 B 例外 #2「真实调用只读 `tools=[]`，**禁止 publish / notify**」；
  2. `backend/agent/runtime/guard.py:199-203` 对 `PUBLISH` / `NOTIFY` scope 的**硬拒绝**（「B10 未接线」）；
  3. `prd.md:40` 合规底线 + `execution_service.py:126-146` 的 FR-13 / BR-13：「gateDone=false 时 external 任务不得标记完成、事件流不得出现完成表述」。

D4 避开了这三道墙（议事无 external 副作用）。Stage 04 若接真实 Agent，**P5 的真实发布必然撞墙**——这是本稿必须单独重评的核心，D4 的签字不能直接继承。

**现状链路（已只读核实，无智能体）**：
- 后端 `execution_service.py:159-249` 的 `advance()`：读写死字典 `EXEC_WRITES`（`execution_service.py:25-34`）或 DB `exec_step.upd_json`，回写 `task_runtime` 的 status/progress，追加 `event_log` / `audit_log`；**全程无 `runner.run()` / `LLMService` / 任何 agent import**。
- 前端 `engine.js:300-305` 的 `case 'advance'`：读 `EXEC_STEPS[s.execStep]`（`fixtures.js:79-92`），对每个 `[id,[status,progress]]` 调 `applyWrite` 改内存状态；`useAutoRunner.js` + `runner.js` 只是 `setTimeout` 节奏调度器。
- `repository.js` **无** `advance` 方法；回写仅 `updateMission` PUT 标量字段，不触发 Agent。

**结论**：Joe 的指令是启动 D4「执行半边」的授权，但档位重评、另开 ADR 与逐项签字仍是前置。本稿即用于闭环该前置。

---

## 2. 档位重评（`arch.md:30` 要求）

| 档位 | 判据 | 现状 |
|---|---|---|
| 2 多文件模块化 | 单页、无后端、5 阶段状态机、21 个 `.vue` | ✅ v1 当前 |
| 4 云原生全栈 | 接后端、持久化、多租户 | ❌ 明确排除 |

接真实执行后新增：真实出域 LLM 调用、子 Agent 实际检索 / 构建 /（可能）发布、真实产物、逐任务独立审计。虽不引入多租户，但已越过「无真实副作用」的档 2 边界——与 D4 同性质。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | 显式保持档 2，登记「受限例外」扩展版：允许 `sandbox` 内构建（非对外副作用）；**P5 真实发布仍不接线**（同 D4 档位 B） | 不隐含升档，与 B10 受限放行同口径 |
| B | 升档 4，全面重评技术栈与验收 | 诚实但代价最大，等于重开 v2 立项 |
| C | 本地确定性插值（按 topic 替换模板占位符），不调真实接口 | 不满足「真正调用真实接口」 |

**产品建议：A**。理由：与 `signoff-b10-landing-adr.md` §7.3 一致；P5 真实发布若需要则走 §3 ④ B 单独重评，不绑架整档。

---

## 3. 逐项决策（建议 5 项，各附签字位）

### ① 授权模型（跨 Gate 2，最大冲突）

Stage 04 推进**跨越 Gate 2**：P1–P4（step 1–5）发生在 Gate 2 之前；P5（step 6 开 Gate 2、step 7 发布）在之后（`prd.md:109-122`、`engine.js` AUTO_SEQUENCE）。而 `guard.check()`（`guard.py:117-206`）默认分支要求 `gate_done==1` + 最近 `gate_approval.decision=='approved'` + `approval_ref` 绑定（`:161-189`）——这在 step 1–5 时全部不成立。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | **复用 D4 议事专用授权票据模式**：在 `contracts.py:33-45` 的 `SideEffect` 与 `agent_run.py:13` 的 `Scope` Literal 新增 `execution` scope；在 `guard.check()` 内（同 `:142-160` 议事分支）为 P1–P4 的 pre-Gate-2 真实执行开合法替代分支；**P5 的真实发布**沿用现有 Gate 2 `approval_ref` 绑定（`:161-189`），不另开分支 | 不削弱 scope 显式授权、不削弱 ③ A 绑定、不放开 publish/notify；复用 `audit_log`，不新增表 |
| B | 把真实执行整体推到 Gate 2 之后（先授权再派发） | 破坏 14 步自动链与 EXEC_STEPS 时序、全部验收基线，拒绝 |
| C | 不在 guard 内开分支，要求 P1–P4 也先过 Gate 2 | 语义错误（P1–P4 是 read/sandbox 非 external），拒绝 |

**产品建议：A**。需明确：新增 `execution` scope 与 D4 的 `deliberation` 语义不同（执行 vs 议事），应独立而非复用。

**签字位**：选项 `A / B / C` ______；新增 scope 命名 `execution` 是否同意 `是 / 否` ______；Joe ______ 日期 ______

---

### ② 任务 → 智能体映射与执行方式（回应「真正调用真实接口」）

`PLAN_SEED`（`fixtures.js:49-75`）已自带 `agent` 字段，可与 `agent_factory.py` 角色一一映射（同 D4 ② 的映射表）：

| 任务 | `level` | `agent` | 真实调用 |
|---|---|---|---|
| P1 竞品调研 | `read` | `research` | 检索 / 事实核验 |
| P2 合规红线 | `read` | `legal` | 法规检索 |
| P3 MVP 原型 | `sandbox` | `eng` | 构建 / 测试（沙箱） |
| P4 埋点方案 | `sandbox` | `data` | 指标设计（沙箱） |
| P5 落地页发布 | `external` | `content` | 见 ④，默认只产出 draft |

| 选项 | 内容 | 影响 |
|---|---|---|
| A | **只复用 `prompts/*.txt` 文本**（`backend/prompts/` 7 份齐备，D4 §7.4 已确认直读无副作用），真实调用统一走 `LLMService.invoke(LIVE)`；每任务 = 一次独立 `RunSpec(agent_name=...)`，独立 `run_id` / 独立 `scope` / 独立审计；**不 import `agent_factory.py`**（违反 `runner.py:4-6` 与 B10 已登记口径） | 满足「每个任务调用真实接口」，完全落在 B10 已登记调用链内 |
| B | 直接 `import agent.agent_factory` 后调 `.run()` | 产生未授权联网 / 发布副作用，拒绝 |
| C | 新增独立 LLM 调用链绕过 `guard.check()` | 绕过授权与审计，拒绝 |

**产品建议：A**。子决策（待 Joe 定）：真实执行是「**用真实结果回写** `task_runtime.status/progress`」还是「**仅生成产物、状态推进仍按剧本**」——影响回写语义与 FR-13 判定，建议前者（更真实），但需配合 ④ 的 external 处理。

**签字位**：选项 `A / B / C` ______；回写语义 `真实结果回写 / 仅产物生成` ______；Joe ______ 日期 ______

---

### ③ 事实基线 / V8 门禁 / 产物落库

`fixtures.js` 的 `EXEC_STEPS`（`:79-92`）8 步写死 status/progress；`frontend/tests/fixtures.spec.js` 37 条逐字断言、`design.md:346` 指定 V8 执行者。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | `EXEC_STEPS` 降级为「离线基线 / 预期模板」；真实执行时以真实结果覆盖 status/progress；8 步断言保留为**断网 / 失败回落路径**（同 D4 ③ B） | 基线零漂移；V8 继续绿 |
| B | 改写基线为真实契约 | 连锁改动评审报告行号，拒绝 |
| C | 删除 fixtures | 破坏 V8，拒绝 |

**产物落库子决策（D4 无此风险，Stage 04 新增）**：真实执行产生真实产物（调研报告 / 原型 / 文案）。当前 `task_runtime` 仅 `out_count`，**无产物列**。

| 子选项 | 内容 | 影响 |
|---|---|---|
| A1 | **不持久化产物**，仅回传前端（瞬态） | 最保守，符合「不新增表」 |
| A2 | 加列（ALTER TABLE） | 需 alembic 迁移，破坏「零漂移」，须 Joe 特批 |
| A3 | 存 `audit_log`（append-only，已允许） | 可追溯但非结构化 |

**产品建议**：③ 选 `A`；产物落库默认 `A1`（先不持久化），待后续独立立项再定。

**签字位**：选项 `A / B / C` ______；产物落库 `A1 / A2 / A3` ______；Joe ______ 日期 ______

---

### ④ 副作用边界（**核心新冲突：P5 external 真实发布**）

档位 B 例外 #2（`signoff-d4-dynamic-deliberation-adr.md` §7.1）明确「禁止 publish / notify」，`guard.py:199-203` 硬拒绝 `PUBLISH` / `NOTIFY` scope，B10 未接线。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | **P5 真实执行只到「产出待发布文案 draft」**（sandbox / 本地），**真实发布由人工在 Gate 2 approve 后手动完成**（系统不代发） | 不突破 publish/notify 禁令，最符合档位 B；FR-13 天然满足（external 任务 gateDone=false 时系统不标记完成、不调发布） |
| B | 允许 P5 真实发布（接线 `PUBLISH` scope） | **突破档位 B 例外 #2**，须另开副作用边界重评 + 独立评审 + 升档讨论 |
| C | P5 完全保持模拟（同 D4 议事外其它 stage），仅 P1–P4 接真实 | 「派发」为真但「执行」对 external 仍为模拟 |

**产品建议：A**（最稳，且 FR-13 零摩擦）。若 Joe 想要真发布请选 B，但须明确知悉这是对档位 B 的突破，触发 §2 / §7 的重新评估。

**签字位**：选项 `A / B / C` ______；若选 B，是否同意另开副作用边界重评 `是 / 否` ______；Joe ______ 日期 ______

---

### ⑤ 鉴权 / 部署前置（真实执行比议事更危险）

沿用 B10 + D4 鉴权 ①–③（已签字闭环，`signoff-d4-dynamic-deliberation-adr.md` §7.3）。真实执行**实际对外做事**（调研出域、沙箱构建、可能发布），风险高于只读议事：

- D4 ADR §8 #⑤ 的**独立评审仍「未闭环」**——对本能力而言，议事可容忍、执行不可，**实施前必须先完成独立评审**。
- B13 / F09 解冻、非可信网络部署放行仍按顺序（本机 / 可信网络之外不得部署）。

| 选项 | 内容 |
|---|---|
| A | 先完成独立评审 + ④–⑤ 拍板再实施 |
| B | 接受限制，但与独立评审并行实施 |

**产品建议：A**（顺序更安全，避免把未评审的真实执行变成既成事实）。

**签字位**：选项 `A / B` ______；Joe ______ 日期 ______

---

## 4. 签字后的实施路径（**不在本稿执行**）

1. Joe 在 §6 逐项签字 → 本 ADR 生效；按选定档位方案回写 `A-PLAN.md` 文末登记，不改三份基线正文。
2. 后端：扩 `contracts.py` 的 `SideEffect` + `agent_run.py:13` 的 `Scope`（新增 `execution`）；`guard.check()` 内新增 pre-Gate-2 合法替代分支（同 `guard.py:142-160` 议事分支）；新增 `agent/runtime/execution.py` 业务层，逐任务 `RunSpec(agent_name=...)` → `runner.run()` → `LLMService.invoke(LIVE)`，回写 `task_runtime`；复用已有表，**不新增表**。
3. 前端：`services/repository.js` 加 `requestExecution(id, payload)`；`Stage04*.vue`（执行视图）消费真实进度；失败 / 离线回落 `EXEC_STEPS`。
4. 测试：mock invoker 的行为测试（不发真实外部调用）、端点契约测试、`fixtures.spec.js` 37 条与 V8 保持全绿、`alembic check` 零漂移。
5. **独立评审**：按 `A-PLAN.md:591-594` 由未参与本会话的独立人出具报告，不由本会话自评——**本能力实施的前置强制项**。

---

## 5. 本稿不做的事

- 不写任何实现代码、不新增端点、不 import `agent_factory.py`、不改动 `EXEC_STEPS` 逐字原文。
- 不改写 `prd.md` / `design.md` / `arch.md` 正文，不删除 fixtures / seed 固定数据，不破坏 V8 门禁。
- 不自行突破档位 B 例外 #2（不接线 `PUBLISH` / `NOTIFY`）、不新增表 / 列、不持久化真实产物（默认 A1）。
- 不自行豁免 FR-13 / PR-13、不自行升档、不出独立评审报告。

---

## 6. 签字区（汇总）· 2026-11-15 已逐项签字生效

| # | 决策 | Joe 结论 | 签署 | 日期 |
|---|---|---|---|---|
| ① | 档位重评（§2）+ 授权模型（跨 Gate 2） | ✅ 档位 **B 扩展**（保持档 2，不升档）；① **A**（新增 `execution` scope，为 P1–P4 开 pre-Gate-2 合法替代分支；P5 真实发布沿用 Gate 2 `approval_ref` 绑定）；scope 命名 `execution` 同意 | Joe | 2026-11-15 |
| ② | 任务→智能体映射 + 执行方式 + 回写语义 | ✅ **A**（只复用 `prompts/*.txt` 文本 + `LLMService.invoke(LIVE)`，不 import `agent_factory.py`）；回写语义采用建议值 **「真实结果回写 `task_runtime.status/progress`」**（用户勾选主选项 A，子项未单列，默认采用建议值） | Joe | 2026-11-15 |
| ③ | 事实基线 / V8 处置 + 产物落库 | ✅ **A**（EXEC_STEPS 降级为离线基线 / 预期模板，8 步断言保留为回落）；产物落库 **A1**（不持久化，仅回传前端，不新增表 / 列） | Joe | 2026-11-15 |
| ④ | 副作用边界（P5 external 真实发布） | ✅ **A**（P5 真实执行只到「产出待发布文案 draft」，真实发布由人工在 Gate 2 approve 后手动完成；不突破 publish/notify 禁令，FR-13 零摩擦） | Joe | 2026-11-15 |
| ⑤ | 鉴权 / 独立评审前置 | ✅ **A**（接受 B10 + D4 鉴权 ①–③ 已闭环的限制）；**独立评审要求经 Joe 2026-11-15 豁免，改 Joe 自审（pass），⑤ A 前置据此满足（非独立评审闭环，风险自担）** | Joe | 2026-11-15 |

> **Joe 签字原文（2026-11-15）**：「1)A 2)A 3)A1 4)A 5)A」。
>
> **签字含义（签字当时）**：本表 = D4「执行半边」重评通过、允许进入 PLAN，不等于独立评审通过、不等于三份基线已修订、不等于非可信网络部署放行、不等于实施已授权。⑤ A 前置明确「先独立评审再实施」，故实施按 §4 推进前须先取得独立评审报告。

---

## 7. 档位 B 例外清单修订草案（依 ④ 选择而定）

### 7.1 若 ④ = A（推荐，不突破 publish/notify）

在 `signoff-d4-dynamic-deliberation-adr.md` §7.1 基础上追加：

1. 允许 `sandbox` 级真实构建（P3 / P4），属非对外副作用，不视为「出域副作用」；仍禁止 `external` 级真实发布。
2. 新增 `execution` scope 的 pre-Gate-2 授权分支，复用议事票据模式（一次性 / TTL / 议题绑定 / append-only 审计），不新增表。
3. 真实产物默认不持久化（§3 ③ A1），不新增列、不破坏 `alembic check` 零漂移。
4. 其余 §7.1 #1–#5 不变（本机 / 可信网络、只读 `tools=[]` 对 deliberation、密钥不落库、审计只 INSERT、不引入多租户等）。

### 7.2 若 ④ = B（突破 publish/notify，须另开重评）

- 原 §7.1 例外 #2「禁止 publish/notify」失效，须重开「副作用边界 ADR」评估真实发布的可撤销性 / 审计 / 回滚，并触发 §2 档位重评（很可能升档）。本稿不在此时展开。

---

---

## 8. 签字落地登记 · 2026-11-15

- §6 五项已逐项签字生效（Joe 原文「1)A 2)A 3)A1 4)A 5)A」），本 ADR 进入生效态，D4「执行半边」重评通过、允许进入 PLAN。
- 档位 B 例外清单按 §7.1 修订（④ = A）：允许 `sandbox` 级真实构建（P3 / P4）、新增 `execution` scope 的 pre-Gate-2 授权分支、真实产物默认不持久化（A1）；`publish` / `notify` 仍禁止接线。
- **实施前置（⑤ A）**：独立评审要求经 Joe 2026-11-15 **豁免**，改 Joe 自我复核（pass），⑤ A 前置据此解除（**非独立评审闭环，P0 治理意义未真正闭合，风险 Joe 自担**）；B13 / F09 解冻、非可信网络部署放行仍按顺序。
- 三份基线（`prd.md` / `design.md` / `arch.md`）、`fixtures.js`、`seed.py` 逐字原文零改动；V8 门禁、11 张表、`alembic check` 零漂移约束继续生效。
- **未做的事**：未写任何实现代码、未新增端点 / 表 / 列、未接线 PUBLISH / NOTIFY、未持久化真实产物、未替 Joe 发起任何 live 真实出域调用、未自行突破档位 B、未出独立评审报告。

> **起草说明（更新）**：本 ADR 已于 2026-11-15 经 Joe 逐项签字生效，进入 PLAN 阶段；实施须待独立评审前置通过（⑤ A），且在实施前不写任何代码、不替 Joe 发起 live 真实出域调用。
