import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import AgentDiscover from '../src/components/agents/AgentDiscover.vue'

describe('AgentDiscover 运行后端展示名', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('普通用户的智能体配置按钮禁用且点击无效', async () => {
    const store = useMissionStore()
    store.authUser = { is_admin: false, organization_roles: [{ role_name: 'user' }] }
    store.loadAgentAdapters = vi.fn(async () => {})
    store.agentCatalog = {
      agents: [{ id: 'a1', name: '测试智能体', builtin: true, tags: [], prompt: '', tools: [], skills: [] }],
      teams: [],
    }
    const w = mount(AgentDiscover, { props: { mode: 'agents' } })
    await w.vm.$nextTick()

    const cfg = w.find('.card-config')
    expect(cfg.attributes('disabled')).toBeDefined()
    expect(cfg.attributes('title')).toContain('仅管理员')
    w.unmount()
  })

  it('分类栏只有一个「全部」按钮（catalog 未加载时也不重复）', () => {
    const store = useMissionStore()
    store.loadAgentAdapters = vi.fn(async () => {})
    // 未登录 / 目录未加载：agentCatalog 为空，categories 走兜底。
    store.agentCatalog = []
    const w = mount(AgentDiscover, { props: { mode: 'agents' } })
    const allButtons = w.findAll('.cat-pill').filter((b) => b.text().trim() === '全部')
    expect(allButtons.length).toBe(1)
    w.unmount()
  })

  async function mountWithAdapters(bindings = { a1: 'codebuddy' }) {
    const store = useMissionStore()
    store.authUser = { is_admin: true }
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

describe('AgentDiscover 技能库 tab', () => {
  beforeEach(() => setActivePinia(createPinia()))

  async function mountSkills() {
    const store = useMissionStore()
    store.loadAgentAdapters = vi.fn(async () => {})
    store.capabilityManifests = {
      tools: [{ name: 'web_search', kind: 'tool', description: '检索', enabled: true }],
      skills: [
        { name: 'grill-me', kind: 'skill', version: '1.0', description: '深度需求访谈', permissions: [], enabled: true, executor_binding: 'prompt_only' },
        { name: 'workflow', kind: 'skill', version: '1.0', description: '交给工作流推进', permissions: ['workflow_write'], enabled: true, executor_binding: 'prompt_only' },
      ],
    }
    const w = mount(AgentDiscover, { props: { mode: 'skills' } })
    await w.vm.$nextTick()
    return w
  }

  it('列出技能卡片，不显示创建智能体按钮', async () => {
    const w = await mountSkills()
    const tabs = w.findAll('.view-tab').map((t) => t.text())
    expect(tabs).toContain('技能库')
    expect(w.find('.view-tab.active').text()).toBe('技能库')
    const cards = w.findAll('.skill-card')
    expect(cards.length).toBe(2)
    expect(cards[0].text()).toContain('grill-me')
    expect(cards[0].text()).toContain('深度需求访谈')
    expect(w.find('.discover-actions button').exists()).toBe(false)
    w.unmount()
  })

  it('搜索框按技能名/描述过滤', async () => {
    const w = await mountSkills()
    await w.find('.discover-search').setValue('工作流')
    await w.vm.$nextTick()
    const cards = w.findAll('.skill-card')
    expect(cards.length).toBe(1)
    expect(cards[0].text()).toContain('workflow')
    w.unmount()
  })

  it('只列技能不列工具', async () => {
    const w = await mountSkills()
    const text = w.findAll('.skill-card').map((c) => c.text()).join(' ')
    expect(text).not.toContain('web_search')
    w.unmount()
  })

  it('展示微信公众号发布技能，长执行绑定精简显示', async () => {
    const store = useMissionStore()
    store.loadAgentAdapters = vi.fn(async () => {})
    store.capabilityManifests = {
      tools: [],
      skills: [
        { name: 'wechat-publisher', kind: 'skill', version: '1.1.6',
          description: '把含 Mermaid 的文章一键发布到微信公众号',
          permissions: ['network_write'], enabled: true,
          executor_binding: 'agent.tools.wechat_publisher.publish_wechat_oa', timeout_s: 600 },
      ],
    }
    const w = mount(AgentDiscover, { props: { mode: 'skills' } })
    await w.vm.$nextTick()
    const cards = w.findAll('.skill-card')
    expect(cards.length).toBe(1)
    expect(cards[0].text()).toContain('wechat-publisher')
    expect(cards[0].text()).toContain('network_write')
    expect(cards[0].text()).toContain('超时 600s')
    expect(cards[0].text()).toContain('publish_wechat_oa')
    expect(cards[0].text()).not.toContain('agent.tools.wechat_publisher.publish_wechat_oa')
    w.unmount()
  })
})

describe('AgentDiscover 工具箱 tab', () => {
  beforeEach(() => setActivePinia(createPinia()))

  async function mountTools() {
    const store = useMissionStore()
    store.loadAgentAdapters = vi.fn(async () => {})
    store.capabilityManifests = {
      tools: [
        { name: 'web_search', kind: 'tool', version: '1.0', description: '公开网页检索',
          permissions: ['network_read'], enabled: true, executor_binding: 'tools.chat_tools.dispatch_chat_tool', timeout_s: 30, retry: 1 },
        { name: 'memory_write', kind: 'tool', version: '1.0', description: '写入全局记忆',
          permissions: ['memory_write'], enabled: true, executor_binding: 'tools.chat_tools.dispatch_chat_tool', timeout_s: 5, retry: 0 },
      ],
      skills: [
        { name: 'grill-me', kind: 'skill', version: '1.0', description: '深度需求访谈', permissions: [], enabled: true, executor_binding: 'prompt_only' },
      ],
    }
    const w = mount(AgentDiscover, { props: { mode: 'tools' } })
    await w.vm.$nextTick()
    return w
  }

  it('列出工具卡片，不显示创建按钮', async () => {
    const w = await mountTools()
    const tabs = w.findAll('.view-tab').map((t) => t.text())
    expect(tabs).toContain('工具箱')
    expect(w.find('.view-tab.active').text()).toBe('工具箱')
    const cards = w.findAll('.tool-card')
    expect(cards.length).toBe(2)
    expect(cards[0].text()).toContain('web_search')
    expect(cards[0].text()).toContain('超时 30s')
    expect(w.find('.discover-actions button').exists()).toBe(false)
    w.unmount()
  })

  it('搜索按工具名/描述/权限过滤', async () => {
    const w = await mountTools()
    await w.find('.discover-search').setValue('memory_write')
    await w.vm.$nextTick()
    const cards = w.findAll('.tool-card')
    expect(cards.length).toBe(1)
    expect(cards[0].text()).toContain('memory_write')
    w.unmount()
  })

  it('只列工具不列技能', async () => {
    const w = await mountTools()
    const text = w.findAll('.tool-card').map((c) => c.text()).join(' ')
    expect(text).not.toContain('grill-me')
    w.unmount()
  })
})
