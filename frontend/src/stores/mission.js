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
import { createInitialState, snapshotState, clonePlan } from '@/domain/state.js'
import { stamp, toUtcIso } from '@/domain/format.js'
import * as E from '@/domain/engine.js'
import * as FA from '@/domain/flowArtifact.js'

// runner 调度钩子：由 composables/useAutoRunner.js 注入（services 层单向依赖 store，
// store 不 import runner，避免循环依赖；见 arch.md §4 分层图）。
let runnerHooks = { schedule: () => {}, clear: () => {} }
export function bindRunner(hooks) {
  runnerHooks = hooks
}

// D4：逐角色真实调用可能持续数分钟。刷新复原时若服务端报「在途」，用有限次
// 轮询跟进（不是常驻进程，有次数上限；reset / 回落 / 拿到结果都会清理）。
let deliberationPoll = null
let deliberationPollTicks = 0
// 切换议题时递增：旧的 loadMissionFlow 响应回来后不得覆盖新议题的产物。
let flowLoadToken = 0
const DELIBERATION_POLL_INTERVAL = 6000
const DELIBERATION_POLL_MAX_TICKS = 60

// 引擎 state 字段（与 state.js createInitialState 一一对应，clock 除外）。
const ENGINE_FIELDS = [
  'topic', 'budget', 'deadline', 'forbid', 'roles',
  'plan', 'seq', 'tasks', 'execStep',
  'gateOpen', 'gateDone', 'gateManual', 'verified',
  'auto', 'autoRunning', 'autoPausedByGate', 'autoSteps',
  'stage', 'maxStage'
]

// 专家议事生成中禁止推进到「议事之后」的步骤。deliberationStatus 不在
// ENGINE_FIELDS（引擎快照无此字段），故守卫放在 dispatch 入口而非 engine.js；
// 自动链 useAutoRunner 直接 dispatch(next) 会绕过所有 UI disabled，必须在此兜住。
// 'start' 不在集合内：startDeliberation 先 dispatch('start') 才置 loading。
const DELIBERATION_BLOCKED_ACTIONS = new Set([
  'compile', 'confirm', 'advance', 'to-deliver', 'verify', 'auto-run',
  'back-exec', 'approve', 'reject', 'gate-cancel', 'reopen-gate',
  'retry', 'reassign', 'escalate', 'hold-at-gate'
])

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

    // —— 服务端驱动推进（/advance）在途标记：按钮 loading + 防重入 ——
    advanceInFlight: false,

    // —— Mission Control · 5 步 Agent 编排（产物只存服务端 audit_log）——
    flowStatus: 'idle',       // idle | loading | ready | failed
    flowSteps: [],            // [{step_no, name, artifact, run_ids, at}]
    flowRollbacks: [],        // 最近一轮的退回链（append-only 审计复原，T4）
    flowAcceptance: null,     // Step 5 确定性机检证据 {ok, checks[]}（第一梯队 #1）
    flowFinalReport: null,
    flowId: '',
    flowMode: 'live',   // 默认真实接口（用户拍板 2026-11-18）；radio 可切回 dry_run
    flowError: null,
    flowPanelOpen: false,

    // —— F04 Gate 2 授权审计（B09 端点已落地，由 loadGateAudit 拉取；null = 空态）——
    // { id, status, canRevoke, history: [{ id, decision, decidedAt, actor, reason }] } | null
    gateAudit: null,
    gateRevoking: false, // F04：撤销写库在途标记，防并发写出重复 revoked 决策行

    // —— F03 状态回写（PUT 乐观锁；合并写，只发最新状态）——
    stateSyncError: null, // 最近一次回写失败原因；null = 与服务端一致
    _stateSync: { pending: false, inFlight: false },

    // —— D4 · 动态议事（ADR §4 / §7.2）——
    // source=fixture 时 getter 恒返回 fixtures 逐字基线；断网 / 调用失败 /
    // dry_run / 总闸关一律回落该态，prd.md:170 在回落态继续适用。
    deliberationSource: 'fixture', // fixture | dynamic
    deliberationStatus: 'idle',    // idle | loading | ready | fallback
    deliberationError: null,
    deliberationProgress: null, // { done, total } —— 生成中刷新后由服务端审计行推导
    dynamicDiscussion: null,
    dynamicConsensus: null,

    // —— 计划按议题动态生成（Stage 03）——
    // planSource: seed（PLAN_SEED 演示基线）| rule（规则草拟）| llm（真实生成）
    // | server（服务端 plan_item 复原）。plan 本身仍是 ENGINE_FIELDS（引擎态），
    // 这里只记「当前这份计划是怎么来的」，供 Stage 03 展示来源与判断能否重生成。
    planSource: 'seed',
    planGenerating: false,
    planError: null,

    // —— 顶栏独立 Tab · 历史提案（只读；事实源是服务端 audit_log）——
    topView: 'mission',        // mission | history | review
    historyItems: [],          // GET /missions 原始行（视图模型在 domain 层归一）
    historyTotal: 0,
    historyLoading: false,
    historyError: null,
    historyRounds: {},         // missionId → GET /missions/{id}/flows 原样缓存
    expandedHistoryId: null,

    // —— #7 顶栏独立 Tab · 待我处理（跨议题 Gate 审批收件箱）——
    pendingGates: [],          // GET /gates/pending 原始行
    pendingGatesTotal: 0,
    pendingGatesLoading: false,
    pendingGatesError: null,

    // —— #6 交付记录（只读；requirement_id 别名 + token 用量）——
    deliveryRecord: null,
    deliveryLoading: false,
    deliveryError: null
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
    // 专家议事生成中（D4 逐角色真实调用可能数分钟）：后续步骤一律不可进入。
    // 单点口径，组件只消费此 getter，避免各组件散落字符串比较。
    deliberationPending: (s) => s.deliberationStatus === 'loading',
    // 断点续跑可行性：上一轮未完成（failed / in_progress）且已定位 flow_id。
    flowCanResume: (s) => s.flowStatus === 'failed' && !!s.flowId,

    // —— 引擎派生（统一走纯函数，禁止组件自行计算，避免口径分叉）——
    activePlan: (s) => E.activePlan(s),
    doneCount: (s) => E.doneCount(s),
    allSettled: (s) => E.allSettled(s),
    overallPct: (s) => E.overallPct(s),
    achievement: (s) => E.achievement(s),
    // 结果交付页编排口径：走完 5 步后从 Step 4 子任务派生达成度/未完成项/产出物，
    // 与验收报告同源（本地引擎态 achievement/unfinished 仅服务 Stage 01–04 本地推进）。
    flowDelivery: (s) => FA.flowDeliveryView(s.flowSteps),
    planStats: (s) => E.planStats(s),
    unfinished: (s) => E.unfinished(s),
    gateImpact: (s) => E.gateImpact(s),
    fleetStats: (s) => E.fleetStats(s),
    autoTotal: () => E.AUTO_TOTAL,
    autoWaitGate: (s) => E.autoWaitGate(s),
    taskOf: (s) => (id) => E.taskOf(s, id),
    nextAutoAction: (s) => E.nextAction(s),

    // —— 只读事实（组件不得自行 import fixtures，arch.md §7.2）——
    // D4：仅当服务端明确返回 dynamic 结果才切源；fixtures 常量 / seed 基线逐字不动，
    // 组件与 engine.js 均无需改写（V8 与 engine.spec 的逐字断言继续成立）。
    discussion: (s) => (
      s.deliberationSource === 'dynamic' && Array.isArray(s.dynamicDiscussion) && s.dynamicDiscussion.length
        ? s.dynamicDiscussion
        : E.discussionOf()
    ),
    consensus: (s) => (
      s.deliberationSource === 'dynamic' && s.dynamicConsensus
        ? s.dynamicConsensus
        : E.consensusOf()
    ),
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
      // 专家议事生成中：后续步骤一律不可进入（含自动链与已解锁阶段的 goto 前跳）。
      // 回跳到 1–2、reset、toggle-auto 放行，用户可停留在议事页或重放。
      if (this.deliberationPending && (
        DELIBERATION_BLOCKED_ACTIONS.has(action) ||
        (action === 'goto' && Number(payload.id ?? payload.stage) > 2)
      )) {
        // 自动链每 tick 都会派发，静默拦截避免 toast 刷屏；UI 按钮已置灰。
        if (payload.source !== 'auto') {
          this.showToast('专家议事生成中，请等待完成后再进入后续步骤')
        }
        return { state: snapshot, logs: [], effects: { toast: null, focus: null, modal: null, runner: null } }
      }
      // 服务端推进在途：本地不得再乐观推进，否则连点 / 自动链会让本地 STEP
      // 领先服务端（服务端只推 1 步）。直接返回空操作，下个 tick 再试。
      if (action === 'advance' && this.advanceInFlight) {
        return { state: snapshot, logs: [], effects: { toast: null, focus: null, modal: null, runner: null } }
      }
      const r = E.applyAction(snapshot, action, payload)

      // 服务端驱动推进：advance 且已落库时，后端 /advance 是唯一写入方
      // （task_runtime + event_log + mission 标量 + audit）。本地 engine 仍即时
      // 落地供 UX，待后端返回再用权威结果覆盖，避免双写事件。
      const serverDriven = action === 'advance' && this.missionId != null

      // 1) state 落地（逐字段；clock / events 不在此列，由 store 独占）
      ENGINE_FIELDS.forEach((k) => { this[k] = r.state[k] })

      // 2) logs 统一 stamp 后追加（BR-08：clock 单调递增）—— 本地即时入列
      r.logs.forEach((l) => this.pushLog(l.kind, l.tx))
      // F05：已落库则后台按序将本批日志写后端（fire-and-forget，不阻塞 UI；
      // reset 会清空 missionId，故跳过以免把重置日志写进旧议题）
      // serverDriven 路径事件由后端 advance 写库，前端不重复 append。
      if (this.missionId != null && action !== 'reset' && !serverDriven) this.flushLogs(r.logs)

      // 3) 重放：事件流清空 + 时钟归位 + 09:02 初始 log（FR-11）
      if (action === 'reset') {
        this.clock = CLOCK_DEFAULT
        this.events = [stamp(1, CLOCK_DEFAULT, 'info', '议题已创建，等待召集专家')]
        this.missionId = null
        this.missionVersion = 0
        this.mission = null
        this.gateAudit = null
        this.stateSyncError = null
        this._stateSync = { pending: false, inFlight: false }
        this.error = null
        this.recoveryStatus = 'idle'
        this.advanceInFlight = false // 重放不继承上一议题的服务端推进在途标记
        this.flowStatus = 'idle'
        this.flowSteps = []
        this.flowRollbacks = []
        this.flowAcceptance = null
        this.flowFinalReport = null
        this.flowId = ''
        this.flowError = null
        // #6：交付记录属于上一议题的审计摘要，重放不继承。
        this.deliveryRecord = null
        this.deliveryError = null
        // D4：重放必须回到离线基线，不把上一议题的动态议事内容带进新会话。
        this.deliberationSource = 'fixture'
        this.deliberationStatus = 'idle'
        this.deliberationError = null
        this.deliberationProgress = null
        this.dynamicDiscussion = null
        this.dynamicConsensus = null
        // 计划来源重置：重放回到 PLAN_SEED 演示基线，不带上一议题的动态计划。
        this.planSource = 'seed'
        this.planGenerating = false
        this.planError = null
        this._stopDeliberationPoll()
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

      // 5) F03：状态推进回写服务端（fire-and-forget；reset 已清 missionId，不写旧议题）
      // serverDriven 路径标量由后端 /advance 一并写入，不再单独 PUT（避免覆盖后端并发写）。
      if (this.missionId != null && action !== 'reset' && !serverDriven) this.queueStateSync()

      // 6) 长期方案：confirm 派发把启用项 code 交后端幂等落 queued task_runtime，
      // 使刷新复原以服务端为事实源（fire-and-forget；失败仅 toast，不阻断本地推进）。
      if (action === 'confirm' && this.missionId != null) this.persistPlanConfirm()

      // 6.1) 进入 Stage 03 时按议题自动草拟计划（dry_run 规则草拟，不出网、瞬时）：
      // 计划项不再是固定 5 项种子，而是由「议题 + 议事共识」推导；用户可在
      // Stage 03 继续勾选/改派/增删，确认时才落库。离线（未落库）时保留
      // PLAN_SEED 基线，保持 Stage 01→05 全链路可离线跑通。
      if (action === 'compile' && this.missionId != null && this.planSource === 'seed') {
        this.generatePlan('dry_run')
      }

      // 7) 服务端驱动推进：拿后端权威 runtime / 标量覆盖本地乐观落地的结果。
      if (serverDriven) this.syncAdvance()

      return r
    },

    // 服务端驱动推进：后端 /advance 为唯一写入方；本地 engine 先即时落地，
    // 返回后用权威 task_runtimes / mission 覆盖。失败仅 toast 并保留本地结果
    // （离线可跑通），不动在途标记以外的任何状态。
    async syncAdvance() {
      if (this.advanceInFlight) return
      this.advanceInFlight = true
      const originId = this.missionId
      try {
        const out = await MissionRepository.advanceMission(originId)
        if (!out || typeof out !== 'object') throw new Error('后端推进无响应')
        // reset / 切换议题后旧请求返回不得污染新会话（FR-11）。
        if (this.missionId !== originId) return
        this._applyAdvanceResult(out)
      } catch (e) {
        if (this.missionId === originId) {
          this.showToast(`服务端推进未生效（已保留本地结果）：${e.message || '未知错误'}`)
        }
      } finally {
        this.advanceInFlight = false
      }
    },

    // 用后端 AdvanceResult 覆盖本地状态：
    //   · task_runtimes（带 code）→ tasks，这是进度事实源；
    //   · 仅推进相关标量 → execStep / gateOpen / gateDone / gateManual / verified；
    //   · advanced=false（verified/gate_open/completed）→ 回滚本地乐观推进。
    // 不覆盖：clock（后端 advance 不递增，覆盖会回退 BR-08 单调时钟）、
    // roles（后端是 JSONText 字符串，前端是数组）、stage/maxStage/topic/mission
    // （本地 UI 态，与推进无关）。missionVersion 需同步以维持 PUT 乐观锁。
    // 事件不替换：后端只回传主事件（warn 只入库不回传），本地乐观 log 含完整
    // warn 语义，双方内容同源（EXEC_STEPS），保留本地展示更完整；后端库为事实源。
    _applyAdvanceResult(out) {
      const m = out.mission || {}
      const setNum = (key, v) => { if (typeof v === 'number') this[key] = v }
      const setFlag = (key, v) => {
        if (typeof v === 'number') this[key] = v === 1
        else if (typeof v === 'boolean') this[key] = v
      }
      setNum('execStep', m.exec_step)
      setFlag('gateOpen', m.gate_open)
      setFlag('gateDone', m.gate_done)
      setFlag('gateManual', m.gate_manual)
      setFlag('verified', m.verified)
      setNum('missionVersion', m.version)

      if (Array.isArray(out.task_runtimes)) {
        const next = { ...(this.tasks || {}) }
        out.task_runtimes.forEach((t) => {
          if (!t.code) return
          next[t.code] = {
            status: t.status,
            progress: t.progress,
            note: t.note,
            out: t.out_count
          }
        })
        this.tasks = next
      }
    },

    persistPlanConfirm() {
      const codes = (this.plan || []).filter((p) => p.on).map((p) => p.id)
      // items 传**全量**计划（含未勾选项）：服务端据此 upsert plan_item
      // —— 落库的计划就是用户在 Stage 03 看到的最终计划，而非固定 5 项种子。
      const items = (this.plan || []).map((p) => ({
        code: p.id,
        title: p.title,
        type: p.type,
        deps: p.deps || [],
        dod: p.dod,
        level: p.level,
        agent: p.agent,
        fail_strategy: p.fail,
        is_parallel: p.parallel ? 1 : 0
      }))
      MissionRepository.confirmPlan(this.missionId, codes, items).catch((e) => {
        this.showToast(`计划派发未落库：${e.message || '未知错误'}`)
      })
    },

    // —— 计划按议题动态生成（Stage 03）——
    // 后端按「议题 + 议事共识」推导计划项：mode=dry_run 走不出网的规则草拟，
    // mode=live 经 runner → guard 唯一闸门调 LLM。生成结果替换本地 plan（引擎态），
    // 用户仍可勾选/改派/增删，确认时才落库。
    async generatePlan(mode = 'dry_run', approvalRef = '') {
      if (this.missionId == null) {
        this.planError = '议题尚未落库，请先在「提交议题」创建议题。'
        return null
      }
      this.planGenerating = true
      this.planError = null
      try {
        const out = await MissionRepository.generatePlan(this.missionId, {
          mode,
          ...(approvalRef ? { approval_ref: approvalRef } : {})
        })
        const tasks = Array.isArray(out?.tasks) ? out.tasks : []
        if (!tasks.length) {
          this.planError = '未能从议题与共识推导出计划项，仍保留当前计划。'
          return null
        }
        this.plan = tasks.map((t) => ({
          id: t.code,
          title: t.title,
          type: t.type,
          deps: Array.isArray(t.deps) ? t.deps.slice() : [],
          dod: t.dod,
          level: t.level,
          agent: t.agent,
          parallel: t.is_parallel === 1,
          fail: t.fail_strategy,
          on: true
        }))
        this.planSource = out.source === 'llm' ? 'llm' : 'rule'
        this.pushLog(
          'ok',
          `按议题生成计划：${this.plan.length} 项（来源：${this.planSource === 'llm' ? '真实生成' : '规则草拟'}）`
        )
        return this.plan
      } catch (e) {
        this.planError = `计划生成失败：${e.message || '未知错误'}`
        return null
      } finally {
        this.planGenerating = false
      }
    },

    // —— 展示层辅助 ——
    pushLog(kind, tx) {
      this.clock += 1
      const ev = stamp(this.events.length + 1, this.clock, kind, tx)
      // D4：本地即时事件也带真实时刻；落库后由服务端 created_at（UTC）覆盖。
      // tm 仍是 B08 模拟时钟（表 CHECK 只允许 HH:MM），只作逐字基线兜底。
      ev.at = new Date().toISOString()
      this.events.push(ev)
      return ev
    },
    // F05：单条事件落库（后端为事实源）。本地先即时入列，再写后端，
    // 成功回写后端权威 seq 与真实时刻，保证刷新对账不丢事件、不丢时间。
    async pushLogPersist(kind, tx) {
      const ev = this.pushLog(kind, tx)
      if (this.missionId == null) return ev
      try {
        const saved = await MissionRepository.appendEvent(this.missionId, { tm: ev.tm, kind, tx })
        ev.seq = saved.seq
        if (toUtcIso(saved.created_at)) ev.at = toUtcIso(saved.created_at)
      } catch (e) {
        this.showToast(`事件未保存：${e.message}`)
      }
      return ev
    },
    // F05：将一批日志按序写后端（与本地入列解耦，避免每个事件等网络才上屏）。
    // 仅回写 seq 与真实时刻，不改变本地展示顺序。
    async flushLogs(logs) {
      for (let i = 0; i < logs.length; i++) {
        const l = logs[i]
        const ev = this.events[this.events.length - logs.length + i]
        if (!ev) continue
        try {
          const saved = await MissionRepository.appendEvent(this.missionId, { tm: ev.tm, kind: l.kind, tx: l.tx })
          ev.seq = saved.seq
          const serverAt = toUtcIso(saved.created_at)
          if (serverAt) ev.at = serverAt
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

    // —— 顶栏独立 Tab · 历史提案 / 待我处理（只读端点，事实源为服务端审计）——
    setTopView(view) {
      this.topView = ['history', 'review'].includes(view) ? view : 'mission'
      if (this.topView === 'history' && !this.historyItems.length && !this.historyLoading) {
        this.loadMissionHistory()
      }
      // 收件箱是易变视图：审批后 gate_open 被清，故每次进入都重新拉取，
      // 不能像历史提案那样只在空态懒加载，否则会展示已处理的陈旧项。
      if (this.topView === 'review') {
        this.fetchPendingGates()
      }
    },
    // #7：跨议题待处理 Gate 收件箱（只读；gate_open==1 为服务端事实源）。
    async fetchPendingGates() {
      this.pendingGatesLoading = true
      this.pendingGatesError = null
      try {
        const data = await MissionRepository.getPendingGates()
        this.pendingGates = Array.isArray(data.items) ? data.items : []
        this.pendingGatesTotal = Number(data.total) || this.pendingGates.length
      } catch (e) {
        this.pendingGatesError = e.message || '加载待处理事项失败'
        this.pendingGates = []
        this.pendingGatesTotal = 0
      } finally {
        this.pendingGatesLoading = false
      }
    },
    // #6：拉取交付记录（requirement_id = mission.id 别名 + 已采集 token 用量）。
    async loadDeliveryRecord(id) {
      const target = id ?? this.missionId
      if (target == null) return
      this.deliveryLoading = true
      this.deliveryError = null
      try {
        const data = await MissionRepository.getDeliveryRecord(target)
        this.deliveryRecord = data || null
      } catch (e) {
        this.deliveryError = e.message || '加载交付记录失败'
        this.deliveryRecord = null
      } finally {
        this.deliveryLoading = false
      }
    },
    // #7：从收件箱进入某议题的 Gate 审批——复用当前议题的 GateModal。
    // 先切回工作区并复原该议题（服务端事实源），再打开 Gate 模态与审计轨迹。
    async openPendingGate(item) {
      const id = item && item.mission_id
      if (id == null) return
      this.topView = 'mission'
      this.flowPanelOpen = true
      this.syncMissionUrl(id)
      await this.resumeMission(id)
      await this.loadGateAudit(id)
      this.gateModalOpen = true
      this.gateFocusSeq += 1
    },
    async loadMissionHistory() {
      this.historyLoading = true
      this.historyError = null
      try {
        const data = await MissionRepository.listMissions({ limit: 50, offset: 0 })
        this.historyItems = Array.isArray(data.items) ? data.items : []
        this.historyTotal = Number(data.total) || this.historyItems.length
      } catch (e) {
        this.historyError = e.message || '加载历史提案失败'
        this.historyItems = []
        this.historyTotal = 0
      } finally {
        this.historyLoading = false
      }
    },
    async toggleHistoryRounds(id) {
      if (id == null) return
      if (this.expandedHistoryId === id) {
        this.expandedHistoryId = null
        return
      }
      this.expandedHistoryId = id
      if (this.historyRounds[id] != null) return
      try {
        const data = await MissionRepository.getMissionFlowRounds(id)
        this.historyRounds[id] = data || { source: 'none', total: 0, flows: [] }
      } catch (e) {
        this.historyRounds[id] = {
          source: 'error', total: 0, flows: [],
          error: e.message || '读取历史轮次失败'
        }
        this.showToast(`读取历史轮次失败：${e.message || '未知错误'}`)
      }
    },
    // 删除：服务端按审计/闸门记录自动分流——无记录物理删，有记录只追加归档审计。
    async deleteHistoryMission(id, mode = 'soft') {
      if (id == null) return false
      const hard = mode === 'hard'
      const tip = hard
        ? '确定删除该历史议题？\n\n该议题未编排、无审计与决策记录，将被物理删除，不可恢复。'
        : '确定删除该历史议题？\n\n该议题已有审计/决策记录，将只从列表移除；数据按 append-only 原样保留，直链仍可追溯。'
      if (!window.confirm(tip)) return false
      try {
        const out = await MissionRepository.deleteMission(id)
        if (this.expandedHistoryId === id) this.expandedHistoryId = null
        delete this.historyRounds[id]
        await this.loadMissionHistory()
        this.showToast(out?.mode === 'hard'
          ? '历史议题已物理删除'
          : '历史议题已移除（数据保留可追溯）')
        return true
      } catch (e) {
        this.showToast(`删除失败：${e.message || '未知错误'}`)
        return false
      }
    },
    async openHistoryMission(id) {
      if (id == null) return
      this.topView = 'mission'
      // 从历史列表进来要直接看到该提案的 5 步产物；resumeMission 会从审计复原。
      this.flowPanelOpen = true
      this.syncMissionUrl(id)
      await this.resumeMission(id)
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
            const saved = await MissionRepository.appendEvent(m.id, { tm: ev.tm, kind: ev.kind, tx: ev.tx })
            const serverAt = toUtcIso(saved.created_at)
            if (serverAt) ev.at = serverAt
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

    // ======================================================================
    // F03 · 状态回写服务端（PUT /missions/{id} + 乐观锁 version）
    // 合并写：14 步自动链每步 dispatch 都置 pending，但只发「最新一次状态」，
    // 且串行执行（inFlight 期间的新状态在 finally 续写），避免多个 PUT 携带
    // 同一 version 触发 409。回写失败不回滚状态机、不阻断 UI（design.md §3.2）。
    // 只回写 MissionUpdate 支持的标量字段；plan / tasks / seq 无后端列，见文末登记。
    // ======================================================================
    _statePayload() {
      return {
        version: this.missionVersion,
        stage: this.stage,
        max_stage: this.maxStage,
        clock: this.clock,
        exec_step: this.execStep,
        gate_open: this.gateOpen ? 1 : 0,
        gate_done: this.gateDone ? 1 : 0,
        gate_manual: this.gateManual ? 1 : 0,
        verified: this.verified ? 1 : 0,
        auto: this.auto ? 1 : 0,
        auto_running: this.autoRunning ? 1 : 0,
        auto_paused_by_gate: this.autoPausedByGate ? 1 : 0,
        auto_steps: this.autoSteps
      }
    },

    queueStateSync() {
      if (this.missionId == null) return
      this._stateSync.pending = true
      this._flushStateSync()
    },

    async _flushStateSync() {
      const sync = this._stateSync // 捕获引用：reset 换对象后，在途写不污染新会话
      if (sync.inFlight || !sync.pending) return
      sync.inFlight = true
      sync.pending = false
      const id = this.missionId
      try {
        const out = await MissionRepository.updateMission(id, this._statePayload())
        if (out && typeof out.version === 'number') {
          this.missionVersion = out.version
          this.mission = out
        }
        this.stateSyncError = null
      } catch (e) {
        const msg = e.message || '后端不可达'
        this.stateSyncError = msg
        this.pushLog('warn', `状态未同步：${msg}`)
        this.showToast(`状态未同步：${msg}`)
        // 409 版本冲突：只对齐 version，不用服务端状态覆盖本地进度（避免丢失用户操作）
        if (/版本冲突|409/.test(msg)) {
          try {
            const fresh = await MissionRepository.getMission(id)
            const v = fresh && fresh.mission && fresh.mission.version
            if (typeof v === 'number') this.missionVersion = v
          } catch { /* 对齐失败则保留原 version，下次 dispatch 再试 */ }
        }
      } finally {
        sync.inFlight = false
        if (sync.pending) this._flushStateSync()
      }
    },

    // F03：把服务端 reconcile 结果回填到引擎 state（后端 0/1 → 前端 boolean）。
    // 仅在刷新复原时调用；createMission 后的常规对账不覆盖用户本地计划。
    _applyServerState(data) {
      const m = data && data.mission
      if (!m) return
      const setNum = (key, v) => { if (typeof v === 'number') this[key] = v }
      const setFlag = (key, v) => {
        if (v === 0 || v === 1 || typeof v === 'boolean') this[key] = Boolean(v)
      }
      setNum('stage', m.stage)
      setNum('maxStage', m.max_stage)
      setNum('execStep', m.exec_step)
      setNum('clock', m.clock)
      setNum('autoSteps', m.auto_steps)
      setFlag('gateOpen', m.gate_open)
      setFlag('gateDone', m.gate_done)
      setFlag('gateManual', m.gate_manual)
      setFlag('verified', m.verified)
      setFlag('auto', m.auto)
      setFlag('autoRunning', m.auto_running)
      setFlag('autoPausedByGate', m.auto_paused_by_gate)
      if (m.topic != null) this.topic = m.topic
      if (m.budget != null) this.budget = m.budget
      if (m.deadline != null) this.deadline = m.deadline
      if (m.forbid != null) this.forbid = m.forbid || ''
      if (Array.isArray(m.roles)) this.roles = [...m.roles]

      // plan / tasks：后端有 plan_item / task_runtime 行才重组；新建议题尚未
      // 持久化这两张表，此时回落到 PLAN_SEED 基线 + 空 tasks，不伪造完成态。
      const pis = Array.isArray(data.plan_items) ? data.plan_items : []
      const trs = Array.isArray(data.task_runtimes) ? data.task_runtimes : []
      if (pis.length) {
        const codeById = Object.fromEntries(pis.map((p) => [p.id, p.code]))
        // 「已派发」= 服务端存在 task_runtime 行的计划项（confirm 只为确认项建行）。
        // plan_item.is_on 在建题时恒为全 1、且 confirm 不会改写它，无法区分
        // 「用户只勾了 P4」与「全选 5 项」；故 on 以派发集合为准，仅在尚未派发
        // （新建未确认）时回落到 is_on，避免把未派发项算进进度分母。
        const dispatched = new Set(
          trs.map((t) => codeById[t.plan_item_id]).filter(Boolean)
        )
        this.plan = pis.map((p) => ({
          id: p.code,
          title: p.title,
          type: p.type,
          deps: Array.isArray(p.deps) ? p.deps.slice() : [],
          dod: p.dod,
          level: p.level,
          agent: p.agent,
          parallel: p.is_parallel === 1,
          fail: p.fail_strategy,
          on: dispatched.size ? dispatched.has(p.code) : p.is_on === 1
        }))
        this.tasks = Object.fromEntries(
          trs.filter((t) => codeById[t.plan_item_id]).map((t) => [
            codeById[t.plan_item_id],
            {
              status: t.status,
              progress: t.progress,
              note: t.note || '',
              out: t.out_count
            }
          ])
        )
        // 兜底：confirm 的派发初始化（queued）不落库（task_runtime 仅真实执行分支写入），
        // 刷新复原时启用中的计划项可能没有 runtime——不补会导致 advance 的 applyWrite
        // 因缺 runtime 全部跳过，出现「STEP 照走、进度恒 0%」的死状态。
        this.plan.forEach((p) => {
          if (p.on && !this.tasks[p.id]) {
            this.tasks[p.id] = { status: 'queued', progress: 0, note: '等待主 Agent 派发', out: 0 }
          }
        })
      } else {
        this.plan = clonePlan()
        this.tasks = {}
      }

      this.mission = m
      this.missionId = m.id
      this.missionVersion = m.version
      this.gateModalOpen = this.gateOpen && !this.gateDone
      // 计划来源 = 服务端 plan_item（可能是按议题动态生成的，不再是固定 5 项种子）
      this.planSource = pis.length ? 'server' : 'seed'
    },

    // B07：拉齐对账（服务端为事实源，不落 localStorage 快照）
    // hydrate=true 时把服务端状态回填引擎 state，**仅用于刷新复原**；
    // createMission 后的常规对账不覆盖用户本地计划 / 任务状态。
    async reconcile(id, hydrate = false) {
      try {
        const data = await MissionRepository.getMission(id)
        this.missionId = data.mission.id
        this.mission = data.mission
        this.missionVersion = data.mission.version
        const incoming = (data.event_logs || []).map((e) => ({
          seq: e.seq, tm: e.tm, kind: e.kind, tx: e.tx,
          at: toUtcIso(e.created_at) // 服务端记录的真实时刻（UTC ISO，含日期）
        }))
        const bySeq = new Map(this.events.map((e) => [e.seq, e]))
        incoming.forEach((e) => {
          const local = bySeq.get(e.seq)
          if (local) {
            // 本地草稿事件落库后也有 created_at：补齐真实时刻，刷新即一致。
            if (!local.at && e.at) local.at = e.at
          } else {
            this.events.push(e)
            bySeq.set(e.seq, e)
          }
        })
        this.events.sort((a, b) => a.seq - b.seq)
        if (hydrate) this._applyServerState(data)
        return data
      } catch (e) {
        this.error = e.message || '对账失败'
        return null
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

    // 切换议题 / 该议题无编排产物时清空，避免残留上一议题的 5 步内容。
    // flowPanelOpen 不清：从历史列表进来时希望在原面板里直接看到新议题。
    _clearFlowState() {
      this.flowSteps = []
      this.flowRollbacks = []
      this.flowAcceptance = null
      this.flowFinalReport = null
      this.flowId = ''
      this.flowStatus = 'idle'
      this.flowError = null
    },

    // F03：从服务端重组状态（loading / error / empty / ready 四态）
    async resumeMission(id) {
      if (!id) { this.recoveryStatus = 'empty'; return }
      this._clearFlowState()
      this.recoveryStatus = 'loading'
      this.error = null
      try {
        const m = await MissionRepository.getMission(id)
        if (!m || !m.mission) { this.recoveryStatus = 'empty'; return }
        // hydrate=true：把服务端标量状态与可用的 plan/tasks 回填引擎 state，
        // 修复「刷新后回到 Stage 01」的 F03 核心待补项（A-PLAN.md:690）。
        await this.reconcile(id, true)
        this.recoveryStatus = 'ready'
        // 复原完成后刷新审计轨迹；hydrate 若在别处清空 gateAudit，这里也能补回。
        await this.loadGateAudit(id)
        // D4：刷新后从服务端取回动态议事，避免 Stage 02 / 05 回落到旧剧本。
        await this.loadDeliberation(id)
        // 5 步 Agent 编排：从 append-only 审计复原最近一轮产物。
        await this.loadMissionFlow(id)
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
    // Mission Control · 5 步 Agent 编排
    // 票据复用 D4 议事专用授权；每步真实调用经服务端 guard.check() 唯一闸门。
    // 产物只写服务端 audit_log（append-only），前端不持有任何密钥。
    // ======================================================================
    toggleFlowPanel() {
      this.flowPanelOpen = !this.flowPanelOpen
    },

    // 断点续跑可行性：上一轮未完成（failed / in_progress）且已定位 flow_id。
    // 票据签发：议事票（必需）+ 执行票（live 必需，Step4 真派发经 guard execution 分支）。
    // 续跑同样要新票——旧票一轮一次性（TTL 600s），失败轮次也已写 consumed。
    async _grantFlowTickets(mode) {
      const grant = await MissionRepository.authorizeDeliberation(this.missionId, this.roles)
      if (!grant || !grant.approval_ref) throw new Error('议事授权未签发')
      // dry_run 下 guard 直接放行，不签票也不出域。
      let execGrant = null
      if (mode === 'live') {
        execGrant = await MissionRepository.authorizeExecution(this.missionId, [])
        if (!execGrant || !execGrant.approval_ref) throw new Error('执行授权未签发')
      }
      return { grant, execGrant }
    },

    async runMissionFlow(mode = 'dry_run', { resume = false, restartFrom = 0, retryTasks = [], rollbackReason = '' } = {}) {
      if (this.flowStatus === 'loading') return
      if (this.missionId == null) {
        this.showToast('议题未落库，无法运行 5 步编排')
        return
      }
      this.flowStatus = 'loading'
      this.flowError = null
      this.flowMode = mode
      this.flowSteps = []
      this.flowRollbacks = []
      this.flowAcceptance = null
      this.flowFinalReport = null
      try {
        const { grant, execGrant } = await this._grantFlowTickets(mode)
        const out = await MissionRepository.runMissionFlow(this.missionId, {
          approvalRef: grant.approval_ref,
          executionApprovalRef: execGrant?.approval_ref || '',
          mode,
          topic: this.topic,
          resume,
          flowId: resume ? this.flowId : '',
          restartFrom,
          retryTasks,
          rollbackReason
        })
        if (!out) throw new Error('编排服务无响应')
        this._applyFlowResult(out)
        if (out.status !== 'completed') {
          throw new Error(out.reason || `编排在第 ${out.steps_done} 步中止`)
        }
        this.pushLog(
          'ok',
          resume
            ? `5 步 Agent 编排断点续跑完成（${mode === 'live' ? '真实接口' : '本地演练'}）`
            : `5 步 Agent 编排完成（${mode === 'live' ? '真实接口' : '本地演练'}）`
        )
      } catch (e) {
        this.flowStatus = 'failed'
        this.flowError = e.message || '编排失败'
        this.showToast(`5 步编排未跑完：${this.flowError}`)
      }
    },

    // 断点续跑：从上次中断处接着跑，已完成步骤与已成功子任务不重复调用。
    async resumeMissionFlow(mode = 'dry_run') {
      if (!this.flowCanResume) {
        this.showToast('没有可续跑的未完成编排轮次')
        return
      }
      await this.runMissionFlow(mode, { resume: true })
    },

    // 任务级失败重跑：只重派发指定子任务，其余已成功子任务复用；
    // Step 4 产物作废、Step 5 验收级联重跑（验收依赖派发结果）。
    async retryFlowTask(code, mode = 'dry_run') {
      if (this.flowStatus === 'loading') return
      if (this.missionId == null) {
        this.showToast('议题未落库，无法重跑子任务')
        return
      }
      if (!this.flowId) {
        this.showToast('没有可重跑的编排轮次')
        return
      }
      await this.runMissionFlow(mode, { resume: true, retryTasks: [code] })
    },

    // 单阶段重跑：作废第 N 步及其后续步骤的产物，复用第 1..N-1 步，从第 N 步重跑。
    // 第 N 步是后一步的输入，只重跑它而不重跑后续会产生前后不一致的产物，
    // 故语义上必须级联到第 5 步（这是唯一自洽的口径）。
    async restartFlowStep(stepNo, mode = 'dry_run') {
      if (this.flowStatus === 'loading') return
      if (this.missionId == null) {
        this.showToast('议题未落库，无法重跑编排阶段')
        return
      }
      if (!this.flowId) {
        this.showToast('没有可重跑的编排轮次')
        return
      }
      await this.runMissionFlow(mode, { resume: true, restartFrom: stepNo })
    },

    // 退回复跑（T3）：业务语义入口，底层复用 restart_from 级联重跑，不另起引擎路径。
    // 原因只写服务端 append-only 审计，绝不进入 LLM prompt（后端 run() 层隔离）。
    async rollbackFlowStep(stepNo, reason, mode = 'dry_run') {
      if (this.flowStatus === 'loading') return
      if (this.missionId == null) { this.showToast('议题未落库，无法退回重做'); return }
      if (!this.flowId) { this.showToast('没有可退回的编排轮次'); return }
      const why = String(reason || '').trim()
      if (!why) { this.showToast('请填写退回原因（将写入审计）'); return }
      await this.runMissionFlow(mode, {
        resume: true, restartFrom: stepNo, rollbackReason: why
      })
    },

    _applyFlowResult(out) {
      this.flowId = out.flow_id || ''
      this.flowSteps = Array.isArray(out.steps) ? out.steps : []
      this.flowRollbacks = Array.isArray(out.rollbacks) ? out.rollbacks : []
      // 机检证据：run() 直接给 acceptance；read() 从 verdict.acceptance 复原。
      this.flowAcceptance = out.acceptance || (out.verdict && out.verdict.acceptance) || null
      this.flowFinalReport = out.final_report || null
      this.flowStatus = out.status === 'completed' ? 'ready' : 'failed'
      this.flowError = out.reason || null
    },

    async loadMissionFlow(id) {
      const token = ++flowLoadToken
      try {
        const out = await MissionRepository.getMissionFlow(id)
        // 期间用户切到了别的议题：丢弃这次响应，不覆盖新议题状态。
        if (token !== flowLoadToken) return
        if (!out || out.source === 'none') {
          // 该议题没跑过编排：必须清空，否则面板继续显示上一议题的产物。
          this._clearFlowState()
          return
        }
        this._applyFlowResult({
          flow_id: out.flow_id,
          steps: out.steps,
          rollbacks: out.rollbacks,
          verdict: out.verdict,
          final_report: out.final_report,
          status: out.status === 'in_progress' ? 'failed' : out.status,
          reason: out.reason
        })
      } catch (e) {
        if (token !== flowLoadToken) return
        // 编排产物是附加展示，复原失败不阻断主流程。
        this.flowError = e.message || '编排产物读取失败'
      }
    },

    // ======================================================================
    // D4 · 动态议事（Joe 2026-11-15 四项签字 + 鉴权 ①–③ 签字后实施，ADR §4）
    // Stage 01「召集专家议事」入口：先推进纯前端状态机（离线可用），再显式
    // 授权一次并逐角色调用真实服务；任一环失败一律回落 fixtures 离线基线。
    // ======================================================================
    async startDeliberation() {
      if (!this.canStart || this.verified) return
      this.dispatch('start')
      // 议题尚未落库时补一次 B07 创建：动态议事必须以服务端 mission 为事实源。
      if (this.missionId == null) await this.createMission()
      if (this.missionId == null) {
        // createMission 吞掉网络错误只留 this.error；回落提示须带出真实原因，
        // 否则用户只看到「议题未落库」，无法判断是断网还是未开闸。
        this._fallbackDeliberation(this.error || '议题未落库，使用离线基线')
        return
      }
      this.deliberationStatus = 'loading'
      this.deliberationError = null
      this.deliberationProgress = null
      try {
        const grant = await MissionRepository.authorizeDeliberation(this.missionId, this.roles)
        if (!grant || !grant.approval_ref) throw new Error('议事授权未签发')
        const out = await MissionRepository.requestDeliberation(this.missionId, {
          approval_ref: grant.approval_ref,
          roles: this.roles,
          mode: 'live'
        })
        if (!out || out.source !== 'dynamic' ||
            !Array.isArray(out.discussion) || !out.discussion.length || !out.consensus) {
          throw new Error((out && out.reason) || '动态议事未生成')
        }
        this.dynamicDiscussion = out.discussion
        this.dynamicConsensus = out.consensus
        this.deliberationSource = 'dynamic'
        this.deliberationStatus = 'ready'
        this.deliberationProgress = null
        this._stopDeliberationPoll()
        await this.pushLogPersist('ok', `动态议事已生成：${out.discussion.length} 位角色（真实服务）`)
      } catch (e) {
        this._fallbackDeliberation(e.message || '动态议事不可用')
      }
    },

    _fallbackDeliberation(msg) {
      this._stopDeliberationPoll()
      this.deliberationProgress = null
      this.dynamicDiscussion = null
      this.dynamicConsensus = null
      this.deliberationSource = 'fixture'
      this.deliberationStatus = 'fallback'
      this.deliberationError = msg
      this.pushLog('warn', `动态议事回落离线基线：${msg}`)
      this.showToast(`动态议事不可用，已使用离线基线：${msg}`)
    },

    // 刷新复原 / 常规对账：服务端无动态段时明确回落到逐字基线；若服务端报
    // 「生成中」，则保持 loading 并启动有限轮询，生成完成后本页自动切源。
    async loadDeliberation(id) {
      const target = id ?? this.missionId
      if (target == null) return
      try {
        const out = await MissionRepository.getDeliberation(target)
        if (out && out.source === 'dynamic' && Array.isArray(out.discussion) &&
            out.discussion.length && out.consensus) {
          this.dynamicDiscussion = out.discussion
          this.dynamicConsensus = out.consensus
          this.deliberationSource = 'dynamic'
          this.deliberationStatus = 'ready'
          this.deliberationError = null
          this.deliberationProgress = null
          this._stopDeliberationPoll()
        } else {
          this.dynamicDiscussion = null
          this.dynamicConsensus = null
          this.deliberationSource = 'fixture'
          if (out && out.in_progress) {
            this.deliberationStatus = 'loading'
            this.deliberationProgress = out.progress || null
            this._startDeliberationPoll(target)
          } else {
            this.deliberationProgress = null
            this._stopDeliberationPoll()
          }
        }
      } catch {
        // 读取失败保持当前态：后端短暂不可达时不擦掉已生成的动态内容。
      }
    },

    // 有限轮询：仅由 loadDeliberation 在服务端明确报「在途」时启动。
    _startDeliberationPoll(id) {
      if (deliberationPoll) return
      deliberationPollTicks = 0
      const tick = async () => {
        deliberationPollTicks += 1
        if (deliberationPollTicks > DELIBERATION_POLL_MAX_TICKS) {
          this._stopDeliberationPoll()
          if (this.deliberationStatus === 'loading') {
            this.deliberationStatus = 'fallback'
            this.deliberationError = '生成未在预期时间内完成，请刷新页面重试'
          }
          return
        }
        try {
          const out = await MissionRepository.getDeliberation(id)
          if (out && out.source === 'dynamic' && Array.isArray(out.discussion) &&
              out.discussion.length && out.consensus) {
            this.dynamicDiscussion = out.discussion
            this.dynamicConsensus = out.consensus
            this.deliberationSource = 'dynamic'
            this.deliberationStatus = 'ready'
            this.deliberationError = null
            this.deliberationProgress = null
            this._stopDeliberationPoll()
          } else if (out && out.in_progress) {
            this.deliberationProgress = out.progress || null
          } else {
            this.deliberationProgress = null
            this._stopDeliberationPoll()
            if (this.deliberationStatus === 'loading') this.deliberationStatus = 'idle'
          }
        } catch {
          // 单次读取失败不打断轮询，下一轮继续。
        }
      }
      deliberationPoll = setInterval(tick, DELIBERATION_POLL_INTERVAL)
    },

    _stopDeliberationPoll() {
      if (deliberationPoll) {
        clearInterval(deliberationPoll)
        deliberationPoll = null
      }
    },

    // ======================================================================
    // F04 · Gate 2 授权撤销（B10 解封后接线，见 docs/usability-test-f04-gate2.md §13）
    // 前端状态机同步生效，B09 写库为追加动作：不产生对外副作用，B10 live
    // 的 guard 校验不受影响；写库失败不回滚状态机，避免 UI 抖动。
    // ======================================================================
    async revokeGate() {
      if (this.gateRevoking) return
      // dispatch 同步置 gateDone=false / gateOpen=true，撤销按钮随之消失（天然防重）；
      // 即使后端不可达，纯前端链路仍可独立撤销（design.md §3.2 降级口径）。
      this.dispatch('revoke-gate')
      const id = this.missionId
      if (id == null) {
        this.gateAudit = null
        return
      }
      this.gateRevoking = true
      try {
        const out = await MissionRepository.postGateDecision(id, 'revoked', {
          reason: '用户撤销 Gate 2 授权'
        })
        if (!out || !out.mission) {
          // 离线夹具 / 空响应：不假装已留痕，保持审计空态
          this.gateAudit = null
          return
        }
        // 服务端为事实源：同步 gate_done=0 / gate_open=1 的权威版本，
        // 只更新 v2 字段，不反向回写引擎 state（避免与状态机分叉）。
        this.mission = out.mission
        // decide_gate 不递增 mission.version；状态回写可能与本动作并发，
        // 取较大值避免把已推进的 version 回退，导致后续 PUT 全部 409。
        if (typeof out.mission.version === 'number') {
          this.missionVersion = Math.max(this.missionVersion, out.mission.version)
        }
        await this.loadGateAudit(id) // 轨迹末端变 revoked，刷新后仍可见（F04 任务 7）
      } catch (e) {
        const msg = e.message || '后端不可达'
        this.gateAudit = null
        this.pushLog('warn', `撤销未写入审计：${msg}`)
        this.showToast(`撤销未写入审计：${msg}`)
      } finally {
        this.gateRevoking = false
      }
    }
  }
})
