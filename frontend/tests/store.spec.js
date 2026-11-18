// ============================================================================
// tests/store.spec.js —— F03 刷新复原态 + F04 Gate 2 授权撤销（store 层）
//
// 判据：resumeMission 四态、retryResume 早返、syncMissionUrl 的 URL 同步与
//   无 history 环境安全跳过、createMission 写 ?m=、reset 清 ?m=、revokeGate
//   状态恢复。仅覆盖 store 行为；覆盖率硬门槛（src/domain）由 engine 的
//   'revoke-gate' 用例一并满足（见文末 revokeGate 测试 dispatch 链路）。
// ============================================================================
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '@/stores/mission.js'

beforeEach(() => setActivePinia(createPinia()))

function jsonOk(data) {
  return { ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) }
}

// GET /missions/{id} 的真实契约（MissionReconcileOut，app/schemas/mission.py:131）：
// { mission, plan_items, task_runtimes, event_logs, reconciled_at }。
// F03 既有红即源于旧 stub 把 mission 铺平在顶层，而 resumeMission 要求 m.mission。
function missionOk(mission = { id: 7, version: 3 }) {
  return jsonOk({
    mission,
    plan_items: [],
    task_runtimes: [],
    event_logs: [],
    reconciled_at: '2026-11-15 00:00:00'
  })
}

function stubFetch(impl) {
  return vi.stubGlobal('fetch', vi.fn(impl))
}

describe('5 步编排默认模式', () => {
  it('flowMode 初始为 live（真实接口，用户拍板 2026-11-18）', () => {
    const s = useMissionStore()
    expect(s.flowMode).toBe('live')
  })

  it('切议题 reset 不重置用户选择的模式', () => {
    const s = useMissionStore()
    s.flowMode = 'dry_run'
    s.dispatch('reset')
    expect(s.flowMode).toBe('dry_run') // 保留用户切换，不强制回到 live
  })
})

describe('F03 · resumeMission 四态', () => {
  it('id 为空 → empty', async () => {
    const s = useMissionStore()
    await s.resumeMission('')
    expect(s.recoveryStatus).toBe('empty')
  })

  it('服务端返回 null → empty', async () => {
    const s = useMissionStore()
    stubFetch(async () => jsonOk(null))
    await s.resumeMission('99')
    expect(s.recoveryStatus).toBe('empty')
  })

  it('成功 → ready（missionId / version 落地，reconcile 合并事件）', async () => {
    const s = useMissionStore()
    stubFetch(async (url) => {
      if (url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/gates')) return jsonOk([])
      return missionOk({ id: 7, version: 3 })
    })
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('ready')
    expect(s.missionId).toBe(7)
    expect(s.missionVersion).toBe(3)
    expect(s.mission.id).toBe(7) // reconcile 真正落地，而非只改了 recoveryStatus
    expect(s.error).toBeNull()   // 防止 reconcile 抛错被 catch 吞掉形成「假绿」
  })

  it('fetch 抛错 → error（request 归一化网络文案）', async () => {
    const s = useMissionStore()
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('network down') }))
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('error')
    expect(s.error).toContain('网络不可达')
  })
})

describe('F03 · retryResume', () => {
  it('missionId 为空 → 直接返回不抛错', async () => {
    const s = useMissionStore()
    const r = await s.retryResume()
    expect(r).toBeUndefined()
  })

  it('missionId 有值 → 重新调 resumeMission(id)', async () => {
    const s = useMissionStore()
    s.missionId = '7'
    const spy = vi.spyOn(s, 'resumeMission')
    stubFetch(async () => missionOk({ id: 7, version: 1 }))
    await s.retryResume()
    expect(spy).toHaveBeenCalledWith('7')
  })
})

describe('F03 · syncMissionUrl / createMission / reset', () => {
  it('createMission 成功后把议题 id 同步到 URL（F03 接线）', async () => {
    const s = useMissionStore()
    const spy = vi.spyOn(s, 'syncMissionUrl')
    s.topic = 't'; s.budget = 'b'; s.deadline = 'd'; s.roles = ['pm', 'eng']
    stubFetch(async (url, opts) => {
      if (opts && opts.method === 'POST' && url.endsWith('/missions')) return jsonOk({ id: 12, version: 1 })
      if (opts && opts.method === 'POST' && url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/missions/')) return missionOk({ id: 12, version: 1 })
      return jsonOk({})
    })
    await s.createMission()
    expect(s.missionId).toBe(12)
    expect(s.recoveryStatus).toBe('ready')
    expect(spy).toHaveBeenCalledWith(12)
    expect(s.mission.id).toBe(12) // 原 stub 会让 reconcile 抛错被吞，此断言防「假绿」
    expect(s.error).toBeNull()
  })

  it('reset 清除 URL 上的 ?m= 并复位 recoveryStatus', async () => {
    const replace = vi.spyOn(window.history, 'replaceState').mockImplementation(() => {})
    const s = useMissionStore()
    s.recoveryStatus = 'ready'
    s.missionId = '12'
    s.syncMissionUrl(12) // 先写一次
    const before = replace.mock.calls.length
    s.dispatch('reset')
    expect(s.recoveryStatus).toBe('idle')
    const clearedUrl = replace.mock.calls[replace.mock.calls.length - 1][2]
    expect(clearedUrl).not.toContain('m=12')
    expect(replace.mock.calls.length).toBeGreaterThan(before)
    replace.mockRestore()
  })

  it('syncMissionUrl 在无 history 环境下安全跳过（不抛错）', () => {
    const s = useMissionStore()
    const real = global.window
    vi.stubGlobal('window', { location: { href: 'http://localhost/' } })
    expect(() => s.syncMissionUrl(5)).not.toThrow()
    vi.unstubAllGlobals()
    global.window = real
  })
})

describe('F04 · revokeGate（状态机 + 离线降级；写库用例见 §13）', () => {
  it('已授权后撤销 → gateDone=false / gateOpen=true / gateAudit=null', async () => {
    const s = useMissionStore()
    s.gateAudit = { id: 'AUD-1', status: 'approved', canRevoke: true }
    s.dispatch('approve') // 模拟已授权
    expect(s.gateDone).toBe(true)
    await s.revokeGate()
    expect(s.gateDone).toBe(false)
    expect(s.gateOpen).toBe(true) // 回到待授权态，弹层重开
    expect(s.gateAudit).toBeNull()
  })

  it('engine revoke-gate 落日志「授权已撤销」', async () => {
    const s = useMissionStore()
    s.dispatch('approve')
    await s.revokeGate()
    expect(s.events.some((e) => e.tx.includes('授权已撤销'))).toBe(true)
  })
})

// ============================================================================
// F04 · Tier B 接线：GET /gates → gateAudit（docs/usability-test-f04-gate2.md §11）
// ============================================================================
describe('F04 · loadGateAudit（决策历史折叠）', () => {
  const rows = [
    { id: 11, decision: 'approved', decided_at: '2026-11-14 09:00', actor_ref: 'joe', reason: '文案已过审' },
    { id: 12, decision: 'revoked', decided_at: '2026-11-14 09:05', actor_ref: 'joe', reason: '' }
  ]

  it('数组响应 → 折叠成当前生效决策 + 全量轨迹', async () => {
    const s = useMissionStore()
    stubFetch(async () => jsonOk(rows))
    await s.loadGateAudit(7)
    expect(s.gateAudit.id).toBe(12)
    expect(s.gateAudit.status).toBe('revoked')
    expect(s.gateAudit.canRevoke).toBe(false)
    expect(s.gateAudit.history).toHaveLength(2)
    expect(s.gateAudit.history[0]).toEqual({
      id: 11, decision: 'approved', decidedAt: '2026-11-14 09:00', actor: 'joe', reason: '文案已过审'
    })
  })

  it('末端为 approved → canRevoke=true', async () => {
    const s = useMissionStore()
    stubFetch(async () => jsonOk([rows[0]]))
    await s.loadGateAudit(7)
    expect(s.gateAudit.canRevoke).toBe(true)
    expect(s.gateAudit.id).toBe(11)
  })

  it('空数组 / 非数组 / 请求失败 → 清空为 null，且不打断主流程', async () => {
    const s = useMissionStore()
    stubFetch(async () => jsonOk([]))
    await s.loadGateAudit(7)
    expect(s.gateAudit).toBeNull()

    stubFetch(async () => jsonOk({ id: 7 }))
    s.gateAudit = { id: 'stale' }
    await s.loadGateAudit(7)
    expect(s.gateAudit).toBeNull()

    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down') }))
    s.gateAudit = { id: 'stale' }
    await expect(s.loadGateAudit(7)).resolves.toBeUndefined()
    expect(s.gateAudit).toBeNull()
  })

  it('无 id 且 missionId 为空 → 不发请求，保持原值', async () => {
    const s = useMissionStore()
    const spy = vi.fn(async () => jsonOk(rows))
    stubFetch(spy)
    s.gateAudit = { id: 'keep' }
    await s.loadGateAudit()
    expect(spy).not.toHaveBeenCalled()
    expect(s.gateAudit).toEqual({ id: 'keep' })
  })

  it('resumeMission 成功后自动拉取审计（刷新可见）', async () => {
    const s = useMissionStore()
    stubFetch(async (url) => {
      if (url.includes('/gates')) {
        return jsonOk([{ id: 21, decision: 'approved', decided_at: '09:00', actor_ref: '', reason: '' }])
      }
      if (url.includes('/events')) return jsonOk({ id: 1 })
      // 统一走真实契约 helper（MissionReconcileOut，见文件头 missionOk）
      return missionOk({ id: 7, version: 3 })
    })
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('ready')
    expect(s.gateAudit?.id).toBe(21)
  })
})

// ============================================================================
// F04 · 撤销写路径（B10 解封后接线，docs/usability-test-f04-gate2.md §13）
// 覆盖：写库成功 / 离线不发请求 / 写库失败降级 / 读轨迹失败 / 空响应 / 并发防重
// ============================================================================
describe('F04 · revokeGate → POST /gates（decision=revoked）', () => {
  const decision = {
    mission: { id: 7, version: 4, gate_done: 0, gate_open: 1 },
    decision: 'revoked',
    gate_approval: { id: 31, decision: 'revoked' },
    audit: { id: 41 }
  }
  const history = [
    { id: 30, decision: 'approved', decided_at: '09:00', actor_ref: 'user:joe', reason: '' },
    { id: 31, decision: 'revoked', decided_at: '09:05', actor_ref: 'user:joe', reason: '用户撤销 Gate 2 授权' }
  ]

  function stubGateWrite(opts = {}) {
    const spy = vi.fn(async (url, o) => {
      if (url.includes('/events')) return jsonOk({ id: 1, seq: 99 })
      if (url.includes('/gates')) {
        if (o && o.method === 'POST') {
          if (opts.postError) {
            return { ok: true, status: 200, json: async () => ({ code: 400, data: null, message: opts.postError }) }
          }
          return jsonOk(opts.emptyPost ? null : decision)
        }
        if (opts.getError) throw new Error(opts.getError)
        return jsonOk(history)
      }
      return jsonOk({})
    })
    vi.stubGlobal('fetch', spy)
    return spy
  }

  const postCalls = (spy) =>
    spy.mock.calls.filter(([url, o]) => url.includes('/gates') && o && o.method === 'POST')

  function approvedStore(id = 7) {
    const s = useMissionStore()
    s.missionId = id
    s.mission = { id, version: 3, gate_done: 1, gate_open: 0 }
    s.gateAudit = { id: 30, status: 'approved', canRevoke: true, history: [] }
    s.dispatch('approve')
    return s
  }

  it('写库成功 → 请求体为 revoked，同步服务端 mission，轨迹末端变 revoked', async () => {
    const s = approvedStore()
    const spy = stubGateWrite()
    await s.revokeGate()

    expect(postCalls(spy)).toHaveLength(1)
    const [url, o] = postCalls(spy)[0]
    expect(url).toContain('/missions/7/gates')
    expect(JSON.parse(o.body)).toEqual({
      decision: 'revoked',
      reason: '用户撤销 Gate 2 授权'
    })
    expect(s.gateDone).toBe(false)
    expect(s.gateOpen).toBe(true)
    expect(s.mission.gate_done).toBe(0)
    expect(s.missionVersion).toBe(4)
    expect(s.gateAudit.status).toBe('revoked')
    expect(s.gateAudit.canRevoke).toBe(false)
    expect(s.gateAudit.history.map((h) => h.decision)).toEqual(['approved', 'revoked'])
    expect(s.gateRevoking).toBe(false)
  })

  it('未落库（离线）→ 不发任何请求，状态机仍复位且审计保持空态', async () => {
    const s = useMissionStore()
    const spy = stubGateWrite()
    s.gateAudit = { id: 'AUD-1' }
    s.dispatch('approve')
    await s.revokeGate()
    expect(spy).not.toHaveBeenCalled()
    expect(s.gateDone).toBe(false)
    expect(s.gateOpen).toBe(true)
    expect(s.gateAudit).toBeNull()
  })

  it('POST 业务失败 → 不回滚状态机，审计置空并给出 warn 日志与 toast', async () => {
    const s = approvedStore()
    stubGateWrite({ postError: '议题不存在' })
    await s.revokeGate()
    expect(s.gateDone).toBe(false)
    expect(s.gateAudit).toBeNull()
    expect(s.events.some((e) => e.tx.includes('撤销未写入审计：议题不存在'))).toBe(true)
    expect(s.toast.text).toContain('撤销未写入审计')
    expect(s.gateRevoking).toBe(false)
  })

  it('POST 成功但 GET /gates 失败 → 不抛错，审计回落空态', async () => {
    const s = approvedStore()
    stubGateWrite({ getError: 'down' })
    await expect(s.revokeGate()).resolves.toBeUndefined()
    expect(s.mission.gate_done).toBe(0)
    expect(s.gateAudit).toBeNull()
    expect(s.gateRevoking).toBe(false)
  })

  it('离线夹具返回空响应 → 不假装已留痕', async () => {
    const s = approvedStore()
    stubGateWrite({ emptyPost: true })
    await s.revokeGate()
    expect(s.gateAudit).toBeNull()
    expect(s.gateRevoking).toBe(false)
  })

  it('并发重复调用 → 只写一条 revoked 决策行', async () => {
    const s = approvedStore()
    const spy = stubGateWrite()
    await Promise.all([s.revokeGate(), s.revokeGate()])
    expect(postCalls(spy)).toHaveLength(1)
    expect(s.gateRevoking).toBe(false)
  })
})

// ============================================================================
// F03 · 状态回写（PUT 乐观锁 / 合并写）与刷新复原回填
// 修复 A-PLAN.md:690「刷新后不重组状态」：推进写服务端、复原读服务端。
// ============================================================================
describe('F03 · 状态回写与刷新复原', () => {
  // 刷新微任务：dispatch 里的 _flushStateSync 是 fire-and-forget，不 await。
  const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

  function stubStateSync(opts = {}) {
    let version = 3
    const spy = vi.fn(async (url, o) => {
      if (url.includes('/events')) return jsonOk({ id: 1, seq: 99 })
      if (url.includes('/gates')) return jsonOk([])
      if (o && o.method === 'PUT' && url.includes('/missions/')) {
        if (opts.conflict) {
          return {
            ok: false, status: 409,
            json: async () => ({
              code: 40900, data: null,
              message: '版本冲突：服务端版本 9，客户端携带 3，请刷新后重试'
            })
          }
        }
        if (opts.putError) {
          return {
            ok: true, status: 200,
            json: async () => ({ code: 400, data: null, message: opts.putError })
          }
        }
        version += 1
        return jsonOk({ id: 7, version })
      }
      // GET /missions：409 对齐 version 时取服务端权威值 9
      return missionOk({ id: 7, version: 9 })
    })
    vi.stubGlobal('fetch', spy)
    return spy
  }

  const puts = (spy) => spy.mock.calls.filter(([, o]) => o && o.method === 'PUT')

  function persisted() {
    const s = useMissionStore()
    s.missionId = 7
    s.missionVersion = 3
    return s
  }

  it('dispatch 后按 version 发 PUT，boolean 转 0/1，成功推进 missionVersion', async () => {
    const s = persisted()
    const spy = stubStateSync()
    s.dispatch('toggle-auto')
    await flush()
    expect(puts(spy)).toHaveLength(1)
    const [url, o] = puts(spy)[0]
    expect(url).toContain('/missions/7')
    const body = JSON.parse(o.body)
    expect(body.version).toBe(3)
    expect(body.stage).toBe(s.stage)
    expect(body.exec_step).toBe(s.execStep)
    expect(body.clock).toBe(s.clock)
    expect(body.auto).toBe(1)
    expect(body.gate_open).toBe(0)
    expect(body.verified).toBe(0)
    expect(body.auto_steps).toBe(0)
    expect(s.missionVersion).toBe(4)
    expect(s.stateSyncError).toBeNull()
  })

  it('连续 dispatch 合并为串行写：后续 PUT 携带已推进的 version', async () => {
    const s = persisted()
    const spy = stubStateSync()
    s.dispatch('toggle-auto')
    s.dispatch('toggle-auto')
    s.dispatch('toggle-auto')
    await flush()
    const ps = puts(spy)
    expect(ps.length).toBeGreaterThanOrEqual(2) // 首次 + 至少一次续写（合并）
    expect(ps.length).toBeLessThanOrEqual(3)
    expect(JSON.parse(ps[0][1].body).version).toBe(3)
    expect(JSON.parse(ps[1][1].body).version).toBe(4) // 不是同一个旧 version → 不会 409
    expect(s.missionVersion).toBe(3 + ps.length)
  })

  it('PUT 业务失败 → 状态机仍推进，记 stateSyncError + warn 日志 + toast', async () => {
    const s = persisted()
    stubStateSync({ putError: '服务不可用' })
    const r = s.dispatch('toggle-auto')
    await flush()
    expect(r).toBeTruthy()
    expect(s.auto).toBe(true)
    expect(s.stateSyncError).toContain('服务不可用')
    expect(s.events.some((e) => e.tx.includes('状态未同步：服务不可用'))).toBe(true)
    expect(s.toast.text).toContain('状态未同步')
  })

  it('409 版本冲突 → 只对齐 version，不用服务端状态覆盖本地进度', async () => {
    const s = persisted()
    stubStateSync({ conflict: true })
    s.dispatch('toggle-auto')
    await flush()
    expect(s.stateSyncError).toContain('版本冲突')
    expect(s.missionVersion).toBe(9)
    expect(s.auto).toBe(true) // 本地进度保留
  })

  it('未落库 / reset → 不发 PUT，且 reset 清空回写状态', async () => {
    const s = useMissionStore()
    const spy = stubStateSync()
    s.dispatch('toggle-auto')
    await flush()
    expect(puts(spy)).toHaveLength(0)

    s.missionId = 7
    s.missionVersion = 3
    s.stateSyncError = 'stale'
    s.dispatch('reset')
    await flush()
    expect(puts(spy)).toHaveLength(0)
    expect(s.missionId).toBeNull()
    expect(s.stateSyncError).toBeNull()
  })

  const serverMission = {
    id: 7, version: 8, topic: '恢复的议题', budget: '¥20,000', deadline: '14 天',
    forbid: null, roles: ['pm', 'eng'], stage: 5, max_stage: 5, clock: 560,
    exec_step: 8, seq: 1, gate_open: 0, gate_done: 1, gate_manual: 0,
    verified: 1, auto: 1, auto_running: 0, auto_paused_by_gate: 0, auto_steps: 14
  }

  function stubReconcile(extra = {}) {
    const spy = vi.fn(async (url) => {
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/events')) return jsonOk({ id: 1, seq: 99 })
      return jsonOk({
        mission: serverMission,
        plan_items: extra.plan_items || [],
        task_runtimes: extra.task_runtimes || [],
        event_logs: extra.event_logs || [],
        reconciled_at: '2026-11-15 00:00:00'
      })
    })
    vi.stubGlobal('fetch', spy)
    return spy
  }

  it('resumeMission 回填服务端标量状态（stage / verified / gate / autoSteps / clock）', async () => {
    const s = useMissionStore()
    stubReconcile()
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('ready')
    expect(s.stage).toBe(5)
    expect(s.maxStage).toBe(5)
    expect(s.execStep).toBe(8)
    expect(s.clock).toBe(560)
    expect(s.verified).toBe(true)
    expect(s.gateDone).toBe(true)
    expect(s.gateOpen).toBe(false)
    expect(s.auto).toBe(true)
    expect(s.autoRunning).toBe(false)
    expect(s.autoSteps).toBe(14)
    expect(s.missionVersion).toBe(8)
    expect(s.topic).toBe('恢复的议题')
    expect(s.roles).toEqual(['pm', 'eng'])
    expect(s.gateModalOpen).toBe(false)
  })

  it('后端无 plan_item 行 → 回落 PLAN_SEED 基线 + 空 tasks，不伪造完成态', async () => {
    const s = useMissionStore()
    stubReconcile()
    await s.resumeMission('7')
    expect(s.plan).toHaveLength(5)
    expect(s.plan[0].id).toBe('P1')
    expect(Object.keys(s.tasks)).toHaveLength(0)
    expect(s.doneCount).toBe(0)
  })

  it('后端有 plan_item / task_runtime 行 → 重组 plan 与 tasks 并正确计算达成度', async () => {
    const s = useMissionStore()
    const plan_items = [
      {
        id: 101, code: 'P1', title: '竞品调研', type: 'research', deps: [],
        dod: 'dod', level: 'read', agent: 'research', is_parallel: 1,
        is_on: 1, fail_strategy: '重试'
      },
      {
        id: 102, code: 'P2', title: '合规红线', type: 'compliance', deps: [],
        dod: 'dod', level: 'read', agent: 'legal', is_parallel: 1,
        is_on: 1, fail_strategy: '转人工'
      }
    ]
    const task_runtimes = [
      { plan_item_id: 101, status: 'done', progress: 100, note: '完成', out_count: 2 },
      { plan_item_id: 102, status: 'queued', progress: 0, note: '待派发', out_count: 0 }
    ]
    stubReconcile({ plan_items, task_runtimes })
    await s.resumeMission('7')
    expect(s.plan.map((p) => p.id)).toEqual(['P1', 'P2'])
    expect(s.plan[0].parallel).toBe(true)
    expect(s.plan[0].on).toBe(true)
    expect(s.tasks.P1).toEqual({ status: 'done', progress: 100, note: '完成', out: 2 })
    expect(s.doneCount).toBe(1)
    expect(s.achievement).toBe(50)
  })

  it('部分确认复原：is_on 恒为 1，但只有已派发项计入启用（管理任务数=1）', async () => {
    // 真实场景：建题时 5 项 is_on 恒 1，用户只勾 P4 → 服务端只派发 P4
    // （confirm 只为确认项建 task_runtime，且不改写 is_on）。
    // 复原时启用集合必须以「已派发」为准，否则未派发项会被算进进度分母、
    // 表现为「管理任务 5 项、进度 0%」，推进时看起来毫无进展。
    const s = useMissionStore()
    const plan_items = [
      { id: 101, code: 'P1', title: '竞品调研', type: 'research', deps: [], dod: 'dod', level: 'read', agent: 'research', is_parallel: 1, is_on: 1, fail_strategy: '重试' },
      { id: 104, code: 'P4', title: '埋点方案', type: 'analytics', deps: [], dod: 'dod', level: 'sandbox', agent: 'data', is_parallel: 0, is_on: 1, fail_strategy: '重试' }
    ]
    const task_runtimes = [
      { plan_item_id: 104, status: 'running', progress: 28, note: '执行中', out_count: 0 }
    ]
    stubReconcile({ plan_items, task_runtimes })
    await s.resumeMission('7')
    expect(s.plan.map((p) => p.on)).toEqual([false, true]) // 只 P4 启用
    expect(s.tasks.P1).toBeUndefined() // 未派发项不补兜底
    expect(s.tasks.P4.progress).toBe(28)
    expect(s.doneCount).toBe(0)
    expect(s.overallPct).toBe(28) // 分母只含已派发项，不被未派发项稀释
  })

  it('后端有 plan_item 但无 task_runtime 行 → 补 queued 兜底，advance 可推进', async () => {
    const s = useMissionStore()
    const plan_items = [
      {
        id: 101, code: 'P1', title: '竞品调研', type: 'research', deps: [],
        dod: 'dod', level: 'read', agent: 'research', is_parallel: 1,
        is_on: 1, fail_strategy: '重试'
      },
      {
        id: 102, code: 'P2', title: '上线红线', type: 'compliance', deps: [],
        dod: 'dod', level: 'read', agent: 'legal', is_parallel: 1,
        is_on: 1, fail_strategy: '转人工'
      }
    ]
    stubReconcile({ plan_items, task_runtimes: [] })
    await s.resumeMission('7')
    // confirm 语义等价兜底：启用中的计划项全部补 queued（不伪造完成态）
    expect(s.tasks.P1).toEqual({ status: 'queued', progress: 0, note: '等待主 Agent 派发', out: 0 })
    expect(s.tasks.P2).toEqual({ status: 'queued', progress: 0, note: '等待主 Agent 派发', out: 0 })
    // 推进后 EXEC_STEPS 第 1 步 writes 可真正写入（修复前 applyWrite 因缺 runtime 全跳过）；
    // stub 议题 verified=1 会触发 BR-11 拦截推进，先还原为执行中状态。
    s.verified = false
    s.gateDone = false
    s.execStep = 0
    s.dispatch('advance')
    expect(s.tasks.P1.status).toBe('running')
    // 派发集合（P1/P2）不满足原剧本适用条件 → 走自适应阶梯（step1 = 12）。
    // 原剧本是为 P1–P5 编排的 8 步叙事，裁剪后 step3/step4 写入会完全落空，
    // 故整段改走自适应，保证「每次推进都有真实变化」。
    expect(s.tasks.P1.progress).toBe(12)
    expect(s.execStep).toBe(1)
  })

  it('createMission 后的常规对账不 hydrate，不覆盖用户本地计划', async () => {
    const s = useMissionStore()
    s.topic = 't'; s.budget = 'b'; s.deadline = 'd'; s.roles = ['pm', 'eng']
    s.plan = [{ id: 'PX', on: false, deps: [], title: '自定义计划' }]
    stubFetch(async (url, opts) => {
      if (opts && opts.method === 'POST' && url.endsWith('/missions')) return jsonOk({ id: 12, version: 1 })
      if (opts && opts.method === 'POST' && url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/gates')) return jsonOk([])
      return missionOk({ id: 12, version: 1 })
    })
    await s.createMission()
    expect(s.plan[0].id).toBe('PX') // reconcile(hydrate=false) 不覆盖
    expect(s.missionId).toBe(12)
  })
})

// D4：事件流时间改用服务端 created_at 的真实时刻（UTC ISO，含日期），
// tm 仍是表 CHECK 限定的 HH:MM 模拟时钟，仅作离线基线逐字兜底。
describe('D4 · 事件流真实时间', () => {
  it('pushLog 本地即时事件带 ISO UTC 时刻；reset 初始条目保持逐字基线', () => {
    const s = useMissionStore()
    s.dispatch('reset') // 初始 09:02 条目由 reset action 生成，新建 store 时 events 为空
    expect(s.events).toHaveLength(1)
    expect(s.events[0].tm).toBe('09:02')
    expect(s.events[0].at).toBeUndefined()
    const ev = s.pushLog('ok', '测试事件')
    expect(ev.at).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/)
  })

  it('落库后用服务端 created_at 覆盖为 UTC 权威时间', async () => {
    const s = useMissionStore()
    s.missionId = 7
    stubFetch(async () => jsonOk({ id: 1, seq: 2, created_at: '2026-11-15 05:30:03' }))
    const ev = await s.pushLogPersist('info', '已召集 4 位专家，开始圆桌议事')
    expect(ev.seq).toBe(2)
    expect(ev.at).toBe('2026-11-15T05:30:03Z')
  })

  it('resumeMission 复原时从 event_logs.created_at 恢复真实时间（含本地草稿补齐）', async () => {
    const s = useMissionStore()
    s.events = [{ seq: 1, tm: '09:02', kind: 'info', tx: '本地草稿：议题已创建' }]
    stubFetch(async (url) => {
      if (url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/deliberation')) return jsonOk({ source: 'fixture', discussion: [], consensus: null })
      return jsonOk({
        mission: { id: 7, version: 3 },
        plan_items: [], task_runtimes: [],
        event_logs: [
          { id: 1, mission_id: 7, seq: 1, tm: '09:03', kind: 'ok', tx: '议题已创建 #7', created_at: '2026-11-15 05:29:59', version: 1 },
          { id: 2, mission_id: 7, seq: 2, tm: '09:04', kind: 'info', tx: '已召集专家', created_at: '2026-11-15 05:30:03', version: 1 }
        ],
        reconciled_at: '2026-11-15 06:00:00'
      })
    })
    await s.resumeMission('7')
    expect(s.events).toHaveLength(2)
    expect(s.events.map((e) => e.at)).toEqual([
      '2026-11-15T05:29:59Z', '2026-11-15T05:30:03Z'
    ])
    expect(s.events[0].tm).toBe('09:02') // 本地草稿基线 tm 不被覆盖
    expect(s.events[1].tm).toBe('09:04')
  })
})

// 长期方案：confirm 派发把启用项 code 交后端幂等落 queued task_runtime。
describe('长期方案 · confirm 落库 task_runtime（服务端为事实源）', () => {
  it('dispatch confirm 后 POST /plan/confirm：codes 只含启用项，items 含全量计划', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [
      { id: 'P1', on: true, title: 'A', type: 'research', deps: [], dod: 'd', level: 'read', agent: 'research', parallel: true, fail: '重试' },
      { id: 'P2', on: false, title: 'B', type: 'build', deps: [], dod: 'd', level: 'sandbox', agent: 'eng', parallel: false, fail: '重试' },
      { id: 'P3', on: true, title: 'C', type: 'analytics', deps: [], dod: 'd', level: 'sandbox', agent: 'data', parallel: false, fail: '重试' }
    ]
    const calls = []
    stubFetch(async (url, opts) => {
      if (url.includes('/plan/confirm')) {
        calls.push({ url, body: JSON.parse(opts.body) })
        return jsonOk({ mission_id: 10, confirmed: ['P1', 'P3'], skipped: [] })
      }
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/events')) return jsonOk({ id: 1, seq: 99 })
      return jsonOk({ id: 10, version: 1 })
    })
    s.dispatch('confirm')
    await vi.waitFor(() => expect(calls.length).toBe(1))
    expect(calls[0].url).toContain('/missions/10/plan/confirm')
    // codes：仅启用项，不含 P2（勾选集的语义不变）
    expect(calls[0].body.codes).toEqual(['P1', 'P3'])
    // items：全量计划（P2 也在内，服务端据此 upsert plan_item；
    // is_on 仍由 codes 决定，故未勾选的 P2 落库为停用）
    expect(calls[0].body.items.map((i) => i.code)).toEqual(['P1', 'P2', 'P3'])
    expect(calls[0].body.items[0]).toMatchObject({
      code: 'P1', title: 'A', type: 'research', level: 'read',
      agent: 'research', fail_strategy: '重试', is_parallel: 1
    })
    expect(s.tasks.P1.status).toBe('queued') // 本地 confirm 语义不变
  })

  it('未落库（missionId 为空）→ 不发 confirmPlan 请求', async () => {
    const s = useMissionStore()
    s.missionId = null
    s.plan = [{ id: 'P1', on: true }]
    const spy = vi.fn(async (url) => {
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    vi.stubGlobal('fetch', spy)
    s.dispatch('confirm')
    expect(spy.mock.calls.some(([url]) => url.includes('/plan/confirm'))).toBe(false)
  })

  it('后端落库失败 → 仅 toast 提示，不抛异常、不阻断本地推进', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [{ id: 'P1', on: true }]
    stubFetch(async (url) => {
      if (url.includes('/plan/confirm')) throw new Error('网络不可达')
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    expect(() => s.dispatch('confirm')).not.toThrow()
    await vi.waitFor(() => expect(s.toast && s.toast.text).toContain('计划派发未落库'))
    expect(s.tasks.P1.status).toBe('queued')
  })
})

// ============================================================================
// 服务端驱动推进（/advance）：后端为 task_runtime / event_log / 标量唯一写入方，
// 前端本地 engine 即时落地后用返回覆盖；失败保留本地结果（离线可跑通）。
// ============================================================================
describe('服务端驱动推进 · dispatch(advance) 走 /advance', () => {
  function advanceOk(overrides = {}) {
    return jsonOk({
      advanced: true,
      step_no: 1,
      mission: {
        id: 10, version: 2, exec_step: 1, gate_open: 0, gate_done: 0,
        gate_manual: 0, verified: 0, stage: 4, max_stage: 5, clock: 543,
        roles: ['pm', 'eng'], topic: 't'
      },
      events: [{ seq: 5, tm: '09:03', kind: 'info', tx: '服务端推进事件', created_at: '2026-11-15 06:03:00' }],
      task_runtimes: [
        { code: 'P1', plan_item_id: 1, status: 'running', progress: 40, note: '服务端权威进度', out_count: 0, version: 2 }
      ],
      audit: { id: 1, action: 'advance' },
      real: [],
      ...overrides
    })
  }

  it('已落库 advance → POST /advance，拿返回覆盖 tasks，不重复写 events/PUT', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '等待主 Agent 派发', out: 0 } }
    s.verified = false
    s.gateOpen = false
    s.execStep = 0
    s.roles = ['pm', 'eng']
    const clockBefore = s.clock
    const calls = []
    stubFetch(async (url, opts) => {
      const method = (opts && opts.method) || 'GET'
      calls.push({ url, method, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/advance')) return advanceOk()
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    s.dispatch('advance')
    // 本地 engine 落地时 status 已是 running/25，故必须等「服务端权威值 40」到达，
    // 否则 waitFor 会在后端覆盖前就通过（时序陷阱）。
    await vi.waitFor(() => expect(s.tasks.P1.progress).toBe(40))
    expect(calls.some((c) => c.url.includes('/missions/10/advance') && c.method === 'POST')).toBe(true)
    expect(s.tasks.P1.note).toBe('服务端权威进度')
    expect(s.execStep).toBe(1)
    expect(s.missionVersion).toBe(2)
    // 后端是唯一写入方：前端不再 append event、不再 PUT 标量
    expect(calls.some((c) => c.url.includes('/events'))).toBe(false)
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)
    // 防回归：后端 advance 不递增 clock、roles 是 JSON 字符串，覆盖会回退单调时钟 /
    // 破坏前端数组类型，故只覆盖推进相关标量。
    expect(s.clock).toBe(clockBefore + 1)
    expect(Array.isArray(s.roles)).toBe(true)
    expect(s.roles).toEqual(['pm', 'eng'])
    expect(s.advanceInFlight).toBe(false)
  })

  it('未落库（missionId 为空）→ 不发 /advance，本地 engine 照常推进', async () => {
    const s = useMissionStore()
    s.missionId = null
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '', out: 0 } }
    s.verified = false
    s.gateOpen = false
    s.execStep = 0
    const spy = vi.fn(async () => jsonOk({}))
    vi.stubGlobal('fetch', spy)
    s.dispatch('advance')
    expect(s.execStep).toBe(1)
    expect(s.tasks.P1.status).toBe('running')
    expect(spy.mock.calls.some(([url]) => url.includes('/advance'))).toBe(false)
  })

  it('后端推进失败 → toast 提示，保留本地结果，不回滚', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '', out: 0 } }
    s.verified = false
    s.gateOpen = false
    s.execStep = 0
    stubFetch(async (url) => {
      if (url.includes('/advance')) throw new Error('后端不可达')
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    s.dispatch('advance')
    expect(s.tasks.P1.status).toBe('running') // 本地即时结果保留
    expect(s.tasks.P1.progress).toBe(12) // 裁剪后走自适应阶梯（见上）
    await vi.waitFor(() => expect(s.toast && s.toast.text).toContain('服务端推进未生效'))
    expect(s.advanceInFlight).toBe(false)
  })

  it('后端 advanced=false（verified）→ 标量回填回滚本地乐观推进', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '', out: 0 } }
    s.verified = false
    s.gateOpen = false
    s.execStep = 0
    stubFetch(async (url) => {
      if (url.includes('/advance')) {
        return advanceOk({
          advanced: false,
          reason: 'verified',
          mission: {
            id: 10, version: 1, exec_step: 0, gate_open: 0, gate_done: 0,
            gate_manual: 0, verified: 1, stage: 4, max_stage: 5, clock: 542, roles: ['pm']
          },
          task_runtimes: [
            { code: 'P1', status: 'queued', progress: 0, note: '等待主 Agent 派发', out_count: 0 }
          ]
        })
      }
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    s.dispatch('advance')
    await vi.waitFor(() => expect(s.verified).toBe(true))
    expect(s.execStep).toBe(0) // 回滚
    expect(s.tasks.P1.status).toBe('queued')
  })
})

// 服务端驱动推进：并发 / 重放边界
describe('服务端驱动推进 · 并发与重放边界', () => {
  function baseStore() {
    const s = useMissionStore()
    s.missionId = 10
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '', out: 0 } }
    s.verified = false
    s.gateOpen = false
    s.execStep = 0
    return s
  }

  it('推进在途时再次 dispatch(advance) → 空操作，本地 STEP 不领先服务端', async () => {
    const s = baseStore()
    let resolveAdvance
    const pending = new Promise((resolve) => { resolveAdvance = resolve })
    stubFetch(async (url) => {
      if (url.includes('/advance')) {
        await pending
        return jsonOk({
          advanced: true, step_no: 1,
          mission: { id: 10, version: 2, exec_step: 1, gate_open: 0, gate_done: 0, gate_manual: 0, verified: 0 },
          task_runtimes: [{ code: 'P1', status: 'running', progress: 40, note: '权威', out_count: 0 }],
          events: []
        })
      }
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    s.dispatch('advance')
    expect(s.advanceInFlight).toBe(true)
    const firstStep = s.execStep
    const r2 = s.dispatch('advance')
    expect(r2.logs).toHaveLength(0)
    expect(s.execStep).toBe(firstStep) // 未再 +1
    resolveAdvance()
    await vi.waitFor(() => expect(s.advanceInFlight).toBe(false))
    expect(s.execStep).toBe(1)
  })

  it('请求在途时 reset → 旧响应不污染新会话、标记清零', async () => {
    const s = baseStore()
    let resolveAdvance
    const pending = new Promise((resolve) => { resolveAdvance = resolve })
    stubFetch(async (url) => {
      if (url.includes('/advance')) {
        await pending
        return jsonOk({
          advanced: true, step_no: 1,
          mission: { id: 10, version: 2, exec_step: 1, gate_open: 0, gate_done: 0, gate_manual: 0, verified: 0 },
          task_runtimes: [{ code: 'P1', status: 'running', progress: 40, note: '权威', out_count: 0 }],
          events: []
        })
      }
      if (url.includes('/gates')) return jsonOk([])
      return jsonOk({})
    })
    s.dispatch('advance')
    s.dispatch('reset')
    expect(s.missionId).toBe(null)
    expect(s.advanceInFlight).toBe(false)
    resolveAdvance()
    await pending
    await vi.waitFor(() => expect(s.advanceInFlight).toBe(false))
    expect(s.missionId).toBe(null)
    expect(s.tasks.P1).toBeUndefined() // 旧响应未写回新会话
  })
})

// ============================================================================
// 专家议事生成中：后续步骤执行按钮不可用（UI 置灰 + dispatch 运行时守卫）
// 守卫必须放在 dispatch 入口：自动链 useAutoRunner 直接 dispatch(next) 绕过 UI。
// ============================================================================
describe('议事生成中 · 后续步骤不可用', () => {
  function readyStore() {
    const s = useMissionStore()
    s.stage = 2
    s.maxStage = 5
    s.plan = [{ id: 'P1', on: true }]
    s.tasks = { P1: { status: 'queued', progress: 0, note: '', out: 0 } }
    return s
  }

  it('getter：loading → deliberationPending=true，其余状态为 false', () => {
    const s = readyStore()
    expect(s.deliberationPending).toBe(false)
    s.deliberationStatus = 'loading'
    expect(s.deliberationPending).toBe(true)
    s.deliberationStatus = 'ready'
    expect(s.deliberationPending).toBe(false)
    s.deliberationStatus = 'fallback'
    expect(s.deliberationPending).toBe(false)
  })

  it('loading 中 compile / confirm / advance / to-deliver / verify / auto-run 全部空操作', () => {
    const s = readyStore()
    s.deliberationStatus = 'loading'
    const before = JSON.stringify({ stage: s.stage, step: s.execStep, tasks: s.tasks })
    for (const a of ['compile', 'confirm', 'advance', 'to-deliver', 'verify', 'auto-run']) {
      const r = s.dispatch(a)
      expect(r.logs).toHaveLength(0)
    }
    expect(JSON.stringify({ stage: s.stage, step: s.execStep, tasks: s.tasks })).toBe(before)
    expect(s.stage).toBe(2)
  })

  it('自动链（source=auto）绕过 UI 也被守卫拦住，且不刷屏 toast', () => {
    const s = readyStore()
    s.deliberationStatus = 'loading'
    s.toast = null
    const r = s.dispatch('compile', { source: 'auto' })
    expect(r.logs).toHaveLength(0)
    expect(s.stage).toBe(2)
    expect(s.toast).toBe(null) // 自动链静默拦截
    s.dispatch('confirm', {})  // 人工点击给一次提示
    expect(s.toast && s.toast.text).toContain('专家议事生成中')
  })

  it('loading 中 goto 前跳到 3/4/5 被拦；回跳 1/2、reset、toggle-auto 放行', () => {
    const s = readyStore()
    s.deliberationStatus = 'loading'
    s.stage = 4
    s.dispatch('goto', { id: 5 })
    expect(s.stage).toBe(4)
    s.dispatch('goto', { id: 2 })
    expect(s.stage).toBe(2)
    s.dispatch('toggle-auto')
    expect(typeof s.auto).toBe('boolean')
    s.dispatch('reset')
    expect(s.deliberationStatus).toBe('idle')
    expect(s.deliberationPending).toBe(false)
  })

  it('议事生成完成（ready）后恢复可推进', () => {
    const s = readyStore()
    s.deliberationStatus = 'loading'
    s.dispatch('compile')
    expect(s.stage).toBe(2)
    s.deliberationStatus = 'ready'
    s.dispatch('compile')
    expect(s.stage).toBe(3)
  })

  it('start 不被守卫拦截（startDeliberation 先 dispatch(start) 才置 loading）', () => {
    const s = readyStore()
    s.stage = 1
    s.maxStage = 1
    s.topic = 'T'; s.budget = 'B'; s.deadline = 'D'; s.roles = ['pm', 'eng']
    s.deliberationStatus = 'loading'
    s.dispatch('start')
    expect(s.stage).toBe(2)
  })
})

// ============================================================================
// 5 步 Agent 编排：前端状态机（签票 → 跑 → 刷新复原）
// ============================================================================
describe('5 步 Agent 编排 · store', () => {
  const flowOk = {
    flow_id: 'flow-1', status: 'completed', mode: 'dry_run', steps_done: 5,
    steps: [1, 2, 3, 4, 5].map((n) => ({ step_no: n, name: `S${n}`, artifact: { n }, run_ids: [] })),
    final_report: { status: 'PASS', summary: '全部达标', issues: [] }
  }

  it('runMissionFlow：先签票再跑，完成后写入 5 步与报告', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.roles = ['pm', 'eng']
    s.topic = 'AI 选品助手'
    const calls = []
    stubFetch(async (url, opts) => {
      calls.push({ url, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-xyz' })
      if (url.includes('/flow')) return jsonOk(flowOk)
      return jsonOk({})
    })
    await s.runMissionFlow('dry_run')
    expect(calls[0].url).toContain('/deliberation/authorize')
    const runCall = calls.find((c) => c.url.includes('/missions/10/flow'))
    expect(runCall.body).toEqual({
      approval_ref: 'delib-xyz', execution_approval_ref: '',
      mode: 'dry_run', topic: 'AI 选品助手',
      resume: false, flow_id: '', restart_from: 0, retry_tasks: [], rollback_reason: ''
    })
    expect(s.flowStatus).toBe('ready')
    expect(s.flowSteps).toHaveLength(5)
    expect(s.flowFinalReport.status).toBe('PASS')
    expect(s.flowId).toBe('flow-1')
  })

  it('runMissionFlow live：先签议事票 + 执行票再跑（真派发双票据）', async () => {
    const s = useMissionStore()
    s.missionId = 11
    s.roles = ['pm']
    s.topic = '小ai导购'
    const calls = []
    stubFetch(async (url, opts) => {
      calls.push({ url, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-1' })
      if (url.includes('/execution-authorize')) return jsonOk({ approval_ref: 'exec-1' })
      if (url.includes('/flow')) return jsonOk(flowOk)
      return jsonOk({})
    })
    await s.runMissionFlow('live')
    const runCall = calls.find((c) => c.url.includes('/missions/11/flow'))
    expect(runCall.body.approval_ref).toBe('delib-1')
    expect(runCall.body.execution_approval_ref).toBe('exec-1')
    expect(calls.some((c) => c.url.includes('/execution-authorize'))).toBe(true)
    expect(s.flowStatus).toBe('ready')
  })

  it('未落库（missionId 为空）→ 不签票不调用', async () => {
    const s = useMissionStore()
    s.missionId = null
    const spy = vi.fn(async () => jsonOk({}))
    vi.stubGlobal('fetch', spy)
    await s.runMissionFlow()
    expect(spy).not.toHaveBeenCalled()
    expect(s.flowStatus).toBe('idle')
  })

  it('票据签发失败 → failed 且 toast，不调 flow', async () => {
    const s = useMissionStore()
    s.missionId = 10
    stubFetch(async (url) => {
      if (url.includes('/deliberation/authorize')) throw new Error('授权未签发')
      return jsonOk({})
    })
    await s.runMissionFlow()
    expect(s.flowStatus).toBe('failed')
    expect(s.toast && s.toast.text).toContain('编排未跑完')
  })

  it('编排中止（status=failed）→ failed 并保留已完成步骤', async () => {
    const s = useMissionStore()
    s.missionId = 10
    stubFetch(async (url) => {
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-x' })
      if (url.includes('/flow')) return jsonOk({
        flow_id: 'f2', status: 'failed', reason: '模型超时', steps_done: 2,
        steps: [{ step_no: 1, artifact: {} }, { step_no: 2, artifact: {} }], final_report: null
      })
      return jsonOk({})
    })
    await s.runMissionFlow()
    expect(s.flowStatus).toBe('failed')
    expect(s.flowSteps).toHaveLength(2)
    expect(s.flowError).toContain('模型超时')
  })

  it('loadMissionFlow 从服务端审计复原；reset 清空', async () => {
    const s = useMissionStore()
    stubFetch(async (url) => {
      if (url.includes('/flow')) return jsonOk({
        source: 'audit', flow_id: 'f9', status: 'completed', reason: '',
        steps: flowOk.steps, final_report: flowOk.final_report
      })
      return jsonOk({})
    })
    await s.loadMissionFlow(10)
    expect(s.flowStatus).toBe('ready')
    expect(s.flowSteps).toHaveLength(5)
    s.dispatch('reset')
    expect(s.flowStatus).toBe('idle')
    expect(s.flowSteps).toHaveLength(0)
    expect(s.flowFinalReport).toBe(null)
  })

  it('flowAcceptance：run 的 acceptance 与 read 的 verdict.acceptance 都能复原，切议题清空', async () => {
    const s = useMissionStore()
    const acc = { ok: true, checks: [{ id: 'status_enum', ok: true, detail: 'status=PASS' }] }
    stubFetch(async (url) => {
      if (url.includes('/flow')) return jsonOk({
        source: 'audit', flow_id: 'f9', status: 'completed',
        steps: flowOk.steps, final_report: flowOk.final_report,
        verdict: { acceptance: acc }
      })
      return jsonOk({})
    })
    await s.loadMissionFlow(10)
    expect(s.flowAcceptance).toEqual(acc)
    s.dispatch('reset')
    expect(s.flowAcceptance).toBe(null)
  })

  it('编排中止 → flowCanResume=true，续跑带 resume=true + 原 flow_id', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.roles = ['pm']
    s.topic = '小ai导购'
    const calls = []
    let flowCalls = 0
    stubFetch(async (url, opts) => {
      calls.push({ url, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-1' })
      if (url.includes('/flow')) {
        flowCalls += 1
        if (flowCalls === 1) {
          return jsonOk({ flow_id: 'f9', status: 'failed', reason: '第 3 步中止', steps_done: 2,
            steps: [{ step_no: 1, artifact: {} }], final_report: null })
        }
        return jsonOk({ flow_id: 'f9', status: 'completed', steps_done: 5,
          steps: [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {} })),
          final_report: { status: 'PASS', summary: 'ok', issues: [] } })
      }
      return jsonOk({})
    })
    // 第一轮：中止
    await s.runMissionFlow('dry_run')
    expect(s.flowStatus).toBe('failed')
    expect(s.flowId).toBe('f9')
    expect(s.flowCanResume).toBe(true)
    // 续跑：重新签票 + 带 resume/flow_id
    await s.resumeMissionFlow('dry_run')
    const runCall = calls.filter((c) => c.url.includes('/missions/10/flow')).pop()
    expect(runCall.body.resume).toBe(true)
    expect(runCall.body.flow_id).toBe('f9')
    // 续跑重新签议事票（旧票一轮一次性）
    expect(calls.filter((c) => c.url.includes('/deliberation/authorize')).length).toBe(2)
    expect(s.flowStatus).toBe('ready')
  })

  it('无未完成轮次时 flowCanResume=false，续跑被拦（不擅自从头跑）', async () => {
    const s = useMissionStore()
    s.missionId = 10
    stubFetch(async (url) => {
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'd' })
      if (url.includes('/flow')) return jsonOk({
        flow_id: 'f1', status: 'completed', steps_done: 5,
        steps: [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {} })),
        final_report: { status: 'PASS', summary: 'ok', issues: [] }
      })
      return jsonOk({})
    })
    await s.runMissionFlow('dry_run')
    expect(s.flowStatus).toBe('ready')
    expect(s.flowCanResume).toBe(false)
  })


  it('restartFlowStep：单阶段重跑带 restart_from + 原 flow_id，复用前序步骤', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.roles = ['pm']
    s.topic = '小ai导购'
    const calls = []
    stubFetch(async (url, opts) => {
      calls.push({ url, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-1' })
      if (url.includes('/flow')) return jsonOk({
        flow_id: 'f3', status: 'completed', steps_done: 5,
        steps: [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {} })),
        final_report: { status: 'PASS', summary: 'ok', issues: [] }
      })
      return jsonOk({})
    })
    // 先跑一轮拿到 flow_id
    await s.runMissionFlow('dry_run')
    expect(s.flowId).toBe('f3')
    // 单阶段重跑第 3 步
    await s.restartFlowStep(3, 'dry_run')
    const runCall = calls.filter((c) => c.url.includes('/missions/10/flow')).pop()
    expect(runCall.body.resume).toBe(true)
    expect(runCall.body.restart_from).toBe(3)
    expect(runCall.body.flow_id).toBe('f3')
    expect(s.flowStatus).toBe('ready')
  })

  it('retryFlowTask：任务级失败重跑带 retry_tasks + resume（不从头跑）', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.roles = ['pm']
    s.topic = '小ai导购'
    const calls = []
    stubFetch(async (url, opts) => {
      calls.push({ url, body: opts && opts.body ? JSON.parse(opts.body) : null })
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'delib-1' })
      if (url.includes('/execution-authorize')) return jsonOk({ approval_ref: 'exec-1' })
      if (url.includes('/flow')) return jsonOk({
        flow_id: 'f4', status: 'completed', steps_done: 5,
        steps: [1, 2, 3, 4, 5].map((n) => ({ step_no: n, artifact: {} })),
        final_report: { status: 'PASS', summary: 'ok', issues: [] }
      })
      return jsonOk({})
    })
    await s.runMissionFlow('live')
    expect(s.flowId).toBe('f4')
    await s.retryFlowTask('T08', 'live')
    const runCall = calls.filter((c) => c.url.includes('/missions/10/flow')).pop()
    expect(runCall.body.resume).toBe(true)
    expect(runCall.body.retry_tasks).toEqual(['T08'])
    // 任务级重跑要重新签执行票据（票据一轮一次性且可能已过期）
    expect(calls.some((c) => c.url.includes('/execution-authorize'))).toBe(true)
    expect(s.flowStatus).toBe('ready')
  })

  it('restartFlowStep：无 flow_id 时拒绝重跑（不擅自从头跑）', async () => {
    const s = useMissionStore()
    s.missionId = 10
    let flowCalled = 0
    stubFetch(async (url) => {
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'd' })
      if (url.includes('/flow')) {
        flowCalled += 1
        return jsonOk({ flow_id: '', status: 'failed', reason: 'x', steps: [], final_report: null })
      }
      return jsonOk({})
    })
    await s.restartFlowStep(2, 'dry_run')
    expect(flowCalled).toBe(0)
  })

})

// 顶栏独立 Tab · 历史提案：只读两端点，不改变引擎态
describe('顶栏历史提案 · store 行为', () => {
  it('setTopView(history) 首次进入拉列表，重复进入不重复请求', async () => {
    const s = useMissionStore()
    let listCalls = 0
    stubFetch(async (url) => {
      if (url.includes('/missions?')) {
        listCalls += 1
        return jsonOk({
          items: [{ id: 21, verdict_status: 'PASS' }], total: 1, limit: 50, offset: 0
        })
      }
      return jsonOk({})
    })
    s.setTopView('history')
    await vi.waitFor(() => expect(s.historyItems).toHaveLength(1))
    expect(s.historyTotal).toBe(1)
    expect(listCalls).toBe(1)
    s.setTopView('history')
    await new Promise((r) => setTimeout(r, 0))
    expect(listCalls).toBe(1)
    s.setTopView('mission')
    expect(s.topView).toBe('mission')
  })

  it('toggleHistoryRounds 展开读轮次并缓存，收起后重开不再请求', async () => {
    const s = useMissionStore()
    let flowCalls = 0
    stubFetch(async (url) => {
      if (url.includes('/flows')) {
        flowCalls += 1
        return jsonOk({
          source: 'audit', mission_id: 21, total: 2,
          flows: [{ flow_id: 'f2' }, { flow_id: 'f1' }]
        })
      }
      return jsonOk({})
    })
    await s.toggleHistoryRounds(21)
    expect(s.expandedHistoryId).toBe(21)
    expect(flowCalls).toBe(1)
    expect(s.historyRounds[21].flows).toHaveLength(2)
    await s.toggleHistoryRounds(21)
    expect(s.expandedHistoryId).toBeNull()
    await s.toggleHistoryRounds(21)
    expect(flowCalls).toBe(1)
  })

  it('openHistoryMission 切回工作区、同步 ?m= 并从服务端复原', async () => {
    const s = useMissionStore()
    stubFetch(async (url) => {
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/deliberation')) return jsonOk({
        source: 'fixture', discussion: [], consensus: null,
        in_progress: false, progress: null
      })
      if (url.includes('/flow')) return jsonOk({
        source: 'none', flow_id: '', status: '', steps: [], final_report: null
      })
      return missionOk({ id: 21, version: 4, stage: 5 })
    })
    s.topView = 'history'
    await s.openHistoryMission(21)
    expect(s.topView).toBe('mission')
    expect(s.flowPanelOpen).toBe(true) // 直接展开该提案的 5 步产物
    expect(s.missionId).toBe(21)
    expect(s.recoveryStatus).toBe('ready')
    expect(new URL(window.location.href).searchParams.get('m')).toBe('21')
  })

  it('列表加载失败 → 记录 error 并清空旧数据', async () => {
    const s = useMissionStore()
    s.historyItems = [{ id: 1 }]
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('network down') }))
    await s.loadMissionHistory()
    expect(s.historyError).toContain('网络不可达')
    expect(s.historyItems).toEqual([])
    expect(s.historyTotal).toBe(0)
    expect(s.historyLoading).toBe(false)
  })

  it('打开没跑过编排的议题：清掉上一议题的 5 步产物', async () => {
    const s = useMissionStore()
    s.flowSteps = [{ step_no: 1, artifact: { topic: '上一议题' } }]
    s.flowFinalReport = { status: 'PASS', summary: '上一议题结论' }
    s.flowId = 'flow-21'
    s.flowStatus = 'ready'
    let flowUrl = null
    stubFetch(async (url) => {
      if (url.includes('/gates')) return jsonOk([])
      if (url.includes('/events')) return jsonOk({ id: 1 })
      if (url.includes('/deliberation')) return jsonOk({
        source: 'fixture', discussion: [], consensus: null
      })
      if (url.includes('/flow')) {
        flowUrl = url
        return jsonOk({ source: 'none', flow_id: '', status: '', steps: [], final_report: null })
      }
      return missionOk({ id: 7, version: 2, stage: 5 })
    })
    await s.openHistoryMission(7)
    expect(flowUrl).toContain('/missions/7/flow')
    expect(s.flowSteps).toEqual([])
    expect(s.flowFinalReport).toBeNull()
    expect(s.flowId).toBe('')
    expect(s.flowStatus).toBe('idle')
    expect(s.flowError).toBeNull()
    expect(s.missionId).toBe(7)
  })

  it('deleteHistoryMission：按 mode 给不同确认文案，确认后删并刷新', async () => {
    const s = useMissionStore()
    const tips = []
    let confirmed = false
    const confirmSpy = vi.spyOn(window, 'confirm').mockImplementation((msg) => {
      tips.push(msg)
      return confirmed
    })
    let deleteCalls = 0
    stubFetch(async (url, opts) => {
      if (opts && opts.method === 'DELETE') {
        deleteCalls += 1
        return jsonOk({ mission_id: 7, mode: 'hard' })
      }
      if (url.includes('/missions?')) {
        return jsonOk({ items: [], total: 0, limit: 50, offset: 0 })
      }
      return jsonOk({})
    })
    s.historyItems = [{ id: 7 }]
    expect(await s.deleteHistoryMission(7, 'soft')).toBe(false)
    expect(tips[0]).toContain('append-only')
    expect(deleteCalls).toBe(0)
    expect(s.historyItems).toHaveLength(1)

    confirmed = true
    expect(await s.deleteHistoryMission(7, 'hard')).toBe(true)
    expect(tips[1]).toContain('不可恢复')
    expect(deleteCalls).toBe(1)
    expect(s.historyItems).toEqual([])
    expect(s.historyTotal).toBe(0)
    confirmSpy.mockRestore()
  })

  it('切换议题时旧的编排响应回来不得覆盖新议题状态', async () => {
    const s = useMissionStore()
    let releaseOld = null
    let flowCalls = 0
    stubFetch(async (url) => {
      if (!url.includes('/flow')) return jsonOk({})
      flowCalls += 1
      if (flowCalls === 1) {
        return {
          ok: true, status: 200,
          json: () => new Promise((resolve) => {
            releaseOld = () => resolve({
              code: 0, message: 'ok',
              data: {
                source: 'audit', flow_id: 'flow-old',
                status: 'completed', steps: [{ step_no: 1, artifact: {} }],
                final_report: { status: 'PASS', summary: '旧议题', issues: [] }
              }
            })
          })
        }
      }
      return jsonOk({ source: 'none', flow_id: '', status: '', steps: [], final_report: null })
    })
    const oldReq = s.loadMissionFlow(21)
    const newReq = s.loadMissionFlow(7)
    await newReq
    releaseOld()
    await oldReq
    expect(s.flowSteps).toEqual([])
    expect(s.flowId).toBe('')
    expect(s.flowFinalReport).toBeNull()
  })
})

// #6 交付记录：只读审计摘要，不改引擎态
describe('交付记录 · store 行为', () => {
  it('loadDeliveryRecord 按议题拉取并落地 requirement_id / token 用量', async () => {
    const s = useMissionStore()
    const spy = vi.fn(async (url) => {
      if (url.includes('/delivery')) {
        return jsonOk({
          requirement_id: 7, mission_id: 7, topic: '交付议题',
          token_usage: { prompt_tokens: 10, completion_tokens: 4, total_tokens: 14, calls: 1, collected: true }
        })
      }
      return jsonOk({})
    })
    stubFetch(spy)
    await s.loadDeliveryRecord(7)
    expect(s.deliveryRecord.requirement_id).toBe(7)
    expect(s.deliveryRecord.token_usage.total_tokens).toBe(14)
    expect(spy.mock.calls[0][0]).toContain('/missions/7/delivery')
  })

  it('loadDeliveryRecord 失败回落空态；reset 不继承上一议题记录', async () => {
    const s = useMissionStore()
    stubFetch(async () => ({ ok: false, status: 500, json: async () => ({ message: 'boom' }) }))
    await s.loadDeliveryRecord(7)
    expect(s.deliveryRecord).toBeNull()
    expect(s.deliveryError).toBeTruthy()

    stubFetch(async () => jsonOk({
      requirement_id: 1, mission_id: 1, topic: 'x',
      token_usage: { collected: false, total_tokens: 0 }
    }))
    await s.loadDeliveryRecord(1)
    s.dispatch('reset')
    expect(s.deliveryRecord).toBeNull()
    expect(s.deliveryError).toBeNull()
  })
})

// #7 待我处理收件箱：跨议题 Gate 聚合，只读，不改变当前引擎态
describe('待我处理收件箱 · store 行为', () => {
  it('setTopView(review) 每次进入都刷新，避免审批后残留陈旧项', async () => {
    const s = useMissionStore()
    let calls = 0
    stubFetch(async (url) => {
      if (url.includes('/gates/pending')) {
        calls += 1
        return jsonOk({
          items: [{ mission_id: 9, topic: '待审批', gate_label: 'Gate 2', opened_at: '2026-11-18 11:00:00' }],
          total: 1
        })
      }
      return jsonOk({})
    })
    s.setTopView('review')
    expect(s.topView).toBe('review')
    await vi.waitFor(() => expect(s.pendingGates).toHaveLength(1))
    expect(s.pendingGatesTotal).toBe(1)
    expect(calls).toBe(1)
    s.setTopView('review')
    await vi.waitFor(() => expect(calls).toBe(2))
  })

  it('fetchPendingGates 失败时回落空列表并记录错误', async () => {
    const s = useMissionStore()
    stubFetch(async () => ({ ok: false, status: 500, json: async () => ({ message: 'boom' }) }))
    await s.fetchPendingGates()
    expect(s.pendingGates).toEqual([])
    expect(s.pendingGatesTotal).toBe(0)
    expect(s.pendingGatesError).toBeTruthy()
    expect(s.pendingGatesLoading).toBe(false)
  })

  it('openPendingGate 复原目标议题后打开 GateModal（复用现有审批入口）', async () => {
    const s = useMissionStore()
    const resume = vi.spyOn(s, 'resumeMission').mockResolvedValue(undefined)
    const audit = vi.spyOn(s, 'loadGateAudit').mockResolvedValue(undefined)
    s.topView = 'review'
    await s.openPendingGate({ mission_id: 42 })
    expect(s.topView).toBe('mission')
    expect(s.flowPanelOpen).toBe(true)
    expect(resume).toHaveBeenCalledWith(42)
    expect(audit).toHaveBeenCalledWith(42)
    expect(s.gateModalOpen).toBe(true)
  })
})

// 退回复跑的 store 行为（T3）
describe('退回复跑 · store', () => {
  it('rollbackFlowStep 透传原因与退回步骤；空原因不请求', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.flowId = 'f1'
    let body = null
    stubFetch(async (url, opts) => {
      if (url.includes('/deliberation/authorize')) return jsonOk({ approval_ref: 'd' })
      if (url.includes('/execution-authorize')) return jsonOk({ approval_ref: 'e' })
      if (url.includes('/flow') && opts && opts.method === 'POST') {
        body = JSON.parse(opts.body)
        return jsonOk({
          flow_id: 'f1', status: 'completed', steps: [], final_report: null,
          rollbacks: [{ from_step: 3, reason: '合规缺佐证', actor_ref: 'joe', at: '2026-11-17 02:15:33', kind: 'rollback' }]
        })
      }
      return jsonOk({})
    })

    await s.rollbackFlowStep(3, '  合规缺佐证  ')
    expect(body.restart_from).toBe(3)
    expect(body.resume).toBe(true)
    expect(body.rollback_reason).toBe('合规缺佐证')
    expect(s.flowStatus).toBe('ready')
    // 后端 run() 直接带回退回链 → store 立即填充，前端「沿用待复核」无需二次刷新。
    expect(s.flowRollbacks).toHaveLength(1)
    expect(s.flowRollbacks[0].reason).toBe('合规缺佐证')

    body = null
    await s.rollbackFlowStep(3, '   ')
    expect(body).toBeNull()
  })

  it('无编排轮次时拒绝退回', async () => {
    const s = useMissionStore()
    s.missionId = 10
    s.flowId = ''
    let called = false
    stubFetch(async (url) => {
      if (url.includes('/flow')) called = true
      return jsonOk({})
    })
    await s.rollbackFlowStep(3, '原因')
    expect(called).toBe(false)
  })
})
