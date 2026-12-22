# 用 PraisonAI AgentFlow / AgentTeam 重构 Workflow —— 可行性与实施方案

> 状态：评估完成，P0 已落地（2026-12-22）
> 日期：2026-12-22
> 参考：https://praison.ai/docs/concepts/agentflow/ · https://praison.ai/docs/concepts/agentteam/

## 1. 结论

**可行，但只能「节点内部替换」，不能「整体替换引擎」。**

- Mission 自研的 `workflow_engine.py` 负责运行控制面（状态机、审批、幂等、审计、dry_run、卡片回推），这部分 PraisonAI 官方文档未覆盖，必须保留。
- PraisonAI 的 `AgentFlow` / `AgentTeam` 负责 Agent 之间的协作编排，适合替换当前「一个 agent 节点调一次 LLM」的细粒度编排方式。
- 项目已部分接入：`agentflow_executor.py`（AgentFlow 适配层）、`agent_team_service.py`（AgentTeam 适配层），继续沿此方向推进是低风险的。

## 2. 现状与官方能力对照

| Mission 现状 | 官方能力 | 匹配度 |
|---|---|---|
| `agent_flow` 节点里的顺序多步 LLM（`default_task` 的 intent→execute、`wechat_article` 的 topic→article） | `AgentFlow(steps=[...])` 顺序/条件/并行/循环 | 已落地，`agentflow_executor.py` 是适配层 |
| `stock_investment` 8 角色辩论 | `AgentTeam(process="hierarchical", manager_llm=...)` | 高，典型场景；目前是逐节点 agent |
| `code_delivery` 5 步 agent 链 | `AgentFlow` / `AgentTeam(process="sequential")` | 高 |
| `script` 节点（发布公众号/头条、AKShare 取数、生成图片/PDF、落盘） | 官方支持普通函数作 step | 部分，但副作用节点不该交给框架裸跑 |
| `human_gate` 审批 + 驳回带意见重跑 | 文档未覆盖 | 不匹配，保留 |
| `dry_run` 总闸、幂等键、审批票据 scope、SSE 续跑 | 文档未覆盖 | 不匹配，保留 |
| audit_log 投影、durable outbox、聊天卡片回推 | 官方 `get_history()` 仅内存轨迹 | 不匹配，保留 |
| Landlock 沙箱、工具 guard/approver、按 user 记忆隔离 | 文档未覆盖 | 不匹配，保留 |

## 3. 为什么不能整体替换引擎

官方文档暴露的能力边界，恰好是 Mission 的命脉：

- **状态持久化**：AgentTeam 的 `set_state/get_state` 未说明持久化/跨进程/事务安全；Mission 的 run 状态是 append-only `audit_log` 投影 + outbox，支持会话恢复。
- **重跑语义**：官方 `start()` 再次调用是 fresh run，没有「驳回意见回注 + 带次数上限的节点重跑」——这是 `approve()` 的核心逻辑。
- **状态机**：官方无显式状态迁移表和终态保护，Mission 有 `RUN_TRANSITIONS` + `transition()`。
- **控制面**：工具级 guard/approver、权限 scope、dry_run、Landlock、`on_failure=skip`——是发布/落盘类副作用的唯一安全边界；`agentflow_executor` 刻意让每步 `tools=[]` 只读，编排在受控壳内。

一句话：PraisonAI 管「Agent 之间怎么协作」，Mission 引擎管「这次运行在系统里如何被授权、审计、暂停、恢复、回滚」。

## 4. 关键约束：逐 step 输出契约

`_agent_flow_handler`（`workflow_engine.py:790`）会把每个 step 的输出写回 `inputs[step_id]`，下游依赖它：

- `human_gate` 的驳回预览 `_review_target()` 取上游节点输出
- `execution` script 节点用 `{{portfolio-manager}}` 模板插值

**AgentTeam hierarchical 只返回综合答案、没有逐 step 输出**，直接替换会打断这条契约。因此：

- **P0 用 `AgentFlow` 顺序编排**（每步是真实 role_agent，输出写回 inputs）——契约不变；
- **AgentTeam hierarchical 列为 P1**，需先改造输出契约（如让 team 的每轮输出显式落到 step 级变量）后再启用。

## 5. 分层方案

### P0（本次落地，低风险）
1. `stock_investment`：把 8 个 agent 节点合并为一个 `agent_flow` 节点，内部用 AgentFlow 顺序编排 8 个真实 role_agent；保留 `human_gate`、`execution` script、三个 AKShare 数据 script 节点。
2. `code_delivery`：把 5 个 agent 节点合并为一个 `agent_flow` 节点，内部用 AgentFlow 顺序编排；保留 `merge-gate` 人工关口。
3. executor 增强：step 支持 `role` 字段，用 `build_role_agent` 构造真实角色 Agent（persona 由 async 层预解析注入）。

### P1（待契约改造，中风险）
4. 用官方 `when()` 条件分支、`parallel()` 并行在节点内部启用（每步仍走 Mission 受控 Agent）。
5. `stock_investment` 的多空辩论 / 风控三角改用 `AgentTeam(process="hierarchical")`，前提是先解决逐 step 输出契约。
6. 用官方 `WorkflowHooksConfig(on_step_error=...)` 统一节点内错误回调。

### P2（暂不做，高风险）
7. 用 AgentFlow 承载跨节点 DAG 调度、审批 Gate、重试、幂等——等于重写 `workflow_engine.py`，得不偿失。

## 6. 红线

**框架只接管编排顺序，不接管工具调用与审批。** 具体：
- 每个 step `tools=[]`，只读指令不变；
- 技能注入、权限检查（`get_permission_provider().check`）、审计（`event_action_repo.record`）、dry_run 模板路径全部保留；
- script 节点、human_gate、run 状态机一律不动。

## 7. 验证方法（零新增错误）

- 新增/更新 workflow 结构测试：节点数、kind、依赖、meta.steps 契约；
- dry_run 全量跑通（不依赖 LLM）：确认模板插值链路未断；
- 全量 pytest 与改动前基线对比：失败数必须一致，通过数只增不减。
