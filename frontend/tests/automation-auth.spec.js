import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AutomationView from '../src/components/automation/AutomationView.vue'
import { useMissionStore } from '../src/stores/mission.js'

describe('AutomationView 非登录态守卫', () => {
  beforeEach(() => setActivePinia(createPinia()))

  function setup(authRequired, authUser) {
    const store = useMissionStore()
    store.authRequired = authRequired
    store.authUser = authUser
    store.loadTimers = vi.fn(async () => {})
    store.createTimer = vi.fn(async () => ({}))
    store.removeTimer = vi.fn(async () => {})
    store.timers = []
    store.timersLoading = false
    store.timersError = null
    return store
  }

  it('非登录态不展示自动化内容，显示需要登录提示', async () => {
    const store = setup(true, null)
    const w = mount(AutomationView)
    await flushPromises()

    expect(w.find('.auth-required').exists()).toBe(true)
    expect(w.text()).toContain('需要登录')
    expect(w.find('.auto-head').exists()).toBe(false)
    expect(w.find('.auto-search').exists()).toBe(false)
    expect(w.find('.auto-card').exists()).toBe(false)
    expect(store.loadTimers).not.toHaveBeenCalled()
    w.unmount()
  })

  it('登录态正常展示自动化内容', async () => {
    const store = setup(true, { sub: 'u1', is_admin: false })
    const w = mount(AutomationView)
    await flushPromises()

    expect(w.find('.auth-required').exists()).toBe(false)
    expect(w.find('.auto-head').exists()).toBe(true)
    expect(w.find('.auto-search').exists()).toBe(true)
    expect(store.loadTimers).toHaveBeenCalled()
    w.unmount()
  })

  it('关闭认证时正常展示（authRequired=false 不误拦）', async () => {
    setup(false, null)
    const w = mount(AutomationView)
    await flushPromises()

    expect(w.find('.auth-required').exists()).toBe(false)
    expect(w.find('.auto-head').exists()).toBe(true)
    w.unmount()
  })
})
