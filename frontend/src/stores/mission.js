// ============================================================================
// stores/mission.js —— 唯一响应式容器（arch.md §3/§4/§5.1；A-PLAN T05）。
//
// 分层：components → stores → domain。store 是引擎 state 的响应式宿主，
// 唯一动作入口 dispatch(action, payload)（BR-09），内部把快照交给纯函数
// engine.applyAction，再把 { state, logs, effects } 落地：
//   · state 逐字段写回响应式容器
//   · logs 由 store 统一 stamp() 后追加（引擎不管时间戳 / seq）
//   · effects：toast / focus / modal / runner 四类副作用在此执行
//
// v2 后端能力（B06 模板 / B07 落库对账）作为独立 action 保留，与纯前端
// 状态机链路并行：Stage 01 的落库是可选项，Stage 01→05 全链路可离线跑通。
// v1 不持久化（prd D2）；不落 localStorage 快照（禁止 token/状态双写）。
// ============================================================================
import { defineStore } from 'pinia'
import { MissionRepository } from '@/services/repository.js'
import { CLOCK_DEFAULT, ROLES_DEFAULT } from '@/domain/fixtures.js'
import { createInitialState, snapshotState } from '@/domain/state.js'
import { stamp } from '@/domain/format.js'
import * as E from '@/domain/engine.js'

// runner 调度钩子：由 composables/useAutoRunner.js 注入（services 层单向依赖 store，
// store 不 import runner，避免循环依赖；见 arch.md §4 分层图）。
let runnerHooks = { schedule: () => {}, clear: () => {} }
export function bindRunner(hooks) {
  runnerHooks = hooks
}

// 引擎 state 字段（与 state.js createInitialState 一一对应，clock 除外）。
const ENGINE_FIELDS = [
  'topic', 'budget', 'deadline', 'forbid', 'roles',
  'plan', 'seq', 'tasks', 'execStep',
  'gateOpen', 'gateDone', 'gateManual', 'verified',
  'auto', 'autoRunning', 'autoPausedByGate', 'autoSteps',
  'stage', 'maxStage'
]

export const useMissionStore = defineStore('mission', {
  state: () => ({
    ...createInitialState(),

    // —— 展示层（store 独占）——
    clock: CLOCK_DEFAULT, // 542 → 09:02；每条 log +1 分钟（BR-08）
    events: [],           // C15 事件流，只追加不删改
    toast: null,          // { text, seq } —— C14 ToastHost 消费
    toastSeq: 0,
    gateFocusSeq: 0,      // C13 GateModal 打开时 focus 令牌
    gateModalOpen: false, // 与 state.gateOpen 同源，由 effects.modal 驱动

    // —— v2 后端事实（B06/B07）——
    templates: [],
    missionId: null,
    missionVersion: 0,
    mission: null,
    loading: false,
    error: null,

    // —— F03 刷新对账复原态（纯前端状态机，不落 localStorage 快照）——
    recoveryStatus: 'idle', // idle | loading | error | ready | empty

    // —— F04 Gate 2 授权审计（B09 端点已落地，由 loadGateAudit 拉取；null = 空态）——
    // { id, status, canRevoke, history: [{ id, decision, decidedAt, actor, reason }] } | null
    gateAudit: null
  }),

  getters: {
    topicAbbr(state) {
      const t = state.topic || ''
      return t.length > 30 ? t.slice(0, 30) + '…' : t
    },
    canStart(state) {
      return (
        (state.roles || []).length >= 2 &&
        !!state.topic && !!state.budget && !!state.deadline
      )
    },
    roleCount: (state) => (state.roles || []).length,

    // —— 引擎派生（统一走纯函数，禁止组件自行计算，避免口径分叉）——
    activePlan: (s) => E.activePlan(s),
    doneCount: (s) => E.doneCount(s),
    allSettled: (s) => E.allSettled(s),
    overallPct: (s) => E.overallPct(s),
    achievement: (s) => E.achievement(s),
    planStats: (s) => E.planStats(s),
    unfinished: (s) => E.unfinished(s),
    gateImpact: (s) => E.gateImpact(s),
    fleetStats: (s) => E.fleetStats(s),
    autoTotal: () => E.AUTO_TOTAL,
    autoWaitGate: (s) => E.autoWaitGate(s),
    taskOf: (s) => (id) => E.taskOf(s, id),
    nextAutoAction: (s) => E.nextAction(s),

    // —— 只读事实（组件不得自行 import fixtures，arch.md §7.2）——
    discussion: () => E.discussionOf(),
    consensus: () => E.consensusOf(),
    execSteps: () => E.execStepsOf(),
    types: () => E.typesOf(),
    levels: () => E.levelsOf(),
    stances: () => E.stancesOf()
  },

  actions: {
    // ======================================================================
    // 唯一动作入口（BR-09）：人工点击与自动引擎共用此实现
    // ======================================================================
    dispatch(action, payload = {}) {
      const before = this.gateOpen
      const snapshot = snapshotState(
        Object.fromEntries(ENGINE_FIELDS.map((k) => [k, this[k]]))
      )
      const r = E.applyAction(snapshot, action, payload)

      // 1) state 落地（逐字段；clock / events 不在此列，由 store 独占）
      ENGINE_FIELDS.forEach((k) => { this[k] = r.state[k] })

      // 2) logs 统一 stamp 后追加（BR-08：clock 单调递增）—— 本地即时入列
      r.logs.forEach((l) => this.pushLog(l.kind, l.tx))
      // F05：已落库则后台按序将本批日志写后端（fire-and-forget，不阻塞 UI；
      // reset 会清空 missionId，故跳过以免把重置日志写进旧议题）
      if (this.missionId != null && action !== 'reset') this.flushLogs(r.logs)

      // 3) 重放：事件流清空 + 时钟归位 + 09:02 初始 log（FR-11）
      if (action === 'reset') {
        this.clock = CLOCK_DEFAULT
        this.events = [stamp(1, CLOCK_DEFAULT, 'info', '议题已创建，等待召集专家')]
        this.missionId = null
        this.missionVersion = 0
        this.mission = null
        this.gateAudit = null
        this.error = null
        this.recoveryStatus = 'idle'
        this.syncMissionUrl(null, true) // F03：清掉 URL 上的 ?m=，回到初始态
      }

      // 4) effects 落地
      if (r.effects.toast) this.showToast(r.effects.toast)
      if (r.effects.focus === 'gate') this.gateFocusSeq += 1
      if (r.effects.modal === 'open') this.gateModalOpen = true
      if (r.effects.modal === 'close') this.gateModalOpen = false
      // gateOpen 与 modal 同源：兜底同步（例如 reopen-gate / gate-cancel 直接改 gateOpen）
      if (this.gateOpen !== before && r.effects.modal === null) {
        this.gateModalOpen = this.gateOpen
      }
      if (r.effects.runner === 'schedule') runnerHooks.schedule()
      else if (r.effects.runner === 'clear') runnerHooks.clear()

      return r
    },

    // —— 展示层辅助 ——
    pushLog(kind, tx) {
      this.clock += 1
      const ev = stamp(this.events.length + 1, this.clock, kind, tx)
      this.events.push(ev)
      return ev
    },
    // F05：单条事件落库（后端为事实源）。本地先即时入列，再写后端，
    // 成功回写后端权威 seq，保证刷新对账不丢事件。写失败走 retryable 提示，不阻断状态机。
    async pushLogPersist(kind, tx) {
      const ev = this.pushLog(kind, tx)
      if (this.missionId == null) return ev
      try {
        const saved = await MissionRepository.appendEvent(this.missionId, { tm: ev.tm, kind, tx })
        ev.seq = saved.seq
      } catch (e) {
        this.showToast(`事件未保存：${e.message}`)
      }
      return ev
    },
    // F05：将一批日志按序写后端（与本地入列解耦，避免每个事件等网络才上屏）。
    // 仅回写 seq，不改变本地展示顺序。
    async flushLogs(logs) {
      for (let i = 0; i < logs.length; i++) {
        const l = logs[i]
        const ev = this.events[this.events.length - logs.length + i]
        if (!ev) continue
        try {
          const saved = await MissionRepository.appendEvent(this.missionId, { tm: ev.tm, kind: l.kind, tx: l.tx })
          ev.seq = saved.seq
        } catch (e) {
          this.showToast(`事件未保存：${e.message}`)
        }
      }
    },
    showToast(text) {
      this.toastSeq += 1
      this.toast = { text, seq: this.toastSeq }
    },
    clearToast() {
      this.toast = null
    },

    // ======================================================================
    // v2 后端能力（B06 模板 / B07 落库）——独立 action，不经过状态机
    // ======================================================================
    async loadTemplates() {
      this.loading = true
      this.error = null
      try {
        this.templates = await MissionRepository.getTemplates()
      } catch (e) {
        this.error = e.message || '加载模板失败'
        this.templates = []
      } finally {
        this.loading = false
      }
    },

    // 套用模板：只填充四字段 + 默认角色，不触发 Agent 执行（F06）
    applyTemplate(code) {
      const t = this.templates.find((x) => x.code === code)
      if (!t) return
      this.topic = t.topic
      this.budget = t.budget
      this.deadline = t.deadline
      this.forbid = t.forbid || ''
      this.roles = Array.isArray(t.roles) ? [...t.roles] : [...ROLES_DEFAULT]
    },

    // B07：创建议题（可选落库；失败不阻断前端状态机链路）
    async createMission() {
      if (!this.canStart) {
        this.showToast('角色不足 2 位或必填项缺失，无法创建')
        return null
      }
      this.loading = true
      this.error = null
      const payload = {
        topic: this.topic,
        budget: this.budget,
        deadline: this.deadline,
        forbid: this.forbid || null,
        roles: this.roles,
        stage: this.stage,
        max_stage: this.maxStage,
        clock: this.clock,
        exec_step: this.execStep
      }
      try {
        const m = await MissionRepository.createMission(payload)
        this.missionId = m.id
        this.missionVersion = m.version
        this.mission = m
        this.recoveryStatus = 'ready'
        this.syncMissionUrl(m.id) // F03：议题 id 写入 URL，刷新后可复原（不落 localStorage 快照）
        // F05：创建前已产生的本地草稿事件按序补录后端，使后端 seq 与本地锁步对齐，
        // 之后所有事件经 pushLogPersist / flushLogs 持续写入。
        for (const ev of this.events) {
          try {
            await MissionRepository.appendEvent(m.id, { tm: ev.tm, kind: ev.kind, tx: ev.tx })
          } catch (e) {
            this.showToast(`历史事件未全部保存：${e.message}`)
          }
        }
        await this.pushLogPersist('ok', `议题已创建 #${m.id}（version ${m.version}）`)
        await this.reconcile(m.id)
        return m
      } catch (e) {
        // 后端不可达时前端状态机链路仍可独立运行，不弹整页错误（design.md §3.2）
        this.error = e.message || '创建议题失败'
        this.pushLog('warn', `后端落库不可用：${this.error}`)
        return null
      } finally {
        this.loading = false
      }
    },

    // F04 · Tier B：拉取 B09 Gate 2 决策历史（只读，不写库）。
    // 后端返回 append-only 数组，折叠成「当前生效决策 + 全量轨迹」，
    // 保持 gateAudit 单对象契约（见 docs/usability-test-f04-gate2.md §11.2）。
    async loadGateAudit(id) {
      const target = id ?? this.missionId
      if (target == null) return
      try {
        const rows = await MissionRepository.getGates(target)
        if (!Array.isArray(rows) || !rows.length) {
          this.gateAudit = null
          return
        }
        const last = rows[rows.length - 1]
        this.gateAudit = {
          id: last.id,
          status: last.decision,
          canRevoke: last.decision === 'approved',
          history: rows.map((r) => ({
            id: r.id,
            decision: r.decision,
            decidedAt: r.decided_at || '',
            actor: r.actor_ref || '',
            reason: r.reason || ''
          }))
        }
      } catch {
        // 审计读取失败不打断主流程：保持空态，避免把对账 / 恢复变成失败。
        this.gateAudit = null
      }
    },

    // B07：拉齐对账（服务端为事实源，不落 localStorage 快照）
    async reconcile(id) {
      try {
        const data = await MissionRepository.getMission(id)
        this.missionId = data.mission.id
        this.mission = data.mission
        this.missionVersion = data.mission.version
        const incoming = (data.event_logs || []).map((e) => ({
          seq: e.seq, tm: e.tm, kind: e.kind, tx: e.tx
        }))
        const seen = new Set(this.events.map((e) => e.seq))
        incoming.forEach((e) => { if (!seen.has(e.seq)) this.events.push(e) })
        this.events.sort((a, b) => a.seq - b.seq)
      } catch (e) {
        this.error = e.message || '对账失败'
      }
    },

    // ======================================================================
    // F03 · 刷新复原（纯前端；不落 localStorage 快照，依赖 URL ?m=<id> 重建会话）
    // ======================================================================
    // 把当前议题 id 同步到 URL：createMission 成功后写入，reset 时清除。
    syncMissionUrl(id, clear = false) {
      if (typeof window === 'undefined' || !window.history) return
      const url = new URL(window.location.href)
      if (clear) url.searchParams.delete('m')
      else if (id != null) url.searchParams.set('m', String(id))
      window.history.replaceState({}, '', url)
    },

    // F03：从服务端重组状态（loading / error / empty / ready 四态）
    async resumeMission(id) {
      if (!id) { this.recoveryStatus = 'empty'; return }
      this.recoveryStatus = 'loading'
      this.error = null
      try {
        const m = await MissionRepository.getMission(id)
        if (!m || !m.mission) { this.recoveryStatus = 'empty'; return }
        await this.reconcile(id)
        this.recoveryStatus = 'ready'
        // 复原完成后刷新审计轨迹；hydrate 若在别处清空 gateAudit，这里也能补回。
        await this.loadGateAudit(id)
      } catch (e) {
        this.error = e.message || '恢复议题失败'
        this.recoveryStatus = 'error'
      }
    },

    // F03：复原失败后的重试入口
    retryResume() {
      if (!this.missionId) return
      return this.resumeMission(this.missionId)
    },

    // ======================================================================
    // F04 · Gate 2 授权撤销（UI 壳；B09 读端点已接，**写库仍未接**，见 §11.2 剩余缺口）
    // ======================================================================
    revokeGate() {
      this.dispatch('revoke-gate')
      this.gateAudit = null // 撤销后审计记录失效，待 B09 重新生成
    }
  }
})
