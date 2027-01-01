/** 事件驱动 API 封装（event-centric）+ 聊天/智能体/工作流模块接口。 */
const API_BASE = import.meta.env.VITE_API_BASE || '/api/v1'

// 401 恢复钩子：由 store 注入刷新会话逻辑，避免 repository ↔ store 循环依赖。
let unauthorizedHandler = null
export function setUnauthorizedHandler(fn) { unauthorizedHandler = fn }

async function request(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' }
  // 超时兜底：裸 fetch 无默认超时，服务端卡住时 UI 会永久 loading（如保存按钮一直转圈）。
  const method = (options.method || 'GET').toUpperCase()
  const timeoutMs = options.timeoutMs ?? (method === 'GET' ? 30000 : 15000)
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  // Logto BFF：凭证是后端签发的 HttpOnly Cookie，前端不接触 token。
  let r
  try {
    r = await fetch(`${API_BASE}${path}`, {
      ...options, credentials: 'include', signal: controller.signal,
      headers: { ...headers, ...(options.headers || {}) },
    })
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw new Error(`请求超时（${timeoutMs / 1000}s）：${path}`)
    }
    throw err
  } finally {
    clearTimeout(timer)
  }
  const data = await r.json().catch(() => ({}))
  if (r.status === 401 && path !== '/auth/me' && path !== '/auth/refresh'
      && !options._authRetried && unauthorizedHandler) {
    const refreshed = await unauthorizedHandler()
    if (refreshed) {
      return request(path, { ...options, _authRetried: true })
    }
  }
  if (r.status === 401 && path !== '/auth/me') {
    const err = new Error(data.message || '未登录或会话已过期')
    err.code = data.code || 40100
    err.unauthorized = true
    throw err
  }
  if (!r.ok || data.code) throw new Error(data.message || `请求失败 (${r.status})`)
  return data
}

const list = (path) => request(path).then(r => r.data)
const post = (path, body, timeoutMs) => request(path, {
  method: 'POST', body: JSON.stringify(body || {}), ...(timeoutMs != null ? { timeoutMs } : {}),
}).then(r => r.data)
const put = (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body || {}) }).then(r => r.data)
const del = (path) => request(path, { method: 'DELETE' }).then(r => r.data)

export const MissionRepository = {
  // Logto BFF（API_BASE 已是 /api/v1）
  authMe: () => list('/auth/me'),
  authRefresh: () => post('/auth/refresh', {}),
  signInUrl: () => `${API_BASE}/auth/sign-in`,
  signOutUrl: () => `${API_BASE}/auth/sign-out`,
  switchAccountUrl: () => `${API_BASE}/auth/switch-account`,
  // 事件收件箱
  async listEvents(params = {}) {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) {
      if (v !== '' && v !== undefined && v !== null) q.set(k, String(v))
    }
    return list(`/event-inbox?${q}`)
  },
  getEventTimeline: (key) => list(`/event-inbox/${encodeURIComponent(key)}/timeline`),
  updateEventStatus: (key, status, reason = '') =>
    post(`/event-inbox/${encodeURIComponent(key)}/status`, { status, reason }),
  listApprovals: (key) => list(`/event-inbox/${encodeURIComponent(key)}/approvals`),
  decideApproval: (key, body) => post(`/event-inbox/${encodeURIComponent(key)}/approvals`, body),
  reviewDiff: (key, body) => post(`/event-inbox/${encodeURIComponent(key)}/diff-review`, body),
  listRules: (enabledOnly = false) => list(`/event-inbox/rules?enabled_only=${enabledOnly}`),
  upsertRule: (rule) => put('/event-inbox/rules', rule),
  // 案例库
  async listCases(params = {}) {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) {
      if (v !== '' && v !== undefined && v !== null) q.set(k, String(v))
    }
    return list(`/event-inbox/cases?${q}`)
  },
  markCase: (key, body) => post(`/event-inbox/${encodeURIComponent(key)}/case`, body),
  getCase: (key) => list(`/event-inbox/${encodeURIComponent(key)}/case`),

  // 链路复盘 / 案例分析（trace）
  async listTraceChains(params = {}) {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) {
      if (v !== '' && v !== undefined && v !== null) q.set(k, String(v))
    }
    return list(`/trace/chains?${q}`)
  },
  getTraceChain: (traceId) => list(`/trace/chains/${encodeURIComponent(traceId)}`),
  async listTraceCases(params = {}) {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) {
      if (v !== '' && v !== undefined && v !== null) q.set(k, String(v))
    }
    return list(`/trace/cases?${q}`)
  },
  getTraceCase: (traceId, clientId = '') =>
    list(`/trace/chains/${encodeURIComponent(traceId)}/case${clientId ? `?client_id=${encodeURIComponent(clientId)}` : ''}`),
  markTraceCase: (traceId, body) => put(`/trace/chains/${encodeURIComponent(traceId)}/case`, body),

  // 单聊 / 群聊统一走 /agents/chat（无状态单轮 + window）
  // 会话目录元数据落后端 app_config；消息事实源仍为 audit_log.group_chat_turn
  listChatSessions: () => list('/agents/chat/sessions').then(r => r?.sessions || []),
  createChatSession: (session) => post('/agents/chat/sessions', session),
  updateChatSession: (id, patch) => put(`/agents/chat/sessions/${encodeURIComponent(id)}`, patch),
  deleteChatSession: (id) => del(`/agents/chat/sessions/${encodeURIComponent(id)}`),
  getChat: (groupId, limit, sessionId) => MissionRepository.getAgentChatHistory(groupId, limit, sessionId),
  getAgentChatHistory: (groupId = 'ungrouped', limit = 500, sessionId = '') =>
    list(`/agents/chat/history?group_id=${encodeURIComponent(groupId)}&limit=${limit}`
      + (sessionId ? `&chat_session_id=${encodeURIComponent(sessionId)}` : '')),
  // 聊天可能走 codebuddy CLI（后端 adapter 超时上限 600s），须用长超时，不能被写请求默认 15s 掐断
  agentChat: (body) => post('/agents/chat', body, 600000),
  postChat: (eventId, body) => post('/agents/chat', body),

  // 聊天窗口 session ↔ 钉钉会话绑定（状态与候选列表脱敏，不含 webhook）
  listDingtalkRecentChannels: (limit = 20) => list(`/runtime/dingtalk/recent-channels?limit=${limit}`),
  listDingtalkChatBindings: (sessionId = '') =>
    list(`/runtime/dingtalk/chat-bindings${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`),
  getDingtalkChatBinding: (sessionId) => list(`/runtime/dingtalk/chat-bindings/${encodeURIComponent(sessionId)}`),
  bindDingtalkChatSession: (body) => post('/runtime/dingtalk/chat-bindings', body),
  unbindDingtalkChatSession: (sessionId) => del(`/runtime/dingtalk/chat-bindings/${encodeURIComponent(sessionId)}`),

  // 群聊会话列表（本地状态）
  listGroupSessions: () => list('/agents/chat/groups').then(r => r?.groups || []),

  // 智能体目录
  listAgents: () => list('/agents'),
  listTeams: () => list('/agents/teams'),
  listCapabilities: () => list('/agents/capabilities'),
  addAgent: (agent) => post('/agents/custom', agent),
  removeAgent: (id) => del(`/agents/custom/${encodeURIComponent(id)}`),
  addTeam: (team) => post('/agents/teams/custom', team),
  removeTeam: (id) => del(`/agents/teams/custom/${encodeURIComponent(id)}`),
  getTeamConfig: (id) => list(`/agents/teams/${encodeURIComponent(id)}/config`),
  saveTeamConfig: (id, config) => put(`/agents/teams/${encodeURIComponent(id)}/config`, config),
  getAgentConfig: (id) => list(`/agents/${encodeURIComponent(id)}/config`),
  saveAgentConfig: (id, config) => put(`/agents/${encodeURIComponent(id)}/config`, config),
  listAdapters: () => list('/agent-adapters'),
  saveAdapter: (adapter) => post('/agent-adapters', adapter),
  checkAdapter: (name) => post(`/agent-adapters/check/${encodeURIComponent(name)}`, {}),
  previewAdapter: (body) => post('/agent-adapters/preview', body),
  getBindings: () => list('/agent-adapters/bindings'),
  setBinding: (agentId, adapterId) => put(`/agent-adapters/bindings/${encodeURIComponent(agentId)}`, { adapter_id: adapterId }),

  // 连接器
  listConnectors: () => list('/connectors'),
  saveMcpServer: (name, config) => put(`/connectors/mcp/${encodeURIComponent(name)}`, config),
  deleteMcpServer: (name) => del(`/connectors/mcp/${encodeURIComponent(name)}`),
  testMcpServer: (name) => post(`/connectors/mcp/${encodeURIComponent(name)}/test`),

  // 运行回放 / 用量
  getRunTimeline: (runKey) => list(`/runtime/runs/${encodeURIComponent(runKey)}/timeline`),
  getUsage: (params = {}) => {
    const q = Object.entries(params).filter(([, v]) => v).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&')
    return list(`/runtime/usage${q ? '?' + q : ''}`)
  },

  // 工作流
  listWorkflows: () => list('/workflows'),
  getWorkflow: (id, version = '') => list(`/workflows/${encodeURIComponent(id)}${version ? `?version=${encodeURIComponent(version)}` : ''}`),
  saveWorkflow: (wf) => put(`/workflows/${encodeURIComponent(wf.id || wf.workflow_id)}`, wf),
  deleteWorkflow: (id) => del(`/workflows/${encodeURIComponent(id)}`),
  renameWorkflow: (id, name) => put(`/workflows/${encodeURIComponent(id)}/rename`, { name }),
  cloneWorkflow: (id, name = '', version = '') => post(`/workflows/${encodeURIComponent(id)}/clone`, { name, version: version === '' ? null : Number(version) }),
  listWorkflowVersions: (id) => list(`/workflows/${encodeURIComponent(id)}/versions`),
  listWorkflowRuns: (id, version = '') => list(`/workflows/${encodeURIComponent(id)}/runs${version ? `?workflow_version=${encodeURIComponent(version)}` : ''}`),
  getWorkflowRun: (id, runId) => list(`/workflows/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}`),
  startWorkflowRun: (payload) => post(`/workflows/${encodeURIComponent(payload.workflow_id)}/runs`, payload),
  continueWorkflowRun: (id, runId) => post(`/workflows/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/continue`, {}),
  cancelWorkflowRun: (id, runId) => post(`/workflows/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/cancel`, {}),
  rerunWorkflowNode: (id, runId, nodeId, body = {}) => post(`/workflows/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/nodes/${encodeURIComponent(nodeId)}/rerun`, body),
  listWorkflowArtifacts: (runId) => list(`/runtime/artifacts?run_id=${encodeURIComponent(runId)}`).then((r) => r?.artifacts || []),
  decideWorkflowGate: (id, runId, nodeId, decision, reason = '', scope = 'once') => post(
    `/workflows/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/decision`,
    { run_id: runId, node_id: nodeId, decision, reason, scope },
  ),
  requestApprovalTicket: (body) => post('/approvals/tickets', body),
  decideToolApproval: (approvalId, decision, reason = '', scope = 'once') => post(
    `/approvals/${encodeURIComponent(approvalId)}/decision`,
    { decision, reason, scope },
  ),

  // C 端决策通知流：用户自建通知渠道 + 一句话小卡确认
  listNotificationChannels: () => list('/decisions/notification-channels'),
  saveNotificationChannel: (channelId, body) => put(`/decisions/notification-channels/${encodeURIComponent(channelId)}`, body),
  deleteNotificationChannel: (channelId) => del(`/decisions/notification-channels/${encodeURIComponent(channelId)}`),
  requestDecision: (body) => post('/decisions', body),
  getDecision: (decisionId) => list(`/decisions/${encodeURIComponent(decisionId)}`),
  respondDecision: (decisionId, body) => post(`/decisions/${encodeURIComponent(decisionId)}/respond`, body),
  revokeStandingDecision: (boundHash) => post('/decisions/revoke', { bound_hash: boundHash }),

  // 定时器
  listTimers: () => list('/timers'),
  createTimer: (timer) => post('/timers', timer),
  deleteTimer: (id) => del(`/timers/${encodeURIComponent(id)}`),
  pauseTimer: (id) => post(`/timers/${encodeURIComponent(id)}/cancel`, {}),
  resumeTimer: (id) => post(`/timers/${encodeURIComponent(id)}/resume`, {}),

  // 全局记忆
  listGlobalMemory: () => list('/memory'),
  saveGlobalMemory: (item) => put('/memory', item),
}

export default MissionRepository
