// ============================================================================
// engine.js —— 状态迁移纯函数（arch.md §4/§5.2/§5.3；prd.md FR-01..13；A-PLAN T04）。
//
// 红线（不得违反）：
//  · 不 import Vue / Pinia / 组件；不调用 setTimeout；不弹 toast（BR-10 / arch.md §6）。
//  · 单一动作入口 applyAction，人工与自动共用同一实现（BR-09）。
//  · 返回契约恒为 { state, logs:[{kind,tx}], effects:{toast,focus,modal,runner} }
//    （arch.md §4，字段名 openGate/closeGate 一律不用）。
//  · gateDone=false 时 external 任务不得被置 done，日志不得出现「发布完成」
//    （FR-13 / BR-13 / design.md R12，状态层 + 日志层双重拦截）。
//
// 展示层不在此处：log 的时间戳 / seq 由 store 统一 stamp() 后追加。
//
// 防御性兜底的唯一入口是 state.snapshotState（applyAction 第一行即调用）：
// 它已把 roles / plan / p.deps / tasks 补齐并深拷贝，createInitialState() 保证
// 其余字段恒存在，EXEC_STEPS 每步均带 writes。因此本模块内不再重复
// (s.plan || []) 一类的短路兜底 —— 那些右操作数在正常契约下不可达，
// 只会在 V8 分支覆盖里留下永远打不中的死分支。残缺输入的健壮性处理集中在
// snapshotState 一处，勿在 getters / action 分支里逐处补 || 造成设计债。
// ============================================================================
import {
  EXEC_STEPS, PLAN_SEED, DISCUSSION, CONSENSUS
} from './fixtures.js'
import {
  AGENTS, TYPES, LEVELS, STANCES, agentName, typeName, levelName, stanceName
} from './registry.js'
import { createInitialState, snapshotState, clonePlan } from './state.js'

// —— 状态 / 权限 / 立场的展示元信息（design.md §6 状态视觉映射）——
// kind 对应 StatusBadge 的语义色；label 是「不只靠颜色」的文字信号。
export const STATUS_META = {
  queued: { label: '待派发', kind: 'info' },
  assigned: { label: '已派发', kind: 'info' },
  running: { label: '执行中', kind: 'warn' },
  review: { label: '待授权', kind: 'warn', shield: true },
  blocked: { label: '阻塞', kind: 'bad' },
  done: { label: '完成', kind: 'ok', check: true },
  escalated: { label: '转人工', kind: 'info' }
}
export const LEVEL_META = {
  read: { label: '只读', hint: '无外部副作用', kind: 'ok', shield: false },
  sandbox: { label: '沙箱可写', hint: '仅生成本地产物', kind: 'warn', shield: false },
  external: { label: '外部副作用', hint: '发布 / 通知 / 写库，须人工授权', kind: 'bad', shield: true }
}
export const STANCE_META = {
  support: { kind: 'ok' }, against: { kind: 'bad' },
  cond: { kind: 'warn' }, close: { kind: 'info' }
}
export const AGENT_ORDER = AGENTS.map((a) => a.id) // research/eng/legal/content/data

// —— 14 步自动链真实时序（prd.md §2.6 v0.2 修正，禁止按 3/8/3 分组顺序误读）——
// start → compile → confirm → advance×6 → approve → advance×2 → to-deliver → verify
// 第 6 次 advance 写入 EXEC_STEPS[5] 打开 Gate 2，此时必须先 approve 才能继续后 2 次推进。
export const AUTO_SEQUENCE = [
  'start', 'compile', 'confirm',
  'advance', 'advance', 'advance', 'advance', 'advance', 'advance',
  'approve',
  'advance', 'advance',
  'to-deliver', 'verify'
]
export const AUTO_TOTAL = 3 + EXEC_STEPS.length + 3 // 14

// 验收后禁止的推进类动作（BR-11）：reset / goto / back-exec / toggle-auto 仍可用。
const ADVANCE_ACTIONS = new Set([
  'start', 'compile', 'confirm', 'advance', 'to-deliver', 'verify',
  'approve', 'reject', 'gate-cancel', 'reopen-gate',
  'retry', 'reassign', 'escalate', 'add-plan', 'remove-plan',
  'toggle-plan', 'cycle-agent', 'hold-at-gate'
])

const EMPTY_EFFECTS = () => ({ toast: null, focus: null, modal: null, runner: null })
const ok = (state, logs = [], effects = {}) => ({
  state,
  logs,
  effects: { ...EMPTY_EFFECTS(), ...effects }
})

// —— 自适应执行写入（部分确认计划时）——
// EXEC_STEPS 的 writes 按 P1..P5 硬编码。当用户在「计划确认」只勾选部分项时，
// 多数写入落到未启用项被 applyWrite 的 BR-02 守卫跳过，出现「STEP 在走、
// 任务进度恒 0%」的死状态。全选时返回 null，调用方走原脚本（FR-05 基线逐字不变）；
// 部分确认时按启用任务生成单调递进的进度阶梯，保证每步（step1..7）都有真实进展，
// step6 保留 Gate 2（external→review），step7 收尾完成（仍受 applyWrite 的 gate 拦截）。
const ADAPTIVE_LADDER = [12, 28, 45, 60, 75, 88] // step1..step6 进度锚点
// 原剧本 8 步涉及的全部 code —— 「全选」判定的基准集（issue 级一致性）。
const SCRIPT_CODES = new Set(
  EXEC_STEPS.flatMap((st) => Object.keys(st.writes))
)
// 汇总步（step8）无写入，不参与「每步都有命中」的判定。
const SCRIPT_STEPS = EXEC_STEPS.slice(0, -1)

// 原剧本是否适用于当前已派发任务集合：
// ① 已派发任务不得超出原剧本 code 集（P6+ 等新增项原剧本不会写它们）；
// ② 原剧本每一步（除汇总步）都必须有写入命中已派发任务，否则该步完全落空。
function scriptApplies(enabledCodes) {
  if (enabledCodes.size === 0) return true
  for (const c of enabledCodes) if (!SCRIPT_CODES.has(c)) return false
  return SCRIPT_STEPS.every((st) => Object.keys(st.writes).some((c) => enabledCodes.has(c)))
}

export function resolveWrites(s, stepNo) {
  const enabled = activePlan(s)
  if (enabled.length === 0) return null
  // 全选判定按**议题级**一致性：原剧本是为 P1–P5 编排的 8 步叙事，只有它完整
  // 适用时整个 8 步才走原剧本（FR-05 基线逐字不变）；动态裁剪（只剩 1 项）或
  // 新增项（P6+）则全程自适应，避免「部分步完全落空 → STEP 在走、任务不动」。
  // 逐步判定会让不同步走不同路径，导致进度忽高忽低（如 done100 又退回 running45）。
  const enabledCodes = new Set(enabled.map((p) => p.id))
  if (scriptApplies(enabledCodes)) return null
  const writes = {}
  if (stepNo >= EXEC_STEPS.length) return writes // 汇总步无写入
  if (stepNo === 7) {
    enabled.forEach((p) => { writes[p.id] = ['done', 100] })
    return writes
  }
  const progress = ADAPTIVE_LADDER[stepNo - 1]
  enabled.forEach((p) => {
    writes[p.id] = stepNo === 6 && p.level === 'external'
      ? ['review', 80]
      : ['running', progress]
  })
  return writes
}

// 自适应路径的事件文案：只引用本议题真实启用的任务。
// 原剧本 EXEC_STEPS[].tx 逐字提到 P1–P5（「5 项任务」「P3 阻塞」「P5 发布完成」），
// 动态裁剪后这些任务不存在，事件流会变成别的议题的记录甚至虚报发布完成。
function adaptiveLog(stepNo, enabled, tasks) {
  const codes = enabled.map((p) => p.id)
  const label = codes.join('、')
  const snapshot = codes.map((c) => {
    const t = tasks[c]
    return `${c} ${t?.status ?? 'queued'} ${t?.progress ?? 0}%`
  }).join('；')
  if (stepNo >= 8) {
    return { kind: 'info', tx: `主 Agent 汇总执行结果：本议题 ${codes.length} 项任务（${label}）` }
  }
  if (stepNo === 6) {
    return { kind: 'gate', tx: `Gate 2 人工授权关口：${label} 阶段产出待确认` }
  }
  if (stepNo === 7) {
    const done = codes.filter((c) => tasks[c]?.status === 'done').length
    return {
      kind: done === codes.length ? 'ok' : 'info',
      tx: `本议题 ${done}/${codes.length} 项任务收敛完成（${label}）`
    }
  }
  if (stepNo === 1) {
    return { kind: 'info', tx: `主 Agent 已按能力注册表路由 ${codes.length} 项任务（${label}），开始执行` }
  }
  return { kind: 'info', tx: `主 Agent 推进 ${label}：${snapshot}` }
}

// —— 派生 getters（原型同名函数，arch.md §5.1）——
export const activePlan = (s) => s.plan.filter((p) => p.on)
export const taskOf = (s, id) => s.tasks[id] || null

export function doneCount(s) {
  // BR-05：escalated 计入「收敛」但不计入达成度分子，此处只数 done。
  return activePlan(s).filter((p) => taskOf(s, p.id)?.status === 'done').length
}

export function allSettled(s) {
  const list = activePlan(s)
  if (list.length === 0) return false
  return list.every((p) => ['done', 'escalated'].includes(taskOf(s, p.id)?.status))
}

export function overallPct(s) {
  // FR-05：所有保留任务 progress 的算术平均后四舍五入。
  const list = activePlan(s)
  if (list.length === 0) return 0
  const sum = list.reduce((acc, p) => acc + (taskOf(s, p.id)?.progress || 0), 0)
  return Math.round(sum / list.length)
}

export function achievement(s) {
  // FR-08：round(done 数 / 保留任务数 × 100)
  const list = activePlan(s)
  if (list.length === 0) return 0
  return Math.round((doneCount(s) / list.length) * 100)
}

export function planStats(s) {
  // FR-04 统计行四个数字：项任务 / 类任务类型 / 项带依赖 / 项需人工授权
  const list = activePlan(s)
  return {
    tasks: list.length,
    types: new Set(list.map((p) => p.type)).size,
    deps: list.filter((p) => p.deps.length > 0).length,
    gates: list.filter((p) => p.level === 'external').length
  }
}

export function unfinished(s) {
  // FR-08：未完成项 = 保留任务中非 done（含 escalated）
  return activePlan(s).filter((p) => taskOf(s, p.id)?.status !== 'done')
}

export function gateImpact(s) {
  // FR-06 Gate 2 弹层 5 行影响信息。v1 仅一个 external 任务（P5，BR-13）。
  const p5 = s.plan.find((p) => p.level === 'external' && p.on) || null
  if (!p5) return null
  const dep = p5.deps.map((id) => {
    const t = taskOf(s, id)
    return { id, title: s.plan.find((p) => p.id === id)?.title || id,
      status: t?.status || 'queued' }
  })
  return {
    id: p5.id,
    task: `${p5.id} ${p5.title}`,
    level: levelName(p5.level),
    levelHint: LEVEL_META[p5.level].hint,
    scope: '对外发布页面，可被公开访问',
    dod: p5.dod,
    deps: dep,
    depsText: dep.length ? dep.map((d) => `${d.id} ${d.title.split(' ')[0]} · ${d.status}`).join('；') : '无依赖'
  }
}

export function fleetStats(s) {
  // FR-09：主 Agent 状态 + 5 子 Agent 卡 + 在线数。
  const list = activePlan(s)
  let master = '待接收计划'
  if (s.verified || s.stage === 5) master = '汇总完成'
  else if (s.gateOpen) master = '等待审批'
  else if (s.stage === 4) master = '编排执行中'

  const agents = AGENTS.map((a) => {
    const owned = list.filter((p) => p.agent === a.id)
    const runtimes = owned.map((p) => taskOf(s, p.id)).filter(Boolean)
    const current = owned.find((p) =>
      ['running', 'review', 'blocked'].includes(taskOf(s, p.id)?.status)) || null
    const avg = runtimes.length
      ? Math.round(runtimes.reduce((acc, t) => acc + t.progress, 0) / runtimes.length)
      : 0
    const outs = runtimes.reduce((acc, t) => acc + (t.out || 0), 0)
    return {
      id: a.id, name: a.name, color: a.color, cap: a.cap,
      taskCount: owned.length,
      current: current ? `${current.id} ${current.title}` : '—',
      avgPct: avg, outs,
      online: runtimes.some((t) => ['running', 'review', 'blocked'].includes(t.status))
    }
  })
  return { master, taskCount: list.length, agents, online: agents.filter((a) => a.online).length }
}

// —— nextAction：按 autoSteps 索引产出 14 步序列中的下一个动作 ——
// 纯索引驱动，保证「14 步可离线回归」（arch.md §5.3 可测性红线）；
// 从保留步数续跑时天然对齐，不因暂停/拒绝而错位。
export function nextAction(s) {
  if (s.verified || s.autoSteps >= AUTO_TOTAL) return null
  return AUTO_SEQUENCE[s.autoSteps]
}

// gateManual=true 且到达 Gate 2 → runner 暂停等人工授权（FR-10）
export const autoWaitGate = (s) => Boolean(s.gateManual && s.gateOpen && !s.gateDone)

// —— 内部小工具 ——
function unlock(s, n) {
  s.stage = n
  s.maxStage = Math.max(s.maxStage, n)
}
const log = (kind, tx) => ({ kind, tx })

function noteFor(status) {
  return ({
    queued: '等待主 Agent 派发', assigned: '已派发', running: '执行中',
    review: '等待人工授权', blocked: '阻塞，等待处置', done: '已完成',
    escalated: '已转人工，记为未完成项'
  })[status]
}

// 日志层拦截（FR-13 / design.md §6 日志层 / prd.md §2.5 白名单例外）：
// gateDone=false 或 external 任务已 escalated 时，任何含「发布完成」的日志
// 一律替换为「未获授权，跳过发布」且降级为 warn，禁止用户误以为副作用已发生。
function sanitizeLogs(logs, s) {
  const p5 = s.plan.find((p) => p.on && p.level === 'external')
  const blocked = !s.gateDone || (p5 && taskOf(s, p5.id)?.status === 'escalated')
  if (!blocked) return logs
  return logs.map((l) =>
    l.tx.includes('发布完成')
      ? { kind: 'warn', tx: l.tx.replace('P5 发布完成', 'P5 未获授权，跳过发布') }
      : l
  )
}

function applyWrite(s, id, status, progress, logs) {
  const p = s.plan.find((x) => x.id === id)
  const t = taskOf(s, id)
  if (!p || !p.on || !t) return // BR-02：on=false 不参与任何回写
  if (t.status === 'escalated') {
    // BR-06 / FR-05：escalated 拒绝后续自动推进
    logs.push(log('warn', `${id} 已转人工接管，主 Agent 不再自动推进`))
    return
  }
  if (p.level === 'external' && !s.gateDone && status === 'done') {
    // FR-13：仅跳过该任务的 upd 项，STEP 照常推进、其余任务正常回写
    logs.push(log('warn', '未获授权的外部动作不得标记完成'))
    return
  }
  // 进度单调：已完成的务不接受倒退回写（否则会出现 done100 又变 running45）。
  if (t.status === 'done' && status !== 'done') return
  if (progress < (t.progress || 0)) return
  t.status = status
  t.progress = progress
  t.note = noteFor(status)
  if (status === 'done') t.out = 1
}

// ============================================================================
// applyAction —— 唯一状态迁移入口
// ============================================================================
export function applyAction(raw, action, payload = {}) {
  const s = snapshotState(raw)
  const effects = EMPTY_EFFECTS()
  const logs = []

  // BR-11：验收后所有推进类动作一律不可用
  if (s.verified && ADVANCE_ACTIONS.has(action)) return ok(s)

  switch (action) {
    // —— 导航（FR-02）——
    case 'goto': {
      const n = Number(payload.id ?? payload.stage)
      if (Number.isInteger(n) && n >= 1 && n <= s.maxStage && n !== s.stage) s.stage = n
      return ok(s, [], effects) // 不写日志
    }

    // —— Stage 01 → 02：召集专家议事（FR-01 / FR-03）——
    case 'start': {
      if (s.roles.length < 2) {
        effects.toast = '至少召集 2 位角色才能进入专家议事'
        return ok(s, [], effects)
      }
      unlock(s, 2)
      logs.push(log('info', `已召集 ${s.roles.length} 位专家，开始圆桌议事`))
      if (s.auto) {
        // FR-10：auto=true 且点击 start → 全链路自动启动；
        // 人工触发收敛为第 1 步，auto 触发交由末尾统一 ++，避免重复计 2（原型 :704/:910）。
        s.autoRunning = true
        effects.runner = 'schedule'
        if (payload.source !== 'auto') s.autoSteps = 1
      }
      break
    }

    // —— Stage 02 → 03：共识编译为执行计划 ——
    case 'compile': {
      unlock(s, 3)
      logs.push(log('info', '共识已编译为执行计划契约，待逐项确认（Gate 1）'))
      break
    }

    // —— Stage 03 → 04：确认计划并派发（Gate 1，FR-04）——
    case 'confirm': {
      const list = activePlan(s)
      if (list.length === 0) {
        effects.toast = '至少保留 1 项计划才能派发'
        return ok(s, [], effects)
      }
      s.tasks = {}
      list.forEach((p) => {
        s.tasks[p.id] = { status: 'queued', progress: 0, note: '等待主 Agent 派发', out: 0 }
      })
      s.execStep = 0
      s.gateDone = false // FR-04：confirm 重置授权状态
      unlock(s, 4)
      logs.push(log('gate', `闸门 1 通过：已确认 ${list.length} 项计划并派发给主 Agent`))
      list.forEach((p) => {
        logs.push(log('info',
          `按能力注册表路由 ${p.id} ${p.title} → ${agentName(p.agent)} 子 Agent（${typeName(p.type)} / ${levelName(p.level)}）`))
      })
      break
    }

    // —— Stage 04：推进执行（FR-05 / FR-13）——
    case 'advance': {
      if (s.gateOpen) return ok(s) // FR-06：等待审批时「推进执行」不可用
      if (s.execStep >= EXEC_STEPS.length) return ok(s)
      const step = EXEC_STEPS[s.execStep]
      const stepNo = s.execStep + 1
      // 部分确认计划时按启用任务动态生成写入，保证每步进度真实变化；全选走原脚本。
      const writes = resolveWrites(s, stepNo)
      const adaptive = writes !== null
      for (const [id, [status, progress]] of Object.entries(writes ?? step.writes)) {
        applyWrite(s, id, status, progress, logs)
      }
      // D4 · 真实执行增量覆盖：若本次 advance 携带服务端 real 结果（code/status/progress），
      // 用真实值覆盖 EXPECT 预期（draft 仅在后端/展示层消费，不落 task 状态；A1 不持久化）。
      if (Array.isArray(payload.real)) {
        for (const r of payload.real) {
          applyWrite(s, r.code, r.status, r.progress, logs)
        }
      }
      s.execStep += 1
      if (adaptive) {
        const ev = adaptiveLog(stepNo, activePlan(s), s.tasks)
        logs.push(log(ev.kind, ev.tx))
      } else {
        logs.push(log(step.kind, step.tx))
      }
      if (step.gate === 'Gate 2') {
        s.gateOpen = true
        effects.modal = 'open'
        effects.focus = 'gate'
        // FR-10：gateManual 的暂停由 runner 在下一 tick 检测 autoWaitGate() 后
        // 派发 hold-at-gate 完成（不在此处停机，避免与 approve 分支的续跑语义打架）。
      }
      break
    }

    // —— Gate 2：授权执行（FR-06 / FR-10）——
    case 'approve': {
      s.gateOpen = false
      s.gateDone = true
      const p5 = s.plan.find((p) => p.on && p.level === 'external')
      const t = p5 ? taskOf(s, p5.id) : null
      if (t && t.status !== 'escalated') {
        t.status = 'running'; t.progress = 88; t.note = '已授权，正在发布'; t.out = 0
      }
      if (s.autoRunning && !s.gateManual) {
        logs.push(log('gate', '自动模式：闸门 2 按预设授权策略放行外部副作用动作'))
      } else {
        // 全选基线逐字保留；动态裁剪后本议题可能没有 P5，不得虚报发布动作。
        logs.push(log('ok', p5
          ? '闸门 2 已授权：发布落地页动作放行'
          : '闸门 2 已授权：阶段产出已放行'))
      }
      effects.modal = 'close'
      if (s.autoPausedByGate) {
        // FR-10：gateManual 暂停后人工授权 → resumeAuto() 补记 1 步并续跑
        s.autoPausedByGate = false
        s.autoRunning = true
        s.autoSteps += 1
        effects.runner = 'schedule'
      } else if (payload.source === 'auto' && s.autoRunning) {
        effects.runner = 'schedule'
      }
      // v0.3 P1 #12：Escape 取消后 reopen-gate → approve 不自动续跑（autoRunning 保持 false）
      break
    }

    // —— Gate 2：拒绝并转人工（FR-06）——
    case 'reject': {
      s.gateOpen = false
      const p5 = s.plan.find((p) => p.on && p.level === 'external')
      const t = p5 ? taskOf(s, p5.id) : null
      if (t) { t.status = 'escalated'; t.progress = 80; t.out = 0; t.note = '用户拒绝授权，已转人工' }
      logs.push(log('warn', '用户拒绝授权，发布动作已转人工，记为未完成项'))
      s.autoRunning = false
      s.autoPausedByGate = false
      effects.modal = 'close'
      effects.runner = 'clear'
      break
    }

    // —— Gate 2：Escape 取消（FR-06 / design.md §3.3 恢复态）——
    case 'gate-cancel': {
      s.gateOpen = false
      // P5 保持 review 80、gateDone=false → awaiting-reauth 由 status 推导，不新增字段
      const p5 = s.plan.find((p) => p.on && p.level === 'external')
      const t = p5 ? taskOf(s, p5.id) : null
      if (t && t.status !== 'escalated') t.note = '审批被取消，等待重新授权'
      logs.push(log('warn', '审批被取消，等待重新授权'))
      s.autoRunning = false
      s.autoPausedByGate = false
      effects.modal = 'close'
      effects.runner = 'clear'
      break
    }

    // —— 审批取消后重新提请授权（FR-13 / design.md §5 v1 新增动作）——
    case 'reopen-gate': {
      s.gateOpen = true
      effects.modal = 'open'
      effects.focus = 'gate'
      // 不自动续跑：autoRunning / autoSteps 保持（FR-10 需人工重新触发）
      break
    }

    // —— F04 Gate 2 授权撤销（B09 数据层之上的 UI 壳；撤销后状态恢复）——
    // 语义：gateDone 回退为 false、gateOpen 重新打开，回到「待重新授权」态，
    // 与 reopen-gate 不同：这里明确表达「已授权 → 撤销」，日志标注可追溯。
    case 'revoke-gate': {
      s.gateDone = false
      s.gateOpen = true
      logs.push(log('warn', '授权已撤销，可重新提请'))
      effects.modal = 'open'
      effects.focus = 'gate'
      break
    }

    // —— runner 内部动作（非 data-act 主表 22 项）：闸门挂起 ——
    case 'hold-at-gate': {
      if (autoWaitGate(s)) {
        s.autoPausedByGate = true
        s.autoRunning = false
        effects.runner = 'clear'
      }
      break
    }

    // —— Stage 03 计划编辑（FR-04）——
    case 'toggle-plan': {
      const p = s.plan.find((x) => x.id === payload.id)
      if (p) p.on = !p.on
      break
    }
    case 'cycle-agent': {
      const p = s.plan.find((x) => x.id === payload.id)
      if (p) {
        const i = AGENT_ORDER.indexOf(p.agent)
        p.agent = AGENT_ORDER[(i + 1 + AGENT_ORDER.length) % AGENT_ORDER.length]
        logs.push(log('info', `${p.id} 改派给 ${agentName(p.agent)} 子 Agent（类型 ${typeName(p.type)} 不变）`))
      }
      break
    }
    case 'remove-plan': {
      s.plan = s.plan.filter((x) => x.id !== payload.id)
      break
    }
    case 'add-plan': {
      s.seq = (s.seq || 0) + 1
      const id = `P${5 + s.seq}`
      s.plan.push({
        id, title: '新增任务项（待编辑）', type: 'research', deps: [],
        dod: '补充验收标准', level: 'read', agent: 'research',
        parallel: true, fail: '重试', on: true
      })
      logs.push(log('info', `新增计划项 ${id}（待编辑）`))
      break
    }

    // —— 失败处置三级策略（FR-07）——
    // FR-07 要求 blocked 或 escalated 都能被人工处置；FR-05/BR-06 禁止的只是
    // EXEC_STEP 的自动推进（在 applyWrite 里拦），不限制人工重试 / 改派。
    case 'retry': {
      const t = taskOf(s, payload.id)
      if (t) {
        t.status = 'running'
        t.progress = Math.max(t.progress, 20)
        t.note = '按失败策略重试中'
        t.out = 0
        logs.push(log('info', `${payload.id} 按失败策略重试中`))
      }
      break
    }
    case 'reassign': {
      const t = taskOf(s, payload.id)
      const p = s.plan.find((x) => x.id === payload.id)
      if (t && p) {
        const i = AGENT_ORDER.indexOf(p.agent)
        p.agent = AGENT_ORDER[(i + 1 + AGENT_ORDER.length) % AGENT_ORDER.length]
        t.status = 'running'
        t.note = `已改派给 ${agentName(p.agent)}`
        t.out = 0
        logs.push(log('info', `${p.id}（${typeName(p.type)}）改派给 ${agentName(p.agent)} 子 Agent`))
      }
      break
    }
    case 'escalate': {
      const t = taskOf(s, payload.id)
      if (t) {
        t.status = 'escalated'; t.out = 0; t.note = '已转人工，记为未完成项'
        logs.push(log('warn', `${payload.id} 已转人工，记为未完成项`))
      }
      break
    }

    // —— Stage 01 角色（BR-01）——
    case 'toggle-role': {
      const i = s.roles.indexOf(payload.id)
      if (i >= 0) {
        if (s.roles.length <= 2) {
          effects.toast = `至少保留 2 位角色，已选数仍为 ${s.roles.length}`
          return ok(s, [], effects)
        }
        s.roles.splice(i, 1)
      } else if (payload.id) {
        s.roles.push(payload.id)
      }
      break
    }

    // —— Stage 04 → 05 → 验收（FR-05 / FR-08）——
    case 'to-deliver': {
      if (!allSettled(s)) return ok(s)
      unlock(s, 5)
      logs.push(log('info', '执行已收敛，进入结果交付与验收'))
      break
    }
    case 'back-exec': {
      s.stage = 4 // FR-08：退回执行，状态保持不重置
      break
    }
    case 'verify': {
      s.verified = true
      s.autoRunning = false
      logs.push(log('gate', '闸门 3 通过：已验收 · 本议题已关闭，执行结果已同步给用户'))
      effects.runner = 'clear'
      break
    }

    // —— 运行模式（FR-10）——
    case 'toggle-auto': {
      s.auto = !s.auto
      s.autoRunning = false
      s.autoPausedByGate = false
      logs.push(log('info', s.auto ? '已切换为自动执行模式' : '已切换为分步确认模式'))
      effects.runner = 'clear'
      break
    }
    case 'toggle-gate-manual': {
      s.gateManual = !s.gateManual
      break
    }
    case 'auto-run': {
      if (s.autoRunning) {
        // 暂停：保留 autoSteps，清除在途定时器
        s.autoRunning = false
        s.autoPausedByGate = false
        logs.push(log('info', '自动运行已暂停，保留当前步数'))
        effects.runner = 'clear'
      } else {
        s.autoRunning = true
        s.autoPausedByGate = false
        logs.push(log('info', '自动链已启动'))
        effects.runner = 'schedule'
      }
      break
    }

    // —— 重放（FR-11）——
    case 'reset': {
      // 保留 auto / gateManual，其余状态回到 Stage 01 初值。
      // 事件流清空 + 时钟归位 + 写入 09:02 初始 log 由 store.dispatch 统一处理
      // （展示层职责，不进引擎 state，避免双写）。
      const fresh = createInitialState({ auto: s.auto, gateManual: s.gateManual })
      return ok(fresh, [], { runner: 'clear' })
    }

    default:
      return ok(s)
  }

  // 日志层拦截统一兜底：任何分支产出的「发布完成」在 gateDone=false / escalated 时改写
  const safeLogs = sanitizeLogs(logs, s)

  // 自动链步数：每个由 runner 驱动的动作 +1（start 的人工触发已在分支内收敛为 1）。
  // 不依赖 s.autoRunning：verify / reject 会把 autoRunning 置 false，但那一步仍须计数，
  // 否则 14 步链会停在 13（FR-10「已完成 14 / 14」）。
  if (payload.source === 'auto') s.autoSteps += 1

  // 自动链运行中的推进类动作 → 排下一次；停机路径已在分支内显式 clear
  if (s.autoRunning && !effects.runner) effects.runner = 'schedule'

  return ok(s, safeLogs, effects)
}

// 供 Stage 02 / 03 视图消费的只读事实（组件不得自行 import fixtures，arch.md §7.2）
export const discussionOf = () => DISCUSSION
export const consensusOf = () => CONSENSUS
export const execStepsOf = () => EXEC_STEPS
export const planSeedOf = () => PLAN_SEED
export const typesOf = () => TYPES
export const levelsOf = () => LEVELS
export const stancesOf = () => STANCES
export const stanceLabel = (id) => stanceName(id)
export { agentName, typeName, levelName, clonePlan }
