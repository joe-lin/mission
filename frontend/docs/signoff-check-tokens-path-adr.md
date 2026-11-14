# check-tokens 路径基准方案 ② · ADR 签字登记

> **文档性质**：ADR 决策登记 + 签字授权记录，**不是对 `design.md` / `arch.md` 的修订**。
> **触发**：`A-PLAN.md:81`（T14 DoD）把 `scripts/check-tokens.mjs` 的路径基准写死为方案 ① `path.resolve(import.meta.dirname, '../docs/design.md')`，并规定「仅在 Joe 明确签字 + 另记 ADR 启用方案 ② 时才同步改用 `fileURLToPath`，两种写法择一、不得混用」；`design.md:439` / `arch.md:361` 同口径。
> **决策**：Joe 2026-11-13 21:31 明确拍板 **保留 `fileURLToPath`、启用方案 ②**，并授权本 ADR 登记与代签。
> **边界**：本 ADR 只解决 T14 的路径基准写法，不放宽 V2 四条断言、不改任何覆盖率阈值、不扩大任何流程豁免。

## 1. 背景与冲突

| 项 | 内容 |
|---|---|
| 基线要求（方案 ①） | `path.resolve(import.meta.dirname, '../docs/design.md')`，要求「不依赖 cwd」，且与 `design.md:439` / `arch.md:361` 逐字一致 |
| 工程现状 | `frontend/scripts/check-tokens.mjs` 使用 `path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')`，再拼 `docs/design.md` |
| 运行时事实 | `import.meta.dirname` 需 Node ≥ 20.11；`frontend/package.json:35` 声明 `engines.node >= 18`。当前环境 `node -v` = **v22.22.2**，两种写法均可运行 |
| 偏离性质 | 上一轮为兼容 Node 18 直接改用方案 ②，**未走签字 + ADR**，构成 `A-PLAN:81` 与 T16 的口径偏离；功能等价（实测 `PASS=74 / FAIL=0`，同样不依赖 cwd） |

## 2. 选项与取舍

| 方案 | 做法 | 代价 |
|---|---|---|
| ① 回到基线 | 脚本改回 `import.meta.dirname` | Node 18 直接报错；须把 `engines` 提到 `>=20.11`，牺牲已声明的兼容范围 |
| ② **保留 `fileURLToPath`（选中）** | 脚本不动，补签字 + 本 ADR | 三处基线正文仍写方案 ①，需登记执行口径例外；下次升版同步文字 |
| ③ 不改不登记 | — | T16「路径写法逐字一致」自查判不通过，`A-PLAN:144` 关闭口径不成立 |

**选择理由**：两种写法在唯一实质判据「不依赖 cwd」上等价；方案 ② 保住 `engines >=18` 的兼容声明且零源码改动，改动面最小。

## 3. 决策（逐条可执行）

1. `frontend/scripts/check-tokens.mjs` **保留** `fileURLToPath(import.meta.url)` 路径基准，方案 ② 自本 ADR 起生效，不再回退方案 ①。
2. `A-PLAN.md:81` / `design.md:439` / `arch.md:361` 正文文字**本次不改动**（避免推高前部行号、不擅自修改已批准的三份基线）；其执行口径以本 ADR 为准，视为已登记例外。
3. T16 提交前自查中的「路径写法 ↔ `design.md` / `arch.md` 逐字一致」项，**按本 ADR 判定为满足**，不再按字面比对；T16 自查记录须可指认本 ADR 文件名。
4. 待下次三份基线升版时，同步把上述三处文字改为方案 ②，并同步 `A-PLAN:81` 的 DoD 措辞；一并修正 `design.md:438` → 实际 `439` 的行号引用（属 T16 的 P2 #4「全文扫 `v0\.N` 与头部跨文档引用同版」范畴）。
5. 本 ADR **不放宽** V2 四条断言、三组正则文档自检（`ROW` / `IDROW` / `BROW + EXPECT`）、`vitest.config.js` 四项 100% 覆盖率阈值，也不改动 `design.md` 附录 A / A.1 / B 的任何数值。

## 4. 影响面

| 对象 | 影响 |
|---|---|
| `frontend/scripts/check-tokens.mjs` | 无代码改动；复跑 `PASS=74 / FAIL=0` |
| `frontend/package.json` | `engines.node` 由 `>=18` 收紧至 `>=20.11`（处置检测意见①「失真」，见 §6）；direct deps major 升级见 B-② 升级清单 |
| `prd.md` / `design.md` / `arch.md` | 本次零改动；仅登记执行口径例外 |
| `A-PLAN.md` | 文末追加本决策登记与同批拍板事项 |
| 验收门禁 | V2 仍须由 Joe 在原生终端正式执行一次 `npm run check:tokens`；`npm install` 未执行的事实不变 |

## 5. 签字区

| 角色 | 结论 | 签署 | 日期 |
|---|---|---|---|
| 决策人 · 技术负责人 | **批准启用方案 ②**，授权代签登记 | Joe（2026-11-13 21:31 会话指令：「保留 fileURLToPath，由你签字 + ADR 登记方案」） | 2026-11-13 |
| 代签 / 登记 | 按试点期代签口径（`A-PLAN.md §0.2`）代行决策登记，**不代行最终验收判定** | UI Designer | 2026-11-13 |
| v1 交付验收结论 | ☐ 未签（判定权仍归 Joe，签字位见 `acceptance-v1-frontend.md` §7） | — | — |

## 6. 检测意见①处置（2026-11-14 · 随 B 任务启动）

- **失真根因**：原 `engines.node >=18` 与真实依赖树/工具链现实不符——本 ADR 第 1 节已确认 `import.meta.dirname` 需 Node ≥ 20.11，且传递依赖（nopt/abbrev）要求 `^22.22.2 || ^24.15.0 || >=26.0.0`。`>=18` 属低报。
- **处置**：`frontend/package.json` 的 `engines.node` 由 `>=18` 收紧至 `>=20.11`，与 `review-A-PLAN-v1.0.md` P1-3 默认决策一致；脚本维持 `fileURLToPath`（在 ≥20.11 下正常工作，零源码改动）。
- **EBADENGINE 与本次改动无关**：该警告来自传递依赖 `nopt@10`/`abbrev@5` 各自的 `engines` 约束，Joe 本机 `v24.12.0` 落在空隙（`^22.22.2 || ^24.15.0 || >=26.0.0`）。改本项目 `engines` 不消除该警告；环境侧须将本机 Node 对齐至 `>=24.15.0` 或 `22.22.2`（属环境动作，非代码改动）。
- **影响面**：仅声明值收紧，不改变运行时行为，不构成范围决策放宽，无需重新签字。

> 按 `prd.md:329` 四大权责：本 ADR 只登记 Joe 已给出的范围决策，AI 不自行放宽闸门、不自行新增业务能力、不自行登记或扩大流程豁免；`review-v0.9.md` 等历史评审证据不因本 ADR 改写。
