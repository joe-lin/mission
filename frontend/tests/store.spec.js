import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import MissionRepository from '../src/services/repository'

describe('事件工作台 store', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('fetchEvents 从仓库加载事件列表', async () => {
    vi.spyOn(MissionRepository, 'listEvents').mockResolvedValue({
      items: [{ key: 'e1', status: 'pending' }], total: 1, pages: 1,
    })
    const store = useMissionStore()
    await store.fetchEvents()
    expect(store.events).toHaveLength(1)
    expect(store.eventsTotal).toBe(1)
  })

  it('fetchTimeline 按 event_key 拉取处理明细', async () => {
    const spy = vi.spyOn(MissionRepository, 'getEventTimeline').mockResolvedValue({
      event_key: 'e2', events: [{ seq: 1, action: 'ingest' }],
    })
    const store = useMissionStore()
    await store.fetchTimeline('e2')
    expect(spy).toHaveBeenCalledWith('e2')
    expect(store.timeline).toHaveLength(1)
  })

  it('fetchCase 读取单个事件的案例标记', async () => {
    vi.spyOn(MissionRepository, 'getCase').mockResolvedValue({
      case: { event_id: 'e5', label: 'goodcase' },
    })
    const store = useMissionStore()
    await store.fetchCase('e5')
    expect(store.currentCaseKey).toBe('e5')
    expect(store.currentCase.label).toBe('goodcase')
  })

  it('newChatSession 创建会话并同步到会话列表', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    expect(store.currentChatSessionId).toBe(session.id)
    expect(store.aiSessions.some(s => s.id === session.id && s.name === '新会话')).toBe(true)
    expect(store.chatSessions.some(s => s.id === session.id)).toBe(true)
  })

  it('切换会话从 aiSessions 恢复消息', async () => {
    const store = useMissionStore()
    const s = await store.newChatSession()
    s.messages = [{ role: 'user', text: 'hi' }]
    await store.newChatSession()
    await store.switchChatSession(s.id)
    expect(store.chatMessages).toEqual([{ role: 'user', text: 'hi' }])
  })

  it('状态更新后刷新时间线与列表', async () => {
    vi.spyOn(MissionRepository, 'updateEventStatus').mockResolvedValue({ key: 'e3' })
    const store = useMissionStore()
    const tl = vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const ev = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    await store.updateEventStatus('e3', 'done', '确认')
    expect(tl).toHaveBeenCalledWith('e3')
    expect(ev).toHaveBeenCalled()
  })

  it('审批决策后刷新审批、时间线与事件列表', async () => {
    vi.spyOn(MissionRepository, 'decideApproval').mockResolvedValue({ id: 1 })
    const store = useMissionStore()
    const a = vi.spyOn(store, 'fetchApprovals').mockResolvedValue()
    const t = vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const e = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    await store.decideApproval('e4', { decision: 'approved' })
    expect(a).toHaveBeenCalledWith('e4')
    expect(t).toHaveBeenCalledWith('e4')
    expect(e).toHaveBeenCalled()
  })
})
