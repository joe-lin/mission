import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import WorkflowCanvas from '../src/components/workflow/WorkflowCanvas.vue'

describe('工作流画布', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('点击节点后打开节点配置面板', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1,
      name: 'demo',
      nodes: [{
        id: 'n1', name: '开始', kind: 'agent', ref: '',
        position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {},
      }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', {
      configurable: true,
      value: vi.fn(() => nodeEl),
    })
    await w.find('.wf-node').trigger('pointerdown', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-canvas').trigger('pointerup', { pointerId: 1, clientX: 10, clientY: 10 })

    expect(w.find('.wf-props').exists()).toBe(true)
    expect(w.text()).toContain('节点配置')
    expect(w.find('.wf-agent-ref-select').exists()).toBe(true)

    await w.find('.wf-props label input').setValue('改名后')
    expect(definition.nodes[0].name).toBe('改名后')

    const saveButton = w.find('.wf-toolbar button[title="保存"]')
    expect(saveButton.attributes('disabled')).toBeUndefined()
    await saveButton.trigger('click')
    expect(w.emitted('save')[0][0].nodes[0].name).toBe('改名后')
    w.unmount()
  })

  it('点击连线后可删除连线', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1,
      name: 'demo',
      nodes: [
        { id: 'n1', name: '开始', kind: 'agent', ref: '', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} },
        { id: 'n2', name: '结束', kind: 'echo', ref: '', position: { x: 300, y: 0 }, depends_on: ['n1'], retry: 0, meta: {} },
      ],
      edges: [{ id: 'n1->n2', source: 'n1', target: 'n2', when: 'success' }],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    expect(w.find('.wf-edge-hit').exists()).toBe(true)
    await w.find('.wf-edge-hit').trigger('click')
    expect(w.find('.wf-edge-props').exists()).toBe(true)
    expect(w.text()).toContain('连线：n1->n2')

    await w.find('.wf-edge-props .wf-del').trigger('click')
    expect(definition.edges).toHaveLength(0)
    expect(definition.nodes[1].depends_on).toEqual([])
    expect(w.find('.wf-toolbar button[title="保存"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('script 节点可编辑脚本内容', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 's1', name: '脚本', kind: 'script', ref: '', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    await w.find('.wf-node').trigger('pointerdown', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-canvas').trigger('pointerup', { pointerId: 1, clientX: 10, clientY: 10 })

    const textareas = w.findAll('.wf-input-label textarea')
    expect(textareas.length).toBeGreaterThan(0)
    await textareas[0].setValue("print('{{s1}}')")
    expect(definition.nodes[0].meta.script).toBe("print('{{s1}}')")
    w.unmount()
  })

  it('节点配置面板可铺满画布并恢复', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 'n1', name: '开始', kind: 'echo', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    await w.find('.wf-node').trigger('pointerdown', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-canvas').trigger('pointerup', { pointerId: 1, clientX: 10, clientY: 10 })

    const toggle = w.find('.wf-props-expand')
    expect(toggle.exists()).toBe(true)
    await toggle.trigger('click')
    expect(w.find('.wf-props').classes()).toContain('is-expanded')
    await w.find('.wf-props-expand').trigger('click')
    expect(w.find('.wf-props').classes()).not.toContain('is-expanded')
    w.unmount()
  })

  it('自动布局、复制节点并可撤销', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [
        { id: 'n1', name: '开始', kind: 'echo', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} },
        { id: 'n2', name: '结束', kind: 'echo', position: { x: 0, y: 0 }, depends_on: ['n1'], retry: 0, meta: {} },
      ],
      edges: [{ id: 'n1->n2', source: 'n1', target: 'n2', when: 'success' }],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    await w.find('.wf-toolbar button[title="按依赖层级自动布局"]').trigger('click')
    expect(definition.nodes[1].position.x).toBe(280)

    const nodeEl = w.findAll('.wf-node')[0].element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    await w.findAll('.wf-node')[0].trigger('pointerdown', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-canvas').trigger('pointerup', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-node-duplicate').trigger('click')
    expect(definition.nodes).toHaveLength(3)

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true }))
    await w.vm.$nextTick()
    expect(definition.nodes).toHaveLength(2)
    w.unmount()
  })
})
