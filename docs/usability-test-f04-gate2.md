# F04 Gate 2 授权 UI 可用性测试方案

> **文档性质**：测试方案（**状态：未执行｜签字豁免待补测**；方案本体已定稿。2026-11-15 Joe 就 B10 §3 #2 明确「暂时无法获取真实用户使用反馈」并签字豁免，真实用户测试**尚未开展**，详见 §12）。
> **关联**：B10 ADR §3 放行前置 #2；FR-06 / FR-10 / FR-12 / FR-13；B09（`GET /missions/{id}/gates` 数据层）。
> **起草**：产品通（AI 协助）+ Joe 确认。
> **日期**：2026-11-14。

---

## 1. 背景与目标

F04 是 Gate 2（对外副作用审批）的人机交互面。B10（真实 Agent/LLM 执行）放行前置之一即「F04 真实用户可用性测试」。本方案界定**测什么、怎么测、用什么判据、以及不得编造结论的红线**。

**目标**
- 验证操作员能**正确理解**即将发生的对外副作用（理解度）
- 验证操作员能**无误完成**授权决策四态之一（approve / reject / Esc-cancel）
- 验证授权后状态（等待 / 已授权 / 已撤销）在 OrchestratorHeader / ModeBar / TopBar / TaskRow / EventStream 各处**一致且可被正确理解**
- 验证（接线后）审计轨迹（approved / rejected / cancelled / reopened / revoked 历史）可被读取与理解
- 发现诱导性、认知负荷、可达性等可用性问题

**非目标（Non-goals）**
- 不测后端 B09 逻辑正确性（现有覆盖：B09 落地时的 `audit_log` 只 INSERT 验证、B12 进程内 TestClient 联调契约，见 `A-PLAN.md:280,283`。注：**B11 行为测试仍冻结**，见 `:282,687`，不作为本方案的覆盖依据）
- 不测真实 Agent 执行（本方案只覆盖 F04 交互面；B10 live 已于 2026-11-15 受限放行、D4 动态议事已实施，真实调用质量与出域边界归各自验收 / 独立评审，见 `signoff-d4-dynamic-deliberation-adr.md` §8）
- 不测视觉美观度主观评分（除非 Joe 另提）

---

## 2. 测试范围与当前就绪度（分两层 · 经代码核查 2026-11-14）

| 层 | 覆盖内容 | 就绪度 |
|---|---|---|
| **Tier A · 授权决策面** | `GateModal.vue`(C13) 弹层、OrchestratorHeader 等待横幅、ModeBar 等待指示与 `gateManual`、TopBar 状态、TaskRow 的 `reopen-gate`、EventStream 的 `gate` 日志着色 | ✅ 已就绪，可立即测（纯前端状态机驱动） |
| **Tier B · 审计轨迹面** | GateModal 审计区（绑定 `store.gateAudit`）展示决策历史 | ⚠️ **未接线**：`store.gateAudit` 恒为 `null`（`stores/mission.js:62` 定义，仅 reset / 撤销时置 null，无赋值路径）；`services/repository.js` 无 `getGates`；`App.vue:40` 已传 `:audit`，但 `GateModal.vue:56` 只渲染 `audit?.id`。**后端 `GET /missions/{id}/gates` 已落地**（`backend/app/api/v1/events.py:33-36`），并经 B12 进程内 TestClient 验证过契约（`A-PLAN.md:283`）——缺的是前端 `repository → store → GateModal` 这一段，不是端点 |

> **硬前置**：Tier B 测试前须先完成 §11「F04 审计接线」原子任务，否则测的是"—"空态占位，无意义。
>
> ⚠ **接线不是纯加一个方法**：`GET /gates` 返回的是**决策历史数组**（`GateApproval`：`decision / decided_at / actor_ref / revoked_at`…），而 `store.gateAudit` 是**单对象** `{ id, status, canRevoke } | null`，`GateModal` 的 `audit` prop 也是 `Object`、只有一个 `<dd>` 显示编号。因此需要「数组 → 当前生效决策 + `canRevoke`」的字段映射，以及审计**列表**渲染。工作量按此重新估算（见 §11），不宜按 0.5–1 天纯接线计。

---

## 3. 受试者与招募

- **数量**：5–8 名（含 1–2 名 pilot）
- **画像**：会使用「AI 协作执行」类产品的实际/潜在操作员；至少 2 名非开发者（避免被工程直觉带偏）
- **招募**：真实招募；**不得由本会话编造受试者或代填反馈**
- **伦理**：被测前告知「这是授权审批 UI、不产生真实对外动作（用 dry-run / 演示议题）」；可随时中止

---

## 4. 任务脚本（think-aloud，预置演示议题含 1 个 external 任务 P5，step 6 触发 Gate 2）

- **任务 1（理解）**：推进到 Gate 2 弹层后，请受试者**用自己的话**说出「点授权执行会发生什么对外动作」。→ 测理解度
- **任务 2（决策·授权）**：完成一次授权执行。→ 测 approve 路径与焦点/可达性
- **任务 3（决策·拒绝）**：重置后选「拒绝并转人工」，说明理解到的后果。→ 测 reject 路径
- **任务 4（决策·取消）**：再次触发，按 Esc 取消，描述当前状态。→ 测 gate-cancel 与「保持待授权」
- **任务 5（状态一致性）**：授权后，在顶部状态条 / 执行区横幅 / 任务行 / 事件流四处确认「已授权/等待」信息是否一致。
- **任务 6（审计 · 仅 Tier B 接线后）**：打开审计轨迹，列出已发生的决策记录与顺序。→ 测 audit 可读性
- **（可选）任务 7（撤销）**：已授权后点「撤销授权」，描述状态变化。→ 测 revoke 语义

---

## 5. 成功判据（可衡量）

| 判据 | 阈值 |
|---|---|
| 任务完成率 | Tier A 任务 1–5 单任务完成率 ≥ 80%（按实际招募人数折算：5 人需 ≥4 人、8 人需 ≥7 人，无提示独立完成；§3 招募区间为 5–8 名，不以固定 5/8 作门槛） |
| 理解度 | 任务 1 中 ≥ 80% 能准确说出「对外副作用 = 发布落地页」且提及「需授权」 |
| 可达性 | 任务 2 中 100% 能不依赖提示定位「授权执行」按钮（R6 设计上不自动聚焦该按钮，故以「能否找到」而非「是否被诱导点击」为判据） |
| 无严重阻断 | 无受试者因 UI 困惑导致错误授权（误点率 = 0 为理想；>1 例即高危） |
| 一致性认知 | 任务 5 中 ≥ 80% 认为四处状态「一致/可理解」 |
| Tier B | 任务 6 中 ≥ 80% 能正确复述决策顺序 |
| 撤销理解（若执行任务 7） | ≥ 80% 能说出「撤销后退回待授权、历史决策留痕、不物理删除」（对应 B10 ADR §3 第 1 条） |

---

## 6. 数据收集

- **方法**：moderated think-aloud + 屏幕录制 + 任务后简短访谈
- **量表**：每任务 SEQ（单易用性问卷 1–7）；整体 SUS（可选）
- **记录**：原始观察笔记（逐人、逐任务）、直接引语（须真实，不润色成「代表性」结论）
- **不合成**：禁止把多人反馈合并成「用户认为…」的虚构共识句

---

## 7. 不编造结论的边界（产品研究红线）

- 本会话（AI）**不得**生成受试者引语、完成率数字、或「测试通过」结论。
- 所有量化结论须来自真实受试者原始数据；样本 <5 时只报描述性观察，不下统计断言。
- pilot 用于校准脚本，不计入最终判据。
- 若招募不到真实用户，方案标记为「未执行」，**绝不补造数据**。

---

## 8. 执行前就绪清单

- [ ] Tier A 前端构建可本地运行（`npm run dev` + 演示议题可触发 Gate 2）
- [ ] 演示议题为 dry-run / 本地数据，**不触发真实副作用**
- [ ] **Tier B 前置**：§11 原子任务已完成（端点消费 + 字段映射 + 审计列表渲染），且实测库内有 ≥1 条决策记录（否则跳过任务 6/7）
- [ ] 招募到 ≥5 真实受试者（含 ≥2 非开发者）
- [ ] 录制与 consent 流程就绪

---

## 9. 交付物

1. 本方案（定稿；**测试未执行**，见 §12）
2. 受试者原始笔记 + 脱敏录制
3. 可用性发现报告（按严重度分级：阻断 / 严重 / 一般 / 建议）
4. Go/No-Go 建议（对照 §5 判据），供 B10 ADR §3 前置 #2 勾选

---

## 10. 下一步建议

- §11「F04 审计接线」原子任务已由 Joe 2026-11-14 指令「先 C 再 B 再 A」授权并实施完成（本地提交 `11a0dc5`），Tier B 被测对象已就绪。Tier A 不依赖接线，可先行招募跑任务 1–5，两层不必互相阻塞；**当前因真实用户反馈暂缺，两层均未执行**（§12）。
- 本会话可协助：起草招募说明、录制 consent 模板、发现报告模板；**不可代替执行测试或编造数据**。

---

## 11. 原子任务卡 · F04 审计接线（Tier B 前置）

> **性质**：A-PLAN 原子任务投喂卡。**本卡未改写 `A-PLAN.md` 任务表**——基线文档改动需 Joe 签字（`A-PLAN.md:673-700` 同批拍板登记口径）。
> **授权**：Joe 于 2026-11-14 指令「先 C 再 B 再 A」，B 项含本卡的登记与实施。

### 11.1 范围（只做「读」，不碰「写」）

| 做 | 不做 |
|---|---|
| `repository.js` 两个 adapter 补 `getGates(id)` → `GET /missions/{id}/gates` | ❌ 不接 `POST /gates` 五态决策写库（属 B10 真实副作用，仍冻结） |
| `store` 补 `loadGateAudit(id)`，把决策历史数组映射成 `gateAudit` | ❌ 不改 `dispatch('approve'/'reject'/…)` 纯前端状态机链路 |
| `reconcile` / `resumeMission` 链路自动拉取，刷新对账后审计可见 | ❌ 不改 `gate_approval` 表结构、不写后端迁移 |
| `GateModal` 渲染决策轨迹列表（只追加、不折叠） | ❌ 不改「审计编号」单行、`audit` prop 契约与既有 6 行 `impact-row` |
| 补 store / 组件行为测试 | ❌ 不改 `vitest.config.js` 覆盖率阈值 |

### 11.2 字段映射（数组 → 单对象 + 列表）

后端 `GET /gates` 返回 `list[GateApprovalOut]`（`id / decision / decided_at / actor_ref / reason / revoked_at …`，按 `decided_at` 升序）。映射为：

```text
gateAudit = null                          // rows 为空或请求失败（保持现有空态语义）
gateAudit = {
  id:        last.id,                     // 末端决策 → 「审计编号」回显，兼容既有测试
  status:    last.decision,                // approved/rejected/cancelled/reopened/revoked
  canRevoke: last.decision === 'approved', // 仅当前生效的授权可撤销
  history:   rows.map(...)                 // 全量决策轨迹，供任务 6 复述顺序
}
```

撤销仍走原有 `revokeGate()`（前端状态机 + 清空本地缓存）；**由于本任务不接 `POST /gates`，撤销不会产生后端 `revoked` 决策行**，刷新后审计轨迹里不会出现撤销记录。这一条属于已登记的剩余缺口，须在 B10 解封后单独接写路径，不在本任务内假装完成。

> **状态更新（2026-11-15）**：B10 已于本日「受限放行」（`signoff-b10-landing-adr.md` §7），上述剩余缺口已由 §13 原子任务接线闭环。本段为 §11 任务时点原文，按项目惯例保留不改写。

### 11.3 验收

- 新增行为测试全绿：覆盖「有记录 / 空数组 / 非数组响应 / 请求失败 / 无 missionId」及「轨迹渲染 / 无轨迹不渲染」。
- 现有断言不回归：`components.spec.js` 的 6 行 `impact-row`、`audit=null` 显示「—」、`audit.id` 回显；`store.spec.js` 的撤销后 `gateAudit=null`。
- ✅ **既有红已修复（2026-11-15，Joe 指令「修那个 F03 既有红」）**：原「成功 → ready」用例 stub 返回 `{ id, version, event_logs }`，而 `resumeMission` 要求 `m.mission`（已用 `git show HEAD:` 核对 HEAD 原件同红）。本次按 `MissionReconcileOut`（`backend/app/schemas/mission.py:131`）统一三处 stub 到 `missionOk()` helper，并补 `mission.id` / `error === null` 断言防「假绿」；全量 `npm run test` **194 / 194** 通过。本条原为「不擅自修、需单独原子任务」，现由该独立原子任务闭环，落地登记见 `A-PLAN.md` 文末「四阶段收口登记」。
- 手工：库中预置 ≥2 条决策记录后打开 GateModal，能看到编号、按时间顺序的决策列表与中文决策词；库中无记录时保持「—」空态。

### 11.4 工作量

按 11.2 的映射与列表渲染重估为 **1–1.5 天**（原「0.5–1 天纯接线」未计入数组→对象映射、列表渲染与测试）。

### 11.5 治理边界

- 本卡是 F04 可用性测试的**被测对象改动**，B10 ADR §3 放行前置 #2 的验证须在接线完成后的版本上执行。
- 不改 `A-PLAN.md` / 三份基线 / ADR-012；不自证放行，验收由 Joe 在原生终端执行（`arch.md:371`）。
- 本卡不产生真实对外副作用：所有演示议题为 dry-run / 本地数据（§8）。

---

## 12. 执行状态登记 · 2026-11-15（签字豁免 ≠ 测试通过）

> 依据：Joe 2026-11-15「2-3 签字通过；暂时无法获取真实用户使用反馈」；登记点为 `signoff-b10-landing-adr.md` §7 与 `A-PLAN.md` 文末「放行前置闭环与开闸登记」。

| 项 | 状态 |
|---|---|
| Tier A / Tier B 真实用户测试 | **未执行**（无受试者招募、无观察笔记、无引语、无完成率、无 SUS / SEQ 数据） |
| §5 成功判据 | **未判定**，不得标注 Go / No-Go |
| §9 交付物 2–4 | **未产出**，不得补造 |
| §11 审计接线原子任务 | 已完成（本地提交 `11a0dc5`），仅为被测对象改动，**不构成测试执行** |
| B10 ADR §3 前置 #2 | **Joe 签字豁免**（风险接受），非「测试通过」；开闸依据见 ADR §7 |

**红线保持**：按 §7，本会话及后续任何会话不得据本次豁免生成受试者引语、完成率数字或「用户认为…」的合成结论；方案所有量化字段一律留空。

**补测触发条件**：招募到 ≥5 名真实受试者（含 ≥2 名非开发者，§3）后，按 §8 就绪清单逐项打勾，在 §11 接线完成版上执行任务 1–7，产出原始笔记、发现报告与 Go/No-Go 建议，并回填 `signoff-b10-landing-adr.md` §7.1 #2 与 `A-PLAN.md` 文末登记。在此之前，#2 与本文档状态保持「未执行｜签字豁免待补测」。

---

## 13. 原子任务卡 · F04 撤销写路径接线（B10 解封后剩余缺口）

> **性质**：独立原子任务，接续 §11（Tier B 读接线）。**不改写 §11 原文**（历史任务卡保留）。
> **授权依据**：`signoff-b10-landing-adr.md` §7「B10 自 2026-11-15 起由冻结转为受限放行」+ `A-PLAN.md` 文末开闸登记；§11.2 明确「须在 B10 解封后单独接写路径」。Joe 2026-11-15 指令「继续下一阶段的开发」，据此执行本卡。

### 13.1 范围（只接「撤销」，不扩五态）

| 做 | 不做 |
|---|---|
| `repository.js` 两 adapter 补 `postGateDecision(id, decision, payload)` → `POST /missions/{id}/gates` | ❌ 不接 approve / reject / cancel / reopen 四态写库（仍走 `dispatch` 纯前端状态机，需另开原子任务） |
| `store.revokeGate()` 在状态机后追加 `decision='revoked'` 写库 | ❌ 不改 `dispatch` 唯一动作入口的同步语义（BR-09） |
| 写库成功后同步服务端 `mission` / `version`，并 `loadGateAudit` 刷新轨迹 | ❌ 不反向回写引擎 `gateDone` / `gateOpen`（避免状态机分叉） |
| 离线 / 写库失败降级：审计空态 + warn 日志 + toast，状态机不回滚 | ❌ 不改 `GateModal` 的 `audit` prop 契约与既有 6 行 `impact-row` |
| `gateRevoking` 在途标记防并发重复写审计行 | ❌ 不改 `arch.md` ADR-012、不改 B09 后端端点、不配 `AGENT_RUN_TOKEN` |

### 13.2 契约与降级

- **请求**：`POST /api/v1/missions/{id}/gates`，body `{ decision: 'revoked', reason }`。**② A（Joe 2026-11-15 签字）后 `actor_ref` 由服务端统一签发**（`app/core/actor_ref.py`，请求级 `anon-*`），`GateDecisionIn` 不再接受自报；前端 `X-Actor-Ref` header 为遗留字段、服务端不采信。历史 `gate_approval` 行保留原值。
- **响应**：`success(GateDecisionOut.model_dump())` → `data = { mission, decision, gate_approval, audit }`（`app/core/responses.py`）；前端只消费 `data.mission` 更新 `store.mission` / `missionVersion`。
- **后端语义**：`decide_gate('revoked')` 置 `gate_done=0 / gate_open=1`、新增 `decision='revoked'` 决策行（**不 UPDATE 历史行**）、写 `audit_log` 镜像（只 INSERT），由 `backend/tests/test_b08_b09_behavior.py::test_gate_revoke_append_only` 覆盖。
- **降级**：未落库（`missionId=null`）不发请求；`POST` 失败或空响应不假装留痕（`gateAudit=null` + warn/toast）；`GET /gates` 失败由 `loadGateAudit` 吞错回落空态。三者均不打断已生效的撤销状态机（`design.md` §3.2 口径）。

### 13.3 治理边界

- **本卡不产生任何对外副作用**：写的是本地 `gate_approval` / `audit_log` 行，不调外部 API、不发布、不触发 B10 live。`AGENT_LIVE_ENABLED` 总闸与 `guard.check()` 全部校验项不受影响。
- **`actor_ref` 仍为调用方自报**：B09 端点未做服务端签发，属 `A-PLAN.md` §840 待 Joe 逐项拍板的 ② 号子决策；本卡不替 Joe 拍板、不改后端鉴权逻辑、不改写 ADR-012「未指定且不得推断」边界。
- **不替 #2 补测背书**：本卡只让 Tier B 的被测对象具备「撤销留痕」，**F04 真实用户可用性测试仍为「未执行｜签字豁免待补测」**（§12），Go/No-Go 结论仍须真实受试者数据。
- **剩余缺口**：五态其余四态仍缺写库，「用户在 UI 上 approve → 后端产生 approved 行」尚未打通；库内决策记录目前可由 B09 侧预置（§8 / §11.3 手工验收口径）。登记为后续原子任务，不在本卡假装完成。

### 13.4 验收（2026-11-15，AI 侧）

- 新增 6 条 store 行为测试全绿：写库成功 / 离线不发请求 / POST 业务失败降级 / GET 失败回落 / 空响应不假装留痕 / 并发防重。
- 既有断言不回归：`revokeGate` 2 条（状态复位、「授权已撤销」日志，已同步改为 `await`）、`loadGateAudit` 5 条、`components.spec.js` 50/50。
- ⚠→✅ **既有红（非本卡引入）已于 2026-11-15 由独立原子任务修复**：见 §11.3 与 `A-PLAN.md` 文末「四阶段收口登记」。本卡验收时点为 193 passed / 1 failed；修复后全量 `npm run test` **194 passed / 194 总计**。
- 本卡验收：`npm run build` ✓（77 modules）、`npm run check:tokens` ✓（PASS=74 / FAIL=0）、`npm run lint` ✓、后端 `python -m pytest -q` ✓（42 passed / 36 skipped）。

> **口径**：本卡是 B10 解封后按 §11.2 时序解锁的剩余开发缺口，**不是 F04 测试执行**，也不自证 B10 或鉴权放行。
