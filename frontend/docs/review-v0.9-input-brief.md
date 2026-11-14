# v0.9 独立评审 · 评审输入与证据包（非终稿）

- **性质**：本文件由 **v0.9 变更的起草会话（同一 AI 助手）** 整理，作为独立评审人的**输入材料与证据索引**。**不是独立评审终稿**，不构成对 v0.9 的通过判定。
- **终稿归属**：`review-v0.9.md` 须由**未参与本会话的独立评审人**署名出具（见 `A-PLAN.md` 第 588–593 行「v0.9 独立评审待办 · 门禁 03」）。本会话不生成终稿、不下通过结论。
- **日期**：2026-11-12
- **为何需要独立评审**：v0.9 的所有改动（A-PLAN / 三份基线 / pyproject / 签字稿 / B05）均由本会话完成。自评存在盲区，须独立视角复核事实一致性、范围边界与遗留风险。

---

## 1. 评审对象与范围

v0.9 = 在 v0.8 基础上，因 **v2 立项授权（2026-11-12，`signoff-v2-initiation.md`）** 触发的基线升版。涉及：

| 文件 | v0.9 变更性质 |
|---|---|
| `A-PLAN.md` | v2 状态段由「草案·未批准·未排期」→「已批准·可排期」；清 ②⑦⑨⑩ 待拍板残留；10.3 表扩到 23 项；立项补充登记首批切片；`review-v2` 五项前置闭合核对 |
| `prd.md` | 头部 `v0.8→v0.9`；变更记录追 v0.9 行；Out of Scope 1 边界注（数据表结构已在 9.3 指定） |
| `design.md` | 头部 `v0.8→v0.9`；变更记录追 v0.9 行（Token/字阶/五态/容器映射/附录数据零改动） |
| `arch.md` | 头部 `v0.8→v0.9`；**ADR-012 边界改写**（数据表结构「未指定」→「已在 A-PLAN 9.3 指定」）；登记 ① fetch 豁免（`:262`）＋ ② 精确版本 ＋ ③ 鉴权口径 |
| `backend/pyproject.toml` | 23 项依赖按 `[project.optional-dependencies]` 拆 `v2`(9)/`rag`(14) 两组；`requires-python` 收紧 `>=3.12` |
| `backend/db/seed.py` | 新增 B05 幂等 seed 脚本（61 行，与 `prd.md` §2 事实基线逐字一致） |
| `signoff-b10-sideeffects-adr.md` | B10 真实副作用 ADR 签字批准（2026-11-12，选推荐默认） |
| `signoff-v2-user-research.md` | P0-2 用户研究决策签字（2026-11-12，选 A） |
| `signoff-v2-initiation.md` | v2 立项总授权签字批准（2026-11-12，按推荐默认） |

> 不在 v0.9 范围：v1 档 2 与范围、Gate 2 红线、21 个 `.vue`、Token/字阶/五态/容器映射/附录 A·A.1·B 数据、B06+ 后端代码（仍草案未排期，仅首批切片 B03+B05+B06+B07 进排期）。

---

## 2. 证据索引（供独立人逐条核对）

### 2.1 签字闭环证据
- `signoff-v2-initiation.md` §4 签字区：Joe 行 ✅「批准立项（按推荐默认 2.1=A / 2.2=拆组+收紧 / 2.3=升 v0.9+独立评审 / 2.4=首批切片排期）」，日期 2026-11-12。
- `signoff-b10-sideeffects-adr.md` §6：Joe 行 ✅ 批准为 v2 立项前置。
- `signoff-v2-user-research.md` §5：Joe 行 ✅ A 接受假设驱动。

### 2.2 A-PLAN v2 状态段更新证据
- 头部 `:5`「版本/状态」：v1.1 + 第 9 节 v2 已批准行。
- 第 9 节状态段 `:219`：由「供评审草案·未批准·未排期」改为「已批准（2026-11-12 立项授权）·可排期」。
- 越界声明 `:45`、10 节状态 `:489`、10.4 逻辑、立项补充登记、9.2 标题（「均为草案」→去掉）、B06/B07 切片表、B10 行、ADR-012 引用块、②⑦⑨⑩ 残留标注、新增事项节——均已消除「未批准/待拍板」旧口径。
- 残留核查（grep）：全仓「待拍板项」仅剩历史评审报告与 ADR-012 原话引用，无实际矛盾；「未批准/未排期」仅剩历史变更记录（描述当时状态）与 B08+ 描述（准确）。

### 2.3 三份基线升版证据
- `prd.md` / `design.md` / `arch.md` 头部 `:7` 均 `v0.9 · 待 v0.9 独立评审`。
- 变更记录 v0.9 行：`prd.md` `:367`、`design.md` `:389`、`arch.md` `:423`。

### 2.4 ADR-012 边界改写证据（`arch.md`）
- 边界段：数据表结构由「未指定」改写为「已在 `A-PLAN.md` 第 9.3 节指定」；接口契约仍标注为后续由 B06 定义（未在本版锁定）。
- ① `:262` fetch 豁免登记（HTTP adapter `baseURL = import.meta.env.VITE_API_BASE`）。
- ② 精确版本登记（见 `A-PLAN.md` 10.3 表 23 项，与 `pyproject.toml` 一致）。
- ③ 鉴权口径登记（会话级匿名 + 服务端签发 `actor_ref`，B10 ADR 已签）。

### 2.5 依赖治理证据（`backend/pyproject.toml`）
- `[project.optional-dependencies]`：`v2` 9 项（fastapi/uvicorn/sqlalchemy/pydantic/python-dotenv/aiosqlite/alembic/pytest/httpx）、`rag` 14 项（praisonaiagents/langchain 系列/openai/chromadb/pypdf/transformers/tavily-python/streamlit/requests）。
- `requires-python = ">=3.12"`；`dependencies = []`（默认 `pip install .` 不装依赖）。
- 解析校验：`tomllib` 解析通过，分组计数 v2=9 / rag=14。

### 2.6 B05 seed 实证证据
- `backend/db/seed.py`：固定主键 → 幂等可重跑；不建表；JSON 字段传 Python 对象由 `JSONText` 序列化。
- 实测（conda `agentenv`，2026-11-12）：
  - `alembic check`：No new upgrade operations detected（model ↔ DB 零漂移）。
  - 入库 61 行：mission 1 / registry_item 42 / discussion_item 4 / mission_consensus 1 / plan_item 5 / exec_step 8。
  - JSON 合法性：roles_json / deps_json 等均可 `json.loads`；registry 9 类枚举计数与 `prd.md` §2.2 逐一对得上；exec_step 7 白名单例外双行在库。
  - 往返：`alembic downgrade base`（仅剩 alembic_version）→ `upgrade head`（重建 11 表）→ `seed.py`（回 61 行）→ `alembic check` 干净。

---

## 3. 门禁与前置条件闭合核对

### 3.1 review-v2 五项立项前置（已闭合）
| 前置条件 | 状态 | 证据 |
|---|---|---|
| P0-1 实证：B03 autogenerate（11 表） | ✅ | `b6b92619cbcd_initial_schema.py`；`alembic check` 零漂移；upgrade/downgrade 往返 |
| P0-1 实证：B05 seed | ✅ | `db/seed.py` 61 行 + 2.6 实证 |
| P0-2 用户研究 | ✅ 选 A | `signoff-v2-user-research.md` |
| P1-1 / P1-3 / P1-4 守卫 | ✅ | 走法 C spike（`review-v2` 附录 A）：时钟 CHECK / version 列乐观锁 / JSONText 校验 |
| P1-2 B10 ADR | ✅ | `signoff-b10-sideeffects-adr.md` |
| 首批价值切片定义 | ✅ | A-PLAN 立项补充登记（B03+B05+B06+B07） |

### 3.2 门禁 01 / 02 / 03
- **门禁 01（v1 CODE 放行）**：此前已闭合（P1-1/2/3 判据），不在 v0.9 范围。
- **门禁 02（草案等评审后批）**：v2 现已批准，但 **v0.9 本身仍待本评审关闭**——批准 ≠ 自评通过。
- **门禁 03（独立评审）**：本 brief 即为满足该门禁的准备动作；**终稿须独立人出**，本会话不自评。

---

## 4. 风险与遗留（独立人须重点确认）

1. **B06–B13 / F01–F09 仍冻结**：仅首批切片 B03+B05+B06+B07 进排期；B08+ 条目仍非 CODE 执行依据（A-PLAN 多处已锁）。⚠️ 独立人须确认文档无「连带放行 B08+」的隐含表述。
2. **11 张 v2 表仍 orphan**：B06 上线前无任何运行进程写入 `mission.db` 业务表。双运行时边界 2.1=A 已选（rag 不纳入 v2 契约），但 **rag 代码层仍共用 `mission.db` 文件**（仅不碰 11 表）。独立人须确认：在 B06 上线前，rag 运行时是否可能被改为写入业务表（范围蔓延风险）。
3. **v0.9 未关闭**：等本评审结论；三份基线头部仍标「待 v0.9 独立评审」。
4. **依赖未实装验证**：版本取自 agentenv 实测，但 `pip install .[v2]` / `.[rag]` 未在原生终端跑过解析；若有冲突以实际为准（A-PLAN 10.3 诚实性边界已声明）。
5. **F04 授权 UI 可用性测试前置**：B10 代码放行前置（signoff-b10 §5 锁定），**不阻塞立项但阻塞真实副作用落地**；独立人须确认此前置未被绕过。
6. **pytest-asyncio 未装**：B11 异步用例若需要须单独拍板（pyproject 注释已标注，不在本版推断）。
7. **双运行时边界仅文档层落实**：2.1=A 已选，但 `backend/` 目录结构、rag 是否拆独立 DB 属后续动作，本版未改代码。

---

## 5. 退出标准 / 评审清单（独立人逐条打勾）

| # | 检查项 | 通过判据 |
|---|---|---|
| 1 | ADR-012 改写一致性 | `arch.md` 边界段、prd/design Out of Scope 注、A-PLAN 9.3 三处对「数据表结构已在 9.3 指定」表述一致，无事实源冲突 |
| 2 | 三份基线同版 | prd/design/arch 头部均为 v0.9，变更记录 v0.9 行齐全且描述一致 |
| 3 | v2 状态段无矛盾残留 | grep「未批准/未排期/待拍板项」仅剩历史记录与 B08+ 描述，无「v2 仍草案」式矛盾 |
| 4 | 首批切片未连带放行 B08+ | B06/B07 排期明确，B08–B13/F01–F09 仍标后续迭代、非 CODE 依据 |
| 5 | F04 可用性测试前置未绕过 | signoff-b10 §5 仍锁定为 B10 代码放行前置 |
| 6 | pyproject 拆组合规 | 语法解析通过；版本与 agentenv 一致；requires-python 收紧 >=3.12 |
| 7 | B05 seed 可复现 | 独立人在 agentenv 重跑 `alembic upgrade head` + `python db/seed.py` 得 61 行、`alembic check` 干净 |
| 8 | 双运行时边界落实 | 文档层 2.1=A 已落；代码层 rag 共用 DB 文件的风险已在 §4.2 识别且未引入业务表写入 |

---

## 6. 结论（由独立评审人填写，本会话不填）

| 项 | 内容 |
|---|---|
| 独立评审人 | _________ |
| 评审日期 | _________ |
| 判定 | ☐ 通过 ／ ☐ 附条件（注明） ／ ☐ 退回 |
| 附条件 / 退回说明 | _________ |
| 对 §4 风险的确认 | 上述 7 项风险是否均已在文档中明确识别且不构成阻塞：☐ 是 ／ ☐ 否（注明） |

> 终稿 `review-v0.9.md` 由独立评审人基于本输入包出具并署名；出具后 A-PLAN 第 588–593 行「待评审」状态更新为「已关闭 / 附条件」，三份基线头部「待 v0.9 独立评审」相应消解。
