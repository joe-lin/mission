import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import GroupChat from '../src/components/agents/GroupChat.vue'

function seedGroup() {
  const store = useMissionStore()
  store.groupSessions = [{
    id: 'g1', teamName: '工程组', members: [{ id: 'engineer', name: 'engineer' }],
    messages: [], updated_at: '2026-12-14 10:00:00',
  }]
  store.currentGroupId = 'g1'
  store.groupSending = false
  return store
}

describe('工具面板（技能列表）点击外部关闭', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('点击技能按钮弹出列表，点击列表外区域后关闭', async () => {
    const store = seedGroup()
    store.loadTeamCatalog = vi.fn(async () => {})
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })

    expect(w.find('.gm-tool-menu').exists()).toBe(false)
    await w.find('.skill-btn').trigger('click')
    expect(w.find('[aria-label="技能列表"]').exists()).toBe(true)

    // 点击面板与工具按钮之外的区域（如聊天头部）应关闭
    await w.find('.gm-head').trigger('click')
    expect(w.find('[aria-label="技能列表"]').exists()).toBe(false)

    w.unmount()
    document.body.innerHTML = ''
  })

  it('点击工具按钮区不会误关闭面板', async () => {
    const store = seedGroup()
    store.loadTeamCatalog = vi.fn(async () => {})
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })

    await w.find('.skill-btn').trigger('click')
    expect(w.find('[aria-label="技能列表"]').exists()).toBe(true)
    // 再点一次技能按钮应切换关闭（按钮在 .gm-tools 内，不被 document 监听误判）
    await w.find('.skill-btn').trigger('click')
    expect(w.find('[aria-label="技能列表"]').exists()).toBe(false)

    w.unmount()
    document.body.innerHTML = ''
  })

  it('技能面板按名称搜索过滤技能', async () => {
    seedGroup()
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })
    await w.find('.skill-btn').trigger('click')

    await w.find('[aria-label="搜索技能"]').setValue('creator')
    const labels = w.findAll('[aria-label="技能列表"] .gam-item-body b').map(n => n.text())
    expect(labels).toEqual(['skill-creator'])
    expect(w.find('[aria-label="技能列表"] .gam-item').exists()).toBe(true)

    await w.find('[aria-label="搜索技能"]').setValue('not-exist')
    expect(w.find('[aria-label="技能列表"] .gam-item').exists()).toBe(false)
    expect(w.find('.gam-empty').exists()).toBe(true)

    w.unmount()
    document.body.innerHTML = ''
  })

  it('连接面板按名称搜索过滤连接', async () => {
    seedGroup()
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })
    await w.find('.connect-btn').trigger('click')

    await w.find('[aria-label="搜索连接"]').setValue('股票')
    const labels = w.findAll('[aria-label="已连接的能力"] .gam-item-body b').map(n => n.text())
    expect(labels).toEqual(['股票数据检索'])

    await w.find('[aria-label="搜索连接"]').setValue('none')
    expect(w.find('[aria-label="已连接的能力"] .gam-static').exists()).toBe(false)
    expect(w.find('.gam-empty').exists()).toBe(true)

    w.unmount()
    document.body.innerHTML = ''
  })
})
