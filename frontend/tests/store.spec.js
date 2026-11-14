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

function stubFetch(impl) {
  return vi.stubGlobal('fetch', vi.fn(impl))
}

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
      return jsonOk({ id: 7, version: 3, event_logs: [] })
    })
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('ready')
    expect(s.missionId).toBe(7)
    expect(s.missionVersion).toBe(3)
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
    stubFetch(async () => jsonOk({ id: 7, version: 1, event_logs: [] }))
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
      if (url.includes('/missions/')) return jsonOk({ id: 12, version: 1, event_logs: [] })
      return jsonOk({})
    })
    await s.createMission()
    expect(s.missionId).toBe(12)
    expect(s.recoveryStatus).toBe('ready')
    expect(spy).toHaveBeenCalledWith(12)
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

describe('F04 · revokeGate（UI 壳 + 状态恢复，数据层待 B09）', () => {
  it('已授权后撤销 → gateDone=false / gateOpen=true / gateAudit=null', () => {
    const s = useMissionStore()
    s.gateAudit = { id: 'AUD-1', status: 'approved', canRevoke: true }
    s.dispatch('approve') // 模拟已授权
    expect(s.gateDone).toBe(true)
    s.revokeGate()
    expect(s.gateDone).toBe(false)
    expect(s.gateOpen).toBe(true) // 回到待授权态，弹层重开
    expect(s.gateAudit).toBeNull()
  })

  it('engine revoke-gate 落日志「授权已撤销」', () => {
    const s = useMissionStore()
    s.dispatch('approve')
    s.revokeGate()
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
      // 按 resumeMission 的真实契约给 mission 包裹（既有 F03 用例的 stub 缺此字段，见 §11.3）
      return jsonOk({ mission: { id: 7, version: 3 }, event_logs: [] })
    })
    await s.resumeMission('7')
    expect(s.recoveryStatus).toBe('ready')
    expect(s.gateAudit?.id).toBe(21)
  })
})
