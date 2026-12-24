import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import MissionRepository from '../src/services/repository'
import EventInboxView from '../src/components/eventinbox/EventInboxView.vue'

const item = (key, status) => ({
  key, event_id: key, source: 'webhook', type: 'test.event',
  subject: '样例事件', tx: '', status, resolved: false,
  overdue: false, processed: false, session_id: '', agent_id: '',
  attempts: 0, created_at: '2026-12-05 10:00:00', updated_at: '',
})

describe('事件收件箱（event-driven）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.spyOn(MissionRepository, 'listCases').mockResolvedValue({
      items: [], counts: { all: 0, goodcase: 0, badcase: 0 },
    })
    // 组件挂载会触发 fetchUsage；Node 环境 fetch 不接受相对 URL，组件测试不应触达网络。
    vi.spyOn(MissionRepository, 'getUsage').mockResolvedValue({ items: [], total: 0 })
  })

  it('点击行展开处理过程并再次点击收起', async () => {
    const store = useMissionStore()
    store.events = [item('evt-1', 'done')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const spy = vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const w = mount(EventInboxView)
    expect(w.find('.inbox-detail').exists()).toBe(false)
    await w.find('.inbox-row').trigger('click')
    expect(spy).toHaveBeenCalledWith('evt-1')
    expect(w.find('.inbox-detail').exists()).toBe(true)
    expect(w.text()).toContain('处理过程')
    await w.find('.inbox-row').trigger('click')
    expect(w.find('.inbox-detail').exists()).toBe(false)
    w.unmount()
  })

  it('时间线展示各处理环节与字段摘要', async () => {
    const store = useMissionStore()
    store.events = [item('evt-2', 'processing')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    store.timeline = [
      { seq: 1, action: 'ingest', actor_type: 'webhook', status: 'succeeded', at: '10:00:00', detail: { source: 'webhook' } },
      { seq: 2, action: 'route', actor_type: 'system', status: 'succeeded', at: '10:00:01', detail: { agent_id: 'coder' } },
      { seq: 3, action: 'agent_run', actor_type: 'agent', status: 'succeeded', at: '10:00:02', detail: { agent_name: '代码助手' } },
    ]
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    expect(w.text()).toContain('事件入账')
    expect(w.text()).toContain('命中分流规则')
    expect(w.text()).toContain('Agent 执行')
    expect(w.text()).toContain('来源=webhook')
    w.unmount()
  })

  it('详情正文里内嵌的 UTC ISO 时间统一显示为本地时间格式', async () => {
    const store = useMissionStore()
    store.events = [item('evt-time', 'done')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    store.timeline = [{
      seq: 1, action: 'notify', actor_type: 'system', status: 'succeeded',
      at: '2026-12-19 14:32:08',
      detail: { text: '定时器触发 2026-12-19T14:32:00.000Z 事件处理完成' },
    }]
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const detailText = w.find('.step-detail').text()
    expect(detailText).not.toContain('T14:32:00.000Z')
    expect(detailText).toMatch(/\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/)
    w.unmount()
  })

  it('状态筛选切换重置页码并重新加载', async () => {
    const store = useMissionStore()
    store.events = [item('evt-3', 'pending')]
    const spy = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const w = mount(EventInboxView)
    const tabs = w.findAll('.status-tab')
    await tabs[2].trigger('click')
    expect(spy).toHaveBeenCalled()
    w.unmount()
  })

  it('审批记录页签加载并展示审批', async () => {
    const store = useMissionStore()
    store.events = [item('evt-4', 'processing')]
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const approvalSpy = vi.spyOn(store, 'fetchApprovals').mockResolvedValue()
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    store.approvals = [{
      id: 1, action_type: 'deploy', decision: 'approved',
      approver_ref: 'u1', reason: 'ok', decided_at: '10:00:03',
    }]
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const tabs = w.findAll('.detail-tabs button')
    await tabs[1].trigger('click')
    expect(approvalSpy).toHaveBeenCalledWith('evt-4')
    expect(w.text()).toContain('审批记录')
    expect(w.text()).toContain('approved')
    w.unmount()
  })

  it('已完结事件的审批按钮置灰，改为提示文案', async () => {
    const store = useMissionStore()
    store.events = [item('evt-done', 'done')]
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    vi.spyOn(store, 'fetchApprovals').mockResolvedValue()
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    store.approvals = [{
      id: 1, action_type: 'deploy', decision: 'approved',
      approver_ref: 'u1', reason: 'ok', decided_at: '10:00:03',
    }]
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const tabs = w.findAll('.detail-tabs button')
    await tabs[1].trigger('click')
    expect(w.find('.approval-actions button').exists()).toBe(false)
    expect(w.text()).toContain('事件已完结')
    expect(w.text()).toContain('无需审批')
    w.unmount()
  })

  it('待审批事件可点批准，且使用待决策记录的 action_type', async () => {
    const store = useMissionStore()
    store.events = [item('evt-wait', 'waiting')]
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    vi.spyOn(store, 'fetchApprovals').mockResolvedValue()
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const approveSpy = vi.spyOn(store, 'decideApproval').mockResolvedValue()
    store.approvals = [{
      id: 1, action_type: 'restart_service', decision: 'pending',
      approver_ref: '', reason: '', decided_at: '',
    }]
    vi.spyOn(window, 'prompt').mockReturnValue('确认')
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const tabs = w.findAll('.detail-tabs button')
    await tabs[1].trigger('click')
    const buttons = w.findAll('.approval-actions button')
    expect(buttons).toHaveLength(2)
    expect(buttons[0].attributes('disabled')).toBeUndefined()
    await buttons[0].trigger('click')
    expect(approveSpy).toHaveBeenCalledWith('evt-wait', expect.objectContaining({
      action_type: 'restart_service', decision: 'approved',
    }))
    w.unmount()
  })

  it('案例按钮默认白底，当前标记按钮点亮为红色', async () => {
    const store = useMissionStore()
    store.events = [item('evt-6', 'done')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    vi.spyOn(store, 'fetchCase').mockImplementation(async (key) => {
      store.currentCaseKey = key || ''
      store.currentCase = key ? { event_id: key, label: 'goodcase' } : null
    })
    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const buttons = w.findAll('.case-actions button')
    expect(buttons[0].classes()).toContain('app-btn--danger')
    expect(buttons[1].classes()).toContain('app-btn--ghost')

    store.currentCase.label = 'badcase'
    await w.vm.$nextTick()
    expect(buttons[0].classes()).toContain('app-btn--ghost')
    expect(buttons[1].classes()).toContain('app-btn--danger')
    w.unmount()
  })

  it('挂载时即加载案例数量徽标', async () => {
    vi.spyOn(MissionRepository, 'listCases').mockResolvedValue({
      items: [], counts: { all: 1, goodcase: 1, badcase: 0 },
    })
    const store = useMissionStore()
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const w = mount(EventInboxView)
    await flushPromises()
    expect(w.find('.case-count').text()).toContain('1')
    w.unmount()
  })

  it('事件行展示事件 ID 与状态', () => {
    const store = useMissionStore()
    store.events = [item('evt-5', 'failed')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const w = mount(EventInboxView)
    expect(w.text()).toContain('evt-5')
    expect(w.text()).toContain('failed')
    w.unmount()
  })

  it('刷新模式可切换：手动默认无间隔选项，自动模式暴露间隔并持久化', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    localStorage.removeItem('mission_event_inbox_refresh_mode')
    localStorage.removeItem('mission_event_inbox_refresh_interval')
    const w = mount(EventInboxView)

    const modeBtns = w.findAll('.refresh-mode button')
    expect(modeBtns.length).toBe(2)
    expect(modeBtns[0].text()).toContain('手动')
    expect(modeBtns[1].text()).toContain('自动')
    expect(w.find('.refresh-interval').exists()).toBe(false) // 手动模式不显示间隔

    await modeBtns[1].trigger('click') // 切到自动
    expect(w.find('.refresh-interval').exists()).toBe(true)
    expect(localStorage.getItem('mission_event_inbox_refresh_mode')).toBe('auto')

    const select = w.find('.refresh-interval select')
    await select.setValue('30')
    expect(localStorage.getItem('mission_event_inbox_refresh_interval')).toBe('30')

    await modeBtns[0].trigger('click') // 切回手动
    expect(w.find('.refresh-interval').exists()).toBe(false)
    expect(localStorage.getItem('mission_event_inbox_refresh_mode')).toBe('manual')
    w.unmount()
  })

  it('自动模式下按间隔定时刷新，手动模式下不定时刷新', async () => {
    vi.useFakeTimers()
    try {
      const store = useMissionStore()
      const fetchSpy = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
      localStorage.setItem('mission_event_inbox_refresh_mode', 'auto')
      localStorage.setItem('mission_event_inbox_refresh_interval', '5')
      const w = mount(EventInboxView)
      await flushPromises()
      fetchSpy.mockClear()

      vi.advanceTimersByTime(5000)
      await flushPromises()
      expect(fetchSpy).toHaveBeenCalledTimes(1)

      vi.advanceTimersByTime(5000)
      await flushPromises()
      expect(fetchSpy).toHaveBeenCalledTimes(2)

      w.unmount()
      fetchSpy.mockClear()
      vi.advanceTimersByTime(5000)
      await flushPromises()
      expect(fetchSpy).not.toHaveBeenCalled() // 卸载后定时器已清理
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('事件收件箱响应异常兜底', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.spyOn(MissionRepository, 'getUsage').mockResolvedValue({ items: [], total: 0 })
    vi.spyOn(MissionRepository, 'listCases').mockResolvedValue({
      items: [], counts: { all: 0, goodcase: 0, badcase: 0 },
    })
  })

  it('事件列表响应缺少 items 时显示可读错误而非 TypeError', async () => {
    vi.spyOn(MissionRepository, 'listEvents').mockResolvedValue(undefined)
    const store = useMissionStore()
    await store.fetchEvents()
    expect(store.eventsError).toContain('响应格式异常')
    expect(store.eventsError).not.toContain('undefined')
  })

  it('审批记录加载失败时展示错误且不抛未捕获异常', async () => {
    const store = useMissionStore()
    store.events = [item('evt-9', 'done')]
    vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    vi.spyOn(MissionRepository, 'listApprovals').mockRejectedValue(new Error('审批服务暂不可用'))

    const w = mount(EventInboxView)
    await w.find('.inbox-row').trigger('click')
    const tabs = w.findAll('.detail-tabs button')
    await tabs.find((b) => b.text() === '审批记录').trigger('click')
    await flushPromises()

    expect(store.approvalsError).toBe('审批服务暂不可用')
    expect(w.text()).toContain('审批服务暂不可用')
    w.unmount()
  })
})
