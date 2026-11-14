// ============================================================================
// state.js —— 初始状态工厂 + 深拷贝（arch.md §5.1 / §6；A-PLAN T04）。
// 纯 JS：不 import Vue / Pinia / 组件，可被 node 直接驱动（可测性红线 BR-10）。
//
// 状态字段与 stores/mission.js 平铺字段一一对应，dispatch 时组装快照传入
// engine.applyAction，再把返回的新 state 逐字段写回响应式容器。
// log / clock / events 属展示层职责：引擎只返回 logs:[{kind,tx}] 增量，
// 由 store 统一 stamp() 后追加（arch.md §4 契约）。
// ============================================================================
import {
  TOPIC_DEFAULT, BUDGET_DEFAULT, DEADLINE_DEFAULT, FORBID_DEFAULT,
  ROLES_DEFAULT, PLAN_SEED
} from './fixtures.js'

// clonePlan：deps 数组必须 slice（arch.md §6），不得直接改 PLAN_SEED。
// on=true 为 Stage 03 勾选态初值；seq 从 0 起，add-plan 生成 P6、P7…
export function clonePlan() {
  return PLAN_SEED.map((p) => ({ ...p, deps: p.deps.slice(), on: true }))
}

export function createInitialState(keep = {}) {
  return {
    // —— Stage 01 议题与约束 ——
    topic: TOPIC_DEFAULT,
    budget: BUDGET_DEFAULT,
    deadline: DEADLINE_DEFAULT,
    forbid: FORBID_DEFAULT,
    roles: ROLES_DEFAULT.slice(),

    // —— Stage 03 计划契约 ——
    plan: clonePlan(),
    seq: 0,
    tasks: {},
    execStep: 0,

    // —— 闸门（Gate 1 确认计划 / Gate 2 副作用审批 / Gate 3 验收）——
    gateOpen: false,
    gateDone: false,
    gateManual: keep.gateManual ?? false,
    verified: false,

    // —— 自动链（RunFSM）——
    auto: keep.auto ?? false,
    autoRunning: false,
    autoPausedByGate: false,
    autoSteps: 0,

    // —— 导航 ——
    stage: 1,
    maxStage: 1
    // clock 不进引擎 state：由 store 独占管理，每条 log +1 分钟（BR-08），
    // 避免「引擎里一份、store 里一份」的 token/状态双写（arch.md §14）。
  }
}

// 引擎内部用的浅快照：把可变集合复制一份，保证 applyAction 不改动入参
// （纯函数约束）。store.dispatch 每次传入全新快照，引擎内仍做一次防御性拷贝。
export function snapshotState(s) {
  return {
    ...s,
    roles: (s.roles || []).slice(),
    plan: (s.plan || []).map((p) => ({ ...p, deps: (p.deps || []).slice() })),
    tasks: Object.fromEntries(
      Object.entries(s.tasks || {}).map(([id, t]) => [id, { ...t }])
    )
  }
}
