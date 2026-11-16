# Mission Control Web · 需求规格（prd.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD 第 3.1 节三基线中的 `prd-A` 位置），字段结构按需求模板基线组织 |
| 条款标记 | `【基线】` = 与具体需求无关、可复用为组织级模板的字段/规则；`【实例】` = 仅属于本需求的内容 |
| 版本 / 状态 | v0.1 · 待 Joe 审核（人调优 / 审核 / 兜底节点未完成） |
| 需求来源 | `mission-control.html`（976 行单文件原型，2026-11-08 20:31） |
| 技术目标 | 参照 `uni-stockweb` 技术栈（Vite + Vue 3 + Pinia + Element Plus）重构为工程化 Web 应用 |
| 依据 | IMA《AI时代项目工程落地规范流程（SDD规范驱动 + 组织级AI Native）》第 3.1 / 4 / 7.2 / 8 节 |
| Who decides | Joe（目标、范围、三项待确认决策 D1–D3） |
| Who designs | UI Designer（design.md） |
| Who builds | 前端 Subagent（CODE 阶段，单任务上下文） |
| Who owns | Joe（结果负责） |

> 复用方式：剥离所有 `【实例】` 条款后，余下骨架可另存为公司级 `prd-v1.md` 模板母版；本文件保持为「Mission Control Web」这一具体需求的需求实例。

---

## 1. 需求定位

**一句话**：把单文件演示原型 `mission-control.html` 1:1 迁移为可维护的 Vite + Vue 3 + Pinia + Element Plus Web 应用，完整保留「提交议题 → 专家议事 → 编译计划 → 主 Agent 编排执行 → 结果交付」五阶段、三道人工闸门、以及「自动执行 / 分步确认」双运行模式。

**问题陈述**：原型把状态、渲染、数据、样式、事件全部塞在一个 976 行的 HTML 里（`renderAll()` 全量重绘、`data-act` 事件委托、字符串拼 HTML）。功能已经跑通 91 项运行时冒烟，但无法继续扩展：新增一个阶段要改 5 处、状态与视图耦合、无类型约束、无法分模块测试。本次只做**等价迁移 + 工程化分层**，不新增业务能力。

**成功判据**：

| 指标 | 目标值 | 测量方式 |
|---|---|---|
| 功能等价 | 原型 5 阶段 / 3 闸门 / 14 步自动链 / 全部交互动作逐项对齐 | 迁移对照表逐项打勾（design.md 第 9 节） |
| 自动链确定性 | `autoNextAction()` 在相同状态下 100% 产出相同动作序列 | 单元测试驱动纯函数，不依赖真实定时器 |
| 可测性 | 状态机与调度器可离线驱动，`setTimeout` 仅负责节奏 | Vitest 单测覆盖 14 步序列 |
| 可访问性 | 文字对比度 ≥ 4.5:1、键盘可达、焦点可见 | 自动化对比度计算 + 键盘走查 |
| 体积 | 首屏 JS gz < 250KB（不引入图表库） | `vite build` 产物统计 |

**非目标（Out of Scope，明确不做）**：

1. 不接真实多智能体后端 / LLM / 任务执行服务。v1 的「子 Agent」是前端状态机内的模拟执行器，数据来自本地 fixture。
2. 不产生任何真实外部副作用（发布、通知、写库、支付）。`external` 级别动作在 v1 一律只走授权弹层 + 模拟回写。
3. 不做用户体系、登录鉴权、权限后台、多租户。
4. 不做多议题列表、议题归档检索、历史回放服务。v1 只有单议题 + 「重放」。
5. 不做服务端持久化、协同编辑、WebSocket 实时推送。
6. 不改变原型的视觉风格与信息架构（不重设计、不加页面、不加动效）。
7. 不引入 ECharts / 3D / 粒子 / 音效 / 图表库；进度用 CSS 条。
8. 不做国际化，界面固定简体中文。

> 待确认决策 **D1**：v1 是否允许接一个只读的「议题模板」接口。默认按 Out of Scope 处理，Repository 预留 adapter。**D2**：是否做 `localStorage` 跨刷新持久化。默认不做（刷新回初始态，与原型一致）。**D3**：是否需要多议题归档页。默认不做。三项均需 Joe 签字后才进入 PLAN。

---

## 2. 事实基线（给事实，不给描述）

以下全部为原型中的**真实值**，迁移时逐字节保留，禁止用「一个典型议题」「若干任务」这类描述替代。

### 2.1 议题与约束（Stage 01 默认值）

| 字段 | 键 | 真实值 |
|---|---|---|
| 议题描述 | `topic` | `为「AI 选品助手」做上线前准备：完成竞品调研、合规核验、MVP 原型、埋点方案与落地页，产出可验收的交付物。` |
| 预算上限 | `budget` | `¥20,000` |
| 交付周期 | `deadline` | `14 天` |
| 禁止事项 | `forbid` | `不做爬虫比价` |
| 默认召集角色 | `roles` | `['pm','eng','review','legal']`（4 位） |
| 顶栏议题缩写 | — | topic 前 30 字 + `…` |
| 事件流起始时钟 | `clock` | `9*60+2` → `09:02`，每次 `pushLog` +1 分钟 |

### 2.2 枚举与注册表（真实 ID）

| 类别 | ID | 名称 | 附加事实 |
|---|---|---|---|
| 角色 | `pm` / `eng` / `review` / `legal` / `design` / `data` | 产品经理 / 工程师 / 评审员 / 法务 / 设计师 / 数据分析师 | 6 位，最少召集 2 位，最多 6 位 |
| 子 Agent | `research` / `eng` / `legal` / `content` / `data` | 研究 / 工程 / 合规 / 内容 / 数据子 Agent | 能力：检索·事实核验 / 代码·构建·测试 / 法规·资质·红线 / 文案·发布 / 埋点·指标 |
| 任务类型 | `research` / `compliance` / `build` / `content` / `analytics` | 调研检索 / 合规审查 / 工程构建 / 内容生产 / 数据埋点 | 类型 → 子 Agent 的能力注册表映射 |
| 权限级别 | `read` / `sandbox` / `external` | 只读 / 沙箱可写 / 外部副作用 | `external` 描述：`发布 / 通知 / 写库，须人工授权` |
| 任务状态 | `queued` / `assigned` / `running` / `review` / `blocked` / `done` / `escalated` | 待派发 / 已派发 / 执行中 / 待授权 / 阻塞 / 完成 / 转人工 | 7 种，`done` 与 `escalated` 均视为「已收敛」 |
| 立场 | `support` / `against` / `cond` / `close` | 支持 / 反对 / 条件 / 收敛 | 4 种 |
| 事件级别 | `info` / `ok` / `warn` / `gate` | 信息 / 成功 / 警告 / 闸门 | 4 种 |
| 五阶段 | `1..5` | 提交议题 / 专家议事 / 计划确认 / 编排执行 / 结果交付 | 副标题：定义目标与约束 / 多角色讨论收敛 / 结论编译为契约 / 主 Agent 派发追踪 / 汇总与验收 |
| 三道闸门 | Gate 1 / 2 / 3 | 计划确认 / 副作用审批 / 验收 | Gate 2 有 `gateManual` 授权策略开关 |

### 2.3 圆桌议事真实内容（Stage 02）

| 时间 | 角色 | 立场 | 发言原文 |
|---|---|---|---|
| 09:02 | 产品经理 | 支持 | 目标拆成五块并行推进：竞品、合规、原型、埋点、落地页。先定义每块的「完成」长什么样，再谈排期。 |
| 09:05 | 法务 | 条件 | 落地页发布属于外部副作用，必须在计划里单列权限级别，执行前由用户授权，不能由 Agent 自行触发。 |
| 09:09 | 工程师 | 反对 | 原型与埋点都依赖竞品结论，不能纯并行。计划里要显式声明依赖，否则主 Agent 派发顺序会错。 |
| 09:12 | 评审员 | 收敛 | 收敛：五条计划项，声明依赖与验收标准；发布动作设为人工审批；失败项按重试 / 改派 / 转人工三级处置。 |

- 共识原文：`以「智能需求解析与选品助手」为主架构，上线前并行完成竞品调研、合规红线、MVP 原型、埋点方案与落地页文案；带依赖的任务串行，外部发布动作须人工授权。`
- 共识元数据：`参与 4 位角色` / `共识度 86%` / `5 轮收敛`（显示值随 `S.roles.length` 变化的是参与人数，另两项固定）。

### 2.4 Plan List 契约种子（Stage 03，`PLAN_SEED`）

| ID | 标题 | type | deps | DoD（验收标准原文） | level | agent | parallel | fail |
|---|---|---|---|---|---|---|---|---|
| P1 | 竞品调研与能力对比矩阵 | `research` | `[]` | 覆盖 3 家同类产品，字段齐全并标注来源等级 | `read` | `research` | true | 重试 |
| P2 | 上线合规红线清单 | `compliance` | `[]` | 列出 6 项红线，逐项给出法规出处与缓解措施 | `read` | `legal` | true | 转人工 |
| P3 | MVP 原型构建与冒烟验证 | `build` | `['P1']` | 单文件可运行，主交互冒烟全部通过 | `sandbox` | `eng` | false | 重试 |
| P4 | 转化与留存埋点方案 | `analytics` | `['P1']` | 事件字典 + 成功指标定义一页纸 | `sandbox` | `data` | false | 重试 |
| P5 | 落地页文案与发布 | `content` | `['P3']` | 文案过审且发布链接可访问 | `external` | `content` | false | 转人工 |

### 2.5 执行脚本（Stage 04，`EXEC_STEPS`，共 8 步）

| STEP | 事件级别 | 任务状态回写（`id / status / progress`） | 日志原文 | 触发闸门 |
|---|---|---|---|---|
| 1 | info | P1 running 25、P2 running 22、P3/P4/P5 queued 0 | 主 Agent 已按能力注册表路由 5 项任务，3 项并行启动 | — |
| 2 | ok | P1 done 100 | 研究子 Agent 返回竞品对比矩阵（3 家 · 来源已分级） | — |
| 3 | warn | P3 blocked 18 | 工程子 Agent 报告：缺少商品库凭证，P3 阻塞 | — |
| 4 | info | P3 running 45、P4 running 30 | 主 Agent 按失败策略自动重试 P3；P1 依赖满足，P4 启动 | — |
| 5 | ok | P2 done 100、P3 done 100 | 合规子 Agent 输出红线清单 6 项；P3 冒烟通过 | — |
| 6 | gate | P5 review 80 | 内容子 Agent 请求执行「发布落地页」— 需人工授权 | **Gate 2** |
| 7 | ok | P4 done 100、P5 done 100 | P4 事件字典就绪；P5 发布完成 | — |
| 8 | info | 无 | 主 Agent 汇总执行结果，生成目标达成度对照 | — |

### 2.6 自动链事实

- `autoTotal() = 3 + EXEC_STEPS.length + 3 = 3 + 8 + 3 = 14` 步：召集/编译/确认（3） + 8 步推进 + 授权/交付/验收（3）。
- 分步确认模式：每个环节完成后人工点击下一步；自动执行模式：`autoTick()` 一步一动作，`autoDelay()` = 620ms，`prefers-reduced-motion` 下 120ms。
- 自动模式默认按预设策略放行 Gate 2；勾选「外部副作用仍需人工授权」后，自动链在 Gate 2 暂停，人工授权后自动续跑。
- 拒绝授权 → 终止自动链、P5 转 `escalated`、后续交还人工；切回分步模式 / 重放 / Escape 取消弹层 → `clearTimeout` 停机。
- 重放（`reset`）保留 `auto` 与 `gateManual` 两项用户选择，其余状态回到 Stage 01。

---

## 3. 用户与场景

| 角色 | 场景 | 期望 |
|---|---|---|
| 议题发起人（Joe） | 提交一个新目标与约束，观察多角色议事如何收敛成可执行计划 | 能看到每条计划项的类型、依赖、验收标准、权限级别，且能在派发前删改 |
| 审批人（同一人） | 执行到外部副作用动作时被拦下 | 弹层必须展示「任务 / 权限级别 / 影响范围 / 验收标准 / 依赖状态」，可授权可拒绝 |
| 验收人（同一人） | 执行完成后核对目标达成度 | 看到与原始共识的逐项对照、未完成项、产出物清单，验收后议题才关闭 |
| 演示者 | 给他人演示全链路 | 一键自动运行 01→05，且能随时暂停、切换模式、重放 |

---

## 4. 功能需求（FR）

`【基线】` 每条 FR 必须含：唯一 ID、优先级、Given/When/Then 验收、可机器提取的功能点、关联数据。禁止「界面友好」「响应迅速」这类不可验证表述。

### FR-01 议题提交与约束录入
- 优先级 P0｜`【实例】`
- **Given** 应用初始化完成；**When** 用户查看 Stage 01；**Then** 四个输入框分别显示 `topic`、`budget=¥20,000`、`deadline=14 天`、`forbid=不做爬虫比价`，且召集角色默认选中 `pm/eng/review/legal` 共 4 位。
- **Given** 用户修改任一字段；**When** 输入事件触发；**Then** `S` 中对应字段即时更新，顶栏议题缩写同步（前 30 字 + `…`），无需点击保存。
- **Given** 已选角色数 = 2；**When** 用户再取消 1 位；**Then** 操作被拒绝并提示「至少保留 2 位角色」，已选数仍为 2。
- **Given** 已选角色数 < 2；**When** 查看「召集专家议事」按钮；**Then** 按钮为 disabled。

### FR-02 五阶段轨道与回退
- 优先级 P0｜`【实例】`
- **Given** 处于 Stage 01；**When** 查看轨道；**Then** 5 个阶段按 `done / active / locked` 渲染，01 为 active，02–05 为 locked 且 disabled。
- **Given** 已解锁到 Stage 04；**When** 点击 Stage 02；**Then** 切回 Stage 02 视图，04 保持 `done`（依据 `maxStage` 而非当前 stage 判定），事件流不新增记录。
- **Given** 点击当前阶段；**When** `n === S.stage`；**Then** 无任何状态变化。

### FR-03 圆桌议事与共识展示
- 优先级 P0｜`【实例】`
- **Given** 召集成功；**When** 进入 Stage 02；**Then** 渲染 4 条真实发言（角色、立场徽章、时间、原文），并展示共识原文与「参与 4 位角色 / 共识度 86% / 5 轮收敛」。
- **Given** 召集了 6 位角色；**When** 进入 Stage 02；**Then** 「参与 6 位角色」，讨论正文仍是同一组 4 条（v1 不做动态生成，见 Out of Scope 1）。

### FR-04 Plan List 编译与编辑（Gate 1）
- 优先级 P0｜`【实例】`
- **Given** Stage 02；**When** 点击「编译为执行计划」；**Then** 解锁 Stage 03，渲染 5 条计划契约（P1–P5），每条含类型、权限级别、依赖/可并行、失败策略、DoD、建议派发子 Agent、改派/移除操作。
- **Given** Stage 03；**When** 取消勾选某条 P 项；**Then** 该条 `on=false`，统计行的「项任务 / 类任务类型 / 项带依赖 / 项需人工授权」四个数字同步重算。
- **Given** Stage 03；**When** 点击「改派」；**Then** `agent` 按 `AGENT_ORDER` 循环到下一个子 Agent，任务类型 `type` 不变，事件流记录改派理由。
- **Given** Stage 03；**When** 点击「增加计划项」；**Then** 新增 `P6`（`seq` 递增），默认 `type=research / deps=[] / level=read / agent=research / parallel=true / fail=重试 / on=true`，标题「新增任务项（待编辑）」、DoD「补充验收标准」。
- **Given** 保留任务数 = 0；**When** 查看「确认计划并派发给主 Agent」；**Then** 按钮 disabled。
- **Given** 保留任务数 ≥ 1；**When** 点击确认；**Then** 每个保留项初始化 `tasks[id] = {status:'queued', progress:0, note:'等待主 Agent 派发', out:0}`，`execStep=0`，解锁 Stage 04，日志写入「闸门 1 通过」+ 每项的路由理由。

### FR-05 主 Agent 编排与状态回写
- 优先级 P0｜`【实例】`
- **Given** Stage 04 且 `execStep = k`（0≤k<8）；**When** 点击「推进执行」；**Then** 按 `EXEC_STEPS[k]` 逐项回写状态/进度/备注，写一条对应级别的事件日志，`execStep++`，STEP 指示更新为 `min(execStep+1,8)/8`。
- **Given** 某任务状态为 `escalated`；**When** 后续 EXEC_STEP 试图更新它；**Then** 跳过该任务并写 warn 日志「已转人工接管，主 Agent 不再自动推进」。
- **Given** `execStep = 8` 且 `gateOpen=false`；**When** 查看「推进执行」；**Then** 按钮文案变为「执行已完成」且 disabled。
- **Given** 全部保留任务为 `done` 或 `escalated`；**When** 查看「进入结果交付」；**Then** 按钮可用，点击后解锁 Stage 05。
- 整体进度 `overallPct()` = 所有保留任务 `progress` 的算术平均后四舍五入；`doneCount()` 把 `escalated` 计入收敛。

### FR-06 Gate 2 副作用审批
- 优先级 P0｜`【实例】`｜合规红线
- **Given** 推进到 EXEC_STEP 6（P5 → `review 80`）；**When** 状态回写完成；**Then** 打开模态弹层，展示 5 行影响信息（任务 / 权限级别 / 影响范围=「对外发布页面，可被公开访问」 / 验收标准 / 依赖状态=`P3 原型 · done`），焦点进入弹层。
- **Given** 弹层打开；**When** 点击「授权执行」；**Then** 关闭弹层、`P5 → running 88`、备注「已授权，正在发布」、写 ok 日志、`gateDone=true`；若自动链处于暂停则自动续跑。
- **Given** 弹层打开；**When** 点击「拒绝并转人工」；**Then** `P5 → escalated 80`、备注「用户拒绝授权，已转人工」、写 warn 日志、自动运行终止并交还人工。
- **Given** 弹层打开；**When** 按 Escape；**Then** `P5 → blocked 80`、备注「审批被取消，任务挂起」、写 warn 日志、自动运行停止。
- **Given** 弹层打开；**When** `gateOpen=true`；**Then** 「推进执行」不可用（disabled 或文案「等待审批」）。

### FR-07 失败处置三级策略
- 优先级 P0｜`【实例】`
- **Given** 任务为 `blocked` 或 `escalated`；**When** 渲染任务卡；**Then** 出现「重试 / 改派子 Agent / 转人工」三个操作。
- **Given** 点击「重试」；**When** 执行；**Then** `status='running'`、`progress=max(当前,20)`、备注「按失败策略重试中」、写 info 日志。
- **Given** 点击「改派」；**Then** `agent` 循环到下一子 Agent，`status='running'`，备注「已改派给 X」，日志记录原任务类型与新执行方。
- **Given** 点击「转人工」；**Then** `status='escalated'`、`out=0`、备注「已转人工，记为未完成项」，该项计入交付页「未完成项」。

### FR-08 结果交付与验收（Gate 3）
- 优先级 P0｜`【实例】`
- **Given** 进入 Stage 05；**When** 渲染；**Then** 目标达成度 = `round(done 数 / 保留任务数 × 100)`，展示与原始共识的对照（原始共识 / 约束边界 / 执行路径 / 未完成项）、产出物清单（每项按 `done` 与否显示 ✓ 或 !）。
- **Given** 存在未完成项；**When** 查看对照表；**Then** 出现「未完成项」行，列出 `P{id} {title}`。
- **Given** 未验收；**When** 点击「验收并关闭议题」；**Then** `verified=true`、写「闸门 3 通过」日志、显示「已验收 · 本议题已关闭，执行结果已同步给用户」、顶栏状态变为「已验收 · 已关闭」。
- **Given** Stage 05；**When** 点击「退回执行补救」；**Then** 回到 Stage 04，状态保持不重置。

### FR-09 右栏执行舰队与事件流
- 优先级 P1｜`【实例】`
- **Given** 任意阶段；**When** 渲染右栏；**Then** 主 Agent 卡显示状态（`待接收计划 / 等待审批 / 汇总完成 / 编排执行中`）与管理的任务数；5 个子 Agent 卡显示能力、任务数、当前任务、平均进度、产出物数；在线数 = 有 `running / review / blocked` 任务的 Agent 数。
- **Given** 有事件；**When** 渲染事件流；**Then** 按时间倒序展示 `tm + tx`，按 `info/ok/warn/gate` 着色；空态文案「暂无事件。提交议题后，主 Agent 的派发与回写会逐条记录在这里。」
- **Given** 任一动作触发；**When** 写入日志；**Then** 时钟从 09:02 起每条 +1 分钟，格式 `HH:MM`。

### FR-10 自动 / 分步双模式
- 优先级 P0｜`【实例】`
- **Given** `auto=false`；**When** 查看模式条；**Then** 标题「分步确认模式」、说明「每个环节完成后，由你手动点击「下一步」继续」、`role=switch` 的 `aria-checked=false`、勾选项隐藏、一键运行按钮 disabled、进度显示「手动逐环节触发」。
- **Given** 用户打开自动开关；**When** `toggle-auto`；**Then** `auto=true`、标题「自动执行模式」、显示「外部副作用仍需人工授权」勾选项、一键运行按钮可用、写模式切换日志、清除在途定时器并停机。
- **Given** `auto=true` 且已点击一键运行；**When** 自动链运行；**Then** 按 `autoNextAction()` 顺序执行 14 步，每步 `autoSteps++`，进度显示 `运行中 N / 14`；人工点击与自动引擎共用同一动作分发入口，日志与渲染完全一致。
- **Given** 自动运行中；**When** 点击「暂停自动运行」；**Then** 清除定时器、`autoRunning=false`，保留 `autoSteps`；再次点击从保留步数续跑。
- **Given** `gateManual=true` 且到达 Gate 2；**When** 自动链判定；**Then** `autoWaitGate()` 为真 → `holdAtGate()` 暂停、按钮显示「等待人工授权」；人工授权后 `resumeAuto()` 补记 1 步并续跑。
- **Given** `gateManual=false` 且到达 Gate 2；**When** 自动链放行；**Then** 先写日志「自动模式：闸门 2 按预设授权策略放行外部副作用动作」，再执行 `approve`。
- **Given** 自动运行结束且 `verified=true`；**When** 查看模式条；**Then** 显示「01–05 已全部完成，执行结果已同步给用户」与「已完成 14 / 14」。
- **Given** 自动运行中；**When** 切回分步 / 重放 / 拒绝授权；**Then** 立即 `clearTimeout`，不残留定时任务。

### FR-11 重放
- 优先级 P1｜`【实例】`
- **Given** 任意阶段；**When** 点击「重放」；**Then** 清除定时器、回到 Stage 01、`verified=false`、`maxStage=1`、`tasks={}`、`execStep=0`、`log` 仅剩 `09:02 议题已创建，等待召集专家`；`auto` 与 `gateManual` 保持用户上次选择。

### FR-12 键盘与焦点
- 优先级 P1｜`【基线】`
- **Given** 焦点在计划项勾选控件；**When** 按 Space 或 Enter；**Then** 切换该计划项 `on` 状态。
- **Given** 任意可交互元素；**When** 键盘 Tab 聚焦；**Then** 出现 2px `--accent-strong` 焦点环，`outline-offset: 2px`。
- **Given** Gate 2 弹层；**When** 打开；**Then** `aria-modal="true"`、`aria-labelledby` 指向标题，焦点移入弹层，Escape 可关闭。

---

## 5. 业务规则（BR）

| ID | 规则 | 标记 |
|---|---|---|
| BR-01 | 召集角色数 ∈ [2, 6]；低于 2 时禁止进入 Stage 02 | 【实例】 |
| BR-02 | 计划项 `on=false` 不参与派发、进度计算、达成度、舰队统计 | 【实例】 |
| BR-03 | `deps` 非空的任务不得先于其依赖完成前派发；v1 由 `EXEC_STEPS` 的固定顺序保证，引擎需校验顺序合法性 | 【实例】 |
| BR-04 | `level='external'` 的任务执行前必须经过 Gate 2 显式授权；`gateManual=false` 时自动放行须留审计日志 | 【实例】·合规红线 |
| BR-05 | `done` 与 `escalated` 均算「已收敛」，但只有 `done` 计入目标达成度分子 | 【实例】 |
| BR-06 | `escalated` 任务不再被 `EXEC_STEPS` 自动推进 | 【实例】 |
| BR-07 | 三道闸门顺序不可跳过：确认计划 → 副作用审批 → 验收 | 【实例】 |
| BR-08 | 事件流只追加、不删除、不编辑；时间由 `clock` 单调递增生成 | 【基线】 |
| BR-09 | 所有状态变更必须经由单一动作分发入口，人工与自动两条路径不得有状态分歧 | 【基线】·可测性红线 |
| BR-10 | 自动引擎是纯状态机，`setTimeout` 只负责节奏，不得承载业务判断 | 【基线】·可测性红线 |
| BR-11 | 议题验收（`verified=true`）之后，所有推进类动作一律不可用 | 【实例】 |
| BR-12 | 禁止事项 `forbid` 必须随共识进入计划契约，并在 Stage 05「约束边界」回显 | 【实例】·合规红线 |

---

## 6. 非功能需求（NFR）

| ID | 要求 | 验证方式 |
|---|---|---|
| NFR-01 | 文字对比度 ≥ 4.5:1（WCAG AA）；不得只靠颜色区分状态，须同时有文字/图标/徽章 | 对比度计算脚本 + 走查 |
| NFR-02 | 断点 1080 / 900 / 640 三档布局无溢出；≤900 右栏落到主列下方；≤640 顶栏议题隐藏、三栏变单列 | 视口走查 |
| NFR-03 | `prefers-reduced-motion: reduce` 时过渡与动画 ≤ 0.01ms，脉冲点停止 | 媒体查询检查 |
| NFR-04 | 关键交互（阶段轨道、开关、勾选、按钮、弹层）100% 键盘可达 | 键盘走查 |
| NFR-05 | 状态机纯函数单测覆盖率 100%（分支），14 步自动链可离线回归 | Vitest |
| NFR-06 | 零外链资源：字体、图标、样式全部本地，不加载 CDN | 构建产物扫描 |
| NFR-07 | `npm run build` 通过，产物可被静态服务器托管；不启动常驻进程做验证 | 构建命令 |
| NFR-08 | 首屏不引入图表库、不引入全量图标包 | 产物体积统计 |

---

## 7. 数据字典（实例层实体）

| 实体 | 字段 | 类型 | 说明 |
|---|---|---|---|
| `TopicState` | `topic, budget, deadline, forbid` | string | Stage 01 输入，实时双向绑定 |
| `RoleSelection` | `roles` | RoleId[] | 默认 4 位，范围 [2,6] |
| `PlanItem` | `id, title, type, deps[], dod, level, agent, parallel, fail, on` | — | 契约字段，见 2.4 |
| `TaskRuntime` | `status, progress, note, out` | — | `progress ∈ [0,100]` 整数 |
| `GateState` | `gateOpen, gateDone, gateManual, verified` | boolean | Gate 2/3 与授权策略 |
| `RunMode` | `auto, autoRunning, autoPausedByGate, autoSteps, execStep` | — | 自动引擎状态 |
| `LogEntry` | `tm, kind, tx` | — | 只追加，见 BR-08 |
| `NavState` | `stage, maxStage, clock, seq` | number | `stage ∈ [1,5]` |

---

## 8. 验收总表（GWT 汇总口径）

`【基线】` 每条 FR 的 GWT 即为 Definition of Done；PLAN 阶段从本表提取验收标准，不得改写为「基本可用」等模糊表述。

| 验收组 | 覆盖 FR | 通过条件 |
|---|---|---|
| A · 人工分步链路 | FR-01..05, 08, 09, 11 | 从 Stage 01 逐环节点击到验收关闭，事件流 09:02 起时间戳连续，达成度 100% |
| B · 自动链路 | FR-10 | `autoNextAction()` 产出 14 步序列，与原型一致；暂停/续跑/切模式/重放无残留定时器 |
| C · 闸门合规 | FR-04, 06, 08, BR-04, BR-07 | Gate 1 未确认不派发；Gate 2 未授权 P5 不推进；Gate 3 未验收议题不关闭 |
| D · 拒绝路径 | FR-06, 07, BR-05, BR-06 | 拒绝授权 → P5 escalated → 自动链终止 → 交付页列出「未完成项」→ 达成度 80% |
| E · 编辑与回退 | FR-02, 04, 08 | 取消勾选/改派/新增/移除后统计重算正确；阶段回退不丢 `maxStage`；退回执行不重置状态 |
| F · 可访问性 | FR-12, NFR-01..04 | 对比度、键盘、焦点环、reduced-motion 全通过 |

---

## 9. 人审点与权责（规范第 4 节 / 5.2 节）

| SDD 步骤 | 本需求对应产出 | 人审点（Joe） | 状态 |
|---|---|---|---|
| 步骤一 需求实例化 | 本文件 `prd.md` | 审核事实基线是否与原型一致、Out of Scope 是否过宽/过窄、D1–D3 决策 | ☐ 待审 |
| 步骤二 设计实例化 | `design.md`（+ 后续 `design-A.html`） | Token / 字阶 / 五态 / 红线清单 | ☐ 待审 |
| 步骤三 架构实例化 | `arch.md` | 技术栈锁定、档位、ADR、接口契约 | ☐ 待审 |
| 步骤四 PLAN | `A-PLAN.md` | 任务拆解、依赖、DoD、风险回退 | 未开始 |
| 步骤五 CODE | 源码 | 单任务上下文产出逐个验收 | 未开始 |

**四大权责**：Joe 定义目标与验收口径；UI Designer 输出设计约束；前端 Subagent 按单任务上下文交付代码；Joe 为最终结果与合规红线负责。AI 不自行放宽闸门、不自行新增业务能力、不自行修改 Out of Scope。

---

## 10. 机器可提取字段索引（供 PLAN 模式读取）

| PLAN 需要的内容 | 从本文件读取的章节 |
|---|---|
| 功能点清单 | 第 4 节 FR-01..FR-12（ID + 优先级 + 动作） |
| 验收标准 / DoD | 第 8 节验收总表 + 各 FR 的 GWT |
| 业务规则 | 第 5 节 BR-01..BR-12 |
| 真实数据示例 | 第 2 节全部（禁止改写） |
| 边界 / 不做的事 | 第 1 节 Out of Scope + D1–D3 |
| 实体与字段 | 第 7 节数据字典 |

---

## 11. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-08 | v0.1 | 首版；事实基线逐项从 `mission-control.html` 提取；状态待 Joe 审核 |
