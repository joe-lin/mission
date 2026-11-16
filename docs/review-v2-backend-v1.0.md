# 评审报告 · mission v2 第 9 节（后端服务架构）独立评审

- **评审人角色**：用户体验研究员（UX Researcher）—— 门禁 03 指定评审人
- **评审对象**：`A-PLAN.md` 9.1–9.6 全节 + 已落地的 `backend/` 骨架（21 文件）+ 9.5 十项决策记录
- **评审方法**：文档精读 + 骨架实读对齐 + 用户体验视角审查（用户旅程 / 边界与异常态 / 无障碍与包容性 / 错误上抛 / 研究决策支撑）
- **评审日期**：2026-11-11
- **独立性声明**：本评审由同一工作会话内被指定为「用户体验研究员」角色执行，属**角色内独立审查**，非跨会话独立人审。结论仅供 Joe 决策参考；按门禁 03 原意「不由本会话自评自审」，正式签署前建议再由一位未参与 A-PLAN 撰写的独立人复核。本节不自证关闭，状态以 Joe 人审为准。

---

## 1. 一致性检查（plan ↔ 骨架）

> 结论：**infra / models 层对齐度高**；**API / seed / 迁移产物层零落地**。

| 核验项 | A-PLAN 9.3 要求 | 骨架实际 | 结论 |
|---|---|---|---|
| 11 表 1:1 | 9.3.1 `models/` 下 11 个同名 `.py` | `models/` 实际 11 个 model py + `__init__.py` | ✅ 一致 |
| 显式 import 全部 11 model | 9.3.5 / B04 | `models/__init__.py:48-58` 显式 import 全部 11 个 | ✅ 一致 |
| 索引命名键 `ix` | 9.3.3 ⑦ 对齐 SQLAlchemy 2.0 标准键 | `NAMING_CONVENTION["ix"]` 已用标准键（注释点名参考项目写 `idx` 已纠正） | ✅ 一致 |
| alembic 补强项 | 9.3.3 `render_as_batch` / `compare_type` / `compare_server_default` 两处都补 | `alembic/env.py` offline + online 两处均传三项 | ✅ 一致 |
| CHECK 显式命名 | 9.3.3 / 9.3.5 | `mission.py` 全部 `CheckConstraint(name=...)`，含 `stage<=max_stage`、`exec_step 0–8`、布尔标志组 | ✅ 一致 |
| 外键级联 + PRAGMA | 9.3.5 | `models/__init__.py` connect listener 开 `foreign_keys=ON` + `journal_mode=WAL` | ✅ 一致 |
| 每请求一 session | B02 | `dependencies.py` `get_session()` 用 `AsyncSessionFactory()` 上下文 | ✅ 一致 |
| DB 落 `backend/` | 9.5 ⑤ | `settings/__init__.py` 默认 `backend/mission.db` + WAL | ✅ 一致 |
| B06–B13 API 层 | 9.2 全节 | **`routers/` `schemas/` `services/` `app/` `db/seed.py` 全不存在** | ❌ 零落地 |
| `alembic/versions/` 初始迁移 | B03 | **仅 `.gitkeep`，11 表从未 `autogenerate` 生成，DB 从未建** | ❌ 未执行 |
| `db/seed.py` 事实基线 | B05 | **不存在** | ❌ 未落地 |
| F01–F09 前端增量 | 9.1.2 | 全部依赖 B06–B13，因 API 层缺失无法启动 | ❌ 连带阻塞 |

**小结**：已落地的 B01–B05 infra 与 9.3 规范高度一致，质量可信；但 v2 的**用户价值完全在 B06–B13 + B05**，而这层是空的。目前骨架是一个「能定义数据、不能读写数据、没有任何端点、没有种子数据」的后端。

---

## 2. UX 视角发现（按严重度）

### P0 · 阻断用户价值（必须处置才能谈立项）

**P0-1　v2 当前无法交付任何用户可感知的功能**
- 数据模型就绪，但无 API（B06–B13）、无 seed（B05）、无迁移产物（B03 未跑）。用户侧（前端 F01–F09）拿不到任何服务端能力。
- **UX 含义**：在 B06–B13 落地前，v2 对终端用户是「零增量」。立项评审若只看数据模型完备度会高估可用性。
- 建议：立项前明确「v2 首批可交付的用户价值切片」= 至少 B03+B05+B06+B07 跑通「单议题可持久化读写 + 刷新对账」，否则不应视为可上线能力。

**P0-2　全程零用户研究证据，v2 建立在未经验证的「事实基线」上**
- 9.3.4 / 9.5 / 第 6 节反复引用 `prd.md` 第 2 节「事实基线」（¥20,000 / 14 天 / 5 个 Agent / 8 步执行 / 14 步自动链等），但**全文档未引用任何用户访谈、可用性测试、行为数据或市场验证**来支撑这些基线。
- **UX 含义**：作为 UX 研究员，最大的风险不是字段设计，而是「我们要服务的用户到底是谁、他们的真实任务和痛点是否被验证过」这一前提未建立。后端工程一旦开工，沉没成本会锁死未验证的假设。
- 建议：**在批准 v2 立项前，补一轮轻量用户研究**（5–8 名目标用户半结构化访谈 + 现有原型可用性测试），确认议题编排的 5 阶段心智模型、Gate 2 授权心智、D1/D2/D4 真实需求。未做这一步即立项，属「assumption-based design」，与本研究员的「用数据验证设计决策」原则冲突。

### P1 · 显著 UX 风险（立项后必须带方案）

**P1-1　事件流时钟契约（09:02 起每条约 +1 分钟）未被后端强制**
- 9.3.4 C 组 `event_log.tm` 为 `Text NN`，`mission.clock` 默认 542（=09:02）。F05 / B09 要求「时钟从 09:02 起每条 +1 分钟」的**展示口径不变**。
- **风险**：`event_log` 另有 `created_at` 真实时间戳；若 B09 / B05 用 `created_at` 填充 `tm`，事件流会显示真实wall-clock 而非叙事时钟，直接破坏核心展示契约。模型中 `tm` 无任何约束保证它是 `clock + (seq-1)` 分钟。
- 建议：B09 写事件时必须按 `mission.clock` 推算 `tm`，并加应用层校验（或测试断言）；B11 补「`tm` 序列单调性」断言。

**P1-2　D4 / B10 真实副作用的用户授权 UX 未经可用性测试**
- B10 是「最高风险项」，依赖 F04 授权 UI + B09 审计 + B11 断言。这些 safeguard 在文档层存在，但**从未用真实用户验证「用户是否理解自己正在授权什么副作用」**。
- **UX 含义**：发布 / 通知 / 外部 API 调用是产品中最危险的时刻。授权界面若信息不充分或撤销路径不显眼，会导致用户在不知情下触发真实副作用。
- 建议：B10 的单独 ADR + Joe 签字之外，要求 F04 授权 UI 走一轮专项可用性测试（含「撤销后状态恢复」可发现性），作为 B10 放行前置。

**P1-3　并发编辑无乐观锁 / 冲突提示（协作场景 UX 风险）**
- 9.4 显式将「多实例 / 并发写」列为非目标（单进程 + WAL）。但 `actor_ref` 为会话级匿名标识，暗示多会话可能共存于同一 mission。
- **风险**：两个会话同时编辑同一议题，WAL 下写入串行化但无冲突提示，后写覆盖前写且用户无感知。对「议题编排」这类协作场景是体验隐患。
- 建议：若 v2 仅单人单会话，在 9.4 补一句「单用户单会话为前提」消除歧义；若需协作，补乐观锁（`updated_at` 版本号）或编辑冲突提示，列为 v2.x 候选。

**P1-4　JSON 字段仅 `Text` 无校验约束**
- 9.3.4 明确「JSON 用 Text + JSON 校验」，但骨架中 `roles_json` / `deps_json` / `upd_json` / `before_json` / `after_json` / `extra_json` 均为裸 `Text`，无 JSON 格式校验（无 CHECK、无 validator、无入库前解析）。
- **UX 含义**：畸形 JSON 入库后会在前端解析失败，表现为「数据加载白屏 / 某卡死」，属难定位的体验 bug。
- 建议：B04 model 层加 JSON 校验（Pydantic `field_validator` 或 CHECK `json_valid()`），或 schema 层强制解析。

### P2 · 改进项（不阻断，建议纳入）

- **P2-1　无障碍 / 包容性设计在 v2 全节零提及**。本研究员默认要求包含无障碍研究。v2 数据层虽以逻辑为主，但 `registry_item` 角色 / 立场枚举、`topic` 文案等会影响前端呈现；建议补一句「前端 v2 增量须沿用 v1 的对比度 / 键盘 / 焦点环既有规范」，并把「用户偏好（如 reduced-motion / 字号 / 语言）」作为 v2.x 字段候选记录。
- **P2-2　错误模型 `{code, message, retryable}`（F07 / B04）是良好 UX 决策**，让前端区分「可重试 / 改派 / 转人工」。建议 F07 落实时配套「retryable=false 时绝不显示重试按钮」的 UI 规则，避免误导。
- **P2-3　B07 每次刷新拉全量重组（mission/plan_item/task_runtime/event_log）**，在长任务 / 大事件流下存在延迟 UX 风险。建议 B07 评估增量拉取或缓存，并设加载态。
- **P2-4　`audit_log` append-only 仅靠应用层 + B11 断言（9.3.5）**，多实例时 DB 级强制缺失（9.5 ⑨ 已记录）。单进程下可接受，建议审计追踪需求明确后评估 DB 级约束。

---

## 3. 对齐核验明细（plan vs 骨架，字段级抽检）

**`models/mission.py` ↔ 9.3.4 A 组**
- 字段集合完全覆盖：`id/topic/budget/deadline/forbid/roles_json/stage/max_stage/clock/exec_step/seq/` 7 个布尔标志 / `auto_steps/created_at/updated_at` ✅
- CHECK：`stage 1–5`、`max_stage 1–5`、`stage<=max_stage`、`exec_step 0–8`、布尔标志组 `IN (0,1)` 全部显式命名 ✅
- 唯一偏差：`seq` 9.3.4 仅写「Int NN」未定默认，骨架 `default=1`，属合理补全，非冲突。

**`models/__init__.py` ↔ 9.3.5**
- `NAMING_CONVENTION` 五类键齐全，且 `ix` 用标准键 ✅
- 末尾 import 11 个 model 顺序与 9.3.1 表序一致 ✅
- WAL + foreign_keys PRAGMA 落 connect listener ✅

**`alembic/env.py` ↔ 9.3.3**
- offline / online 均传 `render_as_batch / compare_type / compare_server_default` ✅
- `target_metadata = Base.metadata`、`settings.DB_URI` 注入、`async_engine_from_config` + `NullPool` ✅

**缺口（非对齐问题，是未落地）**
- `alembic/versions/` 仅 `.gitkeep`：B03 的 `--autogenerate` 从未执行，11 表 + 约束未经真实建表验证。
- `db/seed.py` 不存在：B05 的「事实基线逐字入库」未实现，产品无初始内容。
- `routers/ schemas/ services/ app/` 不存在：B06–B13 全部未启动。

---

## 4. 判定

**维持「供评审草案 · 未批准 · 未排期」状态，不建议在此刻升 v0.9 或批准 v2 立项。**

理由（与门禁 02「维持草案，等评审后批」一致，本评审提供实证支撑）：
1. **P0-2（用户研究缺失）是立项前置级问题**——在验证用户需求前投入后端工程，违背「数据驱动、不靠假设设计」原则。
2. **P0-1（零用户可感知价值）** 说明当前骨架距「可上线能力」差距大，立项范围需先收敛到最小可交付切片。
3. infra / models 层质量良好，但**未被迁移与 seed 验证**，属于「设计可信、尚未实证」。

**升级 v0.9 / 批准立项的建议前置条件**（清除后回门禁 02 谈批准）：
- [ ] 补一轮轻量用户研究，输出 1 页用户洞察 + 需求验证结论（对应 P0-2）
- [ ] 跑通 B03 `autogenerate` + B05 seed，确认 11 表建表 / 种子数据 / upgrade-downgrade 往返全绿（对应 P0-1 实证）
- [ ] 定义 v2 首批用户价值切片（建议 B03+B05+B06+B07），写入第 9 节范围
- [ ] P1-1 / P1-4 在 B04–B09 实现时带方案（时钟契约校验、JSON 校验）
- [ ] D4/B10 单独 ADR + Joe 签字 + F04 授权 UI 可用性测试前置（P1-2）

---

## 5. 待办事项（建议分配）

| 事项 | 建议负责人 | 关联发现 | 优先级 |
|---|---|---|---|
| 补轻量用户研究（访谈 + 原型可用性测试） | 用户体验研究员 + 产品 | P0-2 | 最高 |
| 跑通 autogenerate + seed 验证 schema 可建 | 后端开发 | P0-1 | 高 |
| 收敛 v2 首批用户价值切片 | 产品 + 技术负责人 | P0-1 | 高 |
| 事件流时钟契约后端强制 + 断言 | 后端开发 | P1-1 | 中 |
| JSON 字段校验（model / schema 层） | 后端开发 | P1-4 | 中 |
| D4/B10 单独 ADR + 授权 UI 可用性测试 | 技术负责人 + UX | P1-2 | 中 |
| 并发编辑前提澄清 / 乐观锁候选 | 技术负责人 | P1-3 | 低 |
| 无障碍与包容性条款补入 v2 | UX + 设计 | P2-1 | 低 |

---

## 6. 变更记录与留痕

- 本评审**新建独立报告**，未修改 `A-PLAN.md`、三份基线、两份既有评审报告（review-v0.8 / review-A-PLAN-v1.0），不回写、不自证关闭。
- 评审结论以本文件 + 当日工作日志留痕；是否升 v0.9 由 Joe 在 P0 前置条件清除后决定。
- 独立性提示见文首声明：本评审为同会话角色内审查，正式签署建议另由独立人复核。

---

## 附录 A · 走法 C 地基验证 spike（实证 addendum，不改原判定）

> 本附录为 2026-11-12 Joe 选定「走法 C」（一次性 v2 地基验证 spike）的执行实证记录，**不修改本节任何原判定**：v2 仍维持「供评审草案·未批准·未排期」，原 P0-1/P0-2 与升级前置条件不变。

**范围边界（严守）**：仅动已建 B01–B05 的 model 层；**排除 B06–B13 API 层与 P1-2（B10 冻结 + 待拍板项 04）**。无真实用户，所有验证均不对生产数据产生副作用（测试行全部回滚）。

### A.1 代码层落地（3 道 P1 守卫）
- 新增 `backend/models/types.py`：`JSONText(TypeDecorator, impl=Text)` —— 写端 `json.loads` 校验，畸形 JSON 直接拒写（P1-4）。读端保持 str，不改变既有语义；DDL 仍是 TEXT，迁移无类型变更。
- 11 张表各加 `version INTEGER NOT NULL DEFAULT 1` + `CHECK(version>=1)`（P1-3 乐观锁列；更新冲突检测 `WHERE version=:expected → 409` 留 B06+ 服务层）。
- `event_log.tm` / `discussion_item.tm` 加 `CHECK(tm GLOB '[0-9][0-9]:[0-9][0-9]' AND tm <= '23:59')`（P1-1 时钟格式守卫，杜绝真实时间戳污染叙事展示）。
- 6 处 JSON 字段（`mission.roles_json`、`topic_template.roles_json`、`audit_log.before_json/after_json`、`exec_step.upd_json`、`plan_item.deps_json`、`registry_item.extra_json`）由裸 `Text` 改为 `JSONText`。

### A.2 迁移与建库实证（对应 P0-1 实证前置的一部分）
- `alembic revision --autogenerate` 生成首个迁移 `b6b92619cbcd_spike_p1_guards_version_clock_json.py`（11 表全建 + 上述约束；JSON 列 DDL 渲染为 `sa.Text()`）。
- `alembic upgrade head` 在 `backend/mission.db` 建成 **11 张业务表** + `alembic_version` 置 `b6b92619cbcd`。
- 静态核验：11×`version` 列、11×`ck_*_version`、2×`tm` 格式 CHECK、0 个 `alter`（JSON 列仍 TEXT）。

### A.3 三道守卫真实生效验证（`/tmp/spike_guard_test.py`，全部事务回滚、零残留）
| 用例 | 期望 | 结果 |
|---|---|---|
| C1 合法 Mission 入库 + version 默认 1 + 回填 | 成功 | PASS |
| C2 畸形 JSON 写入 | 被 JSONText 守卫拒绝 | PASS |
| C3 dict JSON 自动序列化落库 | 成功 | PASS |
| C4 真实时间戳 tm（'2026-11-12 10:00:00'） | 被 CK 拒绝 | PASS |
| C5 合法 HH:MM tm（'09:02'） | 成功 | PASS |
| C6 业务表残留行数 | 0（全部回滚） | PASS |

### A.4 仍待 B06+ 服务层闭环（非本次 scope）
- 时钟契约完整强制（tm = mission.clock + seq 单调派生）留 B06+ 服务层。
- 乐观锁冲突检测（`WHERE version=:expected → 409` + 冲突提示）留 B06+ 服务层。
- JSON 字段的 API 层 Pydantic 422 边界校验（model 层 JSONText 为兜底）留 B06+。
- P1-2（D4/B10 真实副作用授权 UX）**未进入本次执行**：绑定待拍板项 04（B10 ADR + Joe 签字）且属冻结的 B10 范围。

### A.5 处置建议
- 本次为 spike：迁移文件 `b6b92619cbcd` 建议**在 v2 正式立项时 squash**（避免探针迁移残留）。
- 原 P0-2（用户研究）仍搁置、无真实用户可反馈；原判定（维持草案）**不变**。
- B06–B13 仍未落地，v2 用户价值仍为零增量，批准立项仍以门禁 02/03 流程为准。
