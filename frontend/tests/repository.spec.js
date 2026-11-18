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

// 5 步 Agent 编排：repository 契约（票据透传 + 刷新复原读回）
describe('F01 · Mission Flow 端点契约', () => {
  const ok = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) })

  it('runMissionFlow POST /missions/{id}/flow 透传执行票据（真派发）', async () => {
    const spy = vi.fn(async () => ok({ status: 'completed', steps_done: 5, steps: [], flow_id: 'f1' }))
    fakeFetch(spy)
    const out = await MissionRepository.runMissionFlow(10, {
      approvalRef: 'delib-abc', executionApprovalRef: 'exec-xyz',
      mode: 'live', topic: 'AI 选品助手'
    })
    expect(out.status).toBe('completed')
    const [url, opts] = spy.mock.calls[0]
    expect(url).toContain('/missions/10/flow')
    expect(opts.method).toBe('POST')
    expect(JSON.parse(opts.body)).toEqual({
      approval_ref: 'delib-abc', execution_approval_ref: 'exec-xyz',
      mode: 'live', topic: 'AI 选品助手',
      resume: false, flow_id: '', restart_from: 0, retry_tasks: [], rollback_reason: ''
    })
  })

  it('getMissionFlow GET 读回产物；异常信封回落 none', async () => {
    fakeFetch(async () => ok({ source: 'audit', flow_id: 'f1', status: 'completed', steps: [{ step_no: 1 }] }))
    const r = await MissionRepository.getMissionFlow(10)
    expect(r.source).toBe('audit')
    expect(r.steps).toHaveLength(1)

    fakeFetch(async () => ok(null))
    const none = await MissionRepository.getMissionFlow(10)
    expect(none).toEqual({ source: 'none', flow_id: '', status: '', steps: [], final_report: null })
  })
})

// #6 交付记录：只读端点契约
describe('F01 · 交付记录只读端点契约', () => {
  const ok = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) })

  it('getDeliveryRecord GET /missions/{id}/delivery，返回 requirement_id 与 token 用量', async () => {
    const spy = vi.fn(async () => ok({
      requirement_id: 7, mission_id: 7, topic: '交付议题',
      token_usage: { prompt_tokens: 100, completion_tokens: 40, total_tokens: 140, calls: 1, collected: true }
    }))
    fakeFetch(spy)
    const r = await MissionRepository.getDeliveryRecord(7)
    expect(r.requirement_id).toBe(7)
    expect(r.token_usage.total_tokens).toBe(140)
    expect(spy.mock.calls[0][0]).toContain('/missions/7/delivery')
  })

  it('getDeliveryRecord 空信封返回 null', async () => {
    fakeFetch(async () => ok(null))
    expect(await MissionRepository.getDeliveryRecord(9)).toBeNull()
  })
})

// #7 待我处理：跨议题 Gate 收件箱只读端点
describe('F01 · 待我处理收件箱只读端点契约', () => {
  const ok = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) })

  it('getPendingGates GET /gates/pending，返回 items/total 原信封 data', async () => {
    const spy = vi.fn(async () => ok({
      items: [{ mission_id: 9, topic: '待审批', gate_label: 'Gate 2', opened_at: '2026-11-18 11:00:00' }],
      total: 1
    }))
    fakeFetch(spy)
    const r = await MissionRepository.getPendingGates()
    expect(r.total).toBe(1)
    expect(r.items[0].mission_id).toBe(9)
    expect(spy.mock.calls[0][0]).toContain('/gates/pending')
    expect(spy.mock.calls[0][0]).not.toContain('include_archived')
  })

  it('getPendingGates includeArchived 入 query；异常信封回落空列表', async () => {
    const spy = vi.fn(async () => ok({ items: [], total: 0 }))
    fakeFetch(spy)
    await MissionRepository.getPendingGates({ includeArchived: true })
    expect(spy.mock.calls[0][0]).toContain('include_archived=true')

    fakeFetch(async () => ok(null))
    expect(await MissionRepository.getPendingGates()).toEqual({ items: [], total: 0 })
  })
})

// 历史提案：顶栏独立 Tab 依赖的两个只读端点
describe('F01 · 历史提案只读端点契约', () => {
  const ok = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) })

  it('listMissions 分页参数入 query，返回原信封 data', async () => {
    const spy = vi.fn(async () => ok({
      items: [{ id: 21, verdict_status: 'PASS' }], total: 12, limit: 50, offset: 0
    }))
    fakeFetch(spy)
    const r = await MissionRepository.listMissions({ limit: 50, offset: 10 })
    expect(r.total).toBe(12)
    expect(r.items).toHaveLength(1)
    expect(spy.mock.calls[0][0]).toContain('/missions?limit=50&offset=10')
  })

  it('getMissionFlowRounds GET /missions/{id}/flows；异常信封回落空列表', async () => {
    const spy = vi.fn(async () => ok({
      source: 'audit', mission_id: 21, total: 2,
      flows: [{ flow_id: 'f2' }, { flow_id: 'f1' }]
    }))
    fakeFetch(spy)
    const r = await MissionRepository.getMissionFlowRounds(21)
    expect(r.flows).toHaveLength(2)
    expect(spy.mock.calls[0][0]).toContain('/missions/21/flows')

    fakeFetch(async () => ok(null))
    const none = await MissionRepository.getMissionFlowRounds(21)
    expect(none).toEqual({ source: 'none', mission_id: 21, total: 0, flows: [] })
  })

  it('deleteMission DELETE /missions/{id}（由服务端自动分流）', async () => {
    const spy = vi.fn(async () => ok({ mission_id: 7, mode: 'hard' }))
    fakeFetch(spy)
    const r = await MissionRepository.deleteMission(7)
    expect(r.mode).toBe('hard')
    expect(spy.mock.calls[0][0]).toContain('/missions/7')
    expect(spy.mock.calls[0][1].method).toBe('DELETE')
  })
})

// 退回复跑的请求体契约（T3）
describe('F02 · 退回原因透传', () => {
  const ok = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data, message: 'ok' }) })

  it('rollbackReason 进入请求体 rollback_reason', async () => {
    const spy = vi.fn(async () => ok({ status: 'completed', steps_done: 5, steps: [], flow_id: 'f1' }))
    fakeFetch(spy)
    await MissionRepository.runMissionFlow(10, {
      approvalRef: 'd', resume: true, restartFrom: 3,
      rollbackReason: '验收发现合规结论缺佐证'
    })
    const body = JSON.parse(spy.mock.calls[0][1].body)
    expect(body.resume).toBe(true)
    expect(body.restart_from).toBe(3)
    expect(body.rollback_reason).toBe('验收发现合规结论缺佐证')
  })
})
