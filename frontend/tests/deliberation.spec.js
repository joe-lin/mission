// ============================================================================
// tests/deliberation.spec.js —— D4 动态议事（store / repository 层行为）
//
// 判据（signoff-d4-dynamic-deliberation-adr.md §4 / §7.2）：
//   · 默认 / 失败 / 未落库一律回落 fixtures 逐字基线（prd.md:170 在回落态继续适用）；
//   · 动态结果只由服务端 source='dynamic' 切换，Stage 02 与 Stage 05 同源；
//   · reset 不带入上一议题内容；刷新复原由 loadDeliberation 取回；
//   · 全程 stub fetch，不发任何真实外部调用。
// ============================================================================
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '@/stores/mission.js'
import { MissionRepository } from '@/services/repository.js'
import { DISCUSSION, CONSENSUS } from '@/domain/fixtures.js'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function jsonOk(data) {
  return { ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) }
}

function stubFetch(impl) {
  vi.stubGlobal('fetch', vi.fn(impl))
}

const DYNAMIC = {
  source: 'dynamic',
  discussion: [
    { tm: '09:02', at: '2026-11-15T05:32:15Z', role: 'pm', stance: 'support', tx: '梦想本先定完成标准' },
    { tm: '09:05', at: '2026-11-15T05:32:36Z', role: 'eng', stance: 'cond', tx: '原型依赖需求解析结论' }
  ],
  consensus: {
    tx: '以 AI 梦想本小程序为主线，先完成需求解析与原型。',
    meta: { roles: 2, degree: '未评估', rounds: 1 }
  },
  runs: [{ agent_name: 'productor', run_id: 'run-1', status: 'completed' }]
}

// 通用 stub：覆盖 dispatch 触发的 PUT / events，以及 D4 三段端点。
function deliberationFetch(out = DYNAMIC, grant = { approval_ref: 'delib-test' }) {
  return async (url, opts) => {
    const method = (opts && opts.method) || 'GET'
    if (url.includes('/deliberation/authorize')) return jsonOk(grant)
    if (url.includes('/deliberation')) {
      return method === 'POST' ? jsonOk(out) : jsonOk(out.source === 'dynamic' ? out : { source: 'fixture' })
    }
    if (url.includes('/events')) return jsonOk({ id: 1 })
    if (method === 'PUT') return jsonOk({ id: 7, version: 2 })
    if (url.includes('/gates')) return jsonOk([])
    return jsonOk(null)
  }
}

describe('D4 · 离线基线（V8 零漂移）', () => {
  it('默认 getter 恒等于 fixtures 逐字常量', () => {
    const s = useMissionStore()
    expect(s.deliberationSource).toBe('fixture')
    expect(s.discussion).toBe(DISCUSSION)
    expect(s.consensus).toBe(CONSENSUS)
  })

  it('后端不可达 → 状态机仍推进且回落离线基线', async () => {
    const s = useMissionStore()
    stubFetch(async () => { throw new Error('network down') })
    await s.startDeliberation()
    expect(s.stage).toBe(2) // 召集议事不被网络阻断
    expect(s.deliberationStatus).toBe('fallback')
    expect(s.deliberationSource).toBe('fixture')
    expect(s.discussion).toBe(DISCUSSION)
    expect(s.deliberationError).toContain('网络不可达')
  })

  it('生成失败（source=failed）→ 回落并记录原因', async () => {
    const s = useMissionStore()
    s.missionId = 7
    s.missionVersion = 1
    stubFetch(deliberationFetch({ source: 'failed', reason: 'live_total_switch' }))
    await s.startDeliberation()
    expect(s.deliberationSource).toBe('fixture')
    expect(s.deliberationStatus).toBe('fallback')
    expect(s.deliberationError).toContain('live_total_switch')
    expect(s.consensus).toBe(CONSENSUS)
  })

  it('授权票据缺失 → 回落，不静默切动态', async () => {
    const s = useMissionStore()
    s.missionId = 7
    s.missionVersion = 1
    stubFetch(deliberationFetch(DYNAMIC, null))
    await s.startDeliberation()
    expect(s.deliberationError).toContain('议事授权未签发')
    expect(s.discussion).toBe(DISCUSSION)
  })
})

describe('D4 · 动态生成与同源', () => {
  it('source=dynamic → discussion / consensus 同时切源', async () => {
    const s = useMissionStore()
    s.missionId = 7
    s.missionVersion = 1
    let authorizeBody = null
    let runBody = null
    stubFetch(async (url, opts) => {
      const method = (opts && opts.method) || 'GET'
      if (url.includes('/deliberation/authorize')) {
        authorizeBody = JSON.parse(opts.body)
        return jsonOk({ approval_ref: 'delib-test' })
      }
      if (url.includes('/deliberation') && method === 'POST') {
        runBody = JSON.parse(opts.body)
        return jsonOk(DYNAMIC)
      }
      if (url.includes('/events')) return jsonOk({ id: 1 })
      if (method === 'PUT') return jsonOk({ id: 7, version: 2 })
      return jsonOk(null)
    })
    await s.startDeliberation()
    expect(s.deliberationSource).toBe('dynamic')
    expect(s.deliberationStatus).toBe('ready')
    expect(s.discussion).toEqual(DYNAMIC.discussion)
    expect(s.consensus).toEqual(DYNAMIC.consensus)
    expect(authorizeBody.roles).toEqual(s.roles)
    expect(runBody).toEqual({
      approval_ref: 'delib-test',
      roles: s.roles,
      mode: 'live'
    })
  })

  it('reset 清掉动态内容，回到逐字基线', async () => {
    const s = useMissionStore()
    s.missionId = 7
    s.missionVersion = 1
    stubFetch(deliberationFetch())
    await s.startDeliberation()
    expect(s.discussion).toEqual(DYNAMIC.discussion)
    s.dispatch('reset')
    expect(s.deliberationSource).toBe('fixture')
    expect(s.deliberationStatus).toBe('idle')
    expect(s.dynamicDiscussion).toBeNull()
    expect(s.discussion).toBe(DISCUSSION)
    expect(s.consensus).toBe(CONSENSUS)
  })

  it('loadDeliberation：服务端有动态段 → 复原；无动态段 → 回落', async () => {
    const s = useMissionStore()
    s.missionId = 7
    stubFetch(async () => jsonOk(DYNAMIC))
    await s.loadDeliberation(7)
    expect(s.deliberationSource).toBe('dynamic')
    expect(s.discussion).toEqual(DYNAMIC.discussion)

    stubFetch(async () => jsonOk({ source: 'fixture', discussion: [], consensus: null }))
    await s.loadDeliberation(7)
    expect(s.deliberationSource).toBe('fixture')
    expect(s.discussion).toBe(DISCUSSION)
  })

  it('getDeliberation 非信封响应 → 安全回落 fixture', async () => {
    stubFetch(async () => jsonOk(null))
    const r = await MissionRepository.getDeliberation(7)
    expect(r.source).toBe('fixture')
  })

  it('repository 三个端点路径与 POST 契约', async () => {
    const seen = []
    stubFetch(async (url, opts) => {
      seen.push([url, (opts && opts.method) || 'GET'])
      if (url.includes('/authorize')) return jsonOk({ approval_ref: 'delib-x' })
      return jsonOk({ source: 'fixture', discussion: [], consensus: null })
    })
    expect((await MissionRepository.authorizeDeliberation(7, ['pm'])).approval_ref).toBe('delib-x')
    await MissionRepository.requestDeliberation(7, { approval_ref: 'delib-x', mode: 'live' })
    await MissionRepository.getDeliberation(7)
    expect(seen[0][0]).toContain('/missions/7/deliberation/authorize')
    expect(seen[0][1]).toBe('POST')
    expect(seen[1][0]).toContain('/missions/7/deliberation')
    expect(seen[1][1]).toBe('POST')
    expect(seen[2][1]).toBe('GET')
  })
})

describe('D4 · 生成中刷新自动跟进', () => {
  it('in_progress → loading + 进度，下一轮拿到 dynamic 后自动切源', async () => {
    vi.useFakeTimers()
    const s = useMissionStore()
    s.missionId = 7
    let call = 0
    stubFetch(async () => {
      call += 1
      return call === 1
        ? jsonOk({ source: 'fixture', discussion: [], consensus: null, in_progress: true, progress: { done: 2, total: 5 } })
        : jsonOk(DYNAMIC)
    })
    await s.loadDeliberation(7)
    expect(s.deliberationStatus).toBe('loading')
    expect(s.deliberationProgress).toEqual({ done: 2, total: 5 })
    expect(s.discussion).toBe(DISCUSSION) // 在途期间仍显示离线基线
    await vi.advanceTimersByTimeAsync(6000)
    expect(s.deliberationSource).toBe('dynamic')
    expect(s.deliberationStatus).toBe('ready')
    expect(s.discussion).toEqual(DYNAMIC.discussion)
    expect(s.consensus).toEqual(DYNAMIC.consensus)
    expect(vi.getTimerCount()).toBe(0) // 拿到结果后自动清理轮询
    vi.useRealTimers()
  })

  it('reset 清掉在途轮询与进度', async () => {
    vi.useFakeTimers()
    const s = useMissionStore()
    s.missionId = 7
    stubFetch(async () => jsonOk({
      source: 'fixture', discussion: [], consensus: null,
      in_progress: true, progress: { done: 1, total: 5 }
    }))
    await s.loadDeliberation(7)
    expect(vi.getTimerCount()).toBe(1)
    s.dispatch('reset')
    expect(s.deliberationStatus).toBe('idle')
    expect(s.deliberationProgress).toBeNull()
    expect(s.discussion).toBe(DISCUSSION)
    expect(vi.getTimerCount()).toBe(0)
    vi.useRealTimers()
  })
})
