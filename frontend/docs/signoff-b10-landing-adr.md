# B10 落地 ADR（真实 Agent / LLM 执行）

> **文档性质**：决策记录草稿（**DRAFT，尚未经 Joe 签字**）。本稿是 `signoff-b10-sideeffects-adr.md`（2026-11-12 仅签「四类副作用框架作为 v2 立项前置」）的**落地补充**，**不替代、也不修订** `arch.md` ADR-012「未指定且不得推断」边界。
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
| **Joe（最终决策）** | ☐ 接受冻结 / ☐ 改 / ☐ 否 | — | — |
