import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import WorkflowCanvas from '../src/components/workflow/WorkflowCanvas.vue'
import WorkflowView from '../src/components/workflow/WorkflowView.vue'

describe('工作流画布', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('异步加载定义后自动适配画布', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const w = mount(WorkflowCanvas, {
      props: { definition: { version: 1, name: '', nodes: [], edges: [] } },
    })
    await flushPromises()

    await w.setProps({
      definition: {
        version: 1, name: 'demo',
        nodes: [{ id: 'n1', name: '开始', kind: 'echo', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
        edges: [],
      },
    })
    await flushPromises()

    // fit 顶部预留 90px（工具栏+运行条），避免首排节点被浮层遮挡
    expect(w.find('.wf-viewport').attributes('style')).toContain('translate(20px, 90px)')
    w.unmount()
  })

  it('只读模式下保存按钮禁用且编辑不触发保存', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 'n1', name: '开始', kind: 'echo', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, {
      props: { definition, readonly: true },
    })
    await flushPromises()

    const saveBtn = w.findAll('.wf-toolbar button').find((b) => b.text() === '保存')
    expect(saveBtn.attributes('disabled')).toBeDefined()

    // 选中节点后修改其名称，readonly 下 commit 被拦截，保存按钮仍禁用。
    await w.find('.wf-node').trigger('pointerdown')
    await w.setProps({
      definition: {
        ...definition,
        nodes: [{ ...definition.nodes[0], name: '被改名' }],
      },
    })
    await flushPromises()
    const saveBtnAfter = w.findAll('.wf-toolbar button').find((b) => b.text() === '保存')
    expect(saveBtnAfter.attributes('disabled')).toBeDefined()
    expect(w.emitted('save')).toBeUndefined()

    // 双击打开节点配置面板：表单区只读，操作按钮禁用。
    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', {
      configurable: true, value: vi.fn(() => nodeEl),
    })
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }
    const fields = w.find('.wf-props-fields')
    expect(fields.exists()).toBe(true)
    expect(fields.attributes('disabled')).toBeDefined()
    expect(w.find('.wf-node-duplicate').attributes('disabled')).toBeDefined()
    expect(w.find('.wf-del').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('节点内运行参数字段可在配置面板编辑', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{
        id: 'params', name: '参数', kind: 'script', position: { x: 0, y: 0 }, depends_on: [], retry: 0,
        meta: { form_fields: [
          { key: 'idea', label: '创意', type: 'text', default: '兔子' },
          { key: 'headless', label: '无头发布', type: 'select', default: 'true', options: ['true', 'false'] },
        ] },
      }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    expect(w.find('.wf-props-form-fields').exists()).toBe(true)
    const defaults = w.findAll('.wf-form-field-row input')
    expect(defaults).toHaveLength(5)
    await defaults[1].setValue('故事创意')
    expect(definition.nodes[0].meta.form_fields[0].label).toBe('故事创意')

    const booleanSelect = w.find('.wf-form-field-row select')
    expect(booleanSelect.exists()).toBe(true)
    expect(booleanSelect.findAll('option').map(o => o.element.value)).toEqual(['true', 'false'])
    await booleanSelect.setValue('false')
    expect(definition.nodes[0].meta.form_fields[1].default).toBe('false')
    w.unmount()
  })

  it('单击节点只选中不打开属性面板', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 'n1', name: '开始', kind: 'agent', ref: '', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    await w.find('.wf-node').trigger('pointerdown', { pointerId: 1, clientX: 10, clientY: 10 })
    await w.find('.wf-canvas').trigger('pointerup', { pointerId: 1, clientX: 10, clientY: 10 })

    expect(w.find('.wf-node').classes()).toContain('selected')
    expect(w.find('.wf-props').exists()).toBe(false)
    w.unmount()
  })

  it('双击节点后打开节点配置面板', async () => {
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
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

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
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    const textareas = w.findAll('.wf-input-label textarea')
    expect(textareas.length).toBeGreaterThan(0)
    await textareas[0].setValue("print('{{s1}}')")
    expect(definition.nodes[0].meta.script).toBe("print('{{s1}}')")
    w.unmount()
  })

  it('属性面板滚轮滚动自身而不缩放画布', async () => {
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
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    const beforeZoom = w.find('.wf-zoom').text()
    await w.find('.wf-props').trigger('wheel', { deltaY: 120 })
    expect(w.find('.wf-zoom').text()).toBe(beforeZoom)
    w.unmount()
  })

  it('节点配置面板可手动拉宽', async () => {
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
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    w.find('.wf-canvas').element.getBoundingClientRect = () => ({
      width: 1000, height: 600, left: 0, top: 0, right: 1000, bottom: 600, x: 0, y: 0,
    })
    expect(w.find('.wf-props').attributes('style')).toContain('width: 190px')

    const handle = w.find('.wf-props-resizer')
    await handle.trigger('pointerdown', { pointerId: 7, clientX: 500 })
    await handle.trigger('pointermove', { pointerId: 7, clientX: 400 })
    await handle.trigger('pointerup', { pointerId: 7, clientX: 400 })
    expect(w.find('.wf-props').attributes('style')).toContain('width: 290px')

    await handle.trigger('pointerdown', { pointerId: 8, clientX: 400 })
    await handle.trigger('pointermove', { pointerId: 8, clientX: 900 })
    await handle.trigger('pointerup', { pointerId: 8, clientX: 900 })
    expect(w.find('.wf-props').attributes('style')).toContain('width: 180px')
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
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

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
    for (const pid of [1, 2]) {
      await w.findAll('.wf-node')[0].trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }
    await w.find('.wf-node-duplicate').trigger('click')
    expect(definition.nodes).toHaveLength(3)

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true }))
    await w.vm.$nextTick()
    expect(definition.nodes).toHaveLength(2)
    w.unmount()
  })

  it('脚本节点配置面板展示真实脚本路径', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const scriptPath = 'app/workflows/picture_book/scripts/collect_inputs.py'
    const definition = {
      version: 1, name: 'demo',
      nodes: [{
        id: 's1', name: '绘本参数', kind: 'script', position: { x: 0, y: 0 }, depends_on: [], retry: 0,
        meta: { script_language: 'python', script_path: scriptPath, timeout_s: 60 },
      }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, { props: { definition } })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    const pathInput = w.findAll('.wf-props input').find((el) => el.element.value === scriptPath)
    expect(pathInput).toBeDefined()
    expect(w.text()).not.toContain("print('hello')")
    w.unmount()
  })

  it('节点配置提供两种重跑按钮', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 'n1', name: '开始', kind: 'echo', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const w = mount(WorkflowCanvas, {
      props: { definition, runState: { run_id: 'r1', status: 'succeeded' } },
    })
    await flushPromises()

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }

    const buttons = w.findAll('.wf-node-rerun')
    expect(buttons).toHaveLength(2)
    expect(buttons[0].text()).toContain('重跑节点及下游')
    expect(buttons[1].text()).toContain('重跑节点')
    await buttons[0].trigger('click')
    await buttons[1].trigger('click')
    expect(w.emitted('rerunNode')).toEqual([
      [{ nodeId: 'n1', includeDownstream: true }],
      [{ nodeId: 'n1', includeDownstream: false }],
    ])
    w.unmount()
  })

  it('已提交重跑的 pending 节点展示运行中动画并禁用重跑按钮', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [{ id: 'debate', name: '多角色辩论', kind: 'agent_flow', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
      edges: [],
    }
    const runState = {
      run_id: 'r1', status: 'running',
      node_states: [{ node_id: 'debate', status: 'pending' }],
    }
    const w = mount(WorkflowCanvas, { props: { definition, runState } })
    await flushPromises()
    expect(w.find('.wf-node').classes()).not.toContain('status-running')

    await w.setProps({ rerunNodes: ['debate'] })
    expect(w.find('.wf-node').classes()).toContain('status-running')
    expect(w.text()).toContain('当前：debate（运行中）')

    const nodeEl = w.find('.wf-node').element
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => nodeEl) })
    for (const pid of [1, 2]) {
      await w.find('.wf-node').trigger('pointerdown', { pointerId: pid, clientX: 10, clientY: 10 })
      await w.find('.wf-canvas').trigger('pointerup', { pointerId: pid, clientX: 10, clientY: 10 })
    }
    expect(w.findAll('.wf-node-rerun').every((b) => b.attributes('disabled') !== undefined)).toBe(true)
    w.unmount()
  })

  it('waiting 的 human_gate 节点展示审批按钮，提交中禁用', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const definition = {
      version: 1, name: 'demo',
      nodes: [
        { id: 'gate-1', name: '审批', kind: 'human_gate', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} },
        { id: 'gate-2', name: '已审批', kind: 'human_gate', position: { x: 0, y: 120 }, depends_on: [], retry: 0, meta: {} },
      ],
      edges: [],
    }
    const runState = {
      run_id: 'r1', status: 'waiting', mode: 'dry_run',
      node_states: [
        { node_id: 'gate-1', status: 'waiting' },
        { node_id: 'gate-2', status: 'succeeded' },
      ],
    }
    const w = mount(WorkflowCanvas, { props: { definition, runState } })
    await flushPromises()

    expect(w.findAll('.wf-gate-actions')).toHaveLength(1)
    await w.find('.wf-gate-approve').trigger('click')
    await w.find('.wf-gate-reject').trigger('click')
    expect(w.emitted('decide')).toEqual([
      [{ nodeId: 'gate-1', decision: 'approve' }],
      [{ nodeId: 'gate-1', decision: 'reject' }],
    ])

    await w.setProps({ decisionBusy: true })
    expect(w.find('.wf-gate-approve').attributes('disabled')).toBeDefined()
    expect(w.find('.wf-gate-reject').attributes('disabled')).toBeDefined()
    w.unmount()
  })
})

describe('工作流实例节点审批', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('实例节点列表上的通过按钮按节点提交并自动推进', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    const decide = vi.spyOn(store, 'decideWorkflowGate').mockResolvedValue()
    const cont = vi.spyOn(store, 'continueWorkflowRun').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '默认' }]
    const nodeStates = [
      { node_id: 'gate-1', status: 'waiting' },
      { node_id: 's1', status: 'succeeded' },
    ]
    store.workflowRuns = [{ run_id: 'run-1', status: 'waiting', events: [], node_states: nodeStates }]
    store.workflowRun = { run_id: 'run-1', status: 'waiting', mode: 'dry_run', node_states: nodeStates }

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    expect(w.findAll('.wf-node-line')).toHaveLength(2)
    expect(w.findAll('.wf-node-decide')).toHaveLength(2)
    expect(w.find('.wf-head').text()).not.toContain('通过')

    await w.findAll('.wf-node-decide')[0].trigger('click')
    await flushPromises()
    expect(decide).toHaveBeenCalledWith('default-five-step', 'run-1', 'gate-1', 'approve')
    expect(cont).toHaveBeenCalledWith('default-five-step', 'run-1')
    w.unmount()
  })

  it('审批提交失败时弹出错误提示，不再静默无反应', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const toast = vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.spyOn(store, 'decideWorkflowGate').mockRejectedValue(new Error('状态冲突，请刷新后重试'))
    const cont = vi.spyOn(store, 'continueWorkflowRun').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '默认' }]
    const nodeStates = [{ node_id: 'gate-1', status: 'waiting' }]
    store.workflowRuns = [{ run_id: 'run-1', status: 'waiting', events: [], node_states: nodeStates }]
    store.workflowRun = { run_id: 'run-1', status: 'waiting', mode: 'dry_run', node_states: nodeStates }

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()
    await w.find('.wf-node-decide').trigger('click')
    await flushPromises()

    expect(toast).toHaveBeenCalledWith('审批提交失败：状态冲突，请刷新后重试', 'error')
    expect(store.workflowError).toBe('状态冲突，请刷新后重试')
    expect(cont).not.toHaveBeenCalled()
    w.unmount()
  })

  it('刷新成功时提示状态已刷新，不再误报失败', async () => {
    const store = useMissionStore()
    const state = { run_id: 'run-1', status: 'succeeded', events: [] }
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    // 模拟 HMR 下旧 action 实例：不返回值，但仍会写入 workflowRun。
    vi.spyOn(store, 'loadWorkflowRun').mockImplementation(async () => {
      store.workflowRun = { ...state, status: 'succeeded' }
    })
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const toast = vi.spyOn(store, 'showToast').mockImplementation(() => {})
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'picture-book', name: '绘本制作' }]
    store.workflowRuns = [{ ...state }]
    store.workflowRun = { ...state }
    vi.stubGlobal('EventSource', class { close() {} })

    const w = mount(WorkflowView)
    await flushPromises()
    await w.find('.wf-instance-btn').trigger('click')
    await flushPromises()

    expect(toast).toHaveBeenCalledWith('工作流状态已刷新', 'info')
    expect(toast).not.toHaveBeenCalledWith(expect.stringContaining('刷新失败'), 'error')
    w.unmount()
  })

  it('保存提示区分新版本与同版本更新', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    const toast = vi.spyOn(store, 'showToast').mockImplementation(() => {})
    const saved = { name: 'demo', version: 2, definition: { version: 2, name: 'demo', nodes: [], edges: [] } }
    vi.spyOn(store, 'saveWorkflow').mockResolvedValue(saved)
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'wf-custom', name: '自定义' }]
    store.workflowRuns = []

    const w = mount(WorkflowView)
    await flushPromises()
    await w.find('.wf-list-item').trigger('click')
    await flushPromises()
    const canvas = w.findComponent(WorkflowCanvas)
    canvas.vm.$emit('save', { version: 1, name: 'demo', nodes: [], edges: [] })
    await flushPromises()
    canvas.vm.$emit('save', { version: 2, name: 'demo', nodes: [], edges: [] })
    await flushPromises()

    expect(toast).toHaveBeenCalledWith(expect.stringContaining('已保存为新版本 v2'))
    expect(toast).toHaveBeenCalledWith(expect.stringContaining('已更新 v2'))
    w.unmount()
  })

  it('预置工作流禁用改名与删除，自定义工作流可用', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [
      { workflow_id: 'default', name: '通用任务', is_builtin: true },
      { workflow_id: 'wf-custom', name: '自定义', updated_at: '2026-12-19 10:00:00', is_builtin: false },
    ]
    store.workflowRuns = []

    const w = mount(WorkflowView)
    await flushPromises()

    const items = w.findAll('.wf-list-item')
    const byId = (id) => items.find((el) => el.find('.wf-list-id').text() === id)
    const builtin = byId('default')
    const custom = byId('wf-custom')
    expect(builtin.find('.wf-list-meta').text()).toBe('预置工作流')
    for (const btn of builtin.findAll('.wf-list-tools button')) {
      const text = btn.text()
      if (text === '改名' || text === '删除') expect(btn.attributes('disabled')).toBeDefined()
      else expect(btn.attributes('disabled')).toBeUndefined()
    }
    const customButtons = custom.findAll('.wf-list-tools button')
    expect(customButtons.find((b) => b.text() === '改名').attributes('disabled')).toBeUndefined()
    expect(customButtons.find((b) => b.text() === '删除').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('管理员登录后可改名与删除预置工作流', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.authUser = {
      is_admin: true,
      organization_roles: [{ organization_id: 'org1', role_name: 'admin' }],
    }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [
      { workflow_id: 'default', name: '通用任务', is_builtin: true },
    ]
    store.workflowRuns = []

    const w = mount(WorkflowView)
    await flushPromises()

    const builtin = w.find('.wf-list-item')
    expect(builtin.find('.wf-list-meta').text()).toBe('预置工作流')
    const buttons = builtin.findAll('.wf-list-tools button')
    expect(buttons.find((b) => b.text() === '改名').attributes('disabled')).toBeUndefined()
    expect(buttons.find((b) => b.text() === '删除').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('工作流列表收拢为按钮，展开后按更新时间倒序并分页', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = Array.from({ length: 7 }, (_, i) => ({
      workflow_id: `wf-${i}`, name: `工作流${i}`, updated_at: `2026-12-0${i + 1} 10:00:00`,
    }))
    store.workflowRuns = []

    const w = mount(WorkflowView)
    await flushPromises()

    // 默认展开工作流列表与画布（截图中的呈现方式）
    expect(w.find('.wf-list-toggle').exists()).toBe(true)

    // 按更新时间倒序，第一页 5 条
    expect(w.findAll('.wf-list-name').map((el) => el.text())).toEqual([
      '工作流6', '工作流5', '工作流4', '工作流3', '工作流2',
    ])
    expect(w.find('.wf-list-pager').text()).toContain('1 / 2')

    await w.findAll('.wf-list-pager button')[1].trigger('click')
    await flushPromises()
    expect(w.findAll('.wf-list-name').map((el) => el.text())).toEqual(['工作流1', '工作流0'])

    await w.find('.wf-list-toggle').trigger('click')
    await flushPromises()
    expect(w.findAll('.wf-list-item')).toHaveLength(0)
    w.unmount()
  })

  it('仅重跑节点时向后端传 only_node', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const rerun = vi.spyOn(store, 'rerunWorkflowNode').mockResolvedValue({ status: 'succeeded' })
    const state = { run_id: 'run-1', status: 'succeeded', events: [] }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '默认' }]
    store.workflowRuns = [{ ...state }]
    store.workflowRun = { ...state }

    const w = mount(WorkflowView)
    await flushPromises()
    w.findComponent(WorkflowCanvas).vm.$emit('rerunNode', { nodeId: 'n1', includeDownstream: false })
    await flushPromises()

    expect(rerun).toHaveBeenCalledWith(
      'default-five-step', 'run-1', 'n1', { only_node: true, background: true }
    )
    w.unmount()
  })
})

describe('工作流实例单栏合并列表', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('运行记录按启动时间倒序展示，展开后内嵌事件流与刷新控制', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '默认' }]
    store.workflowRuns = Array.from({ length: 25 }, (_, i) => ({
      run_id: `run-${i}`, status: 'succeeded',
      events: [{ event: 'run_started', at: `2026-12-15 10:${String(i).padStart(2, '0')}:00` }],
    }))
    store.workflowEvents = [
      { event: 'run_started', at: '2026-12-15 10:00:00' },
      { event: 'node_succeeded', at: '2026-12-15 10:01:00' },
    ]

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    expect(w.find('.wf-side').exists()).toBe(false)
    expect(w.findAll('.wf-run-record')).toHaveLength(25)
    expect(w.findAll('.wf-run-record')[0].text()).toContain('run-24')
    expect(w.findAll('.wf-run-record')[1].text()).toContain('run-23')
    expect(w.find('.wf-instance-bar').text()).toContain('手动')
    expect(w.find('.wf-instance-bar').text()).toContain('自动')

    // 进入实例页时默认展开最新一条运行记录
    expect(w.find('.wf-record-events').text()).toContain('node_succeeded')
    expect(w.findAll('.wf-event')[0].text()).toContain('node_succeeded')
    w.unmount()
  })

  it('待审批节点的通过/驳回收敛到展开卡片内', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    const run = {
      run_id: 'run-wait', status: 'waiting',
      events: [{ event: 'gate_waiting', at: '2026-12-24 17:25:00' }],
      node_states: [{ node_id: 'confirm', status: 'waiting' }],
    }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = [run]
    store.workflowRun = run

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()
    const decided = w.findAll('.wf-record-output .wf-node-decide')
    expect(decided).toHaveLength(2)
    expect(decided[0].text()).toContain('通过')
    expect(decided[1].text()).toContain('驳回')
    expect(w.find('.wf-record-actions').text()).toContain('停止')
    expect(w.find('.wf-wait-hint').exists()).toBe(true)
    w.unmount()
  })
})

describe('工作流实例入参与出参', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('展开记录可查看运行入参，点击失败节点可查看节点入参与错误', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    const run = {
      run_id: 'run-1', status: 'failed', events: [],
      inputs: { request: '闪迪最新股票数据分析', symbol: 'SNDK' },
      node_states: [
        { node_id: 'run-params', status: 'succeeded', inputs: { request: '闪迪最新股票数据分析' }, output: 'SNDK' },
        {
          node_id: 'fundamentals-data', status: 'failed',
          inputs: { symbol: 'SNDK', 'run-params': 'SNDK' },
          error: 'RuntimeError: 脚本执行超时 (120s)',
        },
      ],
    }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = [run]
    store.workflowRun = run

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()
    expect(w.find('.wf-params-details').text()).toContain('运行入参（2 项）')
    expect(w.find('.wf-params-list').text()).toContain('SNDK')

    const outputRows = w.findAll('.wf-record-output .wf-node-row')
    const failedRow = outputRows.find((b) => b.text().includes('fundamentals-data'))
    expect(failedRow.text()).toContain('入参')
    await failedRow.trigger('click')
    await flushPromises()

    const panel = w.find('.wf-output-panel')
    expect(panel.exists()).toBe(true)
    expect(panel.text()).toContain('入参（2 项）')
    expect(panel.text()).toContain('symbol')
    expect(panel.text()).toContain('RuntimeError: 脚本执行超时 (120s)')
    w.unmount()
  })
})

describe('工作流实例列表包含运行中记录', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('左侧实例列表与右侧历史运行一致，running 记录也展示', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = [
      { run_id: 'run-done', status: 'succeeded', events: [{ event: 'run_started', at: '2026-12-23 10:00:00' }] },
      { run_id: 'run-running', status: 'running', events: [{ event: 'run_started', at: '2026-12-23 10:05:00' }] },
    ]

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    expect(w.find('.wf-instance-bar').text()).toContain('共 2 条运行记录')
    expect(w.findAll('.wf-run-record')).toHaveLength(2)
    expect(w.findAll('.wf-run-record')[0].text()).toContain('run-running')
    expect(w.findAll('.wf-run-record')[0].text()).toContain('running')
    w.unmount()
  })

  it('实例过滤不串工作流，展开收起参考事件箱整行切换', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockImplementation(async (id) => {
      // 模拟切换到 stock-investment 时旧的 default 实例仍残留在 store
      if (id === 'stock-investment') store.workflowRuns = [staleRun]
      else store.workflowRuns = [staleRun, targetRun]
    })
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    const staleRun = {
      run_id: 'run-stock', workflow_id: 'stock-investment', status: 'succeeded',
      events: [{ event: 'run_started', at: '2026-12-24 17:25:00' }],
    }
    const targetRun = {
      run_id: 'run-default', workflow_id: 'default-five-step', status: 'succeeded',
      events: [{ event: 'run_started', at: '2026-12-16 21:57:00' }],
    }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [
      { workflow_id: 'default-five-step', name: '通用任务' },
      { workflow_id: 'stock-investment', name: '股票投资' },
    ]
    store.workflowRuns = [staleRun, targetRun]

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    // 选中 default 时不显示 stock-investment 的实例，也不误展开旧 run
    expect(w.find('.wf-instance-bar').text()).toContain('共 1 条运行记录')
    expect(w.findAll('.wf-run-record')).toHaveLength(1)
    expect(w.find('.wf-record-id').text()).toBe('run-default')
    expect(w.find('.wf-record-detail').exists()).toBe(true)

    // 整行点击收起/展开，详情内「收起」按钮也可收起
    expect(w.find('.wf-record-caret').text()).toBe('▾')
    await w.find('.wf-record-head').trigger('click')
    expect(w.find('.wf-record-detail').exists()).toBe(false)
    expect(w.find('.wf-record-caret').text()).toBe('▸')
    await w.find('.wf-record-head').trigger('click')
    expect(w.find('.wf-record-detail').exists()).toBe(true)
    await w.find('.wf-record-detail-bar .wf-record-toggle').trigger('click')
    expect(w.find('.wf-record-detail').exists()).toBe(false)

    // 下拉切换工作流后只显示该工作流的实例
    await w.find('.wf-select').setValue('stock-investment')
    await flushPromises()
    expect(w.find('.wf-instance-bar').text()).toContain('共 1 条运行记录')
    expect(w.find('.wf-record-id').text()).toBe('run-stock')
    expect(w.find('.wf-record-detail').exists()).toBe(true)
    w.unmount()
  })

  it('刷新运行中实例不重复建立 SSE 连接', async () => {
    const store = useMissionStore()
    let streamCount = 0
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class {
      constructor() { streamCount += 1 }
      close() {}
    })
    const run = {
      run_id: 'run-active', status: 'running',
      events: [{ event: 'run_started', at: '2026-12-24 17:25:00' }],
    }
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '通用任务' }]
    store.workflowRuns = [run]
    store.workflowRun = run

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()
    expect(streamCount).toBe(1)

    await w.find('.wf-instance-btn').trigger('click')
    await flushPromises()
    expect(streamCount).toBe(1)
    w.unmount()
  })
})

describe('聊天卡片跳转工作流实例', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('目标 run 不在列表中时按 run_id 直读详情并展开，不误展示其它实例', async () => {
    const store = useMissionStore()
    const staleRun = {
      run_id: 'run-stale', workflow_id: 'stock-investment', status: 'running',
      events: [{ event: 'run_started', at: '2026-12-22 23:12:49' }],
    }
    const targetRun = {
      run_id: 'run-from-chat', workflow_id: 'stock-investment', status: 'succeeded',
      events: [{ event: 'run_started', at: '2026-12-24 18:59:03' }],
    }
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockImplementation(async () => {
      store.workflowRuns = [staleRun]
    })
    const loadRun = vi.spyOn(store, 'loadWorkflowRun').mockImplementation(async (wfId, runId) => {
      if (runId === targetRun.run_id) {
        store.workflowRun = targetRun
        store.workflowEvents = targetRun.events
        return targetRun
      }
      return null
    })
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = [staleRun]
    store.workflowDeepLink = { workflow_id: 'stock-investment', run_id: targetRun.run_id }

    const w = mount(WorkflowView)
    await flushPromises()

    expect(loadRun).toHaveBeenCalledWith('stock-investment', targetRun.run_id)
    expect(w.find('.wf-instance-bar').text()).toContain('共 2 条运行记录')
    expect(w.findAll('.wf-record-id').map((el) => el.text())).toEqual([
      targetRun.run_id, staleRun.run_id,
    ])
    expect(w.find('.wf-record-detail').exists()).toBe(true)
    expect(w.find('.wf-run-record.is-expanded .wf-record-id').text()).toBe(targetRun.run_id)
    expect(store.workflowError).toBe(null)
    w.unmount()
  })

  it('目标 run 不存在时明确报错且不展开其它实例', async () => {
    const store = useMissionStore()
    const staleRun = {
      run_id: 'run-stale', workflow_id: 'stock-investment', status: 'running',
      events: [{ event: 'run_started', at: '2026-12-22 23:12:49' }],
    }
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockImplementation(async () => {
      store.workflowRuns = [staleRun]
    })
    vi.spyOn(store, 'loadWorkflowRun').mockImplementation(async () => {
      store.workflowError = '资源不存在'
      return null
    })
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = [staleRun]
    store.workflowDeepLink = { workflow_id: 'stock-investment', run_id: 'run-missing' }

    const w = mount(WorkflowView)
    await flushPromises()

    expect(store.workflowError).toContain('资源不存在')
    expect(w.find('.wf-record-detail').exists()).toBe(false)
    expect(w.find('.wf-error').text()).toContain('资源不存在')
    w.unmount()
  })
})

describe('工作流 live 运行免票据启动', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  function setupStore() {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRun').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    store.workflowRuns = []
    return store
  }

  it('live 启动免绑定票据，直接启动运行', async () => {
    const store = setupStore()
    const requestTicket = vi.spyOn(store, 'requestApprovalTicket')
    const start = vi.spyOn(store, 'startWorkflowRun').mockResolvedValue({ run_id: 'run-live-1' })

    const w = mount(WorkflowView)
    await flushPromises()
    await w.find('.wf-run-mode-inline select').setValue('live')
    await w.find('.wf-list-tools .is-run').trigger('click')
    await flushPromises()

    expect(requestTicket).not.toHaveBeenCalled()
    expect(start).toHaveBeenCalledWith({
      workflow_id: 'stock-investment',
      workflow_version: null,
      mode: 'live',
    })
    expect(w.find('.wf-live-approval').exists()).toBe(false)
    w.unmount()
  })

  it('dry_run 启动不申请审批票据', async () => {
    const store = setupStore()
    const requestTicket = vi.spyOn(store, 'requestApprovalTicket')
    const start = vi.spyOn(store, 'startWorkflowRun').mockResolvedValue({ run_id: 'run-dry-1' })

    const w = mount(WorkflowView)
    await flushPromises()
    await w.find('.wf-list-tools .is-run').trigger('click')
    await flushPromises()

    expect(requestTicket).not.toHaveBeenCalled()
    expect(start).toHaveBeenCalledWith({
      workflow_id: 'stock-investment',
      workflow_version: null,
      mode: 'dry_run',
    })
    w.unmount()
  })

  it('重跑 live agent_flow 节点不需要审批票据，直接重跑', async () => {
    const store = setupStore()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    store.workflow = {
      definition: {
        version: 1, name: 'demo',
        nodes: [{ id: 'debate', name: '多角色辩论', kind: 'agent_flow', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
        edges: [],
      },
    }
    store.workflowRuns = [{ run_id: 'r-old', status: 'failed', node_states: [] }]
    const requestTicket = vi.spyOn(store, 'requestApprovalTicket')
    const rerun = vi.spyOn(store, 'rerunWorkflowNode').mockResolvedValue({ status: 'running' })

    const w = mount(WorkflowView)
    await flushPromises()
    w.findComponent(WorkflowCanvas).vm.$emit('rerunNode', { nodeId: 'debate', includeDownstream: true })
    await flushPromises()

    expect(requestTicket).not.toHaveBeenCalled()
    expect(w.find('.wf-live-approval').exists()).toBe(false)
    expect(rerun).toHaveBeenCalledWith('default-five-step', 'r-old', 'debate', {
      only_node: false,
      background: true,
    })
    w.unmount()
  })

  it('重跑 script 节点不需要审批票据', async () => {
    const store = setupStore()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    store.workflow = {
      definition: {
        version: 1, name: 'demo',
        nodes: [{ id: 'news-data', name: '新闻资讯', kind: 'script', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} }],
        edges: [],
      },
    }
    store.workflowRuns = [{ run_id: 'r-old', status: 'failed', node_states: [] }]
    const requestTicket = vi.spyOn(store, 'requestApprovalTicket')
    const rerun = vi.spyOn(store, 'rerunWorkflowNode').mockResolvedValue({ status: 'running' })

    const w = mount(WorkflowView)
    await flushPromises()
    w.findComponent(WorkflowCanvas).vm.$emit('rerunNode', { nodeId: 'news-data', includeDownstream: false })
    await flushPromises()

    expect(requestTicket).not.toHaveBeenCalled()
    expect(rerun).toHaveBeenCalledWith('default-five-step', 'r-old', 'news-data', {
      only_node: true,
      background: true,
    })
    w.unmount()
  })

  it('节点重跑接口报错时记录错误并给出可见提示', async () => {
    const store = setupStore()
    const { MissionRepository } = await import('../src/services/repository')
    vi.spyOn(MissionRepository, 'rerunWorkflowNode').mockRejectedValue(new Error('状态冲突，请刷新后重试'))
    const out = await store.rerunWorkflowNode('wf-1', 'r-old', 'debate', { background: true })
    expect(out).toBeNull()
    expect(store.workflowError).toBe('状态冲突，请刷新后重试')
  })

  it('节点重跑成功时展示持续状态与运行中节点，失败时展示错误提示', async () => {
    const store = setupStore()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const toast = vi.spyOn(store, 'showToast')
    store.workflow = {
      definition: {
        version: 1, name: 'demo',
        nodes: [
          { id: 'debate', name: '多角色辩论', kind: 'agent_flow', position: { x: 0, y: 0 }, depends_on: [], retry: 0, meta: {} },
          { id: 'summary', name: '汇总', kind: 'echo', position: { x: 0, y: 100 }, depends_on: ['debate'], retry: 0, meta: {} },
        ],
        edges: [],
      },
    }
    store.workflowRuns = [{ run_id: 'r-old', status: 'failed', node_states: [{ node_id: 'debate', status: 'failed', error: '缺少票据' }] }]
    store.workflowRun = { run_id: 'r-old', status: 'failed', events: [], node_states: [{ node_id: 'debate', status: 'failed', error: '缺少票据' }] }

    const rerun = vi.spyOn(store, 'rerunWorkflowNode').mockResolvedValue({
      run_id: 'r-old', status: 'running', events: [],
      node_states: [
        { node_id: 'debate', status: 'pending' },
        { node_id: 'summary', status: 'pending' },
      ],
    })
    const w = mount(WorkflowView)
    await flushPromises()
    expect(w.text()).toContain('运行失败：debate · 缺少票据')
    const canvasWrap = w.find('.wf-canvas-wrap')
    expect(canvasWrap.find('.wf-run-error').exists()).toBe(true)
    expect(canvasWrap.findComponent(WorkflowCanvas).element.compareDocumentPosition(
      canvasWrap.find('.wf-run-error').element
    ) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    w.findComponent(WorkflowCanvas).vm.$emit('rerunNode', { nodeId: 'debate', includeDownstream: true })
    await flushPromises()
    expect(rerun).toHaveBeenCalled()
    expect(w.text()).toContain('已提交节点「debate」及其所有下游节点重跑')
    expect(w.text()).not.toContain('运行失败：debate · 缺少票据')
    expect(w.findComponent(WorkflowCanvas).props('rerunNodes')).toEqual(['debate', 'summary'])
    expect(toast.mock.calls[0][0]).toContain('已提交节点「debate」及其所有下游节点重跑')
    w.unmount()

    rerun.mockImplementation(async () => {
      store.workflowError = '状态冲突，请刷新后重试'
      return null
    })
    const w2 = mount(WorkflowView)
    await flushPromises()
    w2.findComponent(WorkflowCanvas).vm.$emit('rerunNode', { nodeId: 'debate', includeDownstream: false })
    await flushPromises()
    expect(toast).toHaveBeenCalledWith('节点重跑失败：状态冲突，请刷新后重试', 'error')
    w2.unmount()
  })

  it('工作流列表晚于首屏返回时切到实际工作流并重新加载实例', async () => {
    const store = setupStore()
    store.workflowList = []
    store.workflowRuns = []
    const runs = vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()

    const w = mount(WorkflowView)
    await flushPromises()
    expect(runs).toHaveBeenCalledWith('default-five-step', null)

    store.workflowList = [{ workflow_id: 'stock-investment', name: '股票投资' }]
    await flushPromises()
    expect(runs).toHaveBeenCalledWith('stock-investment', null)
    w.unmount()
  })

  it('AgentFlow 节点 output 为空时用逐步制品汇总展示产出', async () => {
    const { MissionRepository } = await import('../src/services/repository')
    const artifacts = [
      { artifact_id: 'art-r-1-debate-trader', node_id: 'trader', name: '交易员', content: '买入提案正文' },
      { artifact_id: 'art-r-1-debate-portfolio-manager', node_id: 'portfolio-manager', name: '组合经理', content: '最终评级：买入' },
    ]
    vi.spyOn(MissionRepository, 'listWorkflowArtifacts').mockResolvedValue(artifacts)
    const store = setupStore()
    const nodeStates = [
      { node_id: 'debate', status: 'succeeded', inputs: { request: 'NVDA' } },
    ]
    store.workflowRuns = [{
      run_id: 'r-1', status: 'succeeded', events: [], node_states: nodeStates,
      definition_snapshot: {
        name: '股票投资', version: 1,
        nodes: [{ id: 'debate', name: '多角色辩论', kind: 'agent_flow', meta: {
          steps: [
            { id: 'portfolio-manager', name: '组合经理终裁' },
            { id: 'trader', name: '交易员' },
          ],
        } }],
        edges: [],
      },
    }]
    store.workflowRun = { run_id: 'r-1', status: 'succeeded', events: [], node_states: nodeStates }

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    const debateRow = w.findAll('.wf-node-row').find((row) => row.text().includes('debate'))
    expect(debateRow.text()).toContain('产出')
    await debateRow.trigger('click')
    await flushPromises()

    expect(w.find('.wf-output-panel').text()).toContain('交易员')
    expect(w.find('.wf-output-panel').text()).toContain('买入提案正文')
    expect(w.find('.wf-output-panel').text()).toContain('最终评级：买入')
    expect(w.find('.wf-output-panel').text().indexOf('买入提案正文'))
      .toBeLessThan(w.find('.wf-output-panel').text().indexOf('最终评级：买入'))
    w.unmount()
  })
})

describe('工作流实例摘要投影按需补拉详情', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('摘要列表按 started_at 排序并展示产出标记，展开时补拉完整详情', async () => {
    const store = useMissionStore()
    vi.spyOn(store, 'loadWorkflows').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflow').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowVersions').mockResolvedValue()
    vi.spyOn(store, 'loadWorkflowRuns').mockResolvedValue()
    vi.spyOn(store, 'loadCatalogs').mockResolvedValue()
    vi.spyOn(store, 'showToast').mockImplementation(() => {})
    vi.stubGlobal('EventSource', class { close() {} })
    store.workflow = { definition: { version: 1, name: 'demo', nodes: [], edges: [] } }
    store.workflowList = [{ workflow_id: 'default-five-step', name: '默认' }]
    store.workflowRuns = [
      {
        run_id: 'r-old', status: 'succeeded', started_at: '2026-12-27 10:00:00', summary: true,
        node_states: [{ node_id: 'a', status: 'succeeded', has_inputs: true, has_output: true }],
      },
      {
        run_id: 'r-new', status: 'succeeded', started_at: '2026-12-27 11:00:00', summary: true,
        node_states: [{ node_id: 'a', status: 'succeeded', has_inputs: true, has_output: true }],
      },
    ]
    const full = {
      run_id: 'r-new', status: 'succeeded', started_at: '2026-12-27 11:00:00',
      events: [], inputs: { symbol: 'NVDA' },
      definition_snapshot: { name: 'v1', version: 1, nodes: [{ id: 'a', name: 'A', kind: 'echo' }], edges: [] },
      node_states: [{ node_id: 'a', status: 'succeeded', inputs: { request: 'NVDA' }, output: '完成' }],
    }
    const loadRun = vi.spyOn(store, 'loadWorkflowRun').mockImplementation(async () => {
      store.workflowRun = full
      store.workflowEvents = []
      return full
    })

    const w = mount(WorkflowView)
    await flushPromises()
    await w.findAll('.wf-tab')[1].trigger('click')
    await flushPromises()

    expect(w.findAll('.wf-run-record')[0].text()).toContain('r-new')
    expect(loadRun).toHaveBeenCalledWith('default-five-step', 'r-new', { silent: true })
    await flushPromises()
    expect(store.workflowRuns[1].inputs).toEqual({ symbol: 'NVDA' })
    expect(w.find('.wf-record-detail').text()).toContain('运行入参（1 项）')
    w.unmount()
  })
})
