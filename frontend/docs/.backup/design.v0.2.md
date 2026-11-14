# Mission Control Web · 设计约束与页面规格（design.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD `design-A` 位置），字段结构按设计约束基线组织 |
| 条款标记 | `【基线】` = 可复用为组织级设计宪法；`【实例】` = 本需求专属 |
| 版本 / 状态 | v0.2 · 待 Joe 审核（按 `review-v0.1.md` 推荐值收敛） |
| 视觉来源 | `mission-control.html` 的 `:root` 与 `:7-298`（CSS 内容 **290 行**）；暖色编辑风（纸底 + 墨色 + 朱橙点缀） |
| 上游输入 | `prd.md` v0.2 第 2 节事实基线 / 第 4 节 FR（含 FR-13）/ 第 6 节 NFR；`review-v0.1.md` |
| 目标组件库 | Element Plus 2.7（Vue 3） + 自有 token 覆盖层，不引入第二套 UI 库 |
| Who decides | Joe（视觉是否允许偏离原型、试点期豁免是否签字） |
| Who designs | UI Designer |
| Who builds | 前端 Subagent（CODE 阶段，单任务上下文；档 2 单 Agent） |
| Who owns | Joe |

> 复用方式：剥离 `【实例】` 条款后，第 2 / 3 / 7 / 8 节可升级为公司级 `design-v1.md` 基线。按规范第 3.1 节，迁移中若发现新的组件状态，须**反向写回本文第 3 节**，而不是散落在组件代码里。v0.2 已按此规则补入 `awaiting-reauth` 恢复态（3.3 节）。

---

## 1. 设计定位与四条硬原则

**定位**：这是一个「决策控制台」，不是营销页。信息密度优先，动效只用于表达状态变化，不用于制造注意力。视觉必须与原型 1:1 一致，本次只做技术迁移，不做视觉重设计。

`【基线】`

1. **Token 唯一来源**：任何颜色、字号、间距、圆角、阴影、动效时长只能取自第 2 节；组件内禁止出现字面色值（含 `rgba()`）、集合外字号或字重。
2. **五态必填**：每个可交互组件必须同时定义 default / hover / active / focus / disabled 五态；确无某态者须显式写 `N/A + 原因`，**留空即视为未交付**。
3. **红线优先**：第 8 节红线清单是禁止项，不因「更好看」而豁免。
4. **状态完整性（v0.2 新增）**：任何审批、取消、失败、阻塞状态都必须有**可见且键盘可达的下一步出口**。禁止出现「推进会绕过闸门、不推进就卡死」的无出口状态，也禁止把未授权的副作用渲染成完成态。

`【实例】` 迁移时若原型已有的某个细节与上述原则冲突（例如 26px 高的小按钮不满足 44px 触控建议），**以原型为准登记为「兼容例外」**，在第 9 节列出，禁止顺手改视觉。原则 4 是唯一例外：它修复的是状态机缺陷而非视觉，见 3.3 节。

---

## 2. Design Token（迁移时逐值复制）

### 2.1 颜色 `【基线】+【实例】`

| Token | 值 | 用途 | 对比度实测 |
|---|---|---|---|
| `--paper` | `#FAF8F5` | 页面底 | — |
| `--paper-2` | `#F3EFE9` | 次级底 / chip 底 / 进度槽 | — |
| `--surface` | `#FFFFFF` | 卡片 / 顶栏 / 输入 | — |
| `--ink` | `#1C1A17` | 主文字、主按钮底、共识块底 | 17.36:1 on surface |
| `--ink-soft` | `#4A453E` | 正文次级 | 9.49:1 on surface |
| `--muted` | `#6B6359` | 说明文字、模式条进度 | 5.91:1 on surface；**5.57:1 on paper** |
| `--faint` | `#7C746A` | 弱化文字、时间戳 | 4.60:1 on surface；**4.34:1 on paper（禁用）** |
| `--line` | `#E9E4DC` | 常规描边 | 非文字 |
| `--line-strong` | `#DAD3C8` | 强描边、输入框 | 非文字 |
| `--accent` | `#E4572E` | **仅装饰**：圆点、进度条、激活下划线、脉冲 | 3.68:1 on surface → 禁止用作文字 |
| `--accent-strong` | `#C2410C` | 强调按钮底、激活文字、焦点环 | **5.18:1 白字**，达 AA |
| `--accent-wash` | `#FBEDE7` | 强调浅底 | — |
| `--focus-ring-wash` | `rgba(228,87,46,.11)` | **输入聚焦光环**（v0.2 收编，禁止组件内再写字面 rgba） | 非文字 |
| `--accent-strong-hover` | `#9A3412` | C01 accent 按钮 hover 底（原型兼容色，v0.2 收编） | **7.31:1 白字**，达 AA |
| `--scrim` | `rgba(28,26,23,.36)` | C13 弹层遮罩（原型兼容色，v0.2 收编） | 非文字 |
| `--ok` | `#0F6B5C` | 完成、闸门通过（字色） | 5.50:1 on `--ok-bg` |
| `--ok-bg` | `#E6F0EC` | 完成、闸门通过（底） | — |
| `--ok-line` | `#BFD9CF` | 完成、闸门通过（描边） | 非文字 |
| `--warn` | `#8A5A08` | 待授权、警告（字色） | 5.14:1 on `--warn-bg` |
| `--warn-bg` | `#F7EEDC` | 待授权、警告（底） | — |
| `--warn-line` | `#E6D2A8` | 待授权、警告（描边） | 非文字 |
| `--bad` | `#A6370A` | 阻塞、拒绝、external（字色） | 5.63:1 on `--bad-bg` |
| `--bad-bg` | `#FBE9E3` | 阻塞、拒绝、external（底） | — |
| `--bad-line` | `#F0CDBE` | 阻塞、拒绝、external（描边） | 非文字 |
| `--paper` on `--ink` | — | 深色块上的字 | 16.38:1 |
| 共识块标签 / 元数据 | `#E9A88E` / `#C9C1B7` on `--ink` | 仅深色块内 | 8.65:1 / 9.75:1 |

**强制规则 `【基线】`**：

- `--faint` 在 `--paper` 底上仅 4.34:1，**禁止用于纸底承载的文字**。模式条进度 `.mb-prog` 已改用 `--muted`（5.57:1），迁移时不得回退。
- `--accent` 亮橙**禁止承载任何文字**（3.68:1），仅用于非文字装饰；文字一律 `--accent-strong`。
- 上表两条未达标组合是**显式禁用反例**，用于第 9 节 V5 的判据；V5 只检查「实际使用的组合」，不把反例计入。
- 涨跌/状态语义色不得只靠颜色表达，必须同时有文字标签或图标（见第 6 节）。
- 角色头像 6 色与子 Agent 5 色为**身份标识色**，来自原型常量，允许作为装饰块底色；其上文字固定 `#FFFFFF`，仅限 1 个汉字的高对比标识，不承担正文。
- 可机检的 22 条**核心**颜色 token 期望值见**附录 A**；`--accent-strong-hover` / `--scrim` 两条原型兼容色同样纳入 `tokens.scss`、组件内只用 `var(...)`，单独比对但不计入 22 条。`src/styles/tokens.scss` 是唯一实现来源。

| 类别 `【实例】` | 身份 ID → 颜色 |
|---|---|
| 角色色（6 位） | `pm #C2410C` · `eng #0F766E` · `review #B45309` · `legal #9D174D` · `design #5B4B8A` · `data #1E6091` |
| 子 Agent 色（5 类） | `research #1E6091` · `eng #0F766E` · `legal #9D174D` · `content #B45309` · `data #5B4B8A` |

### 2.2 字阶（冻结集合）`【基线】`

字族：`--sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif`；`--serif: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif`（仅标题、数字、logo）；`--mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`（时间戳、ID、编号、进度）。

允许字号集合（px）：`10 / 10.5 / 11 / 11.5 / 12 / 12.5 / 13 / 13.5 / 14 / 14.5 / 19 / 21 / 22 / 25 / 44`。基础正文 14px / 行高 1.6；标题 25px（≤640 时 21px）；达成度数字 44px。

字重集合：`400 / 600 / 650 / 700 / 800 / 900`（原型实际值，迁移冻结）。`【基线】` 新增字号或字重必须先升级本字阶，不得在组件里写字面值。

### 2.3 间距 / 圆角 / 阴影 / 动效

| 类别 | Token | 值 |
|---|---|---|
| 间距主阶 `【基线】` | `--s1..--s8` | 4 / 8 / 12 / 16 / 20 / 24 / 32 / 48 px（4px 基准） |
| 间距兼容别名 `【实例】` | 原型实际值 | 5 / 6 / 7 / 9 / 10 / 11 / 13 / 14 / 18 / 22 / 26 / 64 px，仅用于 1:1 还原，禁止新增 |
| 圆角 | `--r-sm / --r-md / --r-lg / --r-full` | 7 / 10 / 14 / 9999 px |
| 圆角兼容别名 `【实例】` | 局部 | 3 / 4 / 5 / 6 / 8 / 16 / 20 px、50%（头像/圆点） |
| 阴影 | `--sh-sm / --sh-md / --sh-lg` | `0 1px 2px rgba(28,26,23,.05)` / `0 8px 22px -14px rgba(28,26,23,.22)` / `0 24px 56px -26px rgba(28,26,23,.28)` |
| 缓动 | `--ease` | `cubic-bezier(.22,1,.36,1)` |
| 过渡 `【实例】` | 冻结 | 交互 0.18–0.22s；进度条 0.45s；toast 0.22s；脉冲 1.2s 无限 |
| 固定尺寸 | `--top-h` | 56px；轨道区约 62px；右栏 sticky `top: calc(56px + 62px)` |

阴影三条虽含 `rgba()` 字面值，但**只存在于 `tokens.scss` 的 token 定义处**，组件内一律 `var(--sh-*)`，不违反原则 1。

### 2.4 Element Plus 变量映射 `【基线】`

覆盖层写入 `src/styles/element-overrides.scss`，把 `--el-*` 指到自有 token，**禁止直接改 Element Plus 源码或写 `!important` 覆盖组件内部类**：

| Element 变量 | 映射到 | 理由 |
|---|---|---|
| `--el-color-primary` | `--ink` | 原型主按钮是墨底，不是亮橙；亮橙文字不达 AA |
| `--el-color-primary-light-{3,5,7,8,9}` | `--ink-soft` / `--muted` / `--line-strong` / `--line` / `--paper-2` | 保持灰阶，不引入新色 |
| `--el-color-danger` | `--bad` | 与阻塞/拒绝语义一致 |
| `--el-color-warning` | `--warn` | 与待授权一致 |
| `--el-color-success` | `--ok` | 与完成一致 |
| `--el-bg-color` / `--el-fill-color-blank` | `--surface` | 卡片底 |
| `--el-bg-color-page` | `--paper` | 页面底 |
| `--el-text-color-primary / regular / secondary / placeholder` | `--ink` / `--ink-soft` / `--muted` / `--faint` | 文字层级 |
| `--el-border-color{,-light,-lighter}` | `--line-strong` / `--line` / `--line` | 描边 |
| `--el-border-radius-base / small / round` | `--r-sm` / 4px / `--r-full` | 圆角 |
| `--el-font-size-base` | 14px | 与基础正文一致 |
| `--el-font-family` | `--sans` | 字族一致 |
| `--el-box-shadow` / `--el-box-shadow-light` | `--sh-sm` / `--sh-md` | 与自有阴影一致（v0.2 补） |

---

## 3. 组件清单与五态 `【基线】`

五态定义：`default` 静止｜`hover` 指针悬停｜`active`/`selected` 激活或按下｜`focus` 键盘聚焦｜`disabled` 不可用。扩展态（`loading` / `empty` / `error` / `verified` / `awaiting-reauth`）在第 3.2 / 3.3 节统一规定。**确无某态者须显式写 `N/A + 原因`，留空视为未交付**；非交互组件须写明「不进 tab 序列」。所有交互元素必须 `aria-*` 与 `data-act` 对齐，焦点环统一 `outline: 2px solid var(--accent-strong); outline-offset: 2px`。

### 3.0 组件注册表（冻结，v0.2）`【实例】`

| ID | 组件 | ID | 组件 | ID | 组件 |
|---|---|---|---|---|---|
| C01 | `AppButton` | C06 | `Textarea` | C11 | `StatusBadge` |
| C02 | `ModeSwitch` | C07 | `StageTab` | C12 | `ProgressBar` |
| C03 | `RoleChip` | C08 | `PlanRow` | C13 | `GateModal` |
| C04 | `PlanCheck` | C09 | `TaskRow` | C14 | `Toast` |
| C05 | `TextInput` | C10 | `Tag` | C15 | `EventItem` |

共 **15 个组件实体**；第 3.1 节五态表按界面同类合并为 **12 行**（C05/C06、C08/C09、C10/C11 各合并一行）。**验收 V3 按 C01–C15 逐项判定，不按表格行数**。新增组件必须先在本表注册编号，禁止直接落地到代码。

### 3.1 组件五态表（12 行 / 覆盖 C01–C15）

| 组件（ID） | default | hover | active / selected | focus | disabled |
|---|---|---|---|---|---|
| `AppButton`（C01） | 高 32px（sm 26px），圆角 `--r-sm`，主按钮 `--ink` 底 `--paper` 字；accent `--accent-strong` 底白字；ghost `--surface` 底 + `--line-strong` 边 | `translateY(-1px)`；primary 底变 `--accent-strong`；accent 底变 `--accent-strong-hover`；ghost 底变 `--paper-2` | 按下态保持 hover 底色、取消位移 | 2px 焦点环 | `opacity:.45`、`cursor:not-allowed`、无位移、不响应点击 |
| `ModeSwitch`（C02） | 42×24 圆角 13px，`--line-strong` 底，knob 18px 在左 | 无位移动效（开关靠状态而非 hover） | `aria-checked=true`：`--accent-strong` 底 + knob `translateX(18px)` | 2px 焦点环 | **N/A** — 开关本身无禁用态；验收完成后仅「一键运行」按钮（C01）进入 disabled，开关仍可切换模式 |
| `RoleChip`（C03） | 高 30px，`--surface` 底、`--line-strong` 边、`--muted` 字 | 边框变 `--ink`、字变 `--ink` | 选中：`--ink` 底 `--paper` 字，边同底 | 2px 焦点环 | **N/A** — 已选数 = 2 时取消操作由 BR-01 拒绝并通过 Toast（C14，`aria-live`）提示；控件保持选中，不做视觉禁用，避免误导为控件故障 |
| `PlanCheck`（C04） | 17×17，`--surface` 底、`--line-strong` 边，勾隐藏 | 边框变 `--accent`（仅描边，非文字） | `aria-checked=true`：`--ink` 底、勾可见 | 2px 焦点环；Space/Enter 触发 | **N/A** — 计划项勾选无禁用场景 |
| `TextInput` / `Textarea`（C05/C06） | `--surface` 底、`--line-strong` 边、13px 字，textarea min-height 76px | 边框不变 | 输入中保持 | 边框 `--accent` + `0 0 0 3px var(--focus-ring-wash)`；**无 outline**（原生 outline 由焦点环规则接管） | 只读态：`--paper` 底、`--muted` 字、`--line` 边、`cursor:default` |
| `StageTab`（C07） | `locked`：opacity .62、cursor not-allowed；`done`：`--ink` 圆底编号 + `--ink` 标题；`active`：`--accent-strong` 圆底编号 + `--accent` 下边框 | done/active 标题加下划线 | `aria-selected=true` 对应 active | 2px 焦点环 | `locked`：opacity .62 + 原生 `disabled` + `cursor:not-allowed` |
| `PlanRow` / `TaskRow`（C08/C09） | `--surface` 底、`--line` 边、圆角 `--r-md` | 边框 `--accent`（mini 按钮） | `on=false` 的 PlanRow：opacity .48 + `--paper` 底；`awaiting-reauth` 见 3.3 | 内部控件各自焦点环；行容器不进 tab 序列 | **N/A** — 行容器不可禁用；内部按钮按 C01 规则 |
| `Tag` / `StatusBadge`（C10/C11） | 高 20px、圆角 4px，语义色底 + 语义色字（见第 6 节） | 无 | 无 | **N/A** — 非交互，不进 tab 序列 | **N/A** — 非交互 |
| `ProgressBar`（C12） | 5px 高、`--paper-2` 槽、填充 `--accent` | 无 | `done` 填充 `--ok`；`blocked` 填充 `--bad` | **N/A** — 非交互，用 `role=progressbar` + `aria-valuenow` 供读屏 | **N/A** — 非交互 |
| `GateModal`（C13） | 遮罩 `--scrim`；弹层 `min(460px,100%)`、`--r-lg`、`--sh-lg` | 按钮按 C01 规则 | 打开时焦点移入、背景不可交互 | 焦点困在弹层内；Escape 关闭（触发 3.3 恢复态） | **N/A** — 弹层无禁用态，关闭即不渲染 |
| `Toast`（C14） | 底部居中、`--ink` 底 `--paper` 字、opacity 0、pointer-events none | 无 | `.on`：opacity 1、`translate(-50%,0)` | **N/A** — `role=status` + `aria-live=polite`，不抢焦点 | **N/A** — 非交互 |
| `EventItem`（C15） | 11px 行、时间等宽字体 | 无 | `ok/warn/gate` 文字按语义色着色 | **N/A** — 非交互，不进 tab 序列 | **N/A** — 空态文案见 3.2 |

### 3.2 扩展态 `【基线】`

| 态 | 统一表现 |
|---|---|
| `loading` | 仅 C01 支持：保留宽度、文案换为「处理中…」、加 Element Plus `loading` 图标；**禁止整页骨架屏**（本应用状态是即时本地变更） |
| `empty` | 事件流空态、舰队无任务态、Plan List 空态各用一句明确文案，不做插画、不做动画 |
| `error` | 仅 toast + 事件流 `warn` 条目，不做整页错误页、不做红色大块 |
| `verified` | 顶栏 state-chip 切 `--ok` 系；Stage 05 显示「已验收」条；所有推进按钮不可用 |
| `awaiting-reauth` | **v0.2 新增**：审批被取消后的恢复态，规格见 3.3；不新增 store 字段，由 `status==='review' && !gateOpen && !gateDone` 推导 |

### 3.3 阻断与恢复态：审批已取消 · 待重新授权 `【实例】`（v0.2）

原型在 Escape 取消审批后把 P5 置为 `blocked`，但后续 `EXEC_STEPS[7]` 会把未授权的 `external` 任务写成 `done 100`；若不推进则 `allSettled()` 永远为 false。这是**既绕过闸门又无出口**的状态，按原则 4 必须修复。

| 项 | 规格 |
|---|---|
| 判定条件 | 任务 `level==='external'` 且 `status==='review'`、`gateOpen=false`、`gateDone=false` |
| 状态徽章 | 复用 `review` 的 `--warn-bg` / `--warn`（5.14:1） + 盾牌图标 + 文字「**审批已取消 · 待重新授权**」；不得出现 ✓、「完成」徽章或 100% 进度 |
| 备注行 | 「审批被取消，等待重新授权」（`--muted` on `--surface` 5.91:1） |
| 恢复控件 | C01 `AppButton` ghost/sm「重新提请授权」（`data-act="reopen-gate"`），文字不可替代为图标，键盘可达、焦点环 2px |
| 交互结果 | 打开 Gate 2 弹层（C13），焦点移入、`aria-modal=true`，P5 进度与备注保持不重置；可再次授权或拒绝 |
| 引擎约束 | `gateDone=false` 时任何 EXEC_STEP 不得把该任务置为 `done`；「推进执行」对它无效并写 warn 日志（`prd.md` FR-13 / BR-13） |
| 出口完整性 | 两条出口都必须可达：① 重新授权 → 允许收敛；② 拒绝 → `escalated` → 计入未完成项。禁止第三条「静默完成」路径 |
| 移动端 | ≤640px 时该徽章与按钮整行显示，不折叠、不隐藏（红线 R10） |

---

## 4. 页面布局规格 `【实例】`

```
┌─ Topbar 56px ─────────────────────────────────────────────┐
│ 圆 · 执行中枢 / MISSION CONTROL │ 议题 pill │ 状态 chip · 重放 │
├─ StageRail sticky top:56px · 5 等分 · max-width 1240 ─────┤
├─ ModeBar · 开关 / 说明 / 授权选项 / 进度 / 一键运行 ───────┤
├─ Main max-width 1240 · grid 1.62fr / 1fr · gap 22 ───────┤
│ 左：Stage head → 单张 Panel（按 stage 切换） │ 右：舰队 + 事件流 │
└───────────────────────────────────────────────────────────┘
```

| 断点 | 行为 |
|---|---|
| ≥1081px | 双栏 `minmax(0,1.62fr) / minmax(300px,1fr)`，右栏 sticky |
| 901–1080px | 双栏收窄为 `1.45fr / minmax(270px,1fr)`，gap 16 |
| 641–900px | 单栏，右栏 `position:static` 落到主列下方，顶栏副标题隐藏，议题 pill ≤240px |
| ≤640px | 顶栏议题区隐藏；轨道隐藏副标题与连接线、编号 21px；`grid3` 三栏变单列；阶段标题 25→21px；右栏按钮组占满一行；模式条授权选项排第 3 位 |

`【基线】` 移动端不得隐藏关键信息：议题文本虽在顶栏隐藏，但 Stage 01/05 仍可完整看到；Gate 2 弹层的 5 行影响信息与 3.3 的恢复控件在小屏不得折叠。

**触控目标（v0.2 措辞修正）**：WCAG 2.2 **AA 2.5.8** 要求最小 24×24 CSS px，原型 26 / 30 / 32px 控件**已达标**；44×44 是 **AAA 2.5.5**，非 AA 强制项，故登记为「兼容例外」而非缺陷。本设计不擅自放大以免破坏信息密度；未来若面向触控优先的设备升级基线，须走反向升级流程。

---

## 5. 交互规格：动作映射 `【实例】`

原型 `data-act` → Vue 事件（迁移必须保持一一对应，动作名不变，便于回归）：

| 动作 | 触发源 | 目标 |
|---|---|---|
| `goto` / `start` / `compile` / `confirm` / `advance` | Stage 按钮 | 状态机 action |
| `toggle-role` / `toggle-plan` / `cycle-agent` / `remove-plan` / `add-plan` | Stage 01 / 03 控件 | 状态机 action |
| `approve` / `reject` / `reopen-gate` | Gate 2 弹层 / 审批取消后的任务卡 | 状态机 action（`reopen-gate` 为 v0.2 新增，见 3.3） |
| `retry` / `reassign` / `escalate` | 任务卡失败处置 | 状态机 action |
| `to-deliver` / `back-exec` / `verify` / `reset` | Stage 04/05 / 顶栏 | 状态机 action |
| `toggle-auto` / `toggle-gate-manual` / `auto-run` | 模式条 | 状态机 + 自动引擎 |
| `input[data-field]` | 四个输入框 | 即时写 store，不重绘整页 |

`【基线】` 人工点击与自动引擎必须调用同一 action 分发入口（`prd.md` BR-09）；任何组件不得直接修改 store 之外的状态副本。`reopen-gate` 与 `approve` 共用同一弹层组件（C13），仅入口不同，避免第二套审批 UI。

---

## 6. 状态视觉映射 `【实例】`

| 状态 | 底色 / 字色 | 文字标签（非颜色信号） |
|---|---|---|
| `queued` 待派发 | `--paper-2` / `--muted` | 「待派发」 |
| `assigned` 已派发 | `--paper-2` / `--ink-soft` | 「已派发」 |
| `running` 执行中 | `--accent-wash` / `--accent-strong` | 「执行中」 |
| `review` 待授权 | `--warn-bg` / `--warn` | 「待授权」+ 盾牌图标 |
| `awaiting-reauth` 审批已取消 | `--warn-bg` / `--warn` | 「审批已取消 · 待重新授权」+ 盾牌 + 恢复按钮（3.3） |
| `blocked` 阻塞 | `--bad-bg` / `--bad` | 「阻塞」+ 三处置按钮 |
| `done` 完成 | `--ok-bg` / `--ok` | 「完成」+ ✓ 图标 |
| `escalated` 转人工 | `--paper-2` / `--muted` | 「转人工」+ 未完成项列表 |

| 权限级别 | 徽章 | 补充信号 |
|---|---|---|
| `read` 只读 | `--ok` 系 | 文案「无外部副作用」 |
| `sandbox` 沙箱可写 | `--warn` 系 | 文案「仅生成本地产物」 |
| `external` 外部副作用 | `--bad` 系 | 文案「发布 / 通知 / 写库，须人工授权」+ 盾牌，且**必须**在 Gate 2 拦截；`gateDone=false` 时禁止渲染完成态 |

阶段轨道：`done`（✓ + 墨底编号）/ `active`（橙下划线 + 强调色编号）/ `locked`（62% 透明 + disabled）。事件流 `info`（`--ink-soft`）/ `ok`（`--ok`）/ `warn`（`--bad`）/ `gate`（`--warn` 加粗）。

---

## 7. 可访问性规格 `【基线】`

1. 所有文字组合按第 2.1 节实测值使用；`--faint` 不用于纸底文字，`--accent` 不用于文字；两条未达标组合为禁用反例。
2. 焦点环：`:focus-visible { outline: 2px solid var(--accent-strong); outline-offset: 2px; border-radius: 3px }`，全站统一，禁止组件单独覆盖。输入框聚焦改用 `0 0 0 3px var(--focus-ring-wash)` 表达，不写字面 rgba。
3. 语义：阶段轨道 `role=tablist/tab` + `aria-selected`；开关 `role=switch` + `aria-checked`；勾选 `role=checkbox` + `aria-checked` + `tabindex=0`；弹层 `role=dialog` + `aria-modal` + `aria-labelledby`；toast `role=status` + `aria-live=polite`；进度条 `role=progressbar` + `aria-valuenow/min/max`；图标 `aria-hidden=true`。
4. 键盘：Space/Enter 切换计划勾选；Escape 关闭 Gate 2（触发 3.3 恢复态）；**Tab 必须能到达「重新提请授权」按钮**；Tab 顺序遵循 DOM 顺序；弹层打开时焦点移入并回退到触发元素（含由 `reopen-gate` 触发的情况）。
5. `prefers-reduced-motion: reduce`：所有 `transition-duration` / `animation-duration` 压到 `.01ms`，脉冲点 `animation:none`，滚动 `scroll-behavior:auto`；自动引擎的 `autoDelay()` 同时降到 120ms（功能不减，只是节奏）。
6. 高对比/缩放：布局在 200% 文本缩放下不截断关键文本（议题 pill 与任务标题用省略号 + 完整内容可在 Stage 01/05 查看）；3.3 的状态文案在 200% 下不得被徽章截断。
7. 状态不只靠颜色（第 6 节），Gate 2 的两颗按钮文案必须明确「拒绝并转人工」/「授权执行」，恢复按钮文案必须明确「重新提请授权」，不得用图标代替。
8. 触控：AA 2.5.8 最小 24×24，原型 26/30/32px 达标；AAA 44×44 列为兼容例外（第 4 节）。

---

## 8. 红线清单 `【基线】`（禁止事项）

| # | 禁止 | 原因 |
|---|---|---|
| R1 | 3D 效果、粒子、音效、视差、滚动触发动画、装饰性渐变背景 | 规范第 3.1 / 7.2 节「AI 过度设计」典型症状 |
| R2 | 引入集合外颜色 / 字号 / 字重 / 圆角；组件内硬编码 hex **或 `rgba()` 字面值** | Token 是唯一来源（v0.2 收紧） |
| R3 | 亮橙 `--accent` 承载文字；`--faint` 用在纸底文字 | 3.68:1 / 4.34:1 未达 AA |
| R4 | 新增动效 > 450ms、或同时运行 > 1 个无限循环动画 | 原型仅 `mbPulse` 一处 |
| R5 | 用颜色单独表达状态、用图标单独表达操作 | WCAG 1.4.1 |
| R6 | 把 Gate 2「授权执行」做成默认高亮诱导或自动聚焦 | 外部副作用必须显式、可拒绝 |
| R7 | 弹层无焦点管理、背景可交互、无 Escape | 键盘可达性 |
| R8 | 新增页面、新增导航层级、改变五阶段信息架构 | 本次是等价迁移，不是重设计 |
| R9 | 引入第二套 UI 库、图表库、图标包、web 字体 CDN | 体积与零外链约束 |
| R10 | 在移动端隐藏 Gate 2 影响信息、共识原文、未完成项、**审批取消恢复控件** | 关键信息不可折叠 |
| R11 | 为「好看」修改 `prd.md` 第 2 节事实基线中的任何文案、ID、数值 | 事实优先于描述 |
| R12 | **出现无出口的审批/取消/阻塞状态；把 `gateDone=false` 的 external 任务渲染为完成态**（v0.2 新增） | 原则 4 + `prd.md` FR-13 / BR-13，合规红线 |

---

## 9. 迁移一致性验收（1:1 对照 DoD）`【实例】`

| # | 检查项 | 判据 |
|---|---|---|
| V1 | 五阶段 / 三闸门 / 14 步自动链 | 与 `prd.md` 第 2.6 节**真实时序**逐项一致：`start → compile → confirm → advance×6 → approve → advance×2 → to-deliver → verify` |
| V2 | 颜色 token | **附录 A 的 22 条**逐字节一致；字阶 / 间距 / 圆角 / 阴影按第 2.2 / 2.3 节冻结集合；Element 映射覆盖第 2.4 节全部行 |
| V3 | 五态 | 按 **C01–C15 注册表**逐项检查第 3.1 节五态；缺态或留空即不通过，显式 `N/A + 原因` 计为已定义 |
| V4 | 断点 | 1080 / 900 / 640 三档人工走查无溢出（**不生成对照稿、不截图留档**） |
| V5 | 对比度 | 所有**实际使用**的文字组合 ≥ 4.5:1；`--faint` 纸底 4.34:1 与 `--accent` 白底 3.68:1 为禁用反例，不计入 |
| V6 | 键盘 | Tab 全链路可达（含「重新提请授权」）、Space/Enter/Escape 三键行为符合 `prd.md` FR-12 / FR-13 |
| V7 | 红线 | 第 8 节 R1–R12 零违例 |
| V8 | 事实 | `prd.md` 第 2 节议题原文、P1–P5 契约、EXEC_STEPS 8 条日志原文逐字一致 |
| V9 | 授权拦截与恢复（v0.2） | Escape 取消后 external 任务不得被标记完成；3.3 恢复控件存在、键盘可达、移动端不折叠；重新授权后才允许收敛 |

### 9.1 设计实例化产物归属与试点期豁免 `【实例】`（v0.2）

SDD 规范第 3.2 / 4 节要求步骤二产出可点击原型 `design-A.html`，步骤三以其为架构输入、PLAN 阶段从中提取页面组件交互。本单项目试点的落地方式：

| 规范要求 | 本试点实现 |
|---|---|
| `design-A.html` 可点击原型 | 由工程外既有原型 `../mission-control.html`（976 行，2026-11-08 20:31）**直接承担**；本轮不复制、不生成第二份 HTML，避免双份事实源与多余产物 |
| 原型 ↔ 实例文档映射 | 事实数据 ↔ 原型 `:365-432`；本文第 2 节 Token ↔ `:7-298`；第 5 节动作 ↔ `:900-952`；第 6 节状态 ↔ `:727-745`；审批路径 ↔ `:746-776` / `:959-965` |
| 两份约束基线（`design.md` / `arch.md` 母版） | 暂以本文档与 `arch.md` 中标注 `【基线】` 的条款集合充当，`A-PLAN.md` 按条款 ID 内联摘录；待第二个需求复用时机械剥离为独立母版 |
| 人审签核 | 上述豁免与「基线由资深 PM / 设计 / 架构签核」合并为 Joe 在 v0.2 的签字项；**未签字前不进入 PLAN** |

**兼容例外登记**（原型既有、v1 保留、不视为违例）：按钮高度 26/30/32px（AA 2.5.8 达标、未达 AAA 44px）；字阶含 10.5/11.5/12.5 等非整数值；间距含 5/7/9/13/22/26/64 等非 4 倍数；进度条过渡 450ms；`mbPulse` 1.2s 无限动画；阴影 token 定义处含 `rgba()` 字面值。以上若未来升级基线，须走「反向升级」流程而非单组件偷偷改。

---

## 10. 机器可提取字段索引（供 PLAN / CODE）

| PLAN / Subagent 需要 | 读取章节 |
|---|---|
| 组件注册表与交互 | 第 3.0 / 3.1 / 5 节（C01–C15） |
| 颜色 / 字阶 / 间距 token | 第 2 节（含 Element 映射）+ 附录 A 可机检清单 |
| 页面与响应式布局 | 第 4 节 |
| 状态视觉映射与恢复态 | 第 6 节 + 第 3.3 节 |
| 可访问性与红线（校验依据） | 第 7 / 8 节 |
| 前端 Subagent 的校验清单 | 第 9 节 V1–V9 |
| 设计实例化产物与豁免 | 第 9.1 节 |

---

## 11. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-11-08 | v0.1 | 首版；token 逐值从原型 `:root` 提取并实测对比度；登记 5 类兼容例外；状态待 Joe 审核 |
| 2026-11-09 | v0.2 | 按 `review-v0.1.md` 收敛：新增原则 4 与 R12；冻结 C01–C15 注册表与显式 N/A 规则；收编 `--focus-ring-wash`；补 3.3 审批取消恢复态与 V9；修正 V2/V3/V5 判据、CSS 行数、WCAG 2.2 触控措辞；补 9.1 `design-A.html` 归属与试点期豁免；附录 A 22 条可机检 token；收编 `--accent-strong-hover`（7.31:1）/ `--scrim` 两处原型字面色值 |

---

## 附录 A · 可机检颜色 Token 清单（22 条）`【实例】`

> 判据 V2 使用：`src/styles/tokens.scss` 中下列变量的值必须与本表逐字节一致。**本表刻意采用单列 22 行**，正则 `^\|\s*\d+\s*\|\s*`(--[\w-]+)`\s*\|\s*`([^`]+)`\s*\|$` 可直接提取全部 22 条，不依赖人工数数或双列拼接。身份色 11 条（第 2.1 节末表）与兼容色 2 条（`--accent-strong-hover` / `--scrim`）单独比对，均不计入 22。

| # | Token | 期望值 |
|---|---|---|
| 1 | `--paper` | `#FAF8F5` |
| 2 | `--paper-2` | `#F3EFE9` |
| 3 | `--surface` | `#FFFFFF` |
| 4 | `--ink` | `#1C1A17` |
| 5 | `--ink-soft` | `#4A453E` |
| 6 | `--muted` | `#6B6359` |
| 7 | `--faint` | `#7C746A` |
| 8 | `--line` | `#E9E4DC` |
| 9 | `--line-strong` | `#DAD3C8` |
| 10 | `--accent` | `#E4572E` |
| 11 | `--accent-strong` | `#C2410C` |
| 12 | `--accent-wash` | `#FBEDE7` |
| 13 | `--focus-ring-wash` | `rgba(228,87,46,.11)` |
| 14 | `--ok` | `#0F6B5C` |
| 15 | `--ok-bg` | `#E6F0EC` |
| 16 | `--ok-line` | `#BFD9CF` |
| 17 | `--warn` | `#8A5A08` |
| 18 | `--warn-bg` | `#F7EEDC` |
| 19 | `--warn-line` | `#E6D2A8` |
| 20 | `--bad` | `#A6370A` |
| 21 | `--bad-bg` | `#FBE9E3` |
| 22 | `--bad-line` | `#F0CDBE` |

比对方式（CODE 阶段一次性脚本执行，不需常驻进程）：正则提取 `tokens.scss` 中 `--*` 变量名与值，按本表 22 条逐项断言相等；失败即判 V2 不通过。
