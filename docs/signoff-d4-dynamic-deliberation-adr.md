# D4 决策 ADR · 动态议事接入真实 Agent / LLM 服务（已生效 · §4 已实施）

> **文档性质**：ADR（**2026-11-15 Joe 四项逐项签字通过，已生效**）。本稿是 `prd.md:53` / `arch.md:30` / ADR-006 要求的「显式重评复杂度档位并另开 ADR」的产物。签字结论见 §6，档位 B 例外清单与豁免边界见 §7。**④ A 的实施前置（鉴权简报 ①–③ 签字 `①C / ②A / ③A`）已闭环，§4 已于 2026-11-15 落地**，实施登记见 §8 与 `A-PLAN.md` 文末。
> **启动依据**：Joe 2026-11-15 明确指令「2.做动态议事，真正调用后台服务接口生成。而且智能体 `agent_factory.py` 里已经有对应的智能体角色，每个角色的发言也应该有调用真实接口」。
> **判定权**：归 Joe。本稿由 AI 协助起草，只提供证据、选项、影响与建议；**不自证放行、不自行放宽闸门、不自行新增业务能力、不自行修改 Out of Scope、不自行登记流程豁免**（`prd.md:329`、`acceptance-v1-frontend.md:157`）。
> **日期**：2026-11-15。

---

## 1. 为什么必须先有这份 ADR（阻断证据）

本次需求命中项目里被明确定义为 **D4** 的决策，不是普通开发任务：

| 条款 | 原文要点 |
|---|---|
| `prd.md:44` | Out of Scope 1：「**不接真实多智能体后端 / LLM / 任务执行服务**。v1 的「子 Agent」是前端状态机内的模拟执行器，数据来自本地 fixture」 |
| `prd.md:170` | 验收用例：「召集了 6 位角色…讨论正文**仍是同一组 4 条**（**v1 不做动态生成，见 Out of Scope 1**）」 |
| `prd.md:53` | D4：「是否接真实 Agent 执行后端 / LLM 服务，**默认不做**；若开启必须**显式重评复杂度档位并另开 ADR，不得由 D1 顺带引入**。**四项均需 Joe 逐项签字**后才进入 PLAN」 |
| `arch.md:30` | 「需**显式重评档位**并另开 ADR，**不得顺手加服务层把档 2 撑成档 4**」 |
| `arch.md:310` | ADR-006：「v1 不接真实 Agent 执行后端（**D4 默认否**）…**D4 签字通过才升级**；D1 只读模板接口与此无关」 |
| `A-PLAN.md:41-42` | 「不改 `prd.md` / `design.md` / `arch.md` 的任何契约、事实基线、红线与附录表格」「**不引入**…真实 Agent 后端 / LLM 服务」 |
| `A-PLAN.md:225` | 「不新增业务能力、不改写任何逐字原文」 |
| `A-PLAN.md:439-450` | 9.4 Non-goals：不建前端状态快照表 / 不改动 v1 的 21 个 `.vue` 集合 / 不在 SQLite 或前端 `.env` 存密钥 / 不装依赖、不起常驻进程 |

同时，V8 门禁把演示剧本逐字锁死：`fixtures.js:2-3`「prd.md 第 2 节事实基线，逐字保留」，`frontend/tests/fixtures.spec.js` 37 条逐字断言，`backend/tests/test_fixtures_seed_contract.py:72-83` 跨语言比对 4 条发言，`design.md:346` 指定 V8 执行者。`A-PLAN.md:80` 规定 V8 全绿才能进交付验收。

**结论**：Joe 的指令是启动 D4 的授权，但档位重评、另开 ADR 与逐项签字仍是前置。本稿即用于闭环该前置。

---

## 2. 档位重评（`arch.md:30` 要求）

| 档位 | 判据（`arch.md:25-28`） | 现状 |
|---|---|---|
| 2 多文件模块化 | 单页、无后端、5 阶段状态机、21 个 `.vue` | ✅ v1 当前 |
| 4 云原生全栈 | 接后端、持久化、多租户 | ❌ 当前明确排除 |

接入动态议事后会新增：真实 LLM 出域调用、服务端生成内容、前端消费动态数据、逐角色独立审计。虽然不引入多租户，但已越过「无后端 / 无真实副作用」的档 2 边界。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | 显式升档 4，全面重评技术栈与验收 | 诚实但代价最大，等于重开 v2 立项 |
| B | **保持档 2，登记「受限例外」**：仅本机 / 可信网络、只读生成、`tools=[]`、无发布通知、审计只 INSERT，与 B10「受限放行」同口径 | 不隐含升档，但须在 ADR 里逐条列明例外与失效条件 |
| C | 本地确定性插值（按 topic 替换模板占位符），不调真实接口 | 不满足 Joe「真正调用后台服务接口」的要求 |

**产品建议：B**。理由：与 `signoff-b10-landing-adr.md` §7.3 的受限放行边界一致，且不触碰 ADR-012 的 11 张固定表。

---

## 3. 逐项决策（4 项，各附签字位）

### ① 授权位置（**本次最大冲突，必须先定**）

动态议事发生在 **Stage 01→02**，而 B10 的真实调用闸门 `guard.check()`（`backend/agent/runtime/guard.py:72-138`）要求：`AGENT_LIVE_ENABLED`、`scope=llm` 逐项显式授权、`mission.gate_done == 1`、最近一条 `gate_approval.decision == 'approved'`、`approval_ref` 绑定该行 id。**Gate 2 在 Stage 04 才出现**（14 步链），Stage 02 时这些前置全部不成立。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | **新增议事专用授权**：Stage 01→02 前显式授权一次，`scope` 扩 `deliberation`，逐角色复用该授权引用 | 需扩 `schemas/agent_run.py:12` 的 `Scope` Literal、`contracts.py` 的 `SideEffect`、B09 端点与 `describe()` 登记；不改 ADR-012 表结构 |
| B | 把 Gate 2 前移到 Stage 02 | 破坏 14 步自动链、EXEC_STEPS 8 条日志与全部验收基线，拒绝 |
| C | 议事默认 `dry_run`，仅 Joe 手动切 live | 不满足「真正调用真实接口」；且 live 时仍缺 Gate 2 基线，等于留一个走不通的开关 |

**产品建议：A**。它保留「授权不连带」（`contracts.py:9-10`）与逐次审计，且不动 11 张表。

**签字位**：选项 `A / B / C` ______；授权触发点（Stage 01 提交前 / 召集议事弹层 / 其他）____________；Joe ______ 日期 ______

---

### ② 角色调用方式（回应 Joe「`agent_factory.py` 里已有角色」）

`backend/agent/agent_factory.py` 确实有 7 个专家角色（`:114-120`）：`productor / data_analyst / counsel / engineer / reviewer / ui_designer / researcher`，另有 3 个 PRD/UI 工作流角色（`:126-159`），共 **10 个模块级全局 Agent**。与前端 `registry.js:8-15` 的 6 位角色可一一映射：

| 前端 `ROLES` | `agent_factory.py` | Prompt 文本 |
|---|---|---|
| `pm` | `productor` 产品专家 | `load_product_expert_prompt()` |
| `eng` | `engineer` 工程师 | `load_senior_engineer_prompt()` |
| `review` | `reviewer` 评审员 | `load_senior_reviewer_prompt()` |
| `legal` | `counsel` 法务 | `load_senior_counsel_prompt()` |
| `design` | `ui_designer` UI 设计师 | `load_ui_designer_prompt()` |
| `data` | `data_analyst` 数据分析师 | `load_data_analyst_prompt()` |
| —（无对应） | `researcher` 行业研究员 | `load_researcher_prompt()` |

**但不能直接 import 该模块**。`runner.py:4-6` 明确记载：它在 import 期就会加载 `publish_wechat_oa` / `rag_summarize` 并构造挂了联网与发布工具的全局 Agent，「即便本次 `tools=[]` 也已产生未授权副作用」。具体：`agent_factory.py:29` → `llm/factory.py:116-144` 模块级构造 4 个模型客户端；`:34` → `tools/agent_tools.py:12` 模块级 `RagSummarizeService()` 加载向量库；`:114-120` 10 个 Agent 挂 `web_search`（联网）与 `publish_wechat_oa`（发布）；`agent_pm_ui.py:100-117` 更是 import 即联网 + 落盘。B10 因此**刻意不 import 它**（`service.py:65-67` 的 `call_chain` 明确登记）。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | **只复用 `prompts/*.txt` 的 7 份角色指令文本**（`utils/prompt_loader.py` 纯文本读取、无副作用），真实调用统一走 `LLMService.invoke(LIVE)`；每位发言 = 一次独立 `RunSpec(agent_name=...)`，独立 `run_id` / 独立 `scope` / 独立审计 | 满足「每个角色调用真实接口」，且完全落在 B10 已登记的调用链内 |
| B | 直接 `import agent.agent_factory` 后调 `productor.run()` | 违反 `runner.py:4-6`、`A-PLAN.md:826`；会产生未授权联网 / 发布副作用，拒绝 |
| C | 新增一条独立 LLM 调用链 | 绕过 `guard.check()` 与审计，拒绝 |

**产品建议：A**。另需决定：第 7 个 `researcher` 是否纳入（前端只有 6 位角色），以及是否新增 `AGENT_LLM_*` 之外的议事专用超时 / 字数上限。

**签字位**：选项 `A / B / C` ______；`researcher` 是否纳入 `是 / 否` ______；单角色字数 / 超时上限 ____________；Joe ______ 日期 ______

---

### ③ 事实基线 / V8 门禁处置

`fixtures.js` 的 `DISCUSSION` / `CONSENSUS`、后端 `seed.py:146-202` 的 4 条发言 + 1 条共识，都是逐字锁定的事实基线。

| 选项 | 内容 | 影响 |
|---|---|---|
| A | 授权改写三份基线正文（Out of Scope 1、`prd.md:170` 验收用例、`design.md:346` V8 判据） | 范围大，会连锁改动评审报告引用行号 |
| B | **不改基线正文**：常量与 seed 保留为「离线降级基线」，37 条逐字断言与 V8 门禁继续绿；在 `A-PLAN.md` 文末登记「动态议事为签名后的增量能力，原型剧本降级为断网 / 失败回落路径」 | 基线零漂移；但 `prd.md:170`「召集 6 位角色仍是同一组 4 条」在动态模式下不再成立，须由 Joe 明确豁免该用例 |
| C | 删除 fixtures | 破坏 V8，拒绝 |

**产品建议：B**，但必须由 Joe 明确签字豁免 `prd.md:170` 在动态模式下的适用性——AI 不得自行登记该豁免。

**签字位**：选项 `A / B / C` ______；是否豁免 `prd.md:170` 动态模式 `是 / 否` ______；Joe ______ 日期 ______

---

### ④ 副作用 / 出域 / 鉴权边界

沿用 B10 开闸后仍生效的限制（`signoff-b10-landing-adr.md` §7.3）作为**下限**：

- 只读 `tools=[]`，禁止 `publish` / `notify`（`guard.py:131-135` 显式拒绝）；审计只 INSERT；密钥只从 `settings` / `backend/.env` 读，不落库、不进前端、异常文案经 `_scrub()`。
- `AGENT_RUN_TOKEN` 当前为空、**鉴权 5 项子决策未拍板**（`brief-b10-authentication.md` 待签）→ 本能力**仅适用本机 / 可信网络**；非可信网络部署前须完成 5 项拍板 + 独立评审 + 配置凭证。
- 新增 `deliberation` scope 后须同步更新 `LLMService.describe()` 与 `runner.describe()` 的 `call_chain` / `readonly` / `non_goals` 登记（它们是授权核对项）。

| 选项 | 内容 |
|---|---|
| A | 接受上述全部限制，且**先签鉴权简报 ①–③ 再实施动态议事** |
| B | 接受限制，但允许与鉴权拍板并行实施 |
| C | 不加限制（拒绝：`prd.md:45` 合规底线） |

**产品建议：A**（顺序更安全，避免把未拍板的鉴权决策变成既成事实）。

**签字位**：选项 `A / B / C` ______；Joe ______ 日期 ______

---

## 4. 签字后的实施路径（**不在本稿执行**）

1. Joe 在 §6 四项逐项签字 → 本 ADR 生效；按选定档位方案回写 `A-PLAN.md` 文末登记，不改三份基线正文。
2. 后端：`app/api/v1/` 新增 HTTP 薄层端点（`main.py:19,45-49` 注册），业务规则放 `agent/runtime/`；扩 `Scope` / `SideEffect`；逐角色 `runner.run()` → `LLMService.invoke(LIVE)`；生成结果写入已有 `discussion_item` / `mission_consensus` 表（当前 `app/` 下无任何读写端点）。
3. 前端：`services/repository.js` 加 `getDeliberation(id)`；`Stage02Deliberation.vue` 消费动态内容，失败 / 离线回落 `fixtures`；`Stage05Delivery.vue` 的「原始共识」同源切换。
4. 测试：mock invoker 的行为测试（不发真实外部调用）、端点契约测试、`fixtures.spec.js` 37 条与 V8 保持全绿、`alembic check` 零漂移。
5. **独立评审**：按 `A-PLAN.md:591-594` 由未参与本会话的独立人出具报告，不由本会话自评。

---

## 5. 本稿不做的事

- 不写任何实现代码、不新增端点、不改 `Stage02Deliberation.vue`、不 import `agent_factory.py`。
- 不改写 `prd.md` / `design.md` / `arch.md` 正文，不删除 fixtures / seed 固定数据，不破坏 V8 门禁。
- 不改 `AGENT_LIVE_ENABLED` / `settings` 默认值，不配置 `AGENT_RUN_TOKEN`，不自行解冻 B13 / F09。
- 不自行豁免 `prd.md:170`、不自行升档、不出独立评审报告。

---

## 6. 签字区（汇总）· 已完成

| # | 决策 | Joe 结论 | 签署 | 日期 |
|---|---|---|---|---|
| ① | 档位重评（§2）+ 授权位置 | ✅ 档位 **B**（受限例外不升档）；① **A**（议事专用授权，Stage 01→02 前显式授权一次） | Joe | 2026-11-15 |
| ② | 角色调用方式 + `researcher` 取舍 | ✅ **A**（只复用 `prompts/*.txt` 文本 + `LLMService.invoke(LIVE)`，不 import `agent_factory.py`）；`researcher` 未指定，按最小范围**不纳入**（前端 `ROLES` 仅 6 位） | Joe | 2026-11-15 |
| ③ | 事实基线 / V8 处置 + `prd.md:170` 豁免 | ✅ **B**（fixtures 降级为离线基线，37 条逐字断言与 V8 保持全绿）；**明确豁免 `prd.md:170` 在动态模式下的适用性**，三份基线正文不改 | Joe | 2026-11-15 |
| ④ | 副作用边界与鉴权顺序 | ✅ **A**（接受全部限制，且**先签鉴权简报 ①–③ 再实施动态议事**） | Joe | 2026-11-15 |

> **Joe 签字原文（2026-11-15）**：「档位 B（受限例外不升档）+ ① A（议事专用授权）+ ② A（prompt 文本 + LLMService）+ ③ B（fixtures 降级为离线基线，豁免 prd.md:170）+ ④ A（先签鉴权简报 ①–③）。」
>
> **签字含义（签字当时）**：本表 = D4 重评通过、允许进入 PLAN，**不等于独立评审通过、不等于三份基线已修订、不等于非可信网络部署放行、不等于实施已授权**（④ A 前置见 §7.3）。实施按 §4 逐项推进，每次真实 LLM 调用仍受逐项授权与审计约束。
>
> **2026-11-15 补记**：鉴权 ①–③ 已于同日签字闭环（§7.3），§4 已实施（§8）；上句「不等于实施已授权」仅描述签字当时的状态，不代表当前仍被阻塞。其余三项「不等于」继续生效。

---

## 7. 签字落地登记 · 2026-11-15

### 7.1 档位 B 的受限例外清单（`arch.md:30` 不隐含升档 4 的成立条件）

保持档 2（多文件模块化），仅登记以下例外；**任一条件失效即视为档位重评失效，须回 Joe 重新拍板**：

1. 仅本机 / 可信网络；`AGENT_RUN_TOKEN` 与鉴权 5 项子决策拍板完成前，不得部署到非可信网络。
2. 真实调用只读 `tools=[]`，禁止 `publish` / `notify`；**不新增数据库表**（11 张固定），`discussion_item` / `mission_consensus` 复用已有表。
3. 密钥只从 `settings` / `backend/.env` 读，不落库、不进前端、异常文案经 `_scrub()`。
4. 每次真实 LLM 调用仍受逐项授权与审计约束，审计只 INSERT；新增 `deliberation` scope 后同步更新 `LLMService.describe()` / `runner.describe()` 的 `call_chain` / `readonly` / `non_goals` 登记。
5. 不引入多租户、不改 v1 的 21 个 `.vue` 集合、不装新依赖、不起常驻进程（9.4 Non-goals 继续生效）。

### 7.2 `prd.md:170` 豁免登记（Joe 明确授权，非 AI 自行登记）

- **豁免范围**：仅动态议事模式下，「召集 6 位角色…讨论正文仍是同一组 4 条」不再作为验收判据。
- **不豁免**：Out of Scope 1–8 的其余条款、三份基线任何逐字原文、`design.md:346` V8 判据、`fixtures.js` / `seed.py` 的固定数据。
- `fixtures.js` 的 `DISCUSSION` / `CONSENSUS` 与后端 4 条发言 + 1 条共识**保留为离线降级基线**：断网 / 调用失败 / `dry_run` 时回落，此时 `prd.md:170` 继续适用。
- 依据 `prd.md:329` / `acceptance-v1-frontend.md:157`：豁免由 Joe 2026-11-15 签字授权，AI 不自行登记或扩大流程豁免。

### 7.3 实施前置（④ A，2026-11-15 已闭环）

Joe 签字原文：「鉴权 ①C（本机配 token）、②A + 消歧确认（请求级）、③A（不保留可配置关闭）」。三项结论已写入 `brief-b10-authentication.md` §5 与 `A-PLAN.md` 文末「鉴权 ①–③ 签字落地登记」。

| 项 | Joe 结论 | 落地 |
|---|---|---|
| ① 端点凭证 | **C**（分层 + fail-fast） | 本机 `backend/.env` 配 `AGENT_RUN_TOKEN`；`settings` 启动期自检：总闸开而凭证为空即拒绝启动 |
| ② `actor_ref` | **A** + 消歧以 `arch.md:451` ③ 为准，生命周期**请求级** | `app/core/actor_ref.py` 统一签发，B09 / B10 / D4 共用；请求体 / 请求头自报一律忽略 |
| ③ `approval_ref` | **A**（强制绑定 `gate_approval.id`，不保留可配置关闭） | `guard.check()` 无条件校验 `approval_ref_bound` |

> 三项签字完成后 §4 实施路径已启动（见 §8）；独立评审仍按 `A-PLAN.md:591-594` 由未参与本会话的独立人出具，不由本会话自评。

### 7.4 实施准备与偏差登记（2026-11-15）

- `backend/prompts/` 7 份角色文本齐备：`product_expert.txt` / `data_analyst.txt` / `senior_engineer.txt` / `senior_counsel.txt` / `senior_reviewer.txt` / `ui_designer.txt` / `researcher.txt`（另有 `rag_summarize.txt` 不用于议事）。
- **实施偏差（如实更正本稿准备口径）**：原记「`utils/prompt_loader.py` 纯文本读取、无 import 期副作用，实施阶段可直接复用」。实施前只读复核发现它经 `utils/logger_handler.py` 在 import 期执行 `os.makedirs(logs/)`，存在额外文件系统副作用。故实施改为按 `settings.backend_dir / prompts/*.txt` **直读同一批逐字原文**，仍完全落在 ② A「prompt 文本 + LLMService」签字范围内，且比原口径更保守；未 import `agent/agent_factory.py`。
- `researcher` 按最小范围不纳入（前端 `ROLES` 仅 6 位）；如需纳入请 Joe 补一句。

> **口径**：本 ADR 已生效、D4 重评通过、④ A 前置已闭环；**§4 已实施**（详见 §8 与 `A-PLAN.md` 文末）。实施不等于独立评审通过、不等于非可信网络部署放行。

---

## 8. §4 实施落地登记 · 2026-11-15

| §4 步骤 | 落地 |
|---|---|
| ① 回写 `A-PLAN.md` 文末，不改三份基线正文 | 已登记「D4 §4 实施落地登记」；`prd.md` / `design.md` / `arch.md` / `fixtures.js` / `db/seed.py` 逐字原文零改动 |
| ② 后端薄层端点 + 业务规则 + 扩 scope + 逐角色 `RunSpec` + 写已有两表 | `app/api/v1/deliberation.py`、`app/schemas/deliberation.py`、`agent/runtime/deliberation.py`；`guard.check()` **唯一闸门内**的议事专用授权替代分支；`contracts.py` / `agent_run.py` 扩 `deliberation`；`describe()` 按 §7.1 #4 同步登记；动态发言写 `discussion_item.sort_order >= 101`、共识 upsert `mission_consensus`，**不新增表** |
| ③ 前端 `getDeliberation` + Stage02 动态 + Stage05 同源 + 失败回落 | `services/repository.js` 三方法；`stores/mission.js` getter 动态优先 + `startDeliberation` / `loadDeliberation` / 回落；`Stage01Intake.vue` / `Stage02Deliberation.vue` / `Stage05Delivery.vue` 同步，21 个 `.vue` 集合未变 |
| ④ 测试 / V8 门禁 / `alembic check` | 新增后端 9 条、前端 9 条契约测试（全程假 invoker、无真实外部调用）；后端 **51 passed / 39 skipped**、前端 **212 passed**、`fixtures.spec.js` 37 条与 V8 全绿、`alembic check` 零漂移、`check:tokens` PASS=74、`build` / `lint` / `smoke_b12.py` 8 步全过 |
| ⑤ 独立评审 | **未闭环**，仍按 `A-PLAN.md:591-594` 由未参与本会话的独立人出具 |

**须独立评审复核的边界**：D4 专用端点以「议事专用票据」（不可枚举 / 一次性 / TTL / 议题绑定）为凭证，不使用 B10 的 `X-Agent-Token`，以免密钥进入前端；该路径仅在档位 B「本机 / 可信网络」例外下成立，④–⑤ 拍板与独立评审完成前不得非可信网络部署。`X-Agent-Token` 继续适用于 B10 通用端点，两条路径互不连带。

**未做的事**：未发真实外部 LLM 调用（真实出域由 Joe 在 UI 自行触发）、未改三份基线、未新增表 / 依赖 / 常驻进程、未自行解冻 B13 / F09、未自行放行 B12 最终 UI 验收、未出独立评审报告。

### 8.1 补充收口 · 长任务可见性（2026-11-15）

Joe 以 `?m=10` 截图反馈「收敛共识，并没有变化」。只读核查 `audit_log` 证实动态议事**已生成成功**：授权 `05:30:03` → 五次逐角色真实调用 `05:32:15`–`05:33:53` → `deliberation_generated`；`GET /deliberation` 为 `source=dynamic`，共识内容针对 ai 梦想本的合规 / 备案 / 隐私边界。问题在于**逐角色真实调用耗时约 3 分 50 秒，而生成期间页面只显示离线基线且无任何提示**，中途刷新也不会自动跟进。

增量修复（不新增业务能力、不扩签字范围）：`run()` 登记 `deliberation_started`；`read()` 由已有 append-only 审计行推导 `in_progress` / `progress`（不新增表 / 状态列）；前端 `loadDeliberation()` 在途时启动**有限轮询**并在 Stage 02 明示「生成中 x/y 次调用、完成后本页自动更新」，`reset` / 回落 / 成功 / 超时均清理。验证：后端 **53 passed / 39 skipped**、前端 **214 passed / 214**、`check:tokens` 74、`build` / `lint` / `alembic check` 零漂移。详见 `A-PLAN.md` 文末「D4 §4 补充收口」。

诊断期间只发过一次 `dry_run` 探针（不联网、不写业务表，留下 6 条 append-only 审计行）；**未替 Joe 发起 live 真实出域调用**。本节不改变 §7.1 档位 B 例外清单与 §7.2 豁免边界。

### 8.2 再补充 · 真实发言时间（含日期，2026-11-15）

Joe 指出动态议事左侧 `09:04 / 09:07 / 09:10 / 09:13` 并非真实发言时刻、且没有日期。根因：`_tm()` 由 `mission.clock` 派生 B08 模拟时钟；`discussion_item.tm` 受 ADR-012 表 CHECK 死锁为 `GLOB '[0-9][0-9]:[0-9][0-9]'`，**物理上无法存日期**。在「不新增表 / 列、不改 `fixtures.js` 逐字基线、`alembic check` 零漂移」约束下：

- 后端由已有 `deliberation_generated.run_ids` 逐条关联 `agent_run_completed.occurred_at`，回溯真实完成时刻；动态 DTO 增加 `at`（每条，ISO UTC）与 `generated_at`（本轮）。**历史已生成轮次可直接回溯，不必重新调用 LLM**。
- 前端 `formatGeneratedAt()` 按本机时区渲染：左侧改为真实 `HH:MM`，发言者旁显示完整 `YYYY-MM-DD HH:MM:SS`；离线回落态仍逐字显示基线时钟，V8 零漂移。
- 本机实测 mission 10：`generated_at=2026-11-15T05:33:53Z`，四条 `at` = `05:32:15Z / 05:32:36Z / 05:33:08Z / 05:33:22Z`（本机 `13:32:15` 等 CST），与审计时间线吻合。

验证：后端 **54 passed / 39 skipped**、前端 **215 passed / 215**、`check:tokens` 74、`build` / `lint` / `alembic check` / `read_lints` 全绿。库内 `tm` 列仍为模拟时钟（不用于动态展示），真实时间只存在于 DTO / UI 层。详见 `A-PLAN.md` 文末「D4 §4 再补充」。本节不改变 §7.1 例外清单与 §7.2 豁免边界。

### 8.3 再补充 · 事件流时间同步为真实时间（2026-11-15，后端零改动）

Joe 要求右栏「事件流」的 `09:05 / 09:04 / 09:03` 也同步为真实时间。核查发现这是**前端展示链路问题**：`event_log.tm` 同样受表 CHECK 限制只能 HH:MM，但该表本来就有 `created_at`（UTC 秒级）且 `EventLogOut` 已输出；前端 `reconcile()` 映射只取 `seq/tm/kind/tx` 把 `created_at` 丢弃，`EventStream.vue` 又只渲染 `e.tm`。

本轮**未改后端一行代码、未改表结构**：新增 `toUtcIso()`；`pushLog()` 本地即时事件带 `at`；`pushLogPersist()` / `flushLogs()` / `createMission()` 用 `appendEvent` 返回的 `created_at` 覆盖为服务端权威 UTC；`reconcile()` 从 `event_logs[].created_at` 恢复并按 `seq` 给本地草稿补齐；`EventStream.vue` 左侧显示真实本机 `HH:MM`、每条下方显示完整 `YYYY-MM-DD HH:MM:SS`。`reset` 初始 `09:02` 条目与 `stamp()` 四字段签名不动，逐字基线零漂移。

本机实测 mission 10：`05:29:59 / 05:30:03 / 05:33:53 / 06:05:53 UTC` → `13:29:59 / 13:30:03 / 13:33:53 / 14:05:53 CST`；其中 seq 3 与 4 的模拟时钟同为 `09:05`，真实时刻相隔 32 分钟。验证：后端 **54 passed / 39 skipped**（零改动无回归）、前端 **219 passed / 219**（新增 4 条）、`check:tokens` 74、`build` / `lint` / `alembic check` / `read_lints` 全绿。详见 `A-PLAN.md` 文末「D4 §4 再补充 · 事件流时间」。本节不改变 §7.1 例外清单与 §7.2 豁免边界。
