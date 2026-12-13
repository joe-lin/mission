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
})
