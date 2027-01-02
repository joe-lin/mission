/** 事件工作台状态（event-centric）+ 聊天/智能体/工作流模块兼容层。 */
import { defineStore } from 'pinia'
import MissionRepository, { setUnauthorizedHandler } from '../services/repository'

const uid = () => Math.random().toString(36).slice(2, 10)
// 本地 ISO（new Date().toISOString()）与后端 UTC 空格串（YYYY-MM-DD HH:MM:SS.mmm）统一为毫秒时间戳。
function parseChatStamp(ts) {
  if (!ts) return NaN
  const s = String(ts).trim()
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$/.test(s)
    ? `${s.replace(' ', 'T')}Z` : s
  const t = Date.parse(iso)
  return Number.isNaN(t) ? NaN : t
}
let toastTimer = null
// 事件列表 in-flight 去重：bootstrap 与 EventInboxView.onMounted 首屏都会调用，
// 相同参数的并发调用共享一个请求，避免首屏重复拉取同一份大列表。
let eventsInflight = null
let eventsInflightKey = ''
// 聊天发送队列串行消费锁：sendChat 的 finally 与组件 onMounted 都会触发 flush，避免并发重复消费。
let flushingChatQueue = false

// BFF 会话续期：4h 短 TTL 内每 30 分钟主动 refresh；并发 401 合并为单次 refresh rotation。
const AUTH_RENEW_INTERVAL_MS = 30 * 60 * 1000
const AUTH_REFRESH_MIN_GAP_MS = 5000
let authRefreshPromise = null
let authLastRefreshAt = 0
let authRenewTimer = null

async function refreshAuthSession() {
  if (authRefreshPromise) return authRefreshPromise
  if (Date.now() - authLastRefreshAt < AUTH_REFRESH_MIN_GAP_MS) return false
  authRefreshPromise = (async () => {
    try {
      await MissionRepository.authRefresh()
      authLastRefreshAt = Date.now()
      return true
    } catch {
      return false
    } finally {
      authRefreshPromise = null
    }
  })()
  return authRefreshPromise
}

function stopAuthRenewal() {
  if (authRenewTimer !== null) {
    clearInterval(authRenewTimer)
    authRenewTimer = null
  }
}

export const useMissionStore = defineStore('mission', {
  state: () => ({
    // ===== 事件收件箱（event-centric）=====
    events: [], eventsTotal: 0, eventsPage: 1, eventsPages: 1,
    eventsStatus: 'all', eventsSearch: '', eventsLoading: false, eventsError: null,
    timeline: [], timelineKey: '', timelineLoading: false, timelineError: null,
    approvals: [], approvalsLoading: false, approvalsError: null,
    runTimeline: [], runTimelineLoading: false, runTimelineError: null,
    usage: { total: { calls: 0, prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 }, by_agent: [], recent: [] }, usageLoading: false,
    // ===== 案例库（goodcase/badcase）=====
    cases: [], caseCounts: { all: 0, goodcase: 0, badcase: 0 },
    casesLabel: 'all', casesLoading: false, casesError: null,
    currentCaseKey: '', currentCase: null,
    // ===== 链路复盘 / 案例分析（trace）=====
    traceChains: [], traceChain: null, traceChainLoading: false, traceChainError: null,
    traceCases: [], traceCaseCounts: { all: 0, goodcase: 0, badcase: 0 },
    traceCasesLoading: false, traceCasesError: null, traceLabel: 'all',
    rules: [], rulesLoading: false,
    workflows: [],
    error: null,
    // ===== 顶层视图（兼容模块）=====
    // 首页默认进入聊天：事件箱仍由 bootstrap() 预加载，切过去时数据已就绪。
    topView: 'chat',
    // 聊天卡片跳工作流实例：{ workflow_id, run_id }，由 WorkflowView 消费后清空
    workflowDeepLink: null,
    toast: null,
    // ===== Logto 登录态（BFF Cookie 会话）=====
    authUser: null,
    // Logto 托管页面：登录后改密码 / 忘记密码重置（由 /auth/me 下发，不硬编码域名）。
    accountPasswordUrl: '',
    forgotPasswordUrl: '', authReady: false, authRequired: false,
    // ===== 议题兼容（新架构用 event_id 替代）=====
    missionId: 0,
    topic: '',
    roles: [],
    globalMemory: { text: '', version: 0, updated_at: '', entries: [], index: '' }, globalMemoryError: null,
    // ===== 聊天 =====
    chatMessages: [],
    chatScope: 'main',
    chatPhase: 'idle',
    chatLoading: false,
    pendingChatSends: [], // 回复在途时排队的消息：切页/限流期间不静默丢失，按顺序补发
    chatError: null, historyError: null,
    chatSessions: [],
    currentChatSessionId: '',
    aiSessions: [],
    // 聊天窗口 session ↔ 钉钉会话绑定（当前会话维度；不含 webhook 明文）
    dingtalkBinding: null,
    dingtalkRecentChannels: [],
    dingtalkBindingBusy: false,
    dingtalkBindingError: '',
    adapterBindings: {},
    // ===== 群聊 =====
    groupSessions: [],
    currentGroupId: '',
    groupSending: false,
    groupSpeakingName: '',
    // ===== 智能体目录 =====
    agentCatalog: [], teamCatalog: [], catalogLoading: false, catalogError: null,
    agentAdapters: [], capabilityManifests: { tools: [], skills: [] }, adapterError: null,
    // ===== 连接器 =====
    connectors: { builtins: [], custom_mcp: [], total: 0, connected: 0 }, connectorsLoading: false, connectorsError: null,
    // ===== 工作流 =====
    workflowList: [], workflow: null, workflowLoading: false, workflowError: null,
    workflowRuns: [], workflowRun: null, workflowEvents: [], workflowVersions: [],
    // ===== 定时器 =====
    timers: [], timersLoading: false, timersError: null,
  }),

  getters: {
    currentGroup(state) {
      return state.groupSessions.find(g => g.id === state.currentGroupId) || null
    },
    authBlocked(state) {
      return state.authRequired && !state.authUser
    },
    // 预置工作流改名/删除仅管理员可用；从 Logto organization_roles 判定，
    // 兼容服务端下发的 is_admin 标志与老会话未刷新字段的场景。
    isAdmin(state) {
      const user = state.authUser
      if (!user) return false
      if (user.is_admin === true) return true
      // 角色值统一归一化：兼容 'admin'、'<org_id>:admin'（本租户实际下发）、
      // {role_name:'admin'}、{<org_id>:'admin'} 等格式。
      const normalize = (v) => {
        if (typeof v !== 'string') return ''
        const s = v.trim()
        return s.includes(':') ? s.split(':').pop().trim() : s
      }
      const isAdminValue = (r) => {
        if (typeof r === 'string') return normalize(r) === 'admin'
        if (!r || typeof r !== 'object') return false
        if (normalize(r.role_name) === 'admin') return true
        return Object.values(r).some((v) => normalize(v) === 'admin')
      }
      if ((user.roles || []).some(isAdminValue)) return true
      const roles = Array.isArray(user.organization_roles) ? user.organization_roles : []
      return roles.some(isAdminValue)
    },
  },

  actions: {
    async loadAuthUser() {
      try {
        const me = await MissionRepository.authMe()
        const nextUser = me?.authenticated ? me.user : null
        // 用户切换/登出时清空上一个用户的全局记忆，避免短暂残留。
        if ((nextUser?.sub || '') !== (this.authUser?.sub || '')) {
          this.globalMemory = { text: '', version: 0, updated_at: '', entries: [], index: '' }
          this.globalMemoryError = null
        }
        this.authUser = nextUser
        this.authRequired = me?.auth_enabled !== false
        this.accountPasswordUrl = me?.account_password_url || ''
        this.forgotPasswordUrl = me?.forgot_password_url || ''
        this.startAuthRenewal()
      } catch {
        this.authUser = null
        stopAuthRenewal()
      } finally {
        this.authReady = true
      }
    },
    async refreshAuth() {
      const ok = await refreshAuthSession()
      if (!ok) {
        this.authUser = null
        stopAuthRenewal()
      }
      return ok
    },
    startAuthRenewal() {
      stopAuthRenewal()
      if (!this.authUser) return
      authRenewTimer = setInterval(() => {
        if (!this.authUser) { stopAuthRenewal(); return }
        if (document.visibilityState === 'hidden') return
        this.refreshAuth()
      }, AUTH_RENEW_INTERVAL_MS)
    },
    async bootstrap() {
      setUnauthorizedHandler(() => this.refreshAuth())
      await this.loadAuthUser()
      if (this.authRequired && !this.authUser) {
        // /agents/capabilities 无鉴权：未登录也要拉一次，技能菜单才能与后端同源。
        await this.loadCapabilities()
        return
      }
      await Promise.allSettled([
        this.fetchEvents(),
        this.fetchRules(),
        this.loadCatalogs(),
        this.loadAgentAdapters(),
        this.loadWorkflows(),
      ])
    },
    showToast(message, kind = 'info') {
      const id = uid()
      clearTimeout(toastTimer)
      this.toast = { message, kind, id }
      toastTimer = setTimeout(() => {
        if (this.toast?.id === id) this.toast = null
        toastTimer = null
      }, 2600)
    },
    clearToast() {
      clearTimeout(toastTimer)
      toastTimer = null
      this.toast = null
    },
    setTopView(view) {
      this.topView = view
      if (this.authRequired && !this.authUser) return
      if (view === 'event-inbox') this.fetchEvents()
      if (view === 'connectors') this.loadConnectors()
    },
    // ===== 连接器 =====
    async loadConnectors() {
      this.connectorsLoading = true
      this.connectorsError = null
      try {
        this.connectors = await MissionRepository.listConnectors() || { builtins: [], custom_mcp: [], total: 0, connected: 0 }
      } catch (e) {
        this.connectorsError = e.message || '加载连接器失败'
      } finally {
        this.connectorsLoading = false
      }
    },
    async saveMcpServer(name, config) {
      try {
        await MissionRepository.saveMcpServer(name, config)
        await this.loadConnectors()
        return true
      } catch (e) {
        this.connectorsError = e.message || '保存 MCP 服务器失败'
        return false
      }
    },
    async deleteMcpServer(name) {
      try {
        await MissionRepository.deleteMcpServer(name)
        await this.loadConnectors()
        return true
      } catch (e) {
        this.connectorsError = e.message || '删除 MCP 服务器失败'
        return false
      }
    },
    async testMcpServer(name) {
      try {
        const out = await MissionRepository.testMcpServer(name)
        await this.loadConnectors()
        return out
      } catch (e) {
        return { ok: false, error: e.message || '测试 MCP 连接失败' }
      }
    },
    openWorkflowRun(workflowId, runId) {
      if (!workflowId || !runId) return
      this.workflowDeepLink = { workflow_id: workflowId, run_id: runId }
      this.topView = 'workflow'
    },

    // ===== 事件主链路 =====
    async fetchEvents() {
      const key = [this.eventsStatus, this.eventsSearch, this.eventsPage].join('|')
      if (eventsInflight && eventsInflightKey === key) return eventsInflight
      this.eventsLoading = true
      this.eventsError = null
      const task = (async () => {
        try {
          const data = await MissionRepository.listEvents({
            status: this.eventsStatus, search: this.eventsSearch,
            page: this.eventsPage, page_size: 20,
          })
          if (!data || typeof data !== 'object' || !Array.isArray(data.items)) {
            throw new Error('事件列表响应格式异常（缺少 items），请点击刷新重试')
          }
          this.events = data.items
          this.eventsTotal = Number(data.total || 0)
          this.eventsPages = Number(data.pages || 1)
        } catch (e) {
          this.eventsError = e.message || '加载事件失败'
        } finally {
          this.eventsLoading = false
        }
      })()
      eventsInflight = task
      eventsInflightKey = key
      try {
        return await task
      } finally {
        if (eventsInflight === task) { eventsInflight = null; eventsInflightKey = '' }
      }
    },
    async setEventStatusFilter(status) {
      this.eventsStatus = status; this.eventsPage = 1
      await Promise.all([this.fetchEvents(), this.fetchUsage()])
    },
    async setEventSearch(search) {
      this.eventsSearch = search; this.eventsPage = 1
      await Promise.all([this.fetchEvents(), this.fetchUsage()])
    },
    async setEventPage(page) {
      this.eventsPage = Number(page) || 1; await this.fetchEvents()
    },
    async fetchTimeline(key) {
      this.timelineKey = key; this.timeline = []; this.timelineError = null
      this.timelineLoading = true
      try {
        const data = await MissionRepository.getEventTimeline(key)
        this.timeline = Array.isArray(data.events) ? data.events : []
      } catch (e) {
        this.timelineError = e.message || '加载处理明细失败'
      } finally { this.timelineLoading = false }
    },
    async fetchApprovals(key) {
      this.approvalsLoading = true
      this.approvalsError = null
      try {
        const data = await MissionRepository.listApprovals(key)
        this.approvals = Array.isArray(data) ? data : []
      } catch (e) {
        this.approvalsError = e.message || '加载审批记录失败'
      } finally { this.approvalsLoading = false }
    },
    async fetchRunTimeline(key) {
      this.runTimelineLoading = true; this.runTimelineError = null; this.runTimeline = []
      try {
        const data = await MissionRepository.getRunTimeline(key)
        this.runTimeline = Array.isArray(data.steps) ? data.steps : []
      } catch (e) {
        this.runTimelineError = e.message || '加载运行回放失败'
      } finally { this.runTimelineLoading = false }
    },
    async fetchUsage(params = {}) {
      this.usageLoading = true
      // 默认按事件箱当前筛选口径联动统计（scoped=1）；显式传 event_id 时沿用精确过滤。
      const query = params.event_id
        ? params
        : { scoped: 1, status: this.eventsStatus, search: this.eventsSearch, ...params }
      try { this.usage = await MissionRepository.getUsage(query) }
      finally { this.usageLoading = false }
    },
    async decideApproval(key, payload) {
      await MissionRepository.decideApproval(key, payload)
      await Promise.all([this.fetchApprovals(key), this.fetchTimeline(key), this.fetchEvents()])
    },
    async updateEventStatus(key, status, reason = '') {
      await MissionRepository.updateEventStatus(key, status, reason)
      await Promise.all([this.fetchTimeline(key), this.fetchEvents()])
    },
    async fetchCases() {
      this.casesLoading = true; this.casesError = null
      try {
        const out = await MissionRepository.listCases({ label: this.casesLabel })
        this.cases = out?.items || []
        this.caseCounts = out?.counts || { all: 0, goodcase: 0, badcase: 0 }
      } catch (e) {
        this.casesError = e?.message || '加载案例库失败'
      } finally {
        this.casesLoading = false
      }
    },
    async fetchCase(key) {
      this.currentCaseKey = key || ''
      if (!key) { this.currentCase = null; return null }
      try {
        const data = await MissionRepository.getCase(key)
        if (this.currentCaseKey !== key) return null
        this.currentCase = data?.case || null
        return this.currentCase
      } catch (e) {
        if (this.currentCaseKey === key) this.currentCase = null
        return null
      }
    },
    async markCase(key, label, note = '') {
      const out = await MissionRepository.markCase(key, { label, note, operator: 'user' })
      await Promise.all([this.fetchCases(), this.fetchTimeline(key), this.fetchCase(key)])
      return out
    },
    // 未登录时用稳定 client_id，使匿名标记可跨请求回读（登录用户由服务端会话识别）。
    traceClientId() {
      try {
        let id = localStorage.getItem('mission_trace_client_id')
        if (!id) { id = `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`; localStorage.setItem('mission_trace_client_id', id) }
        return id
      } catch (e) { return '' }
    },
    async fetchTraceChains(force = false) {
      // 去重：切 tab 会重新挂载组件，onMounted 与 switchToCases 曾各自请求一次；
      // 已有数据或正在加载时不重复拉取，刷新/标记后由调用方传 force=true 强制更新。
      if (!force && (this.traceChainLoading || this.traceChains.length)) return
      this.traceChainLoading = true; this.traceChainError = null
      try {
        const out = await MissionRepository.listTraceChains({ client_id: this.traceClientId(), limit: 100 })
        this.traceChains = out?.items || []
      } catch (e) {
        this.traceChainError = e?.message || '加载链路失败'
      } finally {
        this.traceChainLoading = false
      }
    },
    async fetchTraceChain(traceId) {
      this.traceChain = null
      if (!traceId) return null
      try {
        const out = await MissionRepository.getTraceChain(traceId)
        this.traceChain = out || null
        return this.traceChain
      } catch (e) {
        this.traceChainError = e?.message || '加载链路详情失败'
        return null
      }
    },
    async fetchTraceCases() {
      this.traceCasesLoading = true; this.traceCasesError = null
      try {
        const out = await MissionRepository.listTraceCases({ label: this.traceLabel, client_id: this.traceClientId(), limit: 200 })
        this.traceCases = out?.items || []
        this.traceCaseCounts = out?.counts || { all: 0, goodcase: 0, badcase: 0 }
      } catch (e) {
        this.traceCasesError = e?.message || '加载案例失败'
      } finally {
        this.traceCasesLoading = false
      }
    },
    async markTraceCase(traceId, label, note = '', meta = {}) {
      const out = await MissionRepository.markTraceCase(traceId, {
        label, note, client_id: this.traceClientId(),
        message: meta.message || '', intent_name: meta.intent_name || '',
        skill_names: meta.skill_names || [],
      })
      await Promise.all([this.fetchTraceChains(true), this.fetchTraceCases()])
      if (this.traceChain) await this.fetchTraceChain(traceId)
      return out
    },
    async fetchRules() {
      this.rulesLoading = true
      try { this.rules = await MissionRepository.listRules() }
      finally { this.rulesLoading = false }
    },
    async saveRule(rule) {
      await MissionRepository.upsertRule(rule); await this.fetchRules()
    },

    // ===== 聊天 =====
    _persistChatSession(session) {
      if (!session?.id) return Promise.resolve()
      // 已删除的会话不再持久化：sendChat 持有会话引用，LLM 回复在途时用户删除会话，
      // 回复完成后的预览 upsert 会把墓碑复活（刷新后「已删除会话又出现」）。
      if (!this.aiSessions.some(x => x.id === session.id)) return Promise.resolve()
      return MissionRepository.createChatSession({
        session_id: session.id,
        name: session.name || '新会话',
        agent_id: session.agent_id || '',
        agent_name: session.agentName || '',
        pinned: !!session.pinned,
        preview: session.preview || '',
        created_at: session.createdAt || Date.now(),
        updated_at: session.updatedAt || Date.now(),
      }).catch(() => {})
    },
    async loadChatSessions() {
      try {
        const rows = await MissionRepository.listChatSessions()
        const sessions = (Array.isArray(rows) ? rows : []).map((r) => ({
          id: r.session_id,
          name: r.name || '新会话',
          title: r.name || '新会话',
          agent_id: r.agent_id || '',
          agentName: r.agent_name || '',
          pinned: !!r.pinned,
          preview: r.preview || '',
          createdAt: r.created_at || Date.now(),
          updatedAt: r.updated_at || Date.now(),
          messages: [],
        }))
        // 合并内存已有会话（在途消息/本地副本不丢），目录顺序由后端按置顶+更新时间给出
        const byId = new Map(this.aiSessions.map(s => [s.id, s]))
        for (const s of sessions) {
          const local = byId.get(s.id)
          byId.set(s.id, local ? {
            ...s,
            messages: local.messages || [],
            dingtalkBinding: local.dingtalkBinding || null,
            failedTurn: local.failedTurn,
          } : s)
        }
        this.aiSessions = [...byId.values()].sort((a, b) => {
          if (!!b.pinned !== !!a.pinned) return b.pinned ? 1 : -1
          return (b.updatedAt || 0) - (a.updatedAt || 0)
        })
        this.chatSessions = sessions
        // 刷新/首屏恢复：回到最近一个会话并读回历史与钉钉绑定
        if (!this.currentChatSessionId && sessions.length) {
          await this.switchChatSession(sessions[0].id)
        } else if (this.currentChatSessionId) {
          void this.loadDingtalkChatBinding(this.currentChatSessionId)
        }
        return sessions
      } catch (e) {
        // 目录加载失败不写 chatError（会被渲染成「发送失败」）
        this.historyError = e.message || '加载会话目录失败'
        return []
      }
    },
    async newChatSession() {
      const id = `chat-${uid()}`
      const now = Date.now()
      const session = {
        id, name: '新会话', title: '新会话', messages: [],
        pinned: false, preview: '', createdAt: now, updatedAt: now,
      }
      this.aiSessions.unshift(session)
      this.chatSessions = this.chatSessions.filter(x => x.id !== id)
      this.chatSessions.unshift(session)
      this.currentChatSessionId = id
      this.chatMessages = []
      this.dingtalkBinding = null
      this.dingtalkBindingError = ''
      void this._persistChatSession(session)
      return session
    },
    async switchChatSession(id) {
      this.currentChatSessionId = id
      const s = this.aiSessions.find(x => x.id === id) || this.chatSessions.find(x => x.id === id)
      this.chatMessages = s ? (s.messages || []) : []
      // 从审计读回该 session 自己的历史（含其工作流卡片），避免跨 session 串台。
      if (id) await this.loadChatHistory('ungrouped', id)
      this.dingtalkBinding = s?.dingtalkBinding || null
      if (id) void this.loadDingtalkChatBinding(id)
    },
    async loadDingtalkRecentChannels() {
      try {
        const out = await MissionRepository.listDingtalkRecentChannels()
        this.dingtalkRecentChannels = Array.isArray(out?.channels) ? out.channels : []
        return this.dingtalkRecentChannels
      } catch (e) {
        this.dingtalkBindingError = e.message || '加载钉钉会话列表失败'
        return []
      }
    },
    async loadDingtalkChatBinding(sessionId = '') {
      const sid = sessionId || this.currentChatSessionId || ''
      this.dingtalkBindingError = ''
      if (!sid) { this.dingtalkBinding = null; return null }
      try {
        const out = await MissionRepository.getDingtalkChatBinding(sid)
        this.dingtalkBinding = out?.binding || null
        return this.dingtalkBinding
      } catch (e) {
        if (/不存在|404/.test(e.message || '')) { this.dingtalkBinding = null; return null }
        this.dingtalkBindingError = e.message || '读取钉钉绑定失败'
        return null
      }
    },
    async bindDingtalkChatSession({ sessionId = '', conversationId = '', botId = '', mode = 'relay' } = {}) {
      const sid = sessionId || this.currentChatSessionId || ''
      const cid = String(conversationId || '').trim()
      if (!sid || !cid) throw new Error('请选择要绑定的钉钉会话')
      this.dingtalkBindingBusy = true
      this.dingtalkBindingError = ''
      try {
        const out = await MissionRepository.bindDingtalkChatSession({
          session_id: sid, conversation_id: cid, bot_id: botId, mode,
        })
        this.dingtalkBinding = out?.binding || null
        const s = this.aiSessions.find(x => x.id === sid)
        if (s) s.dingtalkBinding = this.dingtalkBinding
        this.showToast?.('已绑定钉钉会话', 'success')
        return this.dingtalkBinding
      } catch (e) {
        this.dingtalkBindingError = e.message || '绑定钉钉会话失败'
        throw e
      } finally {
        this.dingtalkBindingBusy = false
      }
    },
    async unbindDingtalkChatSession(sessionId = '') {
      const sid = sessionId || this.currentChatSessionId || ''
      if (!sid) return false
      this.dingtalkBindingBusy = true
      this.dingtalkBindingError = ''
      try {
        const out = await MissionRepository.unbindDingtalkChatSession(sid)
        this.dingtalkBinding = null
        const s = this.aiSessions.find(x => x.id === sid)
        if (s) s.dingtalkBinding = null
        this.showToast?.('已解绑钉钉会话', 'info')
        return !!out?.unbound
      } catch (e) {
        this.dingtalkBindingError = e.message || '解绑钉钉会话失败'
        throw e
      } finally {
        this.dingtalkBindingBusy = false
      }
    },
    async startAgentChat(agent) {
      const isObj = typeof agent === 'object' && agent !== null
      const id = isObj ? (agent.id || agent.name || '') : agent
      const name = isObj ? (agent.name || agent.id || 'AI 助手') : (agent || 'AI 助手')
      const session = await this.newChatSession()
      session.name = `与 ${name} 对话`
      session.title = session.name
      // 消息气泡旁显示的是 agent 名称本身，而不是会话标题「与 X 对话」。
      session.agentName = name
      session.agent_id = id
      void this._persistChatSession(session)
      this.topic = id
      this.chatScope = 'assistant'
      this.topView = 'chat'
    },
    setChatScope(scope) { this.chatScope = scope },
    enqueueChatSend(payload) {
      this.pendingChatSends.push({ ...payload })
      return this.pendingChatSends.length
    },
    async flushPendingChatSends() {
      if (flushingChatQueue || this.chatLoading || !this.pendingChatSends.length) return
      flushingChatQueue = true
      try {
        while (this.pendingChatSends.length && !this.chatLoading) {
          const p = this.pendingChatSends.shift()
          await this.sendChat(
            p.message, p.image || '', null, p.skill || '', p.file || null, p.sessionId || ''
          )
        }
      } finally {
        flushingChatQueue = false
      }
    },
    async sendChat(text, image = '', signal = null, skill = '', file = null, sessionId = '') {
      if (!text) return null
      const sid = sessionId || this.currentChatSessionId || ''
      const session = this.aiSessions.find(s => s.id === sid)
      const agentId = session?.agent_id || ''
      const window = (this.chatMessages || []).slice(-12).map(m => ({
        role: m.role === 'assistant' ? 'assistant' : 'user', text: m.text || '',
      }))
      // 用户消息立即入列并随会话保存：既避免组件乐观展示与这里重复，
      // 也保证请求返回（或失败）后用户消息不会从界面消失。
      const userMsg = {
        role: 'user', text, at: new Date().toISOString(),
        _localId: uid(), // 在途消息唯一标识：历史重载按身份+时刻判重，不再按纯文本误杀重复提问
        ...(image ? { image } : {}),
        ...(file ? { file } : {}),
      }
      this.chatMessages.push(userMsg)
      if (session) {
        session.messages = this.chatMessages.slice()
        session.preview = String(text).slice(0, 80)
        session.updatedAt = Date.now()
        void this._persistChatSession(session)
      }
      this.chatLoading = true; this.chatError = null
      try {
        const out = await MissionRepository.agentChat({
          message: text, agent_id: agentId, window, mode: 'live',
          session_id: sid,
          image: image || null, file: file || null, skill: skill || '',
          client_id: this.traceClientId(),
        })
        const reply = out?.reply || ''
        this.chatMessages.push({
          role: 'assistant', text: reply, at: new Date().toISOString(),
          agent_id: out?.agent_id || agentId,
          agent_name: out?.agent_name || 'Mission',
          agentName: out?.agent_name || 'Mission',
          ...(out?.dingtalk_delivery && Object.keys(out.dingtalk_delivery).length
            ? { dingtalk_delivery: out.dingtalk_delivery } : {}),
        })
        if (out?.dingtalk_delivery && out.dingtalk_delivery.delivered === false) {
          this.showToast?.(
            out.dingtalk_delivery.error === 'no_session_webhook'
              ? '钉钉未送达：需在钉钉 @bot 刷新会话地址'
              : `钉钉未送达：${out.dingtalk_delivery.error || '投递失败'}`,
            'info'
          )
        }
        if (session) {
          session.messages = this.chatMessages.slice()
          session.preview = String(reply || text).slice(0, 80)
          session.updatedAt = Date.now()
          void this._persistChatSession(session)
        }
        if (Array.isArray(out?.workflow_starts) && out.workflow_starts.length) {
          // 只从后端历史补充工作流卡片；绝不用历史整份覆盖本地消息。
          // 本地刚入列的用户原文 / 回复是权威值，历史仅用于补异步落账的卡片，
          // 否则LLM 复述文本可能借历史重载被显示到用户气泡，表现为「发出内容被改写」。
          await this.pullWorkflowCardsFromHistory(this.currentGroupId || 'ungrouped', sid)
        }
        return { ...(out || {}), reply, agent_id: out?.agent_id || agentId }
      } catch (e) {
        this.chatError = e.message || '发送失败'
        if (session) {
          session.failedTurn = { message: text, image, skill, file }
        }
        this.showToast(this.chatError, 'error')
        return null
      } finally {
        this.chatLoading = false
        // 当前回复结束（含失败）后继续消费排队消息，不静默丢弃限流期间用户发送的内容。
        this.flushPendingChatSends()
      }
    },
    async retryFailedMessage() { this.showToast('已重试') },
    async retryAllFailedMessages() { this.showToast('已重试全部') },
    async renameChatSession(id, title) {
      for (const list of [this.aiSessions, this.chatSessions]) {
        const s = list.find(x => x.id === id)
        if (s) { s.name = title; s.title = title; s.updatedAt = Date.now() }
      }
      void MissionRepository.updateChatSession(id, {
        name: title, updated_at: Date.now(),
      }).catch(() => {})
    },
    async deleteChatSession(id) {
      const hadBinding = !!this.aiSessions.find(x => x.id === id)?.dingtalkBinding
        || !!this.dingtalkBinding && this.currentChatSessionId === id
      this.aiSessions = this.aiSessions.filter(x => x.id !== id)
      this.chatSessions = this.chatSessions.filter(x => x.id !== id)
      if (this.currentChatSessionId === id) {
        this.currentChatSessionId = ''
        this.chatMessages = []
        this.dingtalkBinding = null
      }
      if (hadBinding) {
        void MissionRepository.unbindDingtalkChatSession(id).catch(() => {})
      }
      void MissionRepository.deleteChatSession(id).catch(() => {})
    },
    async togglePinChatSession(id) {
      const current = this.aiSessions.find(x => x.id === id) || this.chatSessions.find(x => x.id === id)
      if (!current) return
      const pinned = !current.pinned
      for (const list of [this.aiSessions, this.chatSessions]) {
        const s = list.find(x => x.id === id)
        if (s) s.pinned = pinned
      }
      void MissionRepository.updateChatSession(id, {
        pinned, updated_at: Date.now(),
      }).catch(() => {})
    },

    // ===== 群聊 =====
    async loadGroupSessions() {
      try {
        const remote = await MissionRepository.listGroupSessions()
        // 保留本地在途群（AI 团队创建、尚未有服务端事实），钉钉群 id 以 dingtalk: 开头
        const local = this.groupSessions.filter(g => !String(g.id || '').startsWith('dingtalk:'))
        this.groupSessions = [...remote, ...local]
      }
      catch (e) { this.groupSpeakingName = '' }
    },
    async loadChatHistory(groupId = 'ungrouped', sessionId = '') {
      const gid = groupId || 'ungrouped'
      this.historyError = null
      try {
        // 单聊传 sessionId 隔离；群聊不传（按 group 隔离）。
        const out = await MissionRepository.getAgentChatHistory(gid, 500, sessionId)
        const messages = Array.isArray(out?.messages) ? out.messages : []
        const normalized = messages.map(m => ({
          role: m.role === 'user' ? 'user' : 'assistant',
          text: m.text || '',
          at: m.at || '',
          agent_id: m.agent_id || '',
          agent_name: m.agent_name || '',
          agentName: m.agent_name || '',  // 消息气泡旁显示 agent 名称（驼峰，渲染实际取用）
          name: m.agent_name || '',
          ...(m.image ? { image: m.image } : {}),
          ...(m.file ? { file: m.file } : {}),
          ...(m.workflow_card ? { workflow_card: m.workflow_card } : {}),
          ...(m.approval_card ? { approval_card: m.approval_card } : {}),
          ...(m.decision_card ? { decision_card: m.decision_card } : {}),
          ...(m.workflow_result_for ? { workflow_result_for: m.workflow_result_for } : {}),
          ...(m.source ? {
            source: m.source,
            source_conversation_id: m.source_conversation_id || '',
            source_user_name: m.source_user_name || '',
          } : {}),
        }))
        const g = this.groupSessions.find(x => x.id === gid)
        if (g) g.messages = normalized
        else {
          // 保留本地尚未落账的用户提问：后端已改成请求到达即落 user 行，
          // 但历史请求与发送可能并发（切页/重挂载），导致响应里暂时缺这条。
          // 判重不能只用 role:text —— 用户连续发相同文本（如再次「NVDA股票分析」）时
          // 旧逻辑会把新提问误判成旧记录而丢弃；改为按本地 _localId + 时间窗匹配，
          // 并保留全部在途消息而非仅最后一条。
          const serverUsers = normalized.filter(m => m.role === 'user')
          const inWindow = (localAt, serverAt, ms = 5000) => {
            const a = Number.isNaN(localAt) || Number.isNaN(serverAt)
            return a ? false : Math.abs(localAt - serverAt) <= ms
          }
          const pending = (this.chatMessages || []).filter(m => {
            if (m.role !== 'user') return false
            if (!m._localId && !this.chatLoading) return false
            const localAt = parseChatStamp(m.at)
            if (m._localId) {
              // 带 _localId 的在途消息：只有后端出现「同文本 + 相近时刻」的 user 行才算已落账。
              return !serverUsers.some(s =>
                s.text === m.text && inWindow(localAt, parseChatStamp(s.at))
              )
            }
            // 兼容历史/测试里没有 _localId 的本地副本：沿用文本判重，仅在 chatLoading 时补回。
            return !serverUsers.some(s => s.text === m.text)
          })
          this.chatMessages = pending.length ? [...normalized, ...pending] : normalized
        }
        return normalized
      } catch (e) {
        // 历史加载失败保留本地消息，不能写进 chatError：那会被渲染成「发送失败」并提供误导性的重试。
        this.historyError = e.message || '加载聊天历史失败'
        return []
      }
    },
    // 从后端历史只把「工作流卡片 / 终态结论」补进本地消息，绝不覆盖用户原文与回复。
    // 用 workflow_result_for / run_id 做幂等去重，避免历史重载产生重复卡片。
    async pullWorkflowCardsFromHistory(groupId = 'ungrouped', sessionId = '') {
      const gid = groupId || 'ungrouped'
      try {
        const out = await MissionRepository.getAgentChatHistory(gid, 500, sessionId)
        const incoming = Array.isArray(out?.messages) ? out.messages : []
        const have = new Set(this.chatMessages.map(m => String(m?.workflow_result_for || '')))
        const haveRun = new Set(
          this.chatMessages.map(m => String(m?.workflow_card?.run_id || '')).filter(Boolean)
        )
        let added = 0
        for (const m of incoming) {
          // 只补带卡片/结论的助手消息；普通 user/assistant 文本一律以本地为准。
          const isCard = !!m?.workflow_card || !!m?.approval_card || !!m?.decision_card || !!m?.workflow_result_for
          if (!isCard) continue
          const key = String(m.workflow_result_for || m?.decision_card?.decision_id || m?.workflow_card?.run_id || '')
          const runId = String(m?.workflow_card?.run_id || '')
          // 决策小卡按 decision_id 原地更新（waiting → decided），避免重复卡片
          if (m?.decision_card?.decision_id) {
            const idx = this.chatMessages.findIndex(
              x => String(x?.decision_card?.decision_id || '') === m.decision_card.decision_id
            )
            if (idx >= 0) {
              this.chatMessages.splice(idx, 1, {
                ...this.chatMessages[idx],
                decision_card: m.decision_card,
                text: m.text || this.chatMessages[idx].text,
              })
              have.add(key)
              continue
            }
          }
          // 先按 run_id 判定同 run 状态更新，再按 workflow_result_for 去重：
          // 否则终态结果卡先写入后，同一 run 的后续卡片会被 have 命中跳过而残留旧状态。
          if (runId && haveRun.has(runId)) {
            const idx = this.chatMessages.findIndex(x => String(x?.workflow_card?.run_id || '') === runId)
            if (idx >= 0) {
              this.chatMessages.splice(idx, 1, {
                ...this.chatMessages[idx],
                workflow_card: m.workflow_card,
                text: m.text || this.chatMessages[idx].text,
                ...(m.workflow_result_for ? { workflow_result_for: m.workflow_result_for } : {}),
              })
            }
            if (key) have.add(key)
            continue
          }
          if (key && have.has(key)) continue
          this.chatMessages.push({
            role: 'assistant', text: m.text || '', at: m.at || '',
            agent_name: m.agent_name || 'Mission',
            agentName: m.agent_name || 'Mission',
            name: m.agent_name || 'Mission',
            ...(m.workflow_card ? { workflow_card: m.workflow_card } : {}),
            ...(m.approval_card ? { approval_card: m.approval_card } : {}),
            ...(m.decision_card ? { decision_card: m.decision_card } : {}),
            ...(m.workflow_result_for ? { workflow_result_for: m.workflow_result_for } : {}),
          })
          if (key) have.add(key)
          if (runId) haveRun.add(runId)
          added += 1
        }
        if (added) {
          const session = this.aiSessions.find(s => s.id === (sessionId || this.currentChatSessionId))
          if (session) session.messages = this.chatMessages.slice()
        }
        return added
      } catch (e) {
        // 卡片补充失败不影响主对话（本地消息已完整）。
        return 0
      }
    },
    async refreshWorkflowCard(index) {
      const card = this.chatMessages[index]?.workflow_card
      if (!card?.workflow_id || !card?.run_id) return null
      try {
        const out = await MissionRepository.getWorkflowRun(card.workflow_id, card.run_id)
        const st = out?.state || out || {}
        const current = this.chatMessages[index]
        if (!current?.workflow_card || current.workflow_card.run_id !== card.run_id) return null
        const status = String(st.status || '')
        if (!status) return null
        const waiting = (Array.isArray(st.node_states) ? st.node_states : [])
          .find(n => n?.status === 'waiting')
        const summary = status === 'waiting'
          ? `等待人工审批（节点 ${waiting?.node_id || ''}）`
          : status === 'succeeded' ? '工作流已完成'
          : status === 'failed' ? '工作流执行失败'
          : status === 'running' ? '工作流执行中'
          : card.summary || status
        this.chatMessages[index] = {
          ...current,
          workflow_card: {
            ...card, status,
            node_id: waiting?.node_id || '',
            summary,
          },
        }
        return this.chatMessages[index].workflow_card
      } catch (e) {
        return null
      }
    },
    async decideWorkflowCard(index, decision, reason = '') {
      const card = this.chatMessages[index]?.workflow_card
      if (!card?.workflow_id || !card?.run_id || !card?.node_id) return false
      try {
        if (reason) {
          await MissionRepository.decideWorkflowGate(
            card.workflow_id, card.run_id, card.node_id, decision, reason
          )
        } else {
          await MissionRepository.decideWorkflowGate(
            card.workflow_id, card.run_id, card.node_id, decision
          )
        }
        await MissionRepository.continueWorkflowRun(card.workflow_id, card.run_id)
        await this.refreshWorkflowCard(index)
        this.showToast(decision === 'approve' ? '已通过' : '已驳回', 'info')
        return true
      } catch (e) {
        this.showToast(e.message || '审批失败', 'error')
        return false
      }
    },
    async decideToolApprovalCard(index, decision, reason = '', scope = 'once') {
      const card = this.chatMessages[index]?.approval_card
      if (!card?.approval_id) return false
      try {
        await MissionRepository.decideToolApproval(card.approval_id, decision, reason, scope)
        this.showToast(decision === 'approve' ? '工具审批已通过' : '工具审批已拒绝', 'info')
        return true
      } catch (e) {
        this.showToast(e.message || '工具审批失败', 'error')
        return false
      }
    },
    async switchGroup(id) {
      this.currentGroupId = id
      await this.loadChatHistory(id)
    },
    async addGroupMembers(members) {
      const g = this.currentGroup
      if (g) g.members = [...(g.members || []), ...members]
    },
    async removeGroupMember(memberId) {
      const g = this.currentGroup
      if (g) g.members = (g.members || []).filter(m => m.id !== memberId)
    },
    async sendGroupMessage(text, agentId = '', attachments = null, agentIds = null, skill = '') {
      if (!text) return
      this.groupSending = true
      const g = this.currentGroup
      if (g) {
        g.messages = g.messages || []
        g.messages.push({ role: 'user', text, skill: skill || undefined, at: new Date().toISOString() })
      }
      const ids = Array.isArray(agentIds) && agentIds.length
        ? agentIds : (agentId ? [agentId] : [])
      const targets = ids.length ? ids : (g?.members || []).map(m => m.agent_id).filter(Boolean)
      const window = (g?.messages || []).slice(-12).map(m => ({
        role: m.role === 'assistant' ? 'assistant' : 'user', text: m.text || '',
      }))
      const image = attachments?.image || null
      const file = attachments?.file || null
      try {
        if (targets.length) {
          const replies = await Promise.all(targets.map(agent_id =>
            MissionRepository.agentChat({
              message: text, agent_id, window, group_id: this.currentGroupId,
              mode: 'live', skill: skill || '', image, file,
            })
          ))
          replies.forEach((out, i) => {
            const member = (g?.members || []).find(m => m.agent_id === targets[i])
            g.messages.push({
              role: 'assistant', text: out?.reply || '', at: new Date().toISOString(),
              agent_id: targets[i], agentId: targets[i],
              agent_name: out?.agent_name || '', name: out?.agent_name || member?.name || '',
            })
          })
        } else {
          const out = await MissionRepository.agentChat({
            message: text, window, group_id: this.currentGroupId, mode: 'live',
            skill: skill || '', image, file,
          })
          g.messages.push({
            role: 'assistant', text: out?.reply || '', at: new Date().toISOString(),
            agent_name: out?.agent_name || '', name: out?.agent_name || 'Mission',
          })
        }
      } catch (e) {
        this.showToast(e.message || '群聊发送失败', 'error')
      } finally { this.groupSending = false }
    },

    // ===== 智能体目录 =====
    async loadCapabilities() {
      try {
        const capabilities = await MissionRepository.listCapabilities()
        this.capabilityManifests = {
          tools: Array.isArray(capabilities?.tools) ? capabilities.tools : [],
          skills: Array.isArray(capabilities?.skills) ? capabilities.skills : [],
        }
      } catch (e) { this.catalogError = e.message }
    },
    async loadCatalogs() {
      this.catalogLoading = true
      try {
        const [agents, teams] = await Promise.all([
          MissionRepository.listAgents(), MissionRepository.listTeams(),
        ])
        await this.loadCapabilities()
        this.agentCatalog = {
          agents: Array.isArray(agents?.agents) ? agents.agents : [],
          categories: Array.isArray(agents?.categories) ? agents.categories : [],
          total: Number(agents?.total || 0),
        }
        this.teamCatalog = {
          teams: Array.isArray(teams?.teams) ? teams.teams : [],
          categories: Array.isArray(teams?.categories) ? teams.categories : [],
          total: Number(teams?.total || 0),
        }
      } catch (e) { this.catalogError = e.message }
      finally { this.catalogLoading = false }
    },
    async addAgent(agent) {
      try {
        const out = await MissionRepository.addAgent(agent)
        await this.loadCatalogs()
        return out || agent
      } catch (e) { this.catalogError = e.message; return null }
    },
    async removeAgent(id) {
      await MissionRepository.removeAgent(id)
      this.agentCatalog.agents = this.agentCatalog.agents.filter(a => a.id !== id)
    },
    async addTeam(team) {
      try {
        const out = await MissionRepository.addTeam(team)
        await this.loadCatalogs()
        return out || team
      } catch (e) { this.catalogError = e.message; return null }
    },
    async removeTeam(id) {
      await MissionRepository.removeTeam(id)
      this.teamCatalog.teams = this.teamCatalog.teams.filter(t => t.id !== id)
    },
    async createGroupFromTeam(team) {
      const t = typeof team === 'string'
        ? (this.teamCatalog.teams || []).find(x => x.id === team)
        : team
      const id = `group-${uid()}`
      this.groupSessions.push({
        id, name: t?.name || '新群聊',
        members: (t?.members || []).map(m => ({
          ...m, agent_id: m.agent_id || m.id, name: m.name || m.agent_id || m.id,
        })),
        messages: [],
      })
      this.currentGroupId = id
      this.chatScope = 'group'
      this.topView = 'chat'
    },
    async deleteGroup(id) {
      this.groupSessions = this.groupSessions.filter(g => g.id !== id)
    },
    async loadAgentAdapters() {
      try {
        const data = await MissionRepository.listAdapters()
        this.agentAdapters = Array.isArray(data?.adapters) ? data.adapters : []
        this.adapterBindings = (data?.bindings && typeof data.bindings === 'object')
          ? data.bindings : {}
      } catch (e) { this.adapterError = e.message }
    },
    async saveAgentAdapter(adapter) {
      this.adapterError = null
      try {
        const saved = await MissionRepository.saveAdapter(adapter)
        await this.loadAgentAdapters()
        return { ...adapter, ...(saved || {}) }
      } catch (e) {
        this.adapterError = e.message
        this.showToast(`保存运行后端失败：${e.message}`, 'error')
        return null
      }
    },
    async bindAgentAdapter(agentId, adapterId) {
      try {
        await MissionRepository.setBinding(agentId, adapterId)
        this.adapterBindings[agentId] = adapterId
      } catch (e) { this.adapterError = e.message }
    },
    async checkAgentAdapter(adapterId) {
      try { return await MissionRepository.checkAdapter(adapterId) }
      catch (e) { this.adapterError = e.message; return null }
    },
    async previewAgentAdapter(payload) {
      const out = await MissionRepository.previewAdapter(payload)
      return out || { command: '', reply: '' }
    },
    async loadTeamConfig(id) {
      try { return await MissionRepository.getTeamConfig(id) }
      catch (e) { this.catalogError = e.message; return null }
    },
    async updateTeamConfig(id, config) {
      this.catalogError = null
      try {
        const saved = await MissionRepository.saveTeamConfig(id, config)
        if (saved) await this.loadCatalogs()
        return saved || null
      } catch (e) {
        this.catalogError = e.message
        this.showToast(`保存专家团配置失败：${e.message}`, 'error')
        return null
      }
    },
    async loadAgentConfig(id) {
      try { return await MissionRepository.getAgentConfig(id) }
      catch (e) { this.catalogError = e.message; return null }
    },
    async updateAgentConfig(id, config) {
      this.catalogError = null
      try {
        const saved = await MissionRepository.saveAgentConfig(id, config)
        return saved || { id }
      } catch (e) {
        this.catalogError = e.message
        this.showToast(`保存智能体配置失败：${e.message}`, 'error')
        return null
      }
    },

    // ===== 工作流 =====
    async loadWorkflows() {
      this.workflowLoading = true; this.workflowError = null
      try { this.workflowList = await MissionRepository.listWorkflows() }
      catch (e) { this.workflowError = e.message }
      finally { this.workflowLoading = false }
    },
    async loadWorkflow(id, version = '') {
      try { this.workflow = await MissionRepository.getWorkflow(id, version) }
      catch (e) { this.workflowError = e.message }
    },
    async saveWorkflow(id, name, def = null) {
      try {
        const out = def
          ? await MissionRepository.saveWorkflow({ id, name, definition: def })
          : await MissionRepository.renameWorkflow(id, name)
        await this.loadWorkflows()
        return out || { id, name }
      } catch (e) { this.workflowError = e.message; return null }
    },
    async renameWorkflow(id, name) {
      try {
        const out = await MissionRepository.renameWorkflow(id, name)
        await this.loadWorkflows()
        return out
      } catch (e) { this.workflowError = e.message; return null }
    },
    async deleteWorkflow(id) {
      try {
        await MissionRepository.deleteWorkflow(id)
        await this.loadWorkflows()
        return true
      } catch (e) { this.workflowError = e.message; return false }
    },
    async loadWorkflowVersions(id) {
      try { this.workflowVersions = await MissionRepository.listWorkflowVersions(id) }
      catch (e) { this.workflowError = e.message }
    },
    async cloneWorkflow(id, name = '', version = '') {
      try {
        const out = await MissionRepository.cloneWorkflow(id, name, version)
        await this.loadWorkflows()
        return out
      } catch (e) { this.workflowError = e.message; return null }
    },
    async loadWorkflowRuns(id, version = '') {
      try { this.workflowRuns = await MissionRepository.listWorkflowRuns(id, version) }
      catch (e) { this.workflowError = e.message }
    },
    async loadWorkflowRun(workflowId, runId, { silent = false } = {}) {
      try {
        this.workflowRun = await MissionRepository.getWorkflowRun(workflowId, runId)
        this.workflowEvents = this.workflowRun?.events || []
        return this.workflowRun
      } catch (e) {
        // silent：自动选中历史 run / SSE 补拉等后台加载失败不污染页面级错误位，
        // 避免「资源不存在」残留在顶部（DAG 本身已正常显示）。
        if (!silent) this.workflowError = e.message
        return null
      }
    },
    async requestApprovalTicket(body) {
      try {
        return await MissionRepository.requestApprovalTicket(body)
      } catch (e) {
        this.showToast(e.message || '申请审批票据失败', 'error')
        return null
      }
    },
    async decideApprovalTicket(approvalId, decision, reason = '', scope = 'once') {
      try {
        return await MissionRepository.decideToolApproval(approvalId, decision, reason, scope)
      } catch (e) {
        this.showToast(e.message || '工具审批失败', 'error')
        return null
      }
    },
    async startWorkflowRun(payload) {
      const wfId = typeof payload === 'string' ? payload : (payload?.workflow_id || payload?.id || '')
      const body = typeof payload === 'string' ? {} : payload
      const run = await MissionRepository.startWorkflowRun({ ...body, workflow_id: wfId })
      await this.loadWorkflowRuns(wfId)
      return run
    },
    async cancelWorkflowRun(workflowId, runId) {
      await MissionRepository.cancelWorkflowRun(workflowId, runId)
      await this.loadWorkflowRun(workflowId, runId)
      return this.workflowRun
    },
    async continueWorkflowRun(workflowId, runId, note = '', payload = null) {
      try {
        await MissionRepository.continueWorkflowRun(workflowId, runId)
        await this.loadWorkflowRun(workflowId, runId)
        return this.workflowRun
      } catch (e) {
        this.workflowError = e.message
        throw e
      }
    },
    async rerunWorkflowNode(workflowId, runId, nodeId, payload = null) {
      try {
        await MissionRepository.rerunWorkflowNode(workflowId, runId, nodeId, payload || {})
        await this.loadWorkflowRun(workflowId, runId)
        return this.workflowRun
      } catch (e) {
        this.workflowError = e.message
        return null
      }
    },
    async issueWorkflowGrant(kind = 'deliberation', targetId = 0, roles = []) {
      this.showToast('授权票据已在事件驱动架构中自动处理', 'info')
      return { kind, targetId, roles }
    },
    async decideWorkflowGate(workflowId, runId, nodeId, decision, reason = '') {
      try {
        if (reason) {
          await MissionRepository.decideWorkflowGate(workflowId, runId, nodeId, decision, reason)
        } else {
          await MissionRepository.decideWorkflowGate(workflowId, runId, nodeId, decision)
        }
        await this.loadWorkflowRun(workflowId, runId)
      } catch (e) {
        this.workflowError = e.message
        throw e
      }
    },
    appendWorkflowChatMessages(workflowId, messages) {
      const list = Array.isArray(workflowId) ? workflowId : (Array.isArray(messages) ? messages : [])
      this.chatMessages.push(...list)
    },
    async launchWorkflowFromChat(command, context = {}, workflowId = 'code-delivery') {
      const { skill = '', ...rest } = context || {}
      const input = { request: command, context: rest }
      // 显式选中技能时，作为结构化 skills 随工作流启动传递，供执行节点注入技能规则。
      if (skill) input.skills = Array.isArray(skill) ? skill : [skill]
      return this.startWorkflowRun({ workflow_id: workflowId, input })
    },

    // ===== 定时器 =====
    async loadTimers() {
      this.timersLoading = true
      this.timersError = null
      try {
        const out = await MissionRepository.listTimers()
        // /timers 返回 {timers:[...]}；兼容直接给数组的形态，避免把包装对象
        // 当成列表赋值（否则 length 为 undefined、v-for 渲染不出任何自动化）。
        this.timers = Array.isArray(out) ? out : (Array.isArray(out?.timers) ? out.timers : [])
      }
      catch (e) { this.timersError = e.message }
      finally { this.timersLoading = false }
    },
    async createTimer(timer) {
      try {
        const out = await MissionRepository.createTimer(timer)
        await this.loadTimers()
        return out || timer
      } catch (e) { this.timersError = e.message; return null }
    },
    async removeTimer(id) {
      try {
        await MissionRepository.deleteTimer(id)
        this.timersError = null
        await this.loadTimers()
        return true
      } catch (e) {
        // 删除失败必须可见：页面已有 timersError 的 role=alert 展示位。
        this.timersError = e.message
        await this.loadTimers()
        return false
      }
    },
    async pauseTimer(id) {
      try {
        await MissionRepository.pauseTimer(id)
        this.timersError = null
        await this.loadTimers()
        return true
      } catch (e) {
        this.timersError = e.message
        await this.loadTimers()
        return false
      }
    },
    async resumeTimer(id) {
      try {
        await MissionRepository.resumeTimer(id)
        this.timersError = null
        await this.loadTimers()
        return true
      } catch (e) {
        this.timersError = e.message
        await this.loadTimers()
        return false
      }
    },

    // ===== 全局记忆 =====
    async loadGlobalMemory() {
      try { this.globalMemory = await MissionRepository.listGlobalMemory() }
      catch (e) { this.globalMemoryError = e.message }
    },
    async saveGlobalMemory(item) {
      try {
        const out = await MissionRepository.saveGlobalMemory(item)
        await this.loadGlobalMemory()
        return out || item
      } catch (e) { this.globalMemoryError = e.message; return null }
    },
  },
})

export default useMissionStore
