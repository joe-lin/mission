import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import MissionRepository from '../src/services/repository'
import AppSidebar from '../src/components/layout/AppSidebar.vue'
import UnifiedConversationList from '../src/components/chat/UnifiedConversationList.vue'

function mockLocation() {
  const assign = vi.fn()
  const original = window.location
  delete window.location
  window.location = { assign }
  return { assign, restore: () => { window.location = original } }
}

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
})

describe('AppSidebar 用户菜单（收拢到单个头像按钮）', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('默认不渲染平铺的改密/退出按钮，只有一个用户按钮', () => {
    const store = useMissionStore()
    store.authUser = { name: 'Joe_Jin' }
    store.accountPasswordUrl = 'https://auth.example.com/account/password'
    const w = mount(AppSidebar)

    expect(w.findAll('.side-auth-btn').length).toBe(0)
    expect(w.find('.side-user-trigger').exists()).toBe(true)
    expect(w.find('.user-popover').exists()).toBe(false)
    w.unmount()
  })

  it('点击头像按钮弹出面板；再点或点遮罩关闭', async () => {
    const store = useMissionStore()
    store.authUser = { name: 'Joe_Jin', email: 'joe@example.com' }
    const w = mount(AppSidebar)

    await w.find('.side-user-trigger').trigger('click')
    expect(w.find('.user-popover').exists()).toBe(true)
    expect(w.find('.pop-name').text()).toBe('Joe_Jin')
    expect(w.find('.pop-mail').text()).toBe('joe@example.com')
    expect(w.find('.side-user-trigger').attributes('aria-expanded')).toBe('true')

    await w.find('.user-popover-mask').trigger('click')
    expect(w.find('.user-popover').exists()).toBe(false)

    await w.find('.side-user-trigger').trigger('click')
    await w.find('.side-user-trigger').trigger('click')
    expect(w.find('.user-popover').exists()).toBe(false)
    w.unmount()
  })

  it('已登录：面板内修改密码跳转到后端下发的账户中心', async () => {
    const store = useMissionStore()
    const { assign, restore } = mockLocation()
    store.authUser = { name: 'Joe_Jin' }
    store.accountPasswordUrl = 'https://auth.example.com/account/password?redirect=x'
    const w = mount(AppSidebar)

    await w.find('.side-user-trigger').trigger('click')
    const btn = w.findAll('.pop-item').find((b) => b.text().includes('修改密码'))
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(assign).toHaveBeenCalledWith(store.accountPasswordUrl)
    expect(w.find('.user-popover').exists()).toBe(false)
    w.unmount()
    restore()
  })

  it('已登录：面板内退出登录跳转 Logto', async () => {
    const store = useMissionStore()
    const { assign, restore } = mockLocation()
    store.authUser = { name: 'Joe_Jin' }
    const w = mount(AppSidebar)

    await w.find('.side-user-trigger').trigger('click')
    const btn = w.findAll('.pop-item').find((b) => b.text().includes('退出登录'))
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(assign).toHaveBeenCalledWith(MissionRepository.signOutUrl())
    w.unmount()
    restore()
  })

  it('未登录：面板显示忘记密码与登录入口', async () => {
    const store = useMissionStore()
    const { assign, restore } = mockLocation()
    store.authUser = null
    store.forgotPasswordUrl = 'https://auth.example.com/forgot-password'
    const w = mount(AppSidebar)

    await w.find('.side-user-trigger').trigger('click')
    const forgot = w.findAll('.pop-item').find((b) => b.text().includes('忘记密码'))
    const login = w.findAll('.pop-item').find((b) => b.text().includes('登录'))
    expect(forgot).toBeTruthy()
    expect(login).toBeTruthy()
    await forgot.trigger('click')
    expect(assign).toHaveBeenCalledWith(store.forgotPasswordUrl)
    w.unmount()
    restore()
  })

  it('折叠态仍显示头像按钮，点击可打开面板', async () => {
    const store = useMissionStore()
    store.authUser = { name: 'Joe_Jin' }
    const w = mount(AppSidebar)
    await w.find('.side-toggle').trigger('click')

    expect(w.find('.app-sidebar').classes()).toContain('collapsed')
    expect(w.find('.side-user-trigger').exists()).toBe(true)
    await w.find('.side-user-trigger').trigger('click')
    expect(w.find('.user-popover').exists()).toBe(true)
    w.unmount()
  })
})

describe('UnifiedConversationList 会话重命名', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('新建会话可重命名并同步到列表，空名称不可提交', async () => {
    const store = useMissionStore()
    store.loadChatSessions = vi.fn(async () => {})
    store.loadGroupSessions = vi.fn(async () => {})
    await store.newChatSession()
    const w = mount(UnifiedConversationList)
    expect(w.find('.conv-name').text()).toBe('新会话')

    await w.find('.conv-rename').trigger('click')
    expect(w.find('.rename-input').exists()).toBe(true)
    await w.find('.rename-input').setValue('   ')
    expect(w.find('.dialog-primary').attributes('disabled')).toBeDefined()

    await w.find('.rename-input').setValue('NVDA 股票分析')
    await w.find('.dialog-primary').trigger('click')
    expect(store.aiSessions[0].name).toBe('NVDA 股票分析')
    expect(store.aiSessions[0].title).toBe('NVDA 股票分析')
    expect(w.find('.conv-name').text()).toBe('NVDA 股票分析')
    expect(w.find('.rename-input').exists()).toBe(false)
    w.unmount()
  })

  it('双击会话名称可打开重命名弹窗，取消不修改名称', async () => {
    const store = useMissionStore()
    store.loadChatSessions = vi.fn(async () => {})
    store.loadGroupSessions = vi.fn(async () => {})
    await store.newChatSession()
    const w = mount(UnifiedConversationList)

    await w.find('.conv-name').trigger('dblclick')
    expect(w.find('.rename-input').exists()).toBe(true)
    await w.find('.rename-input').setValue('临时名称')
    await w.find('.dialog-cancel').trigger('click')
    expect(store.aiSessions[0].name).toBe('新会话')
    expect(w.find('.rename-input').exists()).toBe(false)
    w.unmount()
  })
})
