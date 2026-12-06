import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import MissionRepository from '../src/services/repository'

describe('事件工作台 store', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('fetchEvents 从仓库加载事件列表', async () => {
    vi.spyOn(MissionRepository, 'listEvents').mockResolvedValue({
      items: [{ key: 'e1', status: 'pending' }], total: 1, pages: 1,
    })
    const store = useMissionStore()
    await store.fetchEvents()
    expect(store.events).toHaveLength(1)
    expect(store.eventsTotal).toBe(1)
  })

  it('fetchTimeline 按 event_key 拉取处理明细', async () => {
    const spy = vi.spyOn(MissionRepository, 'getEventTimeline').mockResolvedValue({
      event_key: 'e2', events: [{ seq: 1, action: 'ingest' }],
    })
    const store = useMissionStore()
    await store.fetchTimeline('e2')
    expect(spy).toHaveBeenCalledWith('e2')
    expect(store.timeline).toHaveLength(1)
  })

  it('fetchCase 读取单个事件的案例标记', async () => {
    vi.spyOn(MissionRepository, 'getCase').mockResolvedValue({
      case: { event_id: 'e5', label: 'goodcase' },
    })
    const store = useMissionStore()
    await store.fetchCase('e5')
    expect(store.currentCaseKey).toBe('e5')
    expect(store.currentCase.label).toBe('goodcase')
  })

  it('newChatSession 创建会话并同步到会话列表', async () => {
    const store = useMissionStore()
    const session = await store.newChatSession()
    expect(store.currentChatSessionId).toBe(session.id)
    expect(store.aiSessions.some(s => s.id === session.id && s.name === '新会话')).toBe(true)
    expect(store.chatSessions.some(s => s.id === session.id)).toBe(true)
  })

  it('切换会话从 aiSessions 恢复消息', async () => {
    const store = useMissionStore()
    const s = await store.newChatSession()
    s.messages = [{ role: 'user', text: 'hi' }]
    await store.newChatSession()
    await store.switchChatSession(s.id)
    expect(store.chatMessages).toEqual([{ role: 'user', text: 'hi' }])
  })

  it('状态更新后刷新时间线与列表', async () => {
    vi.spyOn(MissionRepository, 'updateEventStatus').mockResolvedValue({ key: 'e3' })
    const store = useMissionStore()
    const tl = vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const ev = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    await store.updateEventStatus('e3', 'done', '确认')
    expect(tl).toHaveBeenCalledWith('e3')
    expect(ev).toHaveBeenCalled()
  })

  it('saveWorkflow 按后端契约提交 name 与 definition', async () => {
    vi.spyOn(MissionRepository, 'listWorkflows').mockResolvedValue([])
    const spy = vi.spyOn(MissionRepository, 'saveWorkflow').mockResolvedValue({ id: 'wf-1' })
    const def = { version: 1, name: 'old', nodes: [], edges: [] }
    const store = useMissionStore()
    await store.saveWorkflow('wf-1', 'new', def)
    expect(spy).toHaveBeenCalledWith({ id: 'wf-1', name: 'new', definition: def })
  })

  it('renameWorkflow 走专用 rename 接口', async () => {
    vi.spyOn(MissionRepository, 'listWorkflows').mockResolvedValue([])
    const spy = vi.spyOn(MissionRepository, 'renameWorkflow').mockResolvedValue({ id: 'wf-2' })
    const store = useMissionStore()
    await store.renameWorkflow('wf-2', '新名称')
    expect(spy).toHaveBeenCalledWith('wf-2', '新名称')
  })

  it('loadWorkflow 与 loadWorkflowRuns 传递版本', async () => {
    const wf = vi.spyOn(MissionRepository, 'getWorkflow').mockResolvedValue({ workflow_id: 'wf-1' })
    const runs = vi.spyOn(MissionRepository, 'listWorkflowRuns').mockResolvedValue([])
    const store = useMissionStore()
    await store.loadWorkflow('wf-1', 3)
    await store.loadWorkflowRuns('wf-1', 3)
    expect(wf).toHaveBeenCalledWith('wf-1', 3)
    expect(runs).toHaveBeenCalledWith('wf-1', 3)
  })

  it('运行控制 action 返回刷新后的运行状态', async () => {
    const state = { run_id: 'r1', status: 'running', events: [] }
    vi.spyOn(MissionRepository, 'cancelWorkflowRun').mockResolvedValue({})
    vi.spyOn(MissionRepository, 'continueWorkflowRun').mockResolvedValue({})
    vi.spyOn(MissionRepository, 'rerunWorkflowNode').mockResolvedValue({})
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockResolvedValue(state)
    const store = useMissionStore()

    expect(await store.cancelWorkflowRun('wf-1', 'r1')).toEqual(state)
    expect(await store.continueWorkflowRun('wf-1', 'r1')).toEqual(state)
    expect(await store.rerunWorkflowNode('wf-1', 'r1', 'n1')).toEqual(state)
  })

  it('loadWorkflowRun 返回运行状态并同步事件', async () => {
    const run = { run_id: 'r1', status: 'succeeded', events: [{ event: 'run_started' }] }
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockResolvedValue(run)
    const store = useMissionStore()
    const out = await store.loadWorkflowRun('wf-1', 'r1')
    expect(out).toEqual(run)
    expect(store.workflowRun).toEqual(run)
    expect(store.workflowEvents).toEqual(run.events)
  })

  it('工作流审批决策传 node_id', async () => {
    const spy = vi.spyOn(MissionRepository, 'decideWorkflowGate').mockResolvedValue({})
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockResolvedValue({})
    const store = useMissionStore()
    await store.decideWorkflowGate('wf-1', 'run-1', 'gate-1', 'approve')
    expect(spy).toHaveBeenCalledWith('wf-1', 'run-1', 'gate-1', 'approve')
  })

  it('cloneWorkflow 调用复制接口', async () => {
    const spy = vi.spyOn(MissionRepository, 'cloneWorkflow').mockResolvedValue({ workflow_id: 'wf-new' })
    vi.spyOn(MissionRepository, 'listWorkflows').mockResolvedValue([])
    const store = useMissionStore()
    const out = await store.cloneWorkflow('wf-1', '副本', 2)
    expect(spy).toHaveBeenCalledWith('wf-1', '副本', 2)
    expect(out.workflow_id).toBe('wf-new')
  })

  it('startWorkflowRun 透传运行输入', async () => {
    const spy = vi.spyOn(MissionRepository, 'startWorkflowRun').mockResolvedValue({ run_id: 'r1' })
    const store = useMissionStore()
    const payload = { workflow_id: 'picture-book', mode: 'live', input: { idea: '小兔' } }
    const out = await store.startWorkflowRun(payload)
    expect(spy).toHaveBeenCalledWith(payload)
    expect(out.run_id).toBe('r1')
  })

  it('审批决策后刷新审批、时间线与事件列表', async () => {
    vi.spyOn(MissionRepository, 'decideApproval').mockResolvedValue({ id: 1 })
    const store = useMissionStore()
    const a = vi.spyOn(store, 'fetchApprovals').mockResolvedValue()
    const t = vi.spyOn(store, 'fetchTimeline').mockResolvedValue()
    const e = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    await store.decideApproval('e4', { decision: 'approved' })
    expect(a).toHaveBeenCalledWith('e4')
    expect(t).toHaveBeenCalledWith('e4')
    expect(e).toHaveBeenCalled()
  })
})
