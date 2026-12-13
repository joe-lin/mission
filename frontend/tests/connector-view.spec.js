import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import ConnectorView from '../src/components/connectors/ConnectorView.vue'

describe('ConnectorView 连接器页面', () => {
  beforeEach(() => setActivePinia(createPinia()))

  function seed() {
    const store = useMissionStore()
    store.loadConnectors = vi.fn(async () => {})
    store.connectors = {
      builtins: [
        { name: 'dingtalk', title: 'DingTalk', kind: 'builtin', icon: '🐦', blurb: '钉钉机器人',
          configured: true, status: 'online', detail: 'connected' },
        { name: 'github', title: 'GitHub', kind: 'builtin', icon: '🐙', blurb: 'GitHub 事件源',
          configured: false, status: 'offline' },
      ],
      custom_mcp: [
        { name: 'fs', transport: 'stdio', enabled: true, status: 'ready', description: 'filesystem',
          config: { command: 'npx', env: { API_TOKEN: '${API_TOKEN}' } } },
      ],
      total: 3, connected: 2,
    }
    return store
  }

  it('分组展示已连接、自定义 MCP 与可用连接器', async () => {
    seed()
    const w = mount(ConnectorView)
    await w.vm.$nextTick()
    const titles = w.findAll('.cx-group-title').map((x) => x.text())
    expect(titles.some((t) => t.startsWith('已连接'))).toBe(true)
    expect(titles.some((t) => t.includes('自定义'))).toBe(true)
    expect(titles.some((t) => t.startsWith('可用'))).toBe(true)
    expect(w.findAll('.cx-row').length).toBe(3)
    w.unmount()
  })

  it('点击自定义 MCP 显示脱敏配置与删除入口', async () => {
    const store = seed()
    store.deleteMcpServer = vi.fn(async () => true)
    vi.stubGlobal('confirm', vi.fn(() => true))
    const w = mount(ConnectorView)
    await w.vm.$nextTick()
    const row = w.findAll('.cx-row').find((r) => r.text().includes('fs'))
    expect(row).toBeTruthy()
    await row.trigger('click')
    await w.vm.$nextTick()
    expect(w.find('.cx-code').text()).toContain('npx')
    expect(w.find('.cx-code').text()).toContain('${API_TOKEN}')
    expect(w.text()).toContain('删除此 MCP 服务器')
    w.unmount()
    vi.unstubAllGlobals()
  })

  it('配置框默认展示 stdio 示例，切换 http 联动且编辑后不覆盖', async () => {
    seed()
    const w = mount(ConnectorView)
    await w.vm.$nextTick()
    await w.find('.cx-actions button').trigger('click')
    const ta = () => w.find('.cx-field textarea')
    expect(ta().element.value).toContain('"command"')
    expect(ta().element.value).toContain('${MY_MCP_TOKEN}')

    await w.find('.cx-field select').setValue('http')
    await w.vm.$nextTick()
    expect(ta().element.value).toContain('"url"')
    expect(ta().element.value).toContain('Bearer ${MCP_AUTH_TOKEN}')

    // 用户手动改过后，再切换传输方式不覆盖其内容
    await ta().setValue('{"url":"https://custom/mcp"}')
    await w.find('.cx-field select').setValue('stdio')
    await w.vm.$nextTick()
    expect(ta().element.value).toBe('{"url":"https://custom/mcp"}')
    w.unmount()
  })

  it('添加 MCP 弹窗提交合法 JSON 并调用 store', async () => {
    const store = seed()
    store.saveMcpServer = vi.fn(async () => true)
    const w = mount(ConnectorView)
    await w.vm.$nextTick()
    await w.find('.cx-actions button').trigger('click')
    expect(w.find('.cx-modal').exists()).toBe(true)
    await w.find('.cx-field input').setValue('filesystem')
    await w.find('.cx-field textarea').setValue(JSON.stringify({ command: 'npx', args: ['-y', 'mcp-fs'] }))
    await w.findAll('.cx-modal-actions button')[1].trigger('click')
    await w.vm.$nextTick()
    expect(store.saveMcpServer).toHaveBeenCalledWith('filesystem', {
      transport: 'stdio', description: '', config: { command: 'npx', args: ['-y', 'mcp-fs'] },
    })
    expect(w.find('.cx-modal').exists()).toBe(false)
    w.unmount()
  })

  it('非法 JSON 不提交且给出提示', async () => {
    const store = seed()
    store.saveMcpServer = vi.fn(async () => true)
    const w = mount(ConnectorView)
    await w.vm.$nextTick()
    await w.find('.cx-actions button').trigger('click')
    await w.find('.cx-field input').setValue('bad')
    await w.find('.cx-field textarea').setValue('{not json}')
    await w.findAll('.cx-modal-actions button')[1].trigger('click')
    await w.vm.$nextTick()
    expect(store.saveMcpServer).not.toHaveBeenCalled()
    expect(w.find('.cx-error').text()).toBe('配置不是合法 JSON')
    w.unmount()
  })
})
