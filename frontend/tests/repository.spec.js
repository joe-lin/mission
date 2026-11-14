// ============================================================================
// tests/repository.spec.js —— F01 · HttpBackendAdapter 信封解析与错误模型
// （arch.md §7；B06/B07 已落地，此处补齐 v2 增量 DoD 测试）
//
// 判据：统一信封 { code, data, message }；HTTP 层错误与业务错误（code!=0）分离；
//   错误对象携带 retryable 标记（F07 失败三级处置依据）；网络不可达 retryable=true。
//   注：src/services 不在 coverage.include（src/domain）内，本文件仅作功能守门。
// ============================================================================
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { MissionRepository } from '@/services/repository.js'

beforeEach(() => vi.unstubAllGlobals())

function fakeFetch(impl) {
  vi.stubGlobal('fetch', vi.fn(impl))
}

describe('F01 · HttpBackendAdapter 信封与错误模型', () => {
  it('getTemplates 解析 data 数组', async () => {
    fakeFetch(async () => ({ ok: true, status: 200, json: async () => ({ code: 0, data: [{ code: 'a', title: 'T' }], message: 'ok' }) }))
    const r = await MissionRepository.getTemplates()
    expect(r).toEqual([{ code: 'a', title: 'T' }])
  })

  it('getMission 解析单条', async () => {
    fakeFetch(async () => ({ ok: true, status: 200, json: async () => ({ code: 0, data: { id: 3 }, message: 'ok' }) }))
    const r = await MissionRepository.getMission(3)
    expect(r.id).toBe(3)
  })

  it('createMission 发 POST 且返回 data', async () => {
    let method = null
    fakeFetch(async (url, opts) => {
      method = opts && opts.method
      return { ok: true, status: 200, json: async () => ({ code: 0, data: { id: 9 }, message: 'ok' }) }
    })
    const r = await MissionRepository.createMission({ topic: 'x' })
    expect(r.id).toBe(9)
    expect(method).toBe('POST')
  })

  it('HTTP 5xx → 抛错且 retryable=true', async () => {
    fakeFetch(async () => ({ ok: false, status: 500, json: async () => ({ message: 'boom' }) }))
    const e = await MissionRepository.getTemplates().catch((x) => x)
    expect(e.retryable).toBe(true)
  })

  it('业务 code!=0 → 抛错且 retryable=false', async () => {
    fakeFetch(async () => ({ ok: true, status: 200, json: async () => ({ code: 400, data: null, message: 'bad' }) }))
    const e = await MissionRepository.getTemplates().catch((x) => x)
    expect(e.retryable).toBe(false)
    expect(e.message).toBe('bad')
  })

  it('网络不可达 → retryable=true', async () => {
    fakeFetch(async () => { throw new Error('network down') })
    const e = await MissionRepository.getTemplates().catch((x) => x)
    expect(e.retryable).toBe(true)
  })

  it('响应体非 JSON → 忽略解析错并继续（data 缺省回落）', async () => {
    fakeFetch(async () => ({ ok: true, status: 200, json: async () => { throw new Error('bad json') } }))
    const r = await MissionRepository.getTemplates()
    expect(r).toEqual([])
  })

  it('appendEvent 发 POST 到 events 路径', async () => {
    let urlSeen = null
    fakeFetch(async (url, _opts) => {
      urlSeen = url
      return { ok: true, status: 200, json: async () => ({ code: 0, data: { id: 1 }, message: 'ok' }) }
    })
    await MissionRepository.appendEvent(5, { tm: '09:02', kind: 'ok', tx: 'x' })
    expect(urlSeen).toContain('/missions/5/events')
  })
})
