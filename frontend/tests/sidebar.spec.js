import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import AppSidebar from '../src/components/layout/AppSidebar.vue'

describe('AppSidebar 折叠交互', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('toggle 收起后点击 brand 可重新展开，且 toggle 点击不被冒泡抵消', async () => {
    const w = mount(AppSidebar)
    const aside = () => w.find('.app-sidebar')

    expect(aside().classes()).not.toContain('collapsed')

    await w.find('.side-toggle').trigger('click')
    expect(aside().classes()).toContain('collapsed')

    await w.find('.side-brand').trigger('click')
    expect(aside().classes()).not.toContain('collapsed')

    await w.find('.side-toggle').trigger('click')
    expect(aside().classes()).toContain('collapsed')

    w.unmount()
  })

  it('点击连接器入口切换到连接器视图并加载数据', async () => {
    const store = useMissionStore()
    store.loadConnectors = vi.fn(async () => {})
    const w = mount(AppSidebar)
    const btn = w.findAll('.side-item').find((b) => b.text().includes('连接器'))
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(store.topView).toBe('connectors')
    expect(store.loadConnectors).toHaveBeenCalled()
    w.unmount()
  })

  it('已登录显示改密入口，点击跳转到后端下发的账户中心', async () => {
    const store = useMissionStore()
    const assign = vi.fn()
    const original = window.location
    delete window.location
    window.location = { assign }
    store.authUser = { name: 'Joe_Jin' }
    store.accountPasswordUrl = 'https://auth.example.com/account/password?redirect=x'
    const w = mount(AppSidebar)
    const btn = w.findAll('.side-auth-btn').find((b) => b.text().includes('改密'))
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(assign).toHaveBeenCalledWith(store.accountPasswordUrl)
    w.unmount()
    window.location = original
  })

  it('未登录显示忘记密码入口，点击跳转到 Logto 重置页', async () => {
    const store = useMissionStore()
    const assign = vi.fn()
    const original = window.location
    delete window.location
    window.location = { assign }
    store.authUser = null
    store.forgotPasswordUrl = 'https://auth.example.com/forgot-password'
    const w = mount(AppSidebar)
    const btn = w.findAll('.side-auth-btn').find((b) => b.text().includes('忘记密码'))
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(assign).toHaveBeenCalledWith(store.forgotPasswordUrl)
    w.unmount()
    window.location = original
  })
})
