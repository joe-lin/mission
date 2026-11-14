// ============================================================================
// useAutoRunner.js —— 组件侧接入 runner 的生命周期封装（arch.md §3/§5.3；A-PLAN T06）。
//
// 桥接职责：把 runner 的 schedule/clear 注入 store（bindRunner），并在每次 tick
// 查询 store.nextAutoAction 后经 store.dispatch(next, {source:'auto'}) 分发，
// 保证「人工点击与自动引擎共用同一动作分发入口」（BR-09）。
// 业务判断（挂闸门 / 停机）只读 store 状态，不写在 runner 里（BR-10）。
// ============================================================================
import { onUnmounted } from 'vue'
import { useMissionStore, bindRunner } from '@/stores/mission.js'
import * as runner from '@/services/runner.js'

export function useAutoRunner() {
  const store = useMissionStore()

  function tick() {
    if (!store.autoRunning) return

    // gateManual=true 且到达 Gate 2 → 挂起，交还人工授权（FR-10）
    if (store.autoWaitGate) {
      store.dispatch('hold-at-gate')
      return
    }

    const next = store.nextAutoAction
    if (!next) {
      // 14 步走完 / 已验收 → 停机，不残留定时器
      runner.clear()
      return
    }
    store.dispatch(next, { source: 'auto' })
    // dispatch 内 engine 的 effects.runner 会决定是否排下一次；
    // 若该步未显式 schedule（例如 verified 收尾），这里兜底续跑。
    if (store.autoRunning && !runner.isScheduled()) runner.schedule(tick)
  }

  // 注入 store 的调度钩子（store 不 import runner，避免循环依赖）
  bindRunner({
    schedule: () => runner.schedule(tick),
    clear: () => runner.clear()
  })

  onUnmounted(() => runner.clear())

  return { tick, stop: () => runner.clear() }
}
