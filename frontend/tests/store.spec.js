import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useMissionStore } from '../src/stores/mission'
import MissionRepository from '../src/services/repository'

describe('事件工作台 store', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  it('首页默认定位到聊天视图', () => {
    const store = useMissionStore()
    expect(store.topView).toBe('chat')
  })

  it('authBlocked 仅在认证开启且未登录时为真', () => {
    const store = useMissionStore()
    expect(store.authBlocked).toBe(false)
    store.authRequired = true
    expect(store.authBlocked).toBe(true)
    store.authUser = { sub: 'u' }
    expect(store.authBlocked).toBe(false)
  })

  it('refreshAuth 失败时清空登录态，引导重新登录', async () => {
    const store = useMissionStore()
    store.authUser = { sub: 'u' }
    vi.spyOn(MissionRepository, 'authRefresh').mockRejectedValue(new Error('刷新失败，请重新登录'))
    expect(await store.refreshAuth()).toBe(false)
    expect(store.authUser).toBe(null)
  })

  it('refreshAuth 成功续期保持登录态，并发调用合并且带冷却', async () => {
    const store = useMissionStore()
    store.authUser = { sub: 'u' }
    const refresh = vi.spyOn(MissionRepository, 'authRefresh').mockResolvedValue({ authenticated: true })
    const [a, b] = await Promise.all([store.refreshAuth(), store.refreshAuth()])
    expect(a).toBe(true)
    expect(b).toBe(true)
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(store.authUser).toEqual({ sub: 'u' })
    // 冷却期内不重复触发 refresh rotation
    expect(await store.refreshAuth()).toBe(false)
    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('isAdmin 兼容 Logto 两种 organization_roles 格式', () => {
    const store = useMissionStore()
    store.authUser = {
      is_admin: false,
      organization_roles: [{ g2c13pq3uof: 'admin' }],
    }
    expect(store.isAdmin).toBe(true)
    store.authUser = {
      organization_roles: [{ organization_id: 'org1', role_name: 'admin' }],
    }
    expect(store.isAdmin).toBe(true)
    // 本租户实际下发：'<org_id>:admin' 冒号拼接字符串。
    store.authUser = {
      is_admin: false,
      roles: ['g2cj13pq3uof:admin'],
      organization_roles: ['g2cj13pq3uof:admin'],
    }
    expect(store.isAdmin).toBe(true)
    store.authUser = {
      organization_roles: [{ organization_id: 'org1', role_name: 'user' }],
    }
    expect(store.isAdmin).toBe(false)
    store.authUser = { is_admin: true }
    expect(store.isAdmin).toBe(true)
  })

  it('loadChatHistory 超时不写 chatError', async () => {
    vi.spyOn(MissionRepository, 'getAgentChatHistory').mockRejectedValue(
      new Error('请求超时（30s）：/agents/chat/history'),
    )
    const store = useMissionStore()
    store.chatError = null

    await store.loadChatHistory('ungrouped', 's1')

    expect(store.chatError).toBeNull()
    expect(store.historyError).toContain('请求超时')
  })

  it('loadChatHistory 在途请求时保留本地未落账的用户提问且不重复', async () => {
    const history = vi.spyOn(MissionRepository, 'getAgentChatHistory')
    history.mockResolvedValue({
      messages: [{ role: 'assistant', text: '历史回复', at: '2026-12-27 13:41:01' }],
    })
    const store = useMissionStore()
    store.chatLoading = true
    store.chatMessages = [
      { role: 'assistant', text: '历史回复', at: '2026-12-27 13:41:01' },
      { role: 'user', text: 'NVDA 股票分析', at: new Date().toISOString() },
    ]
    await store.loadChatHistory('ungrouped', '')
    expect(store.chatMessages.map(m => m.text)).toEqual(['历史回复', 'NVDA 股票分析'])

    history.mockResolvedValue({
      messages: [
        { role: 'assistant', text: '历史回复', at: '2026-12-27 13:41:01' },
        { role: 'user', text: 'NVDA 股票分析', at: '2026-12-27 15:00:00' },
      ],
    })
    await store.loadChatHistory('ungrouped', '')
    expect(store.chatMessages.map(m => m.text)).toEqual(['历史回复', 'NVDA 股票分析'])
    store.chatLoading = false
  })

  it('loadChatHistory 不因重复文本误杀在途用户消息，且保留全部在途提问', async () => {
    const history = vi.spyOn(MissionRepository, 'getAgentChatHistory')
    // 后端历史里已有 14:50 的旧提问，15:48 的新提问尚未出现在历史响应中（并发时序）
    history.mockResolvedValue({
      messages: [
        { role: 'user', text: 'NVDA股票分析', at: '2026-12-31 06:50:17.674' },
        { role: 'assistant', text: '已帮你启动…', at: '2026-12-31 06:50:17.674' },
      ],
    })
    const store = useMissionStore()
    store.chatLoading = true
    store.chatMessages = [
      { role: 'user', text: 'NVDA股票分析', at: '2026-12-31 06:50:17.674' },
      { role: 'assistant', text: '已帮你启动…', at: '2026-12-31 06:50:17.674' },
      { role: 'user', text: 'NVDA股票分析', at: new Date('2026-12-31T07:48:29.633Z').toISOString(), _localId: 'local-1' },
      { role: 'user', text: 'NVDA股票分析', at: new Date('2026-12-31T07:56:44.201Z').toISOString(), _localId: 'local-2' },
    ]
    await store.loadChatHistory('ungrouped', '')
    expect(store.chatMessages.map(m => m.text)).toEqual([
      'NVDA股票分析', '已帮你启动…', 'NVDA股票分析', 'NVDA股票分析',
    ])
    expect(store.chatMessages.slice(2).map(m => m._localId)).toEqual(['local-1', 'local-2'])

    // 后端已落账 15:48 那条（同文本、相近时刻）后，本地副本应被去重，不重复渲染
    history.mockResolvedValue({
      messages: [
        { role: 'user', text: 'NVDA股票分析', at: '2026-12-31 06:50:17.674' },
        { role: 'assistant', text: '已帮你启动…', at: '2026-12-31 06:50:17.674' },
        { role: 'user', text: 'NVDA股票分析', at: '2026-12-31 07:48:29.633' },
      ],
    })
    await store.loadChatHistory('ungrouped', '')
    expect(store.chatMessages.map(m => m.text)).toEqual([
      'NVDA股票分析', '已帮你启动…', 'NVDA股票分析', 'NVDA股票分析',
    ])
    expect(store.chatMessages[2]._localId).toBeUndefined()
    expect(store.chatMessages[3]._localId).toBe('local-2')
    store.chatLoading = false
  })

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

  it('startAgentChat 存真实 agentName，消息气泡不显示会话标题', async () => {
    const store = useMissionStore()
    await store.startAgentChat({ id: 'senior_reviewer', name: 'reviewer' })
    const session = store.aiSessions.find(s => s.id === store.currentChatSessionId)
    expect(session.agentName).toBe('reviewer')
    expect(session.name).toBe('与 reviewer 对话')
    expect(session.agent_id).toBe('senior_reviewer')
  })

  it('切换会话从 aiSessions 恢复消息', async () => {
    const store = useMissionStore()
    const s = await store.newChatSession()
    s.messages = [{ role: 'user', text: 'hi' }]
    await store.newChatSession()
    await store.switchChatSession(s.id)
    expect(store.chatMessages).toEqual([{ role: 'user', text: 'hi' }])
  })

  it('pullWorkflowCardsFromHistory 只补卡片，绝不覆盖本地用户原文', async () => {
    const store = useMissionStore()
    // 本地已入列真实用户原文与回复
    store.chatMessages = [
      { role: 'user', text: '把内容写入 resume.html' },
      { role: 'assistant', text: '已提交' },
    ]
    // 后端历史里同一条用户消息被 LLM 复述改写，另外还有一张工作流卡片
    vi.spyOn(MissionRepository, 'getAgentChatHistory').mockResolvedValue({
      messages: [
        { role: 'user', text: '我需要根据 frontend-design 技能把内容写入 resume.html，写完告诉我' },
        { role: 'assistant', text: '已提交' },
        { role: 'assistant', text: '工作流执行中', workflow_card: { run_id: 'r1', status: 'running' } },
      ],
    })
    const added = await store.pullWorkflowCardsFromHistory('ungrouped', 's1')
    expect(added).toBe(1)
    expect(store.chatMessages).toHaveLength(3)
    // 用户气泡仍是本地原文，没有被后端的复述文本覆盖
    expect(store.chatMessages[0].text).toBe('把内容写入 resume.html')
    expect(store.chatMessages[0].role).toBe('user')
    // 卡片被补充进来
    expect(store.chatMessages[2].workflow_card.run_id).toBe('r1')
  })

  it('pullWorkflowCardsFromHistory 对同一 run 幂等，不重复追加卡片', async () => {
    const store = useMissionStore()
    store.chatMessages = [
      { role: 'user', text: 'hi' },
      { role: 'assistant', text: '工作流执行中', workflow_card: { run_id: 'r1', status: 'running' } },
    ]
    vi.spyOn(MissionRepository, 'getAgentChatHistory').mockResolvedValue({
      messages: [
        { role: 'assistant', text: '工作流已完成', workflow_card: { run_id: 'r1', status: 'succeeded' } },
      ],
    })
    const added = await store.pullWorkflowCardsFromHistory('ungrouped', 's1')
    expect(added).toBe(0)
    expect(store.chatMessages).toHaveLength(2)
    expect(store.chatMessages[1].workflow_card.status).toBe('succeeded')
  })

  it('refreshWorkflowCard 以后端状态为准纠正过期的终态卡片', async () => {
    const store = useMissionStore()
    store.chatMessages = [
      { role: 'assistant', text: '工作流已完成', workflow_card: {
        run_id: 'r1', workflow_id: 'stock-investment', status: 'succeeded', summary: '工作流已完成',
      } },
    ]
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockResolvedValue({
      status: 'waiting',
      node_states: [{ node_id: 'confirm', status: 'waiting' }],
    })
    await store.refreshWorkflowCard(0)
    expect(store.chatMessages[0].workflow_card.status).toBe('waiting')
    expect(store.chatMessages[0].workflow_card.summary).toContain('等待人工审批')
    expect(store.chatMessages[0].workflow_card.node_id).toBe('confirm')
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

  it('silent 模式加载 run 失败不写页面级 workflowError', async () => {
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockRejectedValue(new Error('资源不存在'))
    const store = useMissionStore()
    store.workflowError = null
    const out = await store.loadWorkflowRun('wf-1', 'r1', { silent: true })
    expect(out).toBeNull()
    expect(store.workflowError).toBeNull()  // 后台自动加载失败不污染顶部错误位
  })

  it('非 silent 模式加载 run 失败仍写入 workflowError', async () => {
    vi.spyOn(MissionRepository, 'getWorkflowRun').mockRejectedValue(new Error('资源不存在'))
    const store = useMissionStore()
    const out = await store.loadWorkflowRun('wf-1', 'r1')
    expect(out).toBeNull()
    expect(store.workflowError).toBe('资源不存在')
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

describe('鉴权态下的启动加载', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  const bootstrapTargets = ['fetchEvents', 'fetchRules', 'loadCatalogs', 'loadAgentAdapters', 'loadWorkflows']

  it('认证开启且未登录时跳过受保护业务请求', async () => {
    vi.spyOn(MissionRepository, 'authMe').mockResolvedValue({
      authenticated: false, user: null, auth_enabled: true,
    })
    const store = useMissionStore()
    const spies = bootstrapTargets.map(name => vi.spyOn(store, name).mockResolvedValue())

    await store.bootstrap()

    expect(store.authRequired).toBe(true)
    expect(store.authReady).toBe(true)
    spies.forEach(spy => expect(spy).not.toHaveBeenCalled())
  })

  it('认证关闭时仍加载业务数据', async () => {
    vi.spyOn(MissionRepository, 'authMe').mockResolvedValue({
      authenticated: false, user: null, auth_enabled: false,
    })
    const store = useMissionStore()
    const spies = bootstrapTargets.map(name => vi.spyOn(store, name).mockResolvedValue())

    await store.bootstrap()

    expect(store.authRequired).toBe(false)
    spies.forEach(spy => expect(spy).toHaveBeenCalledOnce())
  })

  it('未登录切换视图时不触发受保护接口', () => {
    const store = useMissionStore()
    store.authRequired = true
    store.authUser = null
    const events = vi.spyOn(store, 'fetchEvents').mockResolvedValue()
    const connectors = vi.spyOn(store, 'loadConnectors').mockResolvedValue()

    store.setTopView('event-inbox')
    store.setTopView('connectors')

    expect(store.topView).toBe('connectors')
    expect(events).not.toHaveBeenCalled()
    expect(connectors).not.toHaveBeenCalled()
  })

  it('loadTimers 解包 {timers:[...]} 包装，保证是数组', async () => {
    const store = useMissionStore()
    vi.spyOn(MissionRepository, 'listTimers').mockResolvedValue({
      timers: [{ timer_id: 't1', kind: 'schedule' }],
    })

    await store.loadTimers()

    expect(Array.isArray(store.timers)).toBe(true)
    expect(store.timers).toHaveLength(1)
    expect(store.timers[0].timer_id).toBe('t1')
  })

  it('loadTimers 兼容裸数组与空响应', async () => {
    const store = useMissionStore()
    const spy = vi.spyOn(MissionRepository, 'listTimers')
    spy.mockResolvedValueOnce([{ timer_id: 't2' }])
    await store.loadTimers()
    expect(store.timers[0].timer_id).toBe('t2')

    spy.mockResolvedValueOnce({})
    await store.loadTimers()
    expect(store.timers).toEqual([])
  })

  it('fetchTraceChains 去重：已有数据不重复请求，force 才强制刷新', async () => {
    const store = useMissionStore()
    const spy = vi.spyOn(MissionRepository, 'listTraceChains')
      .mockResolvedValue({ items: [{ trace_id: 'tc-1', payload: {} }] })

    await store.fetchTraceChains()
    expect(spy).toHaveBeenCalledTimes(1)
    expect(store.traceChains).toHaveLength(1)

    // 再次切换进入案例分析：已有数据，不重复请求。
    await store.fetchTraceChains()
    expect(spy).toHaveBeenCalledTimes(1)

    // 用户主动刷新：force=true 强制重新拉取。
    await store.fetchTraceChains(true)
    expect(spy).toHaveBeenCalledTimes(2)
  })

  it('fetchTraceChains 加载中不重复发起请求', async () => {
    const store = useMissionStore()
    let resolve
    const spy = vi.spyOn(MissionRepository, 'listTraceChains')
      .mockImplementation(() => new Promise(r => { resolve = r }))

    const p1 = store.fetchTraceChains()
    const p2 = store.fetchTraceChains() // 第一次仍在飞
    expect(spy).toHaveBeenCalledTimes(1)
    resolve({ items: [] })
    await Promise.all([p1, p2])
  })

  it('loadTimers 成功时清空历史超时错误，避免陈旧提示一直挂起', async () => {
    const store = useMissionStore()
    const spy = vi.spyOn(MissionRepository, 'listTimers')
      .mockRejectedValueOnce(new Error('请求超时（30s）：/timers'))
      .mockResolvedValueOnce({ timers: [{ timer_id: 't1' }] })

    await store.loadTimers()
    expect(store.timersError).toBe('请求超时（30s）：/timers')

    await store.loadTimers()
    expect(spy).toHaveBeenCalledTimes(2)
    expect(store.timersError).toBeNull()
    expect(store.timers).toEqual([{ timer_id: 't1' }])
  })
})
