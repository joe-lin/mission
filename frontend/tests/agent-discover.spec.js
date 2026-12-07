import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import AgentDiscover from '../src/components/agents/AgentDiscover.vue'

describe('AgentDiscover 运行后端展示名', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  async function mountWithAdapters(bindings = { a1: 'codebuddy' }) {
    const store = useMissionStore()
    store.loadAgentAdapters = vi.fn(async () => {})
    store.loadAgentConfig = vi.fn(async () => null)
    store.agentCatalog = {
      agents: [{
        id: 'a1', name: '测试智能体', builtin: true, tags: [],
        prompt: '测试人设', tools: [], skills: [],
      }],
      teams: [],
    }
    store.agentAdapters = [
      { name: 'command', kind: 'command', enabled: true, program: '', check: '未配置可执行程序' },
      { name: 'codebuddy', kind: 'command', enabled: true, program: 'codebuddy', check: '' },
      { name: 'codebuddy-json', kind: 'command', enabled: true, program: 'codebuddy', check: '' },
      { name: 'github-coder-cli', kind: 'command', enabled: true, program: 'coder', check: '' },
    ]
    store.adapterBindings = bindings
    const w = mount(AgentDiscover, { props: { mode: 'agents' } })
    await w.vm.$nextTick()
    return w
  }

  function optionTexts(w) {
    return w.findAll('.config-box select option').map((o) => o.text())
  }

  it('卡片徽章用友好名显示已绑定的后端', async () => {
    const w = await mountWithAdapters()
    const badge = w.find('.card-badge.is-backend')
    expect(badge.exists()).toBe(true)
    expect(badge.text()).toBe('CodeBuddy CLI')
    w.unmount()
  })

  it('后端下拉隐藏通用模板与状态后缀，option 的 value 仍是适配器原名', async () => {
    const w = await mountWithAdapters()
    await w.find('.card-config').trigger('click')
    await w.vm.$nextTick()

    const options = w.findAll('.config-box select option')
    const values = options.map((o) => o.attributes('value'))
    const texts = optionTexts(w)

    expect(values).toContain('sdk')
    expect(values).toContain('codebuddy')
    expect(values).toContain('codebuddy-json')
    expect(values).not.toContain('command')
    expect(texts).toContain('CodeBuddy CLI')
    expect(texts).toContain('CodeBuddy CLI · JSON')
    expect(texts.some((t) => t.includes(' · 可用') || t.includes(' · 未就绪'))).toBe(false)
    expect(texts.some((t) => t.includes('预设') || t.includes('通用模板'))).toBe(false)

    w.unmount()
  })

  it('已绑定通用模板时仍列出该项，避免选中态丢失', async () => {
    const w = await mountWithAdapters({ a1: 'command' })
    await w.find('.card-config').trigger('click')
    await w.vm.$nextTick()

    const values = w.findAll('.config-box select option').map((o) => o.attributes('value'))
    expect(values).toContain('command')

    w.unmount()
  })
})
