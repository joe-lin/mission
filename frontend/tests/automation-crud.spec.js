import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AutomationView from '../src/components/automation/AutomationView.vue'
import { useMissionStore } from '../src/stores/mission.js'

describe('我的自动化 tab 与 CRUD', () => {
  beforeEach(() => setActivePinia(createPinia()))

  function setup(timers = []) {
    const store = useMissionStore()
    store.authRequired = true
    store.authUser = { sub: 'u1', is_admin: false }
    store.loadTimers = vi.fn(async () => {})
    store.createTimer = vi.fn(async (body) => body)
    store.removeTimer = vi.fn(async () => {})
    store.pauseTimer = vi.fn(async () => true)
    store.resumeTimer = vi.fn(async () => true)
    store.timers = timers
    store.timersLoading = false
    store.timersError = null
    return store
  }

  function catButtons(w) {
    return w.findAll('.cat-bar .cat-pill')
  }

  it('分类与"我的自动化"互斥单选', async () => {
    setup()
    const w = mount(AutomationView)
    await flushPromises()

    const pills = catButtons(w) // 全部 / 工作 / 生活 / 我的自动化
    const all = pills[0]
    const mine = pills[3]

    expect(all.classes()).toContain('active')
    expect(mine.classes()).not.toContain('active')

    await mine.trigger('click')
    expect(mine.classes()).toContain('active')
    expect(all.classes()).not.toContain('active')

    await all.trigger('click')
    expect(all.classes()).toContain('active')
    expect(mine.classes()).not.toContain('active')
    w.unmount()
  })

  it('我的自动化支持修改：沿用原 timer_id 覆盖', async () => {
    const store = setup([{
      timer_id: 'agent-timer-1', kind: 'schedule', interval_s: 86400,
      due_at: '2026-12-21 01:00:00', next_due_at: '2026-12-21 01:00:00',
      prompt: '每天生成日报',
    }])
    const w = mount(AutomationView)
    await flushPromises()

    // 进入我的自动化
    await catButtons(w)[3].trigger('click')
    const editBtn = w.findAll('.card-actions button').find(b => b.text() === '修改')
    expect(editBtn).toBeTruthy()
    await editBtn.trigger('click')

    expect(w.find('.modal-title').text()).toBe('修改自动化')
    // 回填内容
    const promptInput = w.find('input[maxlength="200"]')
    expect(promptInput.element.value).toBe('每天生成日报')

    await w.find('.modal-actions button:last-child').trigger('click')
    await flushPromises()

    expect(store.createTimer).toHaveBeenCalledOnce()
    const body = store.createTimer.mock.calls[0][0]
    expect(body.timer_id).toBe('agent-timer-1')
    expect(body.kind).toBe('schedule')
    expect(body.interval_s).toBe(86400)
    w.unmount()
  })

  it('我的自动化支持删除', async () => {
    const store = setup([{
      timer_id: 'agent-timer-2', kind: 'follow_up',
      due_at: '2026-12-21 01:00:00', prompt: '提醒我',
    }])
    const w = mount(AutomationView)
    await flushPromises()

    await catButtons(w)[3].trigger('click')
    const delBtn = w.findAll('.card-actions button').find(b => b.text() === '删除')
    expect(delBtn).toBeTruthy()
    await delBtn.trigger('click')
    expect(store.removeTimer).toHaveBeenCalledWith('agent-timer-2')
    w.unmount()
  })

  it('我的自动化支持新建', async () => {
    const store = setup()
    const w = mount(AutomationView)
    await flushPromises()

    await catButtons(w)[3].trigger('click')
    const newBtn = w.findAll('.section-head button').find(b => b.text() === '新建')
    expect(newBtn).toBeTruthy()
    await newBtn.trigger('click')

    expect(w.find('.modal-title').text()).toBe('新建自动化')
    await w.find('input[maxlength="200"]').setValue('每小时提醒喝水')
    await w.find('.modal-actions button:last-child').trigger('click')
    await flushPromises()

    expect(store.createTimer).toHaveBeenCalledOnce()
    const body = store.createTimer.mock.calls[0][0]
    expect(body.prompt).toBe('每小时提醒喝水')
    expect(body.timer_id).toBeTruthy()
    w.unmount()
  })

  it('启用中的自动化显示取消按钮并可取消', async () => {
    const store = setup([{
      timer_id: 'agent-timer-3', kind: 'schedule', interval_s: 86400,
      due_at: '2026-12-21 01:00:00', next_due_at: '2026-12-21 01:00:00',
      prompt: '每日日报',
    }])
    const w = mount(AutomationView)
    await flushPromises()
    await catButtons(w)[3].trigger('click')

    expect(w.find('.auto-card').classes()).toContain('is-active')
    expect(w.find('.card-head .card-name').text()).toBe('每日日报')
    expect(w.find('.card-meta .card-badge.is-enabled').text()).toBe('启用')
    expect(w.find('.auto-card .card-foot').exists()).toBe(true)
    const cancelBtn = w.findAll('.card-actions button').find(b => b.text() === '取消')
    expect(cancelBtn).toBeTruthy()
    await cancelBtn.trigger('click')
    await flushPromises()
    expect(store.pauseTimer).toHaveBeenCalledWith('agent-timer-3')
    w.unmount()
  })

  it('已取消的自动化显示恢复按钮并可恢复', async () => {
    const store = setup([{
      timer_id: 'agent-timer-4', kind: 'schedule', interval_s: 86400,
      due_at: '2026-12-21 01:00:00', next_due_at: '2026-12-21 01:00:00',
      prompt: '每日日报', paused: true,
    }])
    const w = mount(AutomationView)
    await flushPromises()
    await catButtons(w)[3].trigger('click')

    expect(w.find('.auto-card').classes()).toContain('is-paused')
    expect(w.find('.card-badge.is-paused').text()).toBe('已取消')
    expect(w.find('.card-desc').text()).toContain('已取消触发，可恢复')
    const resumeBtn = w.findAll('.card-actions button').find(b => b.text() === '恢复')
    expect(resumeBtn).toBeTruthy()
    await resumeBtn.trigger('click')
    await flushPromises()
    expect(store.resumeTimer).toHaveBeenCalledWith('agent-timer-4')
    w.unmount()
  })
})
