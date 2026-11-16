# B10 落地 ADR（真实 Agent / LLM 执行）

> **文档性质**：决策记录（**已于 2026-11-14 经 Joe 签字：接受维持冻结 + 4 项放行前置**）。本稿是 `signoff-b10-sideeffects-adr.md`（2026-11-12 仅签「四类副作用框架作为 v2 立项前置」）的**落地补充**，**不替代、也不修订** `arch.md` ADR-012「未指定且不得推断」边界。
> **依据**：`A-PLAN.md` §268、§818–§840；`review-v2-backend-v1.0.md` P1-2。
> **判定权**：本稿不自证 B10 放行，判定权归 Joe；代码与本文均不自行扩权。

## 1. 当前事实状态（as-built）
- 代码骨架已落：`backend/agent/llm/`（由 `factory.py` 衍生）、`backend/agent/runtime/`（由 `agent_factory.py` 衍生）；`app/api/v1/agent_runs.py` 为 HTTP 薄层，`app/` 不复制 Agent 实现（A-PLAN §826）。
- 默认 `dry_run=True`、`AGENT_LIVE_ENABLED=False` **总闸关闭**；live 需逐项 `scope=llm` + Gate 2 基线、只读 `tools=[]`、审计只 INSERT 且不记密钥、作废 = 新增 `agent_run_invalidated` 行 + 新 `run_id` 重跑；不新增表、不改 B08（A-PLAN §827）。
- 测试：`pytest -q` → 28 passed / 36 skipped，B10 新增 9 例全过（同上）。

## 2. 决策（Decision）
**维持冻结（frozen）**。代码骨架作为「默认安全的可审计离线桩」保留，总闸保持关闭。**本稿不批准任何 live 真实链路放行**。

## 3. 放行前置（须全部闭环，Joe 逐项签字）
1. **本落地 ADR 签字**：Joe 确认副作用边界、endpoint / 数据出域 / 超时重试登记、撤销路径、已知风险与验收判据（本稿 §4–§5）。
2. **F04 授权 UI 专项可用性测试**：用**真实用户**验证「用户是否理解自己正在授权什么副作用」与「撤销后状态恢复」可发现性；**不得由本会话代跑或编造用户结论**（A-PLAN §832，产品研究边界 9.4）。
3. **live 真实链路原生终端验证**：内嵌 shell 单独 `import agent.llm.factory` 曾因 SIGTERM(137) 终止，rag 重依赖未端到端验证（A-PLAN §833）。
4. 以上三项闭环后，由 Joe **明确指令**打开 `AGENT_LIVE_ENABLED` 并在此登记。

## 4. 已知风险（放行判据须覆盖）
- **鉴权未实现**：端点不鉴权、`actor_ref` 为调用方自报匿名占位；非可信网络部署前不得打开总闸（A-PLAN §840）。待拍板子决策：① 端点是否要求凭证；② `actor_ref` 签发方式 / 生命周期；③ `approval_ref` 是否绑定 `gate_approval.id`；④ LLM API key 轮换 / 密钥管理；⑤ F09 / B13 的 PIPL/GDPR 告知与留存。
- **密钥管理**：API key 禁存 SQLite / 前端 `.env`（9.4）。
- **依赖加载**：rag 重依赖在受限环境未端到端验证。

## 5. 选项
- **A（推荐）· 维持冻结 + 保留骨架**：风险可控，未来解锁成本低；骨架本身已默认安全。
- B · 立即解冻放行：拒绝——最高风险项 + 4 项前置未闭环 + 鉴权未实现。
- C · 删除骨架：拒绝——未来重启成本高，且骨架已 dry_run + 总闸关，无即时风险。

## 6. 签字区

| 角色 | 结论 | 签署 | 日期 |
|---|---|---|---|
| 产品建议 | 推荐 **A**（维持冻结，保留可审计骨架，待 §3 四项闭环后由 Joe 开闸） | 产品通 | 2026-11-14 |
| **Joe（最终决策）** | ☑ 接受冻结（option A：维持冻结 + 待 §3 四项闭环后由 Joe 明确开闸） | Joe | 2026-11-14 |

> **签字含义**：本次签字 = 接受「维持冻结、保留可审计骨架」的决策，**不等于放行 live 真实链路**。B10 的实际解冻仍须 §3 四项前置（本 ADR 签字 / F04 真实用户可用性测试 / live 原生终端验证 / Joe 开闸）全部闭环后，由 Joe 另行明确指令打开 `AGENT_LIVE_ENABLED`。

---

## 7. 放行前置闭环与开闸登记 · 2026-11-15（Joe 明确指令「打开指令」）

> **性质**：§3 #4 的执行登记。**不改写 §2「维持冻结」的历史决策与 §6 签字区原文**；开闸依据是 Joe 2026-11-15 的明确指令「打开指令」。判定权仍归 Joe，本节不自证放行，也不替 Joe 拍板 §4 / `A-PLAN.md` §840 的 5 项鉴权子决策。

### 7.1 §3 四项前置状态

| # | 前置 | 状态 | 依据与边界 |
|---|---|---|---|
| 1 | 本落地 ADR 签字 | ✅ 已闭环 | 2026-11-14 Joe 签字接受「维持冻结 + 4 项放行前置」（§6） |
| 2 | F04 授权 UI 专项可用性测试 | ⚠️ **签字豁免，测试未执行** | Joe 2026-11-15「2-3 签字通过；暂时无法获取真实用户使用反馈」。按 9.4 产品研究红线（`usability-test-f04-gate2.md` §7）：**无受试者、无原始笔记、无引语、无完成率、无 Go/No-Go 结论**；不得补造数据，方案状态改为「未执行｜签字豁免待补测」。这是**风险接受**，不是「测试通过」，补测仍为后续必办项 |
| 3 | live 真实链路原生终端验证 | ✅ Joe 签字确认 | Joe 2026-11-15 签字通过 #2–#3。验证对象为「本机原生终端单独 `import agent.llm.factory` / rag 重依赖端到端加载」（§3 #3、`A-PLAN.md` §833）；**本会话未代跑、未产出终端证据**，AI 侧 pytest 不替代该项，证据由 Joe 侧持有 |
| 4 | Joe 明确指令打开 `AGENT_LIVE_ENABLED` 并在此登记 | ✅ 本节即登记 | 指令：「打开指令」（2026-11-15）；开关经 `backend/.env` 注入生效，`settings` 代码默认值仍为 `False` |

### 7.2 实际开闸动作

- `backend/.env` 追加 `AGENT_LIVE_ENABLED=true`（该文件被 `.gitignore` 忽略，仅本机生效；部署环境须显式注入同名环境变量，不随代码库传播）。
- `backend/.env.example` 补同键 `AGENT_LIVE_ENABLED=false` 示例与开闸条件注释（示例恒为安全默认）。
- **未改** `settings/__init__.py` 的 `_bool("AGENT_LIVE_ENABLED", False)` 默认值：测试 / CI / 未显式配置的环境仍默认关闭；`guard.check()` 的 `live_total_switch` 及其余校验项一条未删。
- 未在本次起常驻后端进程、未发起真实外部 LLM 调用。

### 7.3 开闸后仍生效的限制（不得解读为全量放行）

1. live 仍需逐项 `scope=llm` 显式授权 + `gate_done=1` 基线 + 最近一条 `gate_approval` 为 `approved` + `approval_ref` 绑定该决策行 id；默认 `dry_run`、只读 `tools=[]`、审计只 INSERT、作废 append-only 均不变。
2. **鉴权 5 项子决策仍未逐项拍板**（§4 / `A-PLAN.md` §840）：代码侧已有的「默认保守 + 可配置」实现（`AGENT_ACTOR_REF_MODE=server`、`AGENT_REQUIRE_BOUND_APPROVAL=true`）属**实现兜底，不等于决策已拍板**，不改写 `arch.md` ADR-012「未指定且不得推断」边界。
3. `AGENT_RUN_TOKEN` 当前留空 = 端点不额外要求凭证。**据此，本次开闸仅适用于本机 / 可信网络**；非可信网络部署前仍须完成 5 项拍板 + 独立评审 + 配置端点凭证（§4 与 `A-PLAN.md` §840 原文继续有效）。
4. §4 其余已知风险（API key 轮换 / 密钥管理、rag 重依赖加载）继续有效。
5. **#2 补测为后续必办项**：招募到 ≥5 名真实受试者（含 ≥2 名非开发者）后，按 `usability-test-f04-gate2.md` §5 判据与 §8 就绪清单在 §11 接线完成版上补跑，产出原始笔记与 Go/No-Go 建议，并回填本节 7.1 #2。期间不得据本次豁免生成任何 Go 结论。

### 7.4 验证记录（2026-11-15，AI 侧）

- `/opt/miniconda3/envs/agentenv/bin/python -m pytest -q` → **42 passed / 36 skipped / 2 warnings**（3.01s），开闸后无回归。
- 同环境读配置：`agent_live_enabled=True`（经 `.env`）、`agent_actor_ref_mode=server`、`agent_require_bound_approval=True`、`AGENT_RUN_TOKEN` 未设置。
- `git status --short`：`arch.md` / 三份基线无改动；本 ADR 本次**仅追加 §7**，§2 决策与 §6 签字区原文未改，B13 / F09 两份 ADR 未触碰；`.env` 被 `.gitignore` 忽略，不进版本库。

> **口径**：本次是「前置签字闭环 + Joe 明确开闸」，**不是「F04 测试通过」**。§2 历史冻结决策保留原文；B10 自 2026-11-15 起在 7.3 限制条件下由「冻结」转为**受限放行**。
