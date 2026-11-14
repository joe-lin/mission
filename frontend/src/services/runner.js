// ============================================================================
// runner.js —— 自动引擎调度器（arch.md §5.3 / §6；A-PLAN T06）。
//
// 红线：只管 setTimeout / clearTimeout / autoDelay，**不承载任何业务判断**，
// 不 import Vue / Pinia / store / engine。下一个动作由 useAutoRunner 在 tick
// 内向 store.nextAutoAction 查询后 dispatch，runner 不认识「动作」这个概念。
// ============================================================================
let _timer = null

// prefers-reduced-motion 下 120ms，否则 620ms（prd.md §2.6）；只影响节奏。
export function autoDelay() {
  if (typeof window !== 'undefined' && window.matchMedia) {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 120 : 620
  }
  return 620
}

// 排下一次 tick。重复调用只保留一个在途定时器（先清后设）。
export function schedule(fn) {
  clear()
  _timer = setTimeout(() => {
    _timer = null
    fn()
  }, autoDelay())
}

export function clear() {
  if (_timer !== null) {
    clearTimeout(_timer)
    _timer = null
  }
}

export const isScheduled = () => _timer !== null
