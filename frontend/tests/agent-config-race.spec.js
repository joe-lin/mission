import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import AgentDiscover from '../src/components/agents/AgentDiscover.vue'

describe('AgentDiscover 配置弹窗工具勾选', () => {
  beforeEach(() => setActivePinia(createPinia()))

  function mountWith(loadAgentConfig) {
    const store = useMissionStore()
    store.authUser = { is_admin: true }
    store.loadAgentAdapters = vi.fn(async () => {})
    store.loadAgentConfig = vi.fn(loadAgentConfig)
    store.updateAgentConfig = vi.fn(async (id, config) => config)
    store.showToast = vi.fn()
    store.agentCatalog = {
      agents: [{ id: 'a1', name: '测试', builtin: true, tags: [], prompt: '人设', tools: [], skills: [] }],
      teams: [],
    }
    store.capabilityManifests = {
      tools: [{ name: 'web_search' }, { name: 'memory_write' }],
      skills: [],
    }
    store.agentAdapters = []
    store.adapterBindings = {}
    return mount(AgentDiscover, { props: { mode: 'agents' } })
  }

  it('异步加载的配置不应覆盖用户刚勾选的工具', async () => {
    let resolveFresh
    const w = mountWith(() => new Promise((r) => { resolveFresh = r }))
    await w.vm.$nextTick()
    await w.find('.card-config').trigger('click')
    await w.vm.$nextTick()

    const cb = w.find('.config-box input[type="checkbox"][value="web_search"]')
    expect(cb.exists()).toBe(true)
    await cb.setValue(true)

    resolveFresh({ id: 'a1', prompt: '人设', tools: [], skills: [], configured: false })
    await w.vm.$nextTick()

    const saveBtn = w.findAll('button').find((b) => b.text() === '保存配置')
    await saveBtn.trigger('click')
    await w.vm.$nextTick()

    const store = useMissionStore()
    const saved = store.updateAgentConfig.mock.calls[0]?.[1]
    expect(saved?.tools).toContain('web_search')
    w.unmount()
  })
})
