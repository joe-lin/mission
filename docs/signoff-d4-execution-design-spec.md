# D4 扩展 · Stage 04 真实执行 · 实施前设计细化

> **文档性质**：实施前设计规格（非代码）。承接 `signoff-d4-execution-adr.md`（Joe 2026-11-15 签字 ① A ② A ③ A1 ④ A ⑤ A）与 `A-PLAN.md` 文末登记。本稿把 ADR §4 实施路径落到**具体文件 / 函数 / 分支点**，供实施前评审与回归核对；落地时仍不写实现代码，仅规格。
> **前置状态**：⑤ A 实施门控经 Joe 2026-11-15 豁免独立评审、改 Joe 自审（pass）已解除（见 D4 ADR §6/§8、A-PLAN 文末）；本细化据此可进入实施，但 **P0 治理意义未真正闭合（非独立评审闭环），风险 Joe 自担**。
> **边界重申**：档位 B 扩展；不突破 `publish`/`notify`（guard.py:199-203 保持硬拒）；真实产物 **A1 不持久化**；不新增表 / 列（`alembic check` 零漂移）；不 import `agent_factory.py`。
> **日期**：2026-11-15。

---

## 0. 改动面总览（按文件）

| 文件 | 函数 / 位置 | 改动性质 | 风险 |
|---|---|---|---|
| `backend/agent/runtime/contracts.py` | `SideEffect` 枚举（:42-45）、`RunSpec`（:87-） | 新增 `EXECUTION` 枚举值；`RunSpec` 增 `plan_item_code` / `execution_stage` 字段 | 低（纯枚举/字段，不改既有值） |
| `backend/agent/runtime/guard.py` | `check()`（:117）；仿 :142-144 议事分支新增 execution 分支 | pre-Gate-2 下对 `EXECUTION` scope + `LLM` 显式授权放行真实推理（P1-P4 sandbox/llm、P5 仅 draft）；`publish`/`notify` 仍拒（:199-203 不动） | 中（新增授权分支，须严格不削弱三项硬约束） |
| `backend/app/services/execution_service.py` | `advance()`（:159）；新增内部 `_run_real_task()` | authorized 时按映射调 `LLMService.invoke(LIVE)`，真实结果回写 `task_runtime`；`EXEC_WRITES`（:25-）保留为 offline 回落 | 中（业务层改造，须保留 FR-13 拦截与三级失败处置） |
| `backend/app/api/v1/execution.py` | `/advance` 端点 | 透传 `execution` 授权票据；`AdvanceResult` 增 `real` 增量字段（draft 等） | 低 |
| `frontend/src/domain/engine.js` | `case 'advance'`（:300-305） | 若 `AdvanceResult` 含 `real` 增量，则 `applyWrite` 用真实值覆盖 `EXEC_STEPS` 预期；无则维持回落 | 低 |
| `frontend/src/services/repository.js` | `advance`（仍无此方法，靠 `_flushStateSync`） | 仅消费 `AdvanceResult` 标量 + `real` 增量；不新增端点 | 低 |
| 测试 | `tests/test_guard_execution.py`、`tests/test_execution_real.py` | 授权矩阵 + 真实调用 mock + A1 不持久化 + `EXEC_WRITES` 回落 | — |

> **不变项**：`fixtures.js` 的 `PLAN_SEED`（:49-75）/ `EXEC_STEPS`（:79-92）维持为离线基线；`alembic check` 零漂移；V8 门禁、11 张表、三份基线逐字原文。

---

## 1. 授权 / 鉴权设计（contracts + guard）

### 1.1 contracts.py

- `SideEffect` 枚举新增（与 `DELIBERATION` 同级，非新副作用类别，仅为 pre-Gate-2 合法替代标记）：
  ```python
  EXECUTION = "execution"   # D4 执行专用授权（不新增表，复用 audit_log）
  ```
- `RunSpec`（:87-）新增字段（不破坏既有构造）：
  - `plan_item_code: str = ""`（P1-P5，路由到映射表）
  - `execution_stage: str = "pre_gate2"`（仅 pre-Gate-2 阶段允许；Gate 2 之后发布走原 `approval_ref` 绑定，不在此分支）

### 1.2 guard.py `check()`（:117）

仿现有 D4 议事分支（:142-144）**新增 execution 分支**，规则：

1. `execution = bool(auth and auth.allows(SideEffect.EXECUTION))`
2. 若 `execution`：
   - `ck("scope_execution_explicit", True, "D4 执行专用 scope 逐项显式给出；仍须同时显式给 llm")`
   - 复用既有硬约束（一字不改）：`live_total_switch`（:135）、`authorization_present`（:137）、`actor_ref`（:138）、`approval_ref`（:139）、`scope_llm_explicit`（:140-141）。
3. **不放开** `publish`/`notify`（:199-203 维持拒绝）——即使带了 `EXECUTION`，这两类 scope 仍一律 `ck(..., False)`。
4. P5 真实发布（external）**不在本分支放行**：execution 分支只到「产出待发布文案 draft」；真实发布仍须 Gate 2 `approval_ref` 绑定（原分支），与 ADR ④ A 一致。

> 关键不变量：本分支与 D4 议事分支**同源**——都不另起旁路、都不削弱 `scope=llm` 显式授权、都不放开 publish/notify，只是把"Gate 2 之前"的合法授权标记从 `deliberation` 扩到 `execution`。

---

## 2. 后端业务层（execution_service.py）

### 2.1 `advance()`（:159）改造

```text
advance(session, mission_id):
  mission = get(...)
  step_no = mission.exec_step + 1
  writes  = _parse_writes(...) or EXEC_WRITES.get(step_no, {})   # 维持 offline 回落
  before  = _snapshot(...)
  auth    = 取本次 advance 携带的 execution 授权票据（来自端点透传）
  for code, [status, progress] in writes.items():
      tr = ensure_task_runtime(...)
      if authorized_execution(auth) and code in REAL_MAP:        # 真实执行通道
          real = await _run_real_task(session, spec_for(code))   # 调 LLMService.invoke(LIVE)
          _apply_write(session, tr, pi, real.status, real.progress, ...)  # 用真实值覆盖预期
      else:
          _apply_write(session, tr, pi, status, progress, ...)   # 维持原 offline 回写
  mission.exec_step = step_no
  commit; return AdvanceResult(..., real=real_payloads)          # real 增量仅回传前端
```

### 2.2 新增内部 `_run_real_task(session, spec: RunSpec)`

- 构造 `RunSpec`：`mission_id`、`prompt`（来自 `prompts/<agent>.txt` + 议题上下文）、`agent_name`（映射表）、`plan_item_code`、`execution_stage="pre_gate2"`、`is_live=True`、`authorization=auth`。
- 调 `await guard.check(session, spec)` → 不通过则按三级失败处置回落 `EXEC_WRITES`（不破 B08 推进语义）。
- 通过则 `LLMService.invoke(LIVE, spec)`（复用 D4 议事同一调用，不 import `agent_factory.py`），取 `RunOutcome.audit_summary()` 写 `audit_log`（仅 INSERT，record() 不变）。
- 返回 `(status, progress, draft_text)`：P1-P4 回写 `done/running` + progress；P5 仅 `draft_text`（不发布）。

### 2.3 任务 → 智能体映射（精确）

| code | agent | prompt 文件 | 真实执行内容 | 回写 |
|---|---|---|---|---|
| P1 | research | `prompts/research.txt` | 检索/综述真实推理 | status=done, progress=100 |
| P2 | legal | `prompts/legal.txt` | 合规要点真实推理 | status=done, progress=100 |
| P3 | eng | `prompts/eng.txt` | sandbox 级构建（非对外副作用） | status=done, progress=100 |
| P4 | data | `prompts/data.txt` | 真实数据校验（sandbox） | status=done, progress=100 |
| P5 | content | `prompts/content.txt` | **仅产出待发布文案 draft** | status=done, progress=100, draft 回传前端（**不发布**） |

> 映射与 ADR ② A 一致；每任务独立 `run_id` / 审计，互不连带。

---

## 3. 回写语义（A）

- **真实结果回写** `task_runtime.status/progress`（与 offline 回写同一字段，前端无感切换）。
- **draft（P5）仅回传前端**：经 `AdvanceResult.real` 增量（标量 + draft 文本），**不在后端持久化**（A1；不新增表/列、不扩展 `task_runtime`）。
- **审计只 INSERT**：`guard.record()`（:209）维持；`agent_run_invalidated` / `escalated` 行（B10 既有）不变。
- **FR-13 不破**：`gate_done=0` 时 external 任务（P5）不得标记完成（`_log_blocked` :126-134 维持）；真实发布仍锁在 Gate 2 `approval_ref` 之后。

---

## 4. 前端消费（engine.js / repository.js）

- `engine.js` `case 'advance'`（:300-305）：维持读 `EXEC_STEPS[s.execStep]` 回落；**新增**：若 `AdvanceResult.real` 存在，对命中 code 用真实 `status/progress` 覆盖 `applyWrite` 的预期值（draft 仅展示，不写状态完成）。
- `repository.js`：仍只传标量 + 消费 `real` 增量；**不新增 `advance` 端点**（复用既有回写节奏），避免引入新攻击面。
- `useAutoRunner.js`：调度语义不变（仍是节奏器，不认识动作）。

---

## 5. 测试（pytest）

1. **`test_guard_execution.py`**：授权矩阵——
   - `EXECUTION` + `LLM` + actor_ref + approval_ref → 放行（pre-Gate-2）；
   - 缺 `LLM` 显式 → 拒；缺 `approval_ref` → 拒；
   - 带 `PUBLISH`/`NOTIFY` → 拒（:199-203 断言）；
   - `gate_done=1` 且非 external 发布路径 → 仍走原分支。
2. **`test_execution_real.py`**（mock `LLMService.invoke`）：
   - P1-P4 真实回写 `task_runtime`（断言 status/progress）；
   - P5 仅 `draft` 回传、`task_runtime` 不标记发布完成（FR-13）；
   - **A1 断言**：`task_runtime` / 新增表无 draft 持久化列；
   - 授权缺失时回落 `EXEC_WRITES`（断言与 offline 一致）。
3. **零漂移断言**：`alembic check` 通过；`models` 无新增表/列；V8 门禁、11 张表不变。

---

## 6. 风险与回滚

- **回滚基线**：`EXEC_WRITES` / `EXEC_STEPS` 全程保留为 offline 回落；任一真实任务失败按 `retryable` 三级处置（B08 推进语义不归 B10 改），`escalated` 不自动推进（guard.py:196-197）。
- **不变量守护**：publish/notify 拒绝、scope=llm 显式、audit only INSERT、alembic 零漂移——实施后用 §5 测试 + `alembic check` 回归锁定。
- **档位 B 例外清单**（ADR §7.1 修订）维持：允许 sandbox 构建（P3/P4）、`execution` scope pre-Gate-2 分支、真实产物不持久化；publish/notify 仍禁止。

---

## 7. 验收判据

1. D4 ⑤ 等价：逐项授权 / 审计可追溯 / 不破 publish·notify。
2. FR-13 不破：gate_done=0 时 P5 不标记完成；真实发布锁在 Gate 2 后。
3. A1：真实产物不持久化（无新表/列；draft 仅前端）。
4. `alembic check` 零漂移；V8 门禁、11 表、三份基线逐字原文不变。
5. ⑤ A 门控状态（已豁免自审）：实施前已在 D4 ADR §6/§8、A-PLAN 文末登记为「非独立评审闭环」，风险 Joe 自担。

---

> **本细化不做的事**：不出实现代码、不写真实 LLM 调用、不新增表/列、不放开 publish/notify、不替 Joe 发起任何 live 真实出域调用；仅规格，待 Joe 确认后按此落地。
