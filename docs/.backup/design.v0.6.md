# Mission Control Web · 设计约束与页面规格（design.md）

| 字段 | 值 |
|---|---|
| 文档层级 | 项目级实例（SDD `design-A` 位置），字段结构按设计约束基线组织 |
| 条款标记 | `【基线】` = 可复用为组织级设计宪法；`【实例】` = 本需求专属 |
| 版本 / 状态 | v0.6 · 待 Joe 审核（上一轮 P0-3 采用备选 B 并单独登记；**关闭状态以针对当前版本的独立评审报告判定，本文不自证**；v0.6 只收敛第五轮评审的正则可执行性与枚举完整性，不新增功能） |
| 视觉来源 | `mission-control.html` 的 `:root`（**32 个变量**：21 条颜色 + 11 条非颜色，分别由附录 A / B 覆盖）与 `:7-298`（CSS 内容 **290 行**）；暖色编辑风（纸底 + 墨色 + 朱橙点缀）。另 5 条工程化新增颜色 token 见附录 A 说明 |
| 上游输入 | `prd.md` v0.6 第 2 节事实基线（含 2.5 条件化日志白名单例外）/ 第 4 节 FR（含 FR-13）/ 第 6 节 NFR；历次独立评审报告链 `review-v0.1.md` … `review-v0.N.md`（N = 累计轮次） |
| 评审依据 | **历次独立评审报告链 `review-v0.1.md` … `review-v0.N.md`（N 随每次评审递增）**；关闭状态以**针对当前版本**（与本文 `版本 / 状态` 字段标注的版本同版）的那一份为判定主体，若该轮报告尚未产出则状态保持「待评审」，**不得沿用上一版报告的结论**；本文不自证。v0.6 修订范围：`BROW` 正则收紧与 `sectionB` 段落界定、SCSS 四份口径回扫、五态列全表格式统一、附录 B 有序位置映射、目录树测试文件归位 |
| 目标组件库 | Element Plus 2.7（Vue 3） + 自有 token 覆盖层，不引入第二套 UI 库 |
| Who decides | Joe（视觉是否允许偏离原型、试点期豁免与三角色代签是否签字、D1–D4 逐项决策） |
| Who designs | UI Designer |
| Who builds | 前端 Subagent（CODE 阶段，单任务上下文；档 2 单 Agent） |
| Who owns | Joe |

> 复用方式：剥离 `【实例】` 条款后，第 2 / 3 / 7 / 8 节可升级为公司级 `design-v1.md` 基线。按规范第 3.1 节，迁移中若发现新的组件状态，须**反向写回本文第 3 节**，而不是散落在组件代码里。v0.2 补入 `awaiting-reauth` 恢复态（3.3 节）；v0.3 补入容器组件清单 L01–L10（3.0.1）与日志层红线约束；v0.4 重写 3.0.1 的文件↔实体映射、补入 V2 双输入机检契约与附录 A.1 身份色清单；v0.5 部分统一 3.0.1 五态列格式、补入附录 B 的 `BROW` / `EXPECT` 机检契约与 V8 执行者；v0.6 收紧 `BROW` 正则并补 `sectionB` 段落界定、把 SCSS 份数与五态列口径全表统一。

---

## 1. 设计定位与四条硬原则

**定位**：这是一个「决策控制台」，不是营销页。信息密度优先，动效只用于表达状态变化，不用于制造注意力。视觉必须与原型 1:1 一致，本次只做技术迁移，不做视觉重设计。

`【基线】`

1. **Token 唯一来源**：任何颜色、字号、间距、圆角、阴影、动效时长只能取自第 2 节；组件内禁止出现字面色值（含 `rgba()`）、集合外字号或字重。
2. **五态必填**：每个可交互组件必须同时定义 default / hover / active / focus / disabled 五态；确无某态者须显式写 `N/A + 原因`，**留空即视为未交付**。
3. **红线优先**：第 8 节红线清单是禁止项，不因「更好看」而豁免。
4. **状态完整性（v0.2 新增，v0.3 收紧）**：任何审批、取消、失败、阻塞状态都必须有**可见且键盘可达的下一步出口**。禁止出现「推进会绕过闸门、不推进就卡死」的无出口状态，也禁止把未授权的副作用渲染成完成态。**合规红线的边界是「所有可能让用户误以为副作用已发生的输出」**——不只 `status` 字段，还包括事件流日志文案、徽章、✓ 图标、产出物清单与达成度说明；`prd.md` 2.5 的条件化日志白名单例外是唯一允许的改写。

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
| `--consensus-label` | `#E9A88E` | 共识块标签（仅 `--ink` 底，v0.3 收编） | 8.65:1 on `--ink` |
| `--consensus-meta` | `#C9C1B7` | 共识块元数据（仅 `--ink` 底，v0.3 收编） | 9.75:1 on `--ink` |

**强制规则 `【基线】`**：

- `--faint` 在 `--paper` 底上仅 4.34:1，**禁止用于纸底承载的文字**。模式条进度 `.mb-prog` 已改用 `--muted`（5.57:1），迁移时不得回退。
- `--accent` 亮橙**禁止承载任何文字**（3.68:1），仅用于非文字装饰；文字一律 `--accent-strong`。
- 上表两条未达标组合是**显式禁用反例**，用于第 9 节 V5 的判据；V5 只检查「实际使用的组合」，不把反例计入。
- 涨跌/状态语义色不得只靠颜色表达，必须同时有文字标签或图标（见第 6 节）。
- 角色头像 6 色与子 Agent 5 色为**身份标识色**，来自原型常量，允许作为装饰块底色；其上文字固定 `#FFFFFF`，仅限 1 个汉字的高对比标识，不承担正文。**11 条身份色白字实测 5.02–7.88:1**（最低 `review` / `content` `#B45309` = 5.02:1，最高 `legal` `#9D174D` = 7.88:1），**全部达 WCAG AA**；V2 按第 2.1 节末表逐值比对，V5 纳入实际使用组合。
- 可机检的 **26 条颜色 token**（22 核心 + 2 兼容色 + 2 共识块色）期望值统一列于**附录 A**，全部纳入 `src/styles/tokens.scss`（其中 **5 条为工程化新增**，原型 `:root` 无同名变量，见附录 A 说明）；组件内只用 `var(...)`，**不留「单独比对」的机检后门**——身份色 11 条已补入**附录 A.1 三列表**，与附录 A 同一次机检。
- **样式文件四份职责（v0.3 锁定三份，v0.6 补齐第四份，P0-4）**：`src/styles/tokens.scss` **只放 `:root { --* }`**，是 V2 机检的**实际值**来源（期望值来自附录 A / A.1 / B）；`src/styles/tokens-vars.scss` **只放 SCSS `$*` 变量、无 `:root`、无 CSS 输出**，供 `vite.config.js` 的 `additionalData` 注入；`src/styles/global.scss` 只 `@use './tokens.scss'` 一次并由 `main.js` import 一次，避免 `:root` 被注入每个 SFC 重复输出；`src/styles/element-overrides.scss` **只做 `--el-* → 自有 token` 映射、不定义新色值**，由 `main.js` import 一次。**四份文件名与 `arch.md` 第 3 / 8 节、第 12 节、ADR-009 完全一致**，V2 ④ 逐份检查职责。非颜色的字阶 / 间距 / 圆角 / 阴影期望值见**附录 B**。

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

阴影三条虽含 `rgba()` 字面值，但**只存在于 `tokens.scss` 的 `:root` token 定义处**，组件内一律 `var(--sh-*)`，不违反原则 1；附录 B 第 13–15 行给出机检期望值。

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

共 **15 个组件实体**；第 3.1 节五态表按界面同类合并为 **12 行**（C05/C06、C08/C09、C10/C11 各合并一行）。**验收 V3 按 C01–C15 逐项判定，不按表格行数**。本表**只登记「可交互 / 有状态的组件实体」**；承载它们的容器 / 布局 `.vue` 文件另按 3.0.1 的 L01–L10 登记，不纳入 C 编号、不要求五态。新增组件必须先在本表（或 3.0.1）注册编号，禁止直接落地到代码。

### 3.0.1 容器 / 布局组件清单与文件映射（v0.3 新增，v0.4 重写映射口径，v0.5 部分统一、v0.6 全表统一五态列格式）`【实例】`

`arch.md` 第 3 节目录树共规划 **21 个 `.vue` 文件**：**10 个纯容器 / 布局文件**登记为 L01–L10，**11 个 C 宿主 / 独立文件**承载 15 个 C 注册实体。C 实体与文件**不要求同名**：7 个实体有同名独立文件（C01 / C08–C13），8 个以内嵌或异名宿主方式落地（C02 / C03 / C04 / C05 / C06 / C07 / C14 / C15）。因此 V3 不再按「文件编号 ↔ 组件编号一一对应」判定，改按**两条独立断言**（见第 9 节 V3）：文件覆盖无孤儿、实体各有唯一宿主。

| 文件（相对 `src/`） | 文件编号 | 宿主 C 实体（机检列） | 五态判定对象 |
|---|---|---|---|
| `App.vue` | L01 | — | 容器 `N/A + 原因` |
| `components/layout/TopBar.vue` | L02 | —（委托 C01） | 容器 `N/A + 原因`；C01 按 3.1 |
| `components/layout/StageRail.vue` | C07 宿主 | C07 × 5（`StageTab` 实例） | 容器 `N/A + 原因`；C07 按 3.1 |
| `components/layout/ModeBar.vue` | C02 宿主 | C02（另委托 C01） | 容器 `N/A + 原因`；C02 按 3.1；C01 按 3.1 |
| `components/layout/FleetPanel.vue` | L03 | — | 容器 `N/A + 原因` |
| `components/layout/EventStream.vue` | C15 宿主 | C15（`EventItem` 列表） | 容器 `N/A + 原因`；C15 按 3.1 |
| `components/common/AppButton.vue` | C01 | C01 | 容器 `N/A + 原因`；C01 按 3.1 |
| `components/common/StatusBadge.vue` | C11 | C11 | 容器 `N/A + 原因`；C11 按 3.1 |
| `components/common/ProgressBar.vue` | C12 | C12 | 容器 `N/A + 原因`；C12 按 3.1 |
| `components/common/Tag.vue` | C10 | C10 | 容器 `N/A + 原因`；C10 按 3.1 |
| `components/common/GateModal.vue` | C13 | C13（另委托 C01） | 容器 `N/A + 原因`；C13 按 3.1；C01 按 3.1 |
| `components/common/ToastHost.vue` | C14 宿主 | C14（`Toast`） | 容器 `N/A + 原因`；C14 按 3.1 |
| `components/common/SvgSymbols.vue` | L04 | — | 容器 `N/A + 原因` |
| `components/plan/PlanRow.vue` | C08 | C08、C04 | 容器 `N/A + 原因`；C08 按 3.1；C04 按 3.1 |
| `components/exec/TaskRow.vue` | C09 | C09（另委托 C01） | 容器 `N/A + 原因`；C09 按 3.1；C01 按 3.1 |
| `components/exec/OrchestratorHeader.vue` | L05 | — | 容器 `N/A + 原因` |
| `components/stages/Stage01Intake.vue` | L06 | C03、C05、C06 | 容器 `N/A + 原因`；C03 按 3.1；C05 按 3.1；C06 按 3.1 |
| `components/stages/Stage02Deliberation.vue` | L07 | — | 容器 `N/A + 原因` |
| `components/stages/Stage03Plan.vue` | L08 | —（组合 C08 实例列表） | 容器 `N/A + 原因`；C08 按 3.1 |
| `components/stages/Stage04Execution.vue` | L09 | —（组合 C09 实例列表） | 容器 `N/A + 原因`；C09 按 3.1 |
| `components/stages/Stage05Delivery.vue` | L10 | — | 容器 `N/A + 原因` |

**容器组件规则 `【基线】`（v0.4 修正口径）**：L01–L10 不纳入 C 注册表，**容器自身的五态一律 `N/A + 原因「容器不承载交互状态 / 不进 tab 序列」`**；容器不得自行定义 hover / focus / disabled、不得自建交互状态，所有交互控件必须委托给已注册的 C 实体并沿用其五态与焦点环。C 宿主 / 独立文件本身同样是容器（五态 N/A），但其承载或内嵌的 **C 实体**按 3.1 逐项判五态——即「**文件判 N/A、实体判 C 编号**」，两者不冲突。容器可透传父级 props / emits，但不得新造 `data-act` 动作名（`arch.md` 7.2 中 L06–L10 的契约均为透传数据通道，不是交互状态）。新增 `.vue` 文件须在本表取得 L 编号或成为已注册 C 实体的宿主。**五态列格式统一（v0.5 提出，v0.6 全表落地）**：第 4 列对**全部 21 个文件**（含 11 个 C 宿主 / 独立文件）一律以「容器 `N/A + 原因`」开头，其后按宿主 / 委托的 C 实体**逐个列举**「Cxx 按 3.1」、多项之间用「；」分隔；不使用「/」「、」合并列举，不加「实例」「委托的」等修饰词，不因文件带 C 编号而省略容器 N/A 前缀。V3 可按此格式逐行正则机检（21 行零例外），避免「文件判 N/A、实体判 C 编号」在表格里出现两种写法。**V3 拆为两条独立断言**：① 21 个 `.vue` = 10 个 L 容器 + 11 个 C 宿主 / 独立文件，编号覆盖全部文件、无孤儿文件；② 按第 3 列「宿主 C 实体」统计（**忽略括号内的委托 / 引用说明**），15 个 C 实体（C01–C15）各恰好出现一次，即各有且仅有一个宿主文件，不要求实体名与文件名相同。

### 3.1 组件五态表（12 行 / 覆盖 C01–C15）

| 组件（ID） | default | hover | active / selected | focus | disabled |
|---|---|---|---|---|---|
| `AppButton`（C01） | 高 32px（sm 26px），圆角 `--r-sm`，主按钮 `--ink` 底 `--paper` 字；accent `--accent-strong` 底白字；ghost `--surface` 底 + `--line-strong` 边 | `translateY(-1px)`；primary 底变 `--accent-strong`；accent 底变 `--accent-strong-hover`；ghost 底变 `--paper-2` | 按下态保持 hover 底色、取消位移 | 2px 焦点环 | `opacity:.45`、`cursor:not-allowed`、无位移、不响应点击 |
| `ModeSwitch`（C02） | 42×24 圆角 13px，`--line-strong` 底，knob 18px 在左 | 无位移动效（开关靠状态而非 hover） | `aria-checked=true`：`--accent-strong` 底 + knob `translateX(18px)` | 2px 焦点环 | **N/A** — 开关本身无禁用态；验收完成后仅「一键运行」按钮（C01）进入 disabled，开关仍可切换模式 |
| `RoleChip`（C03） | 高 30px，`--surface` 底、`--line-strong` 边、`--muted` 字 | 边框变 `--ink`、字变 `--ink` | 选中：`--ink` 底 `--paper` 字，边同底 | 2px 焦点环 | **N/A** — 已选数 = 2 时取消操作由 BR-01 拒绝并通过 Toast（C14，`aria-live`）提示；控件保持选中，不做视觉禁用，避免误导为控件故障 |
| `PlanCheck`（C04） | 17×17，`--surface` 底、`--line-strong` 边，勾隐藏 | 边框变 `--accent`（仅描边，非文字） | `aria-checked=true`：`--ink` 底、勾可见 | 2px 焦点环；Space/Enter 触发 | **N/A** — 计划项勾选无禁用场景 |
| `TextInput` / `Textarea`（C05/C06） | `--surface` 底、`--line-strong` 边、13px 字，textarea min-height 76px | 边框不变 | 输入中保持 | 边框 `--accent` + `0 0 0 3px var(--focus-ring-wash)`；**FR-12 登记例外**：不叠加全局 outline，以光环 + 边框表达（见 7.2） | 只读态：`--paper` 底、`--muted` 字、`--line` 边、`cursor:default` |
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
| 引擎约束 | `gateDone=false` 时引擎**仅跳过该任务的 `upd` 项**并写 warn 日志「未获授权的外部动作不得标记完成」；**STEP 照常推进、其余任务正常回写、`execStep++` 不阻断**（与 `prd.md` FR-13 同义）。「推进执行」对整体仍有效，禁止实现成整个 `advance` 被阻断、`execStep` 卡在 6 |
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

原型 `data-act`（实测 22 个）→ Vue 事件（迁移必须保持一一对应，动作名不变，便于回归）；**主表恰 22 项、与原型集合相等**。**v1 新增动作与「非 `data-act` 选择器」各单列于表后**，均不计入 1:1 比对：

| 动作 | 触发源 | 目标 |
|---|---|---|
| `goto` / `start` / `compile` / `confirm` / `advance` | Stage 按钮 | 状态机 action |
| `toggle-role` / `toggle-plan` / `cycle-agent` / `remove-plan` / `add-plan` | Stage 01 / 03 控件 | 状态机 action |
| `approve` / `reject` | Gate 2 弹层 | 状态机 action |
| `retry` / `reassign` / `escalate` | 任务卡失败处置 | 状态机 action |
| `to-deliver` / `back-exec` / `verify` / `reset` | Stage 04/05 / 顶栏 | 状态机 action |
| `toggle-auto` / `toggle-gate-manual` / `auto-run` | 模式条 | 状态机 + 自动引擎 |

**v1 新增动作（原型 `data-act` 中不存在，V1 / V8 事实比对时排除）**：

| 动作 | 触发源 | 目标 |
|---|---|---|
| `reopen-gate` | 审批取消后的任务卡（3.3） | 状态机 action；FR-13 / Out of Scope 6 已登记为合规缺陷修复，非视觉改动 |

**非 `data-act` 选择器（属性选择器，不是动作名；V1 / V8 事实比对时与 v1 新增动作一并排除）**：

| 选择器 | 触发源 | 目标 |
|---|---|---|
| `input[data-field]` | 四个输入框 | 原型用 `data-field` 属性 + 事件委托即时写 store、不重绘整页；`input[data-field]` 是选择器而非 `data-act` 值，故不计入主表 22 项的 1:1 比对 |

`【基线】` 人工点击与自动引擎必须调用同一 action 分发入口（`prd.md` BR-09）；任何组件不得直接修改 store 之外的状态副本。`reopen-gate` 与 `approve` 共用同一弹层组件（C13），仅入口不同，避免第二套审批 UI。

`【实例】` **自动链恢复（v0.3，P1 #12）**：Escape 取消后 `reopen-gate` → `approve` **不自动续跑**自动链（`autoRunning` 保持 false、`autoSteps` 保持），模式条显示「已暂停 · 待人工重新触发」，需再点 `auto-run` 从保留步数续跑（`prd.md` FR-06 / FR-10 / 第 2.6 节）。

`【实例】` **日志层约束（v0.3，P0-2）**：`advance` 写事件流日志时须按 `prd.md` 2.5 白名单例外条件化——`gateDone=false` 或该 external 任务为 `escalated` 时，STEP 7 日志改为「P4 事件字典就绪；P5 未获授权，跳过发布」，禁止输出「P5 发布完成」。与状态层 FR-13 同属红线 R12。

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

**日志层（v0.3 新增）**：事件流文案同样受本节约束——`gateDone=false` 或 `escalated` 的 external 任务，其日志不得出现「发布完成」/「已完成」/ ✓ 语义，按 `prd.md` 2.5 白名单例外改为「未获授权，跳过发布」；该替换日志不得着成 `ok`（`--ok`）色，须用 `warn` 级别表达未完成。

---

## 7. 可访问性规格 `【基线】`

1. 所有文字组合按第 2.1 节实测值使用；`--faint` 不用于纸底文字，`--accent` 不用于文字；两条未达标组合为禁用反例。
2. 焦点环：全站统一 `:focus-visible { outline: 2px solid var(--accent-strong); outline-offset: 2px; border-radius: 3px }`，禁止组件单独覆盖。**唯一登记例外**：`TextInput` / `Textarea`（C05/C06，`prd.md` FR-12 已登记、`arch.md` V6 专项走查）用边框 `--accent` + `0 0 0 3px var(--focus-ring-wash)` 光环表达，**不叠加全局 outline**，不写字面 rgba；3.1 五态表与本条同义。其它组件一律走全局焦点环，不得以「更好看」再开例外。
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
| R12 | **出现无出口的审批/取消/阻塞状态；把 `gateDone=false` 的 external 任务渲染为完成态；在事件流日志 / 徽章 / 产出物清单中输出该任务的「发布完成」等完成表述**（v0.3 收紧至全部输出层） | 原则 4 + `prd.md` FR-13 / BR-13 / 2.5 白名单例外，合规红线 |

---

## 9. 迁移一致性验收（1:1 对照 DoD）`【实例】`

| # | 检查项 | 判据 |
|---|---|---|
| V1 | 五阶段 / 三闸门 / 14 步自动链 | 与 `prd.md` 第 2.6 节**真实时序**逐项一致：`start → compile → confirm → advance×6 → approve → advance×2 → to-deliver → verify` |
| V2 | 颜色与非颜色 token | `node scripts/check-tokens.mjs` 一次执行**四条断言**：① **期望值输入** = 附录 A 26 条 + 附录 A.1 身份色 11 条 + 附录 B 18 项（分别用 `ROW` / `IDROW` / **`BROW` + `EXPECT`** 三个 fenced 正则解析，见附录 A / A.1 / B；`BROW` 只作用于按 `^## 附录 B` 行首标题切出的 `sectionB`，脚本先跑**文档自检**断言 26 / 11 / 18 三组编号连续）；② **实际值输入** = `src/styles/tokens.scss` 的 `:root` 块（CSS 正则 `/^\s*(--[\w-]+)\s*:\s*([^;]+);/gm`）与 `domain/registry.js` 的身份色表，按变量名 / 身份 ID 求交，逐项断言相等且编号连续；③ **越界断言** = 实现中的字号 / 字重 / 间距 / 圆角 / 阴影 / 过渡数值须 ⊆ 附录 B 允许集合，组件内无集合外 hex 或 `rgba()`；④ **职责断言** = `tokens-vars.scss` 不含 `:root`、`global.scss` 只 `@use './tokens.scss'` 一次、`element-overrides.scss` 只映射 `--el-*`。Element 映射须覆盖第 2.4 节全部行；任一项失败即判 V2 不通过 |
| V3 | 五态与组件映射 | 按 **C01–C15** 逐项检查 3.1 五态（缺态 / 留空不通过，显式 `N/A + 原因` 计已定义）；**容器自身按 3.0.1 判 `N/A + 原因`，其承载 / 内嵌的 C 实体仍按 C 编号判**；两条独立断言：① 21 个 `.vue` = 10 个 L 容器 + 11 个 C 宿主 / 独立文件，编号覆盖全部文件、无孤儿文件；② 按 3.0.1 第 3 列机检统计，15 个 C 实体各有且仅有一个宿主文件 |
| V4 | 断点 | **1081 / 1080 / 901 / 900 / 641 / 640 六个临界宽度**人工走查无溢出（**不生成对照稿、不截图留档**） |
| V5 | 对比度 | 所有**实际使用**的文字组合 ≥ 4.5:1；`--faint` 纸底 4.34:1 与 `--accent` 白底 3.68:1 为禁用反例，不计入 |
| V6 | 键盘 | Tab 全链路可达（含「重新提请授权」）、Space/Enter/Escape 三键行为符合 `prd.md` FR-12 / FR-13；**输入框 FR-12 登记例外专项走查**：边框 + 光环可见、不叠加全局 outline、Tab 可达 |
| V7 | 红线 | 第 8 节 R1–R12 零违例 |
| V8 | 事实 | `prd.md` 第 2 节议题原文、P1–P5 契约、EXEC_STEPS 8 条日志原文逐字一致；**唯一白名单例外**：拒绝 / 取消路径下 STEP 7 日志按 `prd.md` 2.5 条件化为「P4 事件字典就绪；P5 未获授权，跳过发布」，授权通过路径仍逐字保留；**验证层 = `arch.md` 第 12 节「事实快照比对」专项（执行者 = Vitest 用例 `tests/fixtures.spec.js`，CODE 阶段 DoD 必须包含该用例且全绿）** |
| V9 | 授权拦截与恢复（v0.3） | Escape 取消后 external 任务不得被标记完成、**事件流日志不得出现「发布完成」**；3.3 恢复控件存在、键盘可达、移动端不折叠；重新授权不自动续跑、需人工重新触发；重新授权后才允许收敛 |

### 9.1 设计实例化产物归属与试点期豁免 `【实例】`（v0.2）

SDD 规范第 3.2 / 4 节要求步骤二产出可点击原型 `design-A.html`，步骤三以其为架构输入、PLAN 阶段从中提取页面组件交互。本单项目试点采用上一轮评审的**备选 B**（不补 3 份母版与独立 HTML），偏离推荐 A，已在 `prd.md` 第 9 节单独登记；落地方式：

| 规范要求 | 本试点实现 |
|---|---|
| `design-A.html` 可点击原型 | 由工程外既有原型 `/Users/joe/Documents/workbuddy/2026-09-07-18-23-56/mission-control.html` 直接承担（**相对 `docs/` 为 `../../mission-control.html`**（上溯两级到工作区根，即 `mission-control-web/` 的上一级；不另设第二套路径基准）；976 行，2026-11-08 20:31）；本轮不复制、不生成第二份 HTML，避免双份事实源与多余产物 |
| 原型 ↔ 实例文档映射 | 事实数据 ↔ 原型 `:365-432`；本文第 2 节 Token ↔ `:7-298`；第 5 节动作 ↔ `:900-952`；第 6 节状态 ↔ `:727-745`；审批路径 ↔ `:746-776` / `:959-965` |
| 两份约束基线（`design.md` / `arch.md` 母版） | 暂以本文档与 `arch.md` 中标注 `【基线】` 的条款集合充当，`A-PLAN.md` 按条款 ID 内联摘录；待第二个需求复用时机械剥离为独立母版 |
| 人审签核 | 试点期由 **Joe 代签** PM / 设计 / 架构三角色（权责代行，非取消签核），产品化立项或出现第二个复用需求时补三角色独立签核；规范 5.2 增量价值豁免与退出条件、D1–D4 逐项决策同属 v0.6 签字项，详见 `prd.md` 第 9 节；**未签字前不进入 PLAN** |

**兼容例外登记**（原型既有、v1 保留、不视为违例）：按钮高度 26/30/32px（AA 2.5.8 达标、未达 AAA 44px）；字阶含 10.5/11.5/12.5 等非整数值；间距含 5/7/9/13/22/26/64 等非 4 倍数；进度条过渡 450ms；`mbPulse` 1.2s 无限动画；阴影 token 定义处含 `rgba()` 字面值。以上若未来升级基线，须走「反向升级」流程而非单组件偷偷改。

---

## 10. 机器可提取字段索引（供 PLAN / CODE）

| PLAN / Subagent 需要 | 读取章节 |
|---|---|
| 组件注册表、容器映射与交互 | 第 3.0 / **3.0.1** / 3.1 / 5 节（C01–C15 + L01–L10） |
| 颜色 / 字阶 / 间距 token | 第 2 节（含 Element 映射）+ **附录 A（26 条颜色 + `ROW`）/ 附录 A.1（11 条身份色 + `IDROW`）/ 附录 B（18 项非颜色 + `BROW` / `EXPECT` + `sectionB` 段落界定）**可机检清单 |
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
| 2026-11-09 | v0.3 | 按 `review-v0.2.md` 收敛：修订 3.0.1 容器清单 L01–L10 与 V3 容器判据、锁定三份 SCSS 职责；原则 4 / R12 / 3.3 / 5 / 6 / V8 / V9 扩到日志层；附录 A 扩至 26 条并把正则移入 fenced block；新增附录 B；补身份色实测证据与三角色代签；关闭结论见 `review-v0.3.md`；状态待 Joe 审核 |
| 2026-11-09 | v0.4 | 按 `review-v0.3.md` 收敛：① 重写 3.0.1 文件↔实体映射表（21 文件 = 10 L + 11 C 宿主 / 独立；15 个 C 实体各有唯一宿主），五态口径改为「文件判 N/A、实体判 C 编号」，V3 拆两条独立断言；② 附录 A 建立 V2 **双输入单输出**契约（表格正则读期望值、CSS 正则读 `:root` 实际值、按变量名求交），新增**附录 A.1 身份色 11 条**三列表与 `IDROW`，附录 B 集合项目改 `⊆` 越界断言，V2 判据列明四条断言；③ Token 来源分层登记 5 条工程化新增 token；④ V4 细化到六个临界宽度、V8 指定事实快照比对验证层；⑤ 动作表拆出 v1 新增 `reopen-gate`；⑥ 路径基准、头部判定依据、历史自证措辞统一。关闭结论以本版独立评审报告判定，本文不自证；状态待 Joe 审核 |
| 2026-11-09 | v0.5 | 按第四轮独立评审报告收敛：① 头部评审依据与上游输入改为「历次评审报告链 `review-v0.1.md` … `review-v0.N.md`，以针对当前版本的一份为判定主体」，不再写死最近一轮文件名；② 附录 B 补 `BROW` 四列表 + `EXPECT` 拆分正则与四条拆分口径，V2 ① 与「比对方式」同步为三组正则；③ V8 验证层补执行者 `tests/fixtures.spec.js` 与 CODE 阶段 DoD 要求；④ 3.0.1 独立 C 文件五态列统一为「容器 `N/A + 原因`；Cxx 按 3.1」并补格式规则；⑤ 动作主表移出 `input[data-field]`、单列「非 `data-act` 选择器」，主表恰 22 项；⑥ 字段索引、签字项与版本号同步。关闭结论以本版独立评审报告判定，本文不自证；状态待 Joe 审核 |
| 2026-11-09 | v0.6 | 按第五轮独立评审报告收敛：① **P0-1** 把 `BROW` 的 4 处 `\s*` 收紧为 `[ \t]*`（全文扫描实测 36 项 → 恰好 18 项 1..18），补 `sectionB` 段落界定规则与「用 design.md 自身跑三组正则 26 / 11 / 18」文档自检回归用例，V2 ①、比对方式、字段索引同步；② **P1-1** 2.1 节样式文件份数由三改为**四份**并补 `element-overrides.scss` 定义，与 arch 第 8 / 12 节、ADR-009 一致；③ **P2-1** 3.0.1 剩余 7 行五态列统一为「容器 `N/A + 原因`；Cxx 按 3.1；…」逐项列举（含 GateModal 补 `C13 按 3.1`），规则段改为精确格式、21 行零例外可机检；④ **P2-2** 附录 B 拆分口径补第 5 条「第 5–7 行有序位置映射项按 span 顺序逐项相等、不做 `⊆`」，比对口径同步例外；⑤ **P2-3** 头部评审依据去掉括号里写死的当前版本号常量，改为「与本文 `版本 / 状态` 字段标注的版本同版」；⑥ 版本号、上游输入、签字项同步 v0.6。关闭结论以本版独立评审报告判定，本文不自证；状态待 Joe 审核 |

---

## 附录 A · 可机检颜色 Token 清单（26 条）`【实例】`

> **判据 V2 的双输入单输出契约（v0.4）**：本表是**期望值输入**，不是实现文件。`scripts/check-tokens.mjs` 用下方 `ROW` 正则解析本表得到 `{编号, 变量名, 期望值}`，再用 **CSS 正则** `/^\s*(--[\w-]+)\s*:\s*([^;]+);/gm` 解析 `src/styles/tokens.scss` 的 `:root` 块得到**实际值**；按变量名求交，断言 26 条全部存在且逐字节相等、编号连续 1..26，并断言实现中不存在期望集合外的 `--*`（`--el-*` 覆盖层除外）。**`ROW` 只解析 Markdown 表格行，不得用于读 CSS**。
>
> 本表刻意采用**单列 26 行**（22 核心 + 2 兼容色 + 2 共识块色），不依赖人工数数或双列拼接。**来源分层**：21 条为原型 `:root` 既有；5 条（`--focus-ring-wash` / `--accent-strong-hover` / `--scrim` / `--consensus-label` / `--consensus-meta`）是**工程化新增 token**——只把原型内的字面色值抽成变量，不改变任何渲染结果，不属 `prd.md` 第 2 节事实基线改写，也不受 R11 约束。原型 `:root` 的 32 个变量中另 11 个非颜色变量由附录 B 覆盖。身份色 11 条见附录 A.1。

**提取正则**（期望值侧；v0.3 起放入 fenced code block，避免行内 code span 被反引号切断；**只解析本附录的 Markdown 表格行**）：

```js
const ROW = /^\|\s*(\d+)\s*\|\s*`(--[\w-]+)`\s*\|\s*`([^`]+)`\s*\|\s*$/gm;
```

> 行尾用 `\s*$` 允许行尾空白，与上一轮实际校验脚本一致。v0.2 把该正则写在行内 code span 中，反引号导致 Markdown 断裂、照抄拿不到完整表达式（P1 #11）。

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
| 23 | `--accent-strong-hover` | `#9A3412` |
| 24 | `--scrim` | `rgba(28,26,23,.36)` |
| 25 | `--consensus-label` | `#E9A88E` |
| 26 | `--consensus-meta` | `#C9C1B7` |


**比对方式**（CODE 阶段一次性执行 `node scripts/check-tokens.mjs`，不需常驻进程）：按 V2 的四条断言执行——① **先按 `^## 附录 B` 行首标题到文件末切出 `sectionB`，`BROW` 只作用于 `sectionB`**（正文里出现的同名字面串不作定位依据）；用 `ROW` 解析附录 A（26 条）、`IDROW` 解析附录 A.1（11 条）、`BROW` 四列表 + `EXPECT` 拆分第 4 列解析 `sectionB`（18 项）得到**期望值**，并先做**文档自检**：三组编号各自连续 1..26 / 1..11 / 1..18、每行至少 1 个 span，任一不符即判 V2 不通过；② 用 **CSS 正则**解析 `tokens.scss` 的 `:root`、从 `domain/registry.js` 读取角色 / 子 Agent 色表得到**实际值**；③ 按变量名 / 身份 ID 逐项断言相等且编号连续，对附录 B 的「集合」项目做 `实际值 ⊆ 允许集合` 的**越界断言**（不做集合相等）；④ 断言 `tokens-vars.scss` 不含 `:root`、`global.scss` 只 `@use './tokens.scss'` 一次、`element-overrides.scss` 只映射 `--el-*`。任一项失败即判 V2 不通过。

---

### 附录 A.1 · 可机检身份色清单（11 条）`【实例】`（v0.4 新增）

> 判据 V2 的第二组期望值：身份色不是 CSS 变量，实际值来自 `domain/registry.js` 中 `ROLES` / `AGENTS` 常量的色值字段，按 `(类别, ID)` 求交逐项断言；白字实测 **5.02–7.88:1 全部达 AA**（见 2.1 / V5），本表只比色值、不重复算对比度。复合 ID 用 `类别:ID` 避免角色与子 Agent 的 `eng` / `legal` / `data` 重名，同时让 `IDROW` 只匹配本表、**不会误吃附录 A 的 `--*` token 行**。

```js
const IDROW = /^\|\s*(\d+)\s*\|\s*`((?:role|agent):[a-z]+)`\s*\|\s*`(#[0-9A-Fa-f]{6})`\s*\|\s*$/gm;
```

| # | 身份 ID（类别:ID） | 期望色值 |
|---|---|---|
| 1 | `role:pm` | `#C2410C` |
| 2 | `role:eng` | `#0F766E` |
| 3 | `role:review` | `#B45309` |
| 4 | `role:legal` | `#9D174D` |
| 5 | `role:design` | `#5B4B8A` |
| 6 | `role:data` | `#1E6091` |
| 7 | `agent:research` | `#1E6091` |
| 8 | `agent:eng` | `#0F766E` |
| 9 | `agent:legal` | `#9D174D` |
| 10 | `agent:content` | `#B45309` |
| 11 | `agent:data` | `#5B4B8A` |

---

## 附录 B · 可机检非颜色 Token 清单 `【实例】`（v0.3 新增，v0.4 补比对口径，v0.5 补 `BROW` / `EXPECT` 契约，v0.6 收紧正则并补段落界定）

> 判据 V2 的第二半：v0.2 把字阶 / 间距 / 圆角 / 阴影写成「按冻结集合人工核对」，无期望值、不可机检。本表补齐 18 项期望值，由 `scripts/check-tokens.mjs` 与附录 A / A.1 同一次执行断言。

**提取正则与期望值拆分口径（v0.5 补，v0.6 收紧正则并补段落界定）**：附录 B 是**四列表**（`# / 类别 / 项目 / 期望值`），不是三列表。`BROW` 捕获第 4 列整格（含反引号外的单位与注释），`EXPECT` 再从该格取出全部 code span（第 12 行有 2 个）。三个正则都**只解析 Markdown 表格行，不读 CSS**。

**段落界定规则 `【基线】`（v0.6，P0-1 收口）**：`BROW` 第 4 组是宽松 `(.+?)`，**不具备 `ROW` / `IDROW` 靠严格列格式天然隔离的能力**，不能拿它扫全文。`check-tokens.mjs` 须先用行首正则 `/^## 附录 B/m` 定位**唯一的二级标题行**（正文中出现的 `## 附录 B` 字面串不作定位依据），从该行到文件末（或下一个 `^## ` 标题前）切出 `sectionB`，**`BROW` 只作用于 `sectionB`**；`ROW` / `IDROW` 因第 2 / 3 组格式严格可扫全文。同时把 `BROW` 的 4 处 `\s*` 收紧为 `[ \t]*`——`\s` 在 `re.M` 下会吞掉换行符，旧写法扫全文实测得 **36 项**、编号跳号（`1,3,5…25` + `1,3,5,7,9` + `1..18`），收紧后全文恰好 **18 项**、编号连续 1..18。两道防线同时生效，任一实现只取其一也能通过。

**文档自检（v0.6，回归用例）**：脚本进入断言前，先用**本文 `design.md` 自身**跑一遍三组正则——`ROW` 扫全文应得 26 条、`IDROW` 扫全文应得 11 条、`BROW` 扫 `sectionB` 应得 18 行；三组编号各自连续（1..26 / 1..11 / 1..18）、每行至少 1 个 span，**任一不符即判 V2 不通过**。任何标记为「可机检」的条款，交付前必须用它自己的文档做一次输入验证，避免「正则与文档表格漂移」再次变成阻塞。

```js
const BROW = /^\|[ \t]*(\d+)[ \t]*\|[ \t]*([^|]+?)[ \t]*\|[ \t]*([^|]+?)[ \t]*\|[ \t]*(.+?)[ \t]*\|[ \t]*$/gm;
const EXPECT = /`([^`]+)`/g;
```

**期望值列的拆分口径 `【基线】`**（`scripts/check-tokens.mjs` 唯一遵循，不得由实现者自行发明解析方式）：

- 每个 code span 按 `/` 拆成允许值数组，逐项剥离 `px` / `s` / `%` 单位后归一为数值或字符串；
- `a–b` 形式（第 17 行 `0.18–0.22s`）展开为区间 `[min,max]`，实现值落在区间内即通过；第 17 行其余 `0.45s / 0.22s / 1.2s` 按离散允许值处理；
- 字族串（第 1–3 行）、阴影串（第 13–15 行）、`cubic-bezier(...)`（第 16 行）为**整体字符串**，按变量名与 `tokens.scss` 的 `:root` 逐字比对，不参与 `⊆`；
- 「项目」列含 `--*` 变量名时按变量名逐值比对；其余不含变量名的「集合」项目，用拆分后的数组作为**允许集合**做 `实际值 ⊆ 允许集合` 越界断言（不做集合相等）。
- **第 5–7 行是有序位置映射项（v0.6 补）**：基础正文 / 行高、标题 / ≤640 标题、达成度数字，按 `EXPECT` 提取的 span **顺序逐项相等**比对，**不做集合 `⊆` 判定**——第 6 行把 `25px` 与 `21px` 对调即判失败；第 5 行的 `1.6` 是无单位行高倍数，归一为数值比较。

| # | 类别 | 项目（见 2.2 / 2.3） | 期望值 |
|---|---|---|---|
| 1 | 字族 | `--sans` | `-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif` |
| 2 | 字族 | `--serif` | `"Noto Serif SC", "Songti SC", "STSong", Georgia, serif` |
| 3 | 字族 | `--mono` | `ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` |
| 4 | 字号 | 允许字号集合 | `10 / 10.5 / 11 / 11.5 / 12 / 12.5 / 13 / 13.5 / 14 / 14.5 / 19 / 21 / 22 / 25 / 44` px |
| 5 | 字号 | 基础正文 / 行高 | `14px / 1.6` |
| 6 | 字号 | 标题 / ≤640 标题 | `25px / 21px` |
| 7 | 字号 | 达成度数字 | `44px` |
| 8 | 字重 | 允许字重集合 | `400 / 600 / 650 / 700 / 800 / 900` |
| 9 | 间距 | 主阶 `--s1..--s8` | `4 / 8 / 12 / 16 / 20 / 24 / 32 / 48` px |
| 10 | 间距 | 兼容别名集合 | `5 / 6 / 7 / 9 / 10 / 11 / 13 / 14 / 18 / 22 / 26 / 64` px（禁止新增） |
| 11 | 圆角 | `--r-sm / --r-md / --r-lg / --r-full` | `7 / 10 / 14 / 9999` px |
| 12 | 圆角 | 兼容别名集合 | `3 / 4 / 5 / 6 / 8 / 16 / 20` px + `50%` |
| 13 | 阴影 | `--sh-sm` | `0 1px 2px rgba(28,26,23,.05)` |
| 14 | 阴影 | `--sh-md` | `0 8px 22px -14px rgba(28,26,23,.22)` |
| 15 | 阴影 | `--sh-lg` | `0 24px 56px -26px rgba(28,26,23,.28)` |
| 16 | 缓动 | `--ease` | `cubic-bezier(.22,1,.36,1)` |
| 17 | 过渡 | 交互 / 进度条 / toast / 脉冲 | `0.18–0.22s / 0.45s / 0.22s / 1.2s` |
| 18 | 固定尺寸 | `--top-h` | `56px` |

> **比对口径（v0.4）**：带 `--` 的项目按变量名与 `tokens.scss` 的 `:root` 逐值比对；不带变量名的「集合」项目只做**越界断言**——脚本从 `tokens.scss` 的 `:root`、`tokens-vars.scss` 的 `$*` 与组件样式中提取实际出现的字号 / 字重 / 间距 / 圆角 / 阴影 / 过渡数值，断言 `实际值 ⊆ 允许集合`，**不做集合相等**（实现里未用到某个允许值不算失败，避免确定性假失败）。第 9 行 `--s1..--s8` 与第 11 行 `--r-full` 是**工程化新增 / 组织级基线 token**，原型 `:root` 无同名变量：实现中若以字面值或 SCSS `$*` 表达，脚本只判数值是否落在允许集合内，不要求同名变量存在。第 17 行交互过渡是区间值，断言落在 `[0.18, 0.22]` 秒内即可。第 4 列的结构化提取与拆分一律以本节开头的 `BROW` / `EXPECT` 为准；**第 5–7 行按上述「有序位置映射项」逐项相等比对，不走 `⊆`**；`BROW` 的作用域与文档自检以「段落界定规则」为准。
