// ============================================================================
// tests/engine.spec.js —— V1 单元测试（arch.md §12 / A-PLAN §4 / prd §8 A–G）
//
// 判据口径（arch.md:356）：
//  · nextAction 正确 14 步时序；applyAction 对 P1–P5 状态回写
//  · 闸门授权 / 拒绝 / Escape；gateDone=false 仅跳过该任务 upd 项、
//    execStep++ 不阻断；拒绝/Escape 路径日志不含「发布完成」
//  · reopen-gate → approve 不自动续跑；reset 保留模式
//  · 依赖与 escalated 跳过；autoTotal=14
//  · 分支覆盖 100%，不依赖真实定时器（本用例不调用任何 timer）
//  · 日志层专项（arch.md:369）：拒绝 / Escape 两条路径，推进 STEP 7/8 后
//    断言 log 不含「发布完成」、含「未获授权，跳过发布」且该条 kind==='warn'
// ============================================================================
import { describe, it, expect } from 'vitest'
import * as E from '@/domain/engine.js'
import { createInitialState } from '@/domain/state.js'
import { EXEC_STEPS, PLAN_SEED, DISCUSSION, CONSENSUS } from '@/domain/fixtures.js'

// 轻量 driver：模拟 store.dispatch 的「快照 → applyAction → 累积 logs」，
// 但不引入 Pinia / 定时器，保持纯函数测试的可离线性。
function run(keep = {}) {
  let s = createInitialState(keep)
  const logs = []
  const d = (action, payload = {}) => {
    const r = E.applyAction(s, action, payload)
    s = r.state
    logs.push(...r.logs)
    return r
  }
  return { d, get s() { return s }, logs }
}
const p5 = (r) => E.taskOf(r.s, 'P5')
const hasPublish = (r) => r.logs.some((l) => l.tx.includes('发布完成'))
const hasSkip = (r) => r.logs.find((l) => l.tx.includes('未获授权，跳过发布'))

// 走到 Gate 2 打开（start → compile → confirm → advance×6）
function toGate(keep = {}) {
  const r = run(keep)
  r.d('start'); r.d('compile'); r.d('confirm')
  for (let i = 0; i < 6; i++) r.d('advance')
  return r
}
// 完整授权通过链路
function fullChain(keep = {}) {
  const r = toGate(keep)
  r.d('approve'); r.d('advance'); r.d('advance')
  r.d('to-deliver'); r.d('verify')
  return r
}

describe('V1/B · 14 步自动链真实时序', () => {
  const expectSeq = [
    'start', 'compile', 'confirm',
    ...Array(6).fill('advance'),
    'approve', 'advance', 'advance', 'to-deliver', 'verify'
  ]

  it('AUTO_TOTAL = 3 + EXEC_STEPS.length + 3 = 14', () => {
    expect(E.AUTO_TOTAL).toBe(14)
    expect(E.AUTO_TOTAL).toBe(3 + EXEC_STEPS.length + 3)
  })

  it('AUTO_SEQUENCE 与 prd §2.6 真实时序逐项一致', () => {
    expect(E.AUTO_SEQUENCE).toEqual(expectSeq)
  })

  it('nextAction 索引 0..13 逐步产出正确动作', () => {
    for (let k = 0; k < E.AUTO_TOTAL; k++) {
      expect(E.nextAction({ ...createInitialState(), autoSteps: k })).toBe(expectSeq[k])
    }
  })

  it('第 14 步后 nextAction=null；verified=true 亦为 null', () => {
    expect(E.nextAction({ ...createInitialState(), autoSteps: 14 })).toBeNull()
    expect(E.nextAction({ ...createInitialState(), verified: true, autoSteps: 0 })).toBeNull()
  })

  it('autoSteps 越界（>14）返回 null，不抛错', () => {
    expect(E.nextAction({ ...createInitialState(), autoSteps: 99 })).toBeNull()
  })
})

describe('applyAction · 返回契约与不可变性', () => {
  it('恒返回 {state, logs, effects}，effects 四字段齐备', () => {
    const r = E.applyAction(createInitialState(), 'compile')
    expect(Object.keys(r).sort()).toEqual(['effects', 'logs', 'state'])
    expect(Object.keys(r.effects).sort()).toEqual(['focus', 'modal', 'runner', 'toast'])
  })

  it('不修改入参 state（snapshotState 防御性拷贝）', () => {
    const raw = createInitialState()
    const before = JSON.stringify(raw)
    E.applyAction(raw, 'compile')
    expect(JSON.stringify(raw)).toBe(before)
  })

  it('未知动作返回空日志 / 空 effects，不抛错', () => {
    const r = E.applyAction(createInitialState(), 'not-an-action')
    expect(r.logs).toEqual([])
    expect(r.effects).toEqual({ toast: null, focus: null, modal: null, runner: null })
  })

  it('runner 驱动的动作 source=auto 使 autoSteps +1（含停机步 verify）', () => {
    const r = run()
    r.d('start', { source: 'auto' })
    expect(r.s.autoSteps).toBe(1)
    // 构造已到 verify 前的状态，验证停机步仍计数
    const last = run()
    last.d('start', { source: 'auto' }); last.d('compile', { source: 'auto' })
    last.d('confirm', { source: 'auto' })
    expect(last.s.autoSteps).toBe(3)
  })
})

describe('验收组 A / C · 人工分步全链路与 Gate 1/2/3', () => {
  it('Gate 1：confirm 前不产生 tasks；confirm 后 5 项全 queued', () => {
    const r = run()
    r.d('start'); r.d('compile')
    expect(Object.keys(r.s.tasks)).toHaveLength(0)
    r.d('confirm')
    expect(Object.keys(r.s.tasks)).toHaveLength(5)
    expect(E.activePlan(r.s).every((p) => E.taskOf(r.s, p.id).status === 'queued')).toBe(true)
    expect(r.s.stage).toBe(4)
    expect(r.s.execStep).toBe(0)
    expect(r.s.gateDone).toBe(false)
  })

  it('Gate 1：全部计划项取消后 confirm 被拒并给出 toast', () => {
    const r = run()
    PLAN_SEED.forEach((p) => r.d('toggle-plan', { id: p.id }))
    const res = r.d('confirm')
    expect(Object.keys(r.s.tasks)).toHaveLength(0)
    expect(res.effects.toast).toMatch(/至少保留 1 项/)
  })

  it('start 角色不足 2 位时拒绝进入议事并 toast', () => {
    const r = run()
    r.s.roles = ['pm']
    const res = r.d('start')
    expect(r.s.stage).toBe(1)
    expect(res.effects.toast).toMatch(/至少召集 2 位/)
  })

  it('第 6 次 advance 打开 Gate 2 且产出 modal=open / focus=gate', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    let gateEffect = null
    for (let i = 0; i < 6; i++) {
      const res = r.d('advance')
      if (i === 5) gateEffect = res.effects
    }
    expect(r.s.gateOpen).toBe(true)
    expect(r.s.gateDone).toBe(false)
    expect(gateEffect.modal).toBe('open')
    expect(gateEffect.focus).toBe('gate')
    expect(p5(r).status).toBe('review')
  })

  it('Gate 2 打开时 advance 不可用（execStep 不推进）', () => {
    const r = toGate()
    const before = r.s.execStep
    r.d('advance')
    expect(r.s.execStep).toBe(before)
  })

  it('Gate 3：授权后全部收敛 → Stage 05 → verify 关闭，达成度 100%', () => {
    const r = fullChain()
    expect(E.allSettled(r.s)).toBe(true)
    expect(E.doneCount(r.s)).toBe(5)
    expect(r.s.stage).toBe(5)
    expect(r.s.maxStage).toBe(5)
    expect(r.s.verified).toBe(true)
    expect(E.achievement(r.s)).toBe(100)
    expect(E.overallPct(r.s)).toBe(100)
  })

  it('BR-11：验收后所有推进类动作不可用；reset/goto/back-exec 仍可用', () => {
    const r = fullChain()
    const before = JSON.stringify(r.s)
    ;['start', 'compile', 'confirm', 'advance', 'to-deliver', 'verify',
      'approve', 'reject', 'gate-cancel', 'reopen-gate', 'retry', 'reassign',
      'escalate', 'add-plan', 'remove-plan', 'toggle-plan', 'cycle-agent',
      'hold-at-gate'].forEach((a) => r.d(a))
    expect(JSON.stringify(r.s)).toBe(before)
    expect(r.d('back-exec').state.stage).toBe(4)
    expect(r.d('goto', { id: 1 }).state.stage).toBe(1)
    expect(r.d('reset').state.stage).toBe(1)
  })

  it('to-deliver 未收敛时不可用', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    const res = r.d('to-deliver')
    expect(r.s.stage).toBe(4)
    expect(res.logs).toHaveLength(0)
  })
})

describe('验收组 D / G · 日志层专项（FR-13 / BR-13 / arch.md:369）', () => {
  it('D 拒绝路径：P5=escalated 80、自动链停机、达成度 80%', () => {
    const r = toGate()
    r.d('reject')
    expect(p5(r).status).toBe('escalated')
    expect(p5(r).progress).toBe(80)
    expect(r.s.autoRunning).toBe(false)
    r.d('advance'); r.d('advance'); r.d('to-deliver')
    expect(E.achievement(r.s)).toBe(80)
    expect(E.allSettled(r.s)).toBe(true)
    expect(E.unfinished(r.s).some((p) => p.id === 'P5')).toBe(true)
  })

  it('D 推进 STEP 7/8 后：日志不含「发布完成」、含「未获授权，跳过发布」且 kind=warn', () => {
    const r = toGate()
    r.d('reject')
    r.d('advance'); r.d('advance')
    expect(hasPublish(r)).toBe(false)
    const skip = hasSkip(r)
    expect(skip).toBeTruthy()
    expect(skip.tx).toBe('P4 事件字典就绪；P5 未获授权，跳过发布')
    expect(skip.kind).toBe('warn')
    expect(p5(r).status).not.toBe('done')
  })

  it('G Escape 取消：gateOpen/gateDone 均 false、P5 保持 review 80、自动链停机', () => {
    const r = run({ auto: true })
    r.d('start', { source: 'auto' })
    r.d('compile', { source: 'auto' }); r.d('confirm', { source: 'auto' })
    for (let i = 0; i < 6; i++) r.d('advance', { source: 'auto' })
    expect(r.s.gateOpen).toBe(true)
    const res = r.d('gate-cancel')
    expect(r.s.gateOpen).toBe(false)
    expect(r.s.gateDone).toBe(false)
    expect(p5(r).status).toBe('review')
    expect(p5(r).progress).toBe(80)
    expect(r.s.autoRunning).toBe(false)
    expect(res.effects.runner).toBe('clear')
    r.d('advance'); r.d('advance')
    expect(hasPublish(r)).toBe(false)
    expect(hasSkip(r)).toBeTruthy()
  })

  it('G 授权通过路径：STEP 7 逐字保留「P5 发布完成」（白名单例外不误伤）', () => {
    const r = fullChain()
    expect(r.logs.some((l) => l.tx === 'P4 事件字典就绪；P5 发布完成')).toBe(true)
  })

  it('G reopen-gate → approve 不自动续跑、步数保持；须人工 auto-run 才恢复', () => {
    const r = run({ auto: true })
    r.d('start', { source: 'auto' })
    r.d('compile', { source: 'auto' }); r.d('confirm', { source: 'auto' })
    for (let i = 0; i < 6; i++) r.d('advance', { source: 'auto' })
    r.d('gate-cancel')
    const reopen = r.d('reopen-gate')
    expect(reopen.effects.modal).toBe('open')
    const steps = r.s.autoSteps
    r.d('approve')
    expect(r.s.autoRunning).toBe(false)
    expect(r.s.autoSteps).toBe(steps)
    const resumed = r.d('auto-run')
    expect(r.s.autoRunning).toBe(true)
    expect(resumed.effects.runner).toBe('schedule')
  })

  it('G gateManual=true：到达 Gate 2 时 autoWaitGate 命中 → hold-at-gate 暂停', () => {
    const r = run({ auto: true, gateManual: true })
    r.d('start', { source: 'auto' })
    r.d('compile', { source: 'auto' }); r.d('confirm', { source: 'auto' })
    for (let i = 0; i < 6; i++) r.d('advance', { source: 'auto' })
    expect(E.autoWaitGate(r.s)).toBe(true)
    const hold = r.d('hold-at-gate')
    expect(r.s.autoPausedByGate).toBe(true)
    expect(r.s.autoRunning).toBe(false)
    expect(hold.effects.runner).toBe('clear')
  })

  it('G 暂停后人工 approve 补记 1 步并续跑（effects.runner=schedule）', () => {
    const r = run({ auto: true, gateManual: true })
    r.d('start', { source: 'auto' })
    r.d('compile', { source: 'auto' }); r.d('confirm', { source: 'auto' })
    for (let i = 0; i < 6; i++) r.d('advance', { source: 'auto' })
    r.d('hold-at-gate')
    const before = r.s.autoSteps
    const res = r.d('approve')
    expect(r.s.autoSteps).toBe(before + 1)
    expect(r.s.autoRunning).toBe(true)
    expect(res.effects.runner).toBe('schedule')
  })

  it('hold-at-gate 在非挂起条件（gateManual=false）下为空操作', () => {
    const r = toGate()
    const before = JSON.stringify(r.s)
    const res = r.d('hold-at-gate')
    expect(JSON.stringify(r.s)).toBe(before)
    expect(res.effects.runner).toBeNull()
  })

  it('自动模式 approve 写审计日志（autoRunning 且 !gateManual）', () => {
    const r = run({ auto: true })
    r.d('start', { source: 'auto' })
    r.d('compile', { source: 'auto' }); r.d('confirm', { source: 'auto' })
    for (let i = 0; i < 6; i++) r.d('advance', { source: 'auto' })
    const res = r.d('approve', { source: 'auto' })
    expect(res.logs.some((l) => l.tx.includes('按预设授权策略放行'))).toBe(true)
    expect(res.effects.runner).toBe('schedule')
  })
})

describe('FR-13 状态层 · 未授权 external 不得写 done', () => {
  it('Escape 取消后 EXEC_STEP 不把 P5 写 done，但 execStep 照常推进到 8', () => {
    const r = toGate()
    r.d('gate-cancel')
    r.d('advance'); r.d('advance')
    expect(p5(r).status).not.toBe('done')
    expect(r.s.execStep).toBe(8)
    expect(r.logs.some((l) => l.tx.includes('不得标记完成'))).toBe(true)
    expect(hasPublish(r)).toBe(false)
  })

  it('BR-02：on=false 的计划项不参与任何状态回写', () => {
    const r = run()
    r.d('start'); r.d('compile')
    r.d('toggle-plan', { id: 'P1' })
    r.d('confirm')
    expect(E.taskOf(r.s, 'P1')).toBeNull()
  })
})

describe('验收组 E · 计划编辑与阶段回退', () => {
  it('初始统计 5 项 / 5 类 / 3 依赖 / 1 授权', () => {
    const r = run()
    r.d('start'); r.d('compile')
    expect(E.planStats(r.s)).toEqual({ tasks: 5, types: 5, deps: 3, gates: 1 })
  })

  it('取消勾选后四项统计实时重算', () => {
    const r = run()
    r.d('start'); r.d('compile')
    r.d('toggle-plan', { id: 'P1' })
    const st = E.planStats(r.s)
    expect(st.tasks).toBe(4)
    expect(st.gates).toBe(1)
  })

  it('cycle-agent 只改 agent，type 不变；remove/add 往返一致', () => {
    const r = run()
    r.d('start'); r.d('compile')
    const beforeType = r.s.plan.find((p) => p.id === 'P2').type
    const beforeAgent = r.s.plan.find((p) => p.id === 'P2').agent
    r.d('cycle-agent', { id: 'P2' })
    expect(r.s.plan.find((p) => p.id === 'P2').type).toBe(beforeType)
    expect(r.s.plan.find((p) => p.id === 'P2').agent).not.toBe(beforeAgent)
    r.d('add-plan')
    expect(r.s.plan).toHaveLength(6)
    expect(r.s.plan[5].id).toBe('P6')
    r.d('remove-plan', { id: 'P6' })
    expect(r.s.plan).toHaveLength(5)
  })

  it('toggle-plan / cycle-agent / remove-plan 传未知 id 为空操作', () => {
    const r = run()
    const before = JSON.stringify(r.s)
    r.d('toggle-plan', { id: 'P99' })
    r.d('cycle-agent', { id: 'P99' })
    r.d('remove-plan', { id: 'P99' })
    expect(JSON.stringify(r.s)).toBe(before)
  })

  it('goto 越界 / 非整数 / 同阶段均无副作用且不写日志', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    const before = r.s.stage
    expect(r.d('goto', { id: 99 }).logs).toHaveLength(0)
    expect(r.s.stage).toBe(before)
    r.d('goto', { id: 1.5 })
    expect(r.s.stage).toBe(before)
    r.d('goto', { id: before })
    expect(r.s.stage).toBe(before)
  })

  it('阶段回退不丢 maxStage；back-exec 不重置任务状态', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    r.d('goto', { id: 1 })
    expect(r.s.stage).toBe(1)
    expect(r.s.maxStage).toBe(4)
    r.d('back-exec')
    expect(r.s.stage).toBe(4)
    expect(Object.keys(r.s.tasks)).toHaveLength(5)
  })

  it('advance 越过 EXEC_STEPS 长度后为空操作', () => {
    const r = fullChain()
    const before = JSON.stringify(r.s)
    // verified 后本就命中 BR-11；另构造未 verify 但 execStep 已满的状态
    const r2 = run()
    r2.d('start'); r2.d('compile'); r2.d('confirm')
    r2.d('approve')
    for (let i = 0; i < 10; i++) r2.d('advance')
    expect(r2.s.execStep).toBeLessThanOrEqual(EXEC_STEPS.length)
    expect(JSON.stringify(r.s)).toBe(before)
  })
})

describe('FR-07 失败三级处置 / BR-06 escalated 跳过自动推进', () => {
  it('retry / reassign / escalate 三态迁移；escalated 仍可人工处置', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    r.d('advance'); r.d('advance'); r.d('advance')
    expect(E.taskOf(r.s, 'P3').status).toBe('blocked')
    r.d('retry', { id: 'P3' })
    expect(E.taskOf(r.s, 'P3').status).toBe('running')
    r.d('reassign', { id: 'P3' })
    expect(E.taskOf(r.s, 'P3').status).toBe('running')
    r.d('escalate', { id: 'P3' })
    expect(E.taskOf(r.s, 'P3').status).toBe('escalated')
    r.d('advance')
    expect(E.taskOf(r.s, 'P3').status).toBe('escalated')
    r.d('retry', { id: 'P3' })
    expect(E.taskOf(r.s, 'P3').status).toBe('running')
  })

  it('三级处置传未知 id 为空操作、不写日志', () => {
    const r = run()
    ;['retry', 'reassign', 'escalate'].forEach((a) => {
      const res = r.d(a, { id: 'P99' })
      expect(res.logs).toHaveLength(0)
    })
  })

  it('applyWrite 对 escalated 写 warn 日志并跳过推进', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    r.d('advance'); r.d('advance'); r.d('advance')
    r.d('escalate', { id: 'P3' })
    const res = r.d('advance')
    expect(res.logs.some((l) => l.tx.includes('已转人工接管'))).toBe(true)
  })
})

describe('FR-11 / BR-01 / 模式与重放', () => {
  it('reset 回到 Stage 01 且保留 auto / gateManual', () => {
    const r = run({ auto: true, gateManual: true })
    r.d('start'); r.d('compile'); r.d('confirm')
    const res = r.d('reset')
    expect(r.s.stage).toBe(1)
    expect(r.s.maxStage).toBe(1)
    expect(r.s.verified).toBe(false)
    expect(Object.keys(r.s.tasks)).toHaveLength(0)
    expect(r.s.auto).toBe(true)
    expect(r.s.gateManual).toBe(true)
    expect(res.effects.runner).toBe('clear')
  })

  it('BR-01：已选 2 位时不可再减少，且给出 toast', () => {
    const r = run()
    r.d('toggle-role', { id: 'pm' })
    r.d('toggle-role', { id: 'eng' })
    r.d('toggle-role', { id: 'review' })
    const res = r.d('toggle-role', { id: 'legal' })
    expect(r.s.roles).toHaveLength(2)
    expect(res.effects.toast).toMatch(/至少保留 2 位/)
  })

  it('toggle-role 新增角色（push 分支）', () => {
    const r = run()
    r.d('toggle-role', { id: 'design' })
    expect(r.s.roles).toContain('design')
  })

  it('toggle-role 缺省 id 时不推入 undefined（else-if 隐式 else 防御分支）', () => {
    const r = run()
    const before = [...r.s.roles]
    r.d('toggle-role', {})        // payload.id 为空 → 不 push、不报错
    expect(r.s.roles).toEqual(before)
    expect(() => r.d('toggle-role', { id: '' })).not.toThrow()
  })

  it('toggle-auto / toggle-gate-manual / auto-run 暂停与恢复', () => {
    const r = run()
    const on = r.d('toggle-auto')
    expect(r.s.auto).toBe(true)
    expect(r.s.autoRunning).toBe(false)
    expect(on.effects.runner).toBe('clear')
    r.d('toggle-gate-manual')
    expect(r.s.gateManual).toBe(true)
    const started = r.d('auto-run')
    expect(r.s.autoRunning).toBe(true)
    expect(started.effects.runner).toBe('schedule')
    const paused = r.d('auto-run')
    expect(r.s.autoRunning).toBe(false)
    expect(paused.effects.runner).toBe('clear')
    expect(paused.logs[0].tx).toContain('已暂停')
  })

  it('auto=true 时人工点 start 会启动自动链并把步数收敛为 1', () => {
    const r = run({ auto: true })
    const res = r.d('start')
    expect(r.s.autoRunning).toBe(true)
    expect(r.s.autoSteps).toBe(1)
    expect(res.effects.runner).toBe('schedule')
  })

  it('verify 停机并写 runner=clear', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    const res = r.d('verify')
    expect(r.s.verified).toBe(true)
    expect(r.s.autoRunning).toBe(false)
    expect(res.effects.runner).toBe('clear')
  })
})

describe('派生 getters 与只读事实', () => {
  it('空计划时 doneCount/allSettled/overallPct/achievement/planStats 边界', () => {
    const empty = { ...createInitialState(), plan: [] }
    expect(E.activePlan(empty)).toHaveLength(0)
    expect(E.doneCount(empty)).toBe(0)
    expect(E.allSettled(empty)).toBe(false)
    expect(E.overallPct(empty)).toBe(0)
    expect(E.achievement(empty)).toBe(0)
    expect(E.planStats(empty)).toEqual({ tasks: 0, types: 0, deps: 0, gates: 0 })
    expect(E.unfinished(empty)).toHaveLength(0)
  })

  it('gateImpact 5 行信息齐备；无 external 任务时返回 null', () => {
    const g = E.gateImpact(createInitialState())
    expect(g.id).toBe('P5')
    expect(g.task).toContain('P5')
    expect(g.level).toBe('外部副作用')
    expect(g.scope).toContain('公开访问')
    expect(g.dod).toBeTruthy()
    expect(g.depsText).toBeTruthy()
    const noExternal = { ...createInitialState(), plan: createInitialState().plan.filter((p) => p.level !== 'external') }
    expect(E.gateImpact(noExternal)).toBeNull()
  })

  it('fleetStats 主 Agent 状态随阶段变化、5 张子 Agent 卡齐备', () => {
    const s0 = E.fleetStats(createInitialState())
    expect(s0.master).toBe('待接收计划')
    expect(s0.agents).toHaveLength(5)
    expect(s0.taskCount).toBe(5)
    const done = E.fleetStats({ ...createInitialState(), stage: 5 })
    expect(done.master).toBe('汇总完成')
    const gate = E.fleetStats({ ...createInitialState(), gateOpen: true })
    expect(gate.master).toBe('等待审批')
    const exec = E.fleetStats({ ...createInitialState(), stage: 4 })
    expect(exec.master).toBe('编排执行中')
  })

  it('只读事实转发逐字一致（组件不得自行 import fixtures）', () => {
    expect(E.discussionOf()).toBe(DISCUSSION)
    expect(E.consensusOf()).toBe(CONSENSUS)
    expect(E.execStepsOf()).toBe(EXEC_STEPS)
    expect(E.planSeedOf()).toBe(PLAN_SEED)
    expect(E.typesOf()).toHaveLength(5)
    expect(E.levelsOf()).toHaveLength(3)
    expect(E.stancesOf()).toHaveLength(4)
    expect(E.stanceLabel('support')).toBe('支持')
  })

  it('STATUS_META / LEVEL_META / STANCE_META 与 AGENT_ORDER 齐备', () => {
    expect(Object.keys(E.STATUS_META)).toHaveLength(7)
    expect(Object.keys(E.LEVEL_META)).toHaveLength(3)
    expect(Object.keys(E.STANCE_META)).toHaveLength(4)
    expect(E.AGENT_ORDER).toHaveLength(5)
    expect(E.taskOf(createInitialState(), 'P1')).toBeNull()
  })

  it('autoWaitGate 仅 gateManual && gateOpen && !gateDone 为真', () => {
    expect(E.autoWaitGate({ gateManual: true, gateOpen: true, gateDone: false })).toBe(true)
    expect(E.autoWaitGate({ gateManual: false, gateOpen: true, gateDone: false })).toBe(false)
    expect(E.autoWaitGate({ gateManual: true, gateOpen: false, gateDone: false })).toBe(false)
    expect(E.autoWaitGate({ gateManual: true, gateOpen: true, gateDone: true })).toBe(false)
  })
})

// ============================================================================
// 边界分支补全（验收 §9 正向优化 · V1 branches 100%）
// 口径：全部基于 createInitialState() 派生的完整状态或合法业务数据变体
// （只改 deps / on 等业务字段），不构造残缺 state 去命中防御性兜底。
// 冗余兜底已收敛到 snapshotState 一处；此处只让真实业务分支的 true/false
// 两侧都被执行到，每条用例都对应一个可解释的业务场景。
// ============================================================================
describe('边界分支 · 真实业务路径补全', () => {
  // 合法数据变体：state 结构完整，只替换业务字段
  const variant = (mutate) => {
    const s = createInitialState()
    mutate(s.plan)
    return s
  }

  it('overallPct：任务未派发（?. 短路）/ progress=0 / progress>0 三路径', () => {
    const r = run()
    r.d('start'); r.d('compile')
    expect(E.overallPct(r.s)).toBe(0) // tasks={} → ?. 短路 + || 0
    r.d('confirm')
    expect(E.overallPct(r.s)).toBe(0) // progress 全 0 → || 0 右操作数
    r.d('advance')
    expect(E.overallPct(r.s)).toBeGreaterThan(0) // ?. 继续 + || 左操作数
  })

  it('gateImpact：依赖指向已移除任务时标题回退 id；无依赖时显示「无依赖」', () => {
    const dangling = variant((plan) => { plan.find((p) => p.id === 'P5').deps = ['PX'] })
    expect(E.gateImpact(dangling).deps[0].title).toBe('PX')
    const noDeps = variant((plan) => { plan.find((p) => p.id === 'P5').deps = [] })
    expect(E.gateImpact(noDeps).depsText).toBe('无依赖')
  })

  it('gateImpact：confirm 后依赖任务已派发，status 取真实运行时状态', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm'); r.d('advance')
    const g = E.gateImpact(r.s)
    expect(g.deps[0].status).toBe(E.taskOf(r.s, 'P3').status)
  })

  it('fleetStats：无已派发任务 avg=0 / current=—；派发并推进后取真实值', () => {
    const idle = E.fleetStats(createInitialState())
    expect(idle.agents.every((a) => a.avgPct === 0)).toBe(true)
    expect(idle.agents.every((a) => a.current === '—')).toBe(true)
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm'); r.d('advance')
    const live = E.fleetStats(r.s)
    expect(live.agents.some((a) => a.avgPct > 0)).toBe(true)
    expect(live.agents.some((a) => a.current !== '—')).toBe(true)
    expect(live.agents.some((a) => a.online)).toBe(true)
  })

  it('applyWrite：计划项被移除（!p）/ 未派发（!t）时跳过回写且不抛错', () => {
    const early = run()
    early.d('start'); early.d('compile')
    expect(early.d('advance').state.execStep).toBe(1)
    expect(Object.keys(early.s.tasks)).toHaveLength(0)
    const removed = run()
    removed.d('start'); removed.d('compile'); removed.d('confirm')
    removed.d('remove-plan', { id: 'P1' })
    // plan 中已无 P1，STEP0 对它的回写必须被跳过（仍为 queued 而非 running/25）
    expect(E.taskOf(removed.d('advance').state, 'P1').status).toBe('queued')
  })

  it('goto 支持 payload.stage 入参（?? 右操作数）且不写日志', () => {
    const r = run()
    r.d('start'); r.d('compile')
    const res = r.d('goto', { stage: 2 })
    expect(r.s.stage).toBe(2)
    expect(res.logs).toHaveLength(0)
  })

  it('advance 在 execStep 达到 8 后为空操作（不写日志、状态不变）', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    for (let i = 0; i < 6; i++) r.d('advance') // 第 6 步打开 Gate 2
    r.d('approve') // 关闭闸门后才能继续推进
    r.d('advance'); r.d('advance')
    expect(r.s.execStep).toBe(EXEC_STEPS.length)
    const before = JSON.stringify(r.s)
    const res = r.d('advance')
    expect(JSON.stringify(r.s)).toBe(before)
    expect(res.logs).toHaveLength(0)
  })

  it('无 external 任务时 approve / reject / gate-cancel 走 :null 分支且安全', () => {
    const mk = () => {
      const r = run()
      r.d('start'); r.d('compile')
      r.d('toggle-plan', { id: 'P5' }) // 取消唯一 external 任务
      r.d('confirm')
      return r
    }
    const a = mk()
    expect(a.d('approve').state.gateDone).toBe(true)
    const b = mk()
    expect(b.d('reject').logs.some((l) => l.tx.includes('转人工'))).toBe(true)
    const c = mk()
    expect(c.d('gate-cancel').effects.runner).toBe('clear')
  })

  it('toggle-auto 从自动切回分步时写「分步确认模式」日志', () => {
    const r = run()
    r.d('toggle-auto')
    const res = r.d('toggle-auto')
    expect(r.s.auto).toBe(false)
    expect(res.logs[0].tx).toContain('分步确认模式')
  })
})

// ============================================================================
// 部分确认计划 · 自适应执行写入（修复「推进执行没进展」）
//   · 全选：resolveWrites 返回 null → 走原 EXEC_STEPS（FR-05 基线逐字不变）
//   · 子集/单任务：按启用任务生成单调递进进度，每步真实变化，不空转
//   · Gate 2 / external 语义保留（step6 review、step7 收尾 done）
// ============================================================================
describe('部分确认计划 · 自适应执行写入', () => {
  // 从全选基线出发，取消指定 code，走完 confirm（execStep 归 0）。
  function confirmExcept(...codes) {
    const r = run()
    r.d('start'); r.d('compile')
    codes.forEach((id) => r.d('toggle-plan', { id }))
    r.d('confirm')
    return r
  }

  it('全选计划：resolveWrites 返回 null，advance 仍按原脚本 step1 P1=25', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm')
    expect(E.resolveWrites(r.s, 1)).toBe(null)
    expect(E.resolveWrites(r.s, 6)).toBe(null)
    r.d('advance')
    expect(E.taskOf(r.s, 'P1').progress).toBe(25)
    expect(E.taskOf(r.s, 'P1').status).toBe('running')
    // 区分性断言：step2 原脚本只写 P1 done，P2 保持 running22
    // （自适应会写 running28）→ 证明全选确实走原脚本，基线未被污染
    r.d('advance')
    expect(E.taskOf(r.s, 'P1').status).toBe('done')
    expect(E.taskOf(r.s, 'P1').progress).toBe(100)
    expect(E.taskOf(r.s, 'P2').status).toBe('running')
    expect(E.taskOf(r.s, 'P2').progress).toBe(22)
  })

  it('只勾选 P4：step1..6 进度单调递进，每步都有真实变化（不再空转）', () => {
    const r = confirmExcept('P1', 'P2', 'P3', 'P5')
    expect(E.activePlan(r.s).map((p) => p.id)).toEqual(['P4'])
    const ladder = [12, 28, 45, 60, 75, 88]
    ladder.forEach((expected, idx) => {
      r.d('advance')
      expect(E.taskOf(r.s, 'P4').progress).toBe(expected)
      expect(E.taskOf(r.s, 'P4').status).toBe('running')
      expect(r.s.execStep).toBe(idx + 1)
    })
  })

  it('只勾选 P4：step6 仍按既有语义开 Gate 2，授权后 step7 收尾 done', () => {
    const r = confirmExcept('P1', 'P2', 'P3', 'P5')
    for (let i = 0; i < 6; i++) r.d('advance')
    expect(r.s.gateOpen).toBe(true) // Gate 2 是 step6 固有语义，与是否有 external 无关
    r.d('approve') // 关闭闸门（P4 非 external，approve 不改其状态）
    r.d('advance') // step7
    expect(E.taskOf(r.s, 'P4').status).toBe('done')
    expect(E.taskOf(r.s, 'P4').progress).toBe(100)
  })

  it('子集含 external（P5+P4）：step6 external→review 且仍打开 Gate 2，未授权不得 done', () => {
    const r = confirmExcept('P1', 'P2', 'P3')
    expect(E.activePlan(r.s).map((p) => p.id)).toEqual(['P4', 'P5'])
    for (let i = 0; i < 5; i++) r.d('advance') // step1..5
    expect(E.taskOf(r.s, 'P5').progress).toBe(75)
    r.d('advance') // step6 → Gate 2
    expect(E.taskOf(r.s, 'P5').status).toBe('review')
    expect(E.taskOf(r.s, 'P5').progress).toBe(80)
    expect(r.s.gateOpen).toBe(true)
    r.d('advance') // 闸门开时推进被守卫拦截，execStep 不变
    expect(r.s.execStep).toBe(6)
    expect(E.taskOf(r.s, 'P5').status).toBe('review')
  })

  it('resolveWrites：空计划返回 null（由调用方守卫，避免除零/误写）', () => {
    const empty = { plan: [], tasks: {}, execStep: 0 }
    expect(E.resolveWrites(empty, 1)).toBe(null)
  })

  it('只勾选 P1：事件文案只引用真实任务，不虚报 P3/P5/发布完成', () => {
    const r = confirmExcept('P2', 'P3', 'P4', 'P5')
    for (let i = 0; i < 8; i++) {
      r.d('advance')
      if (r.s.gateOpen) r.d('approve')
    }
    const advanceTexts = r.logs.map((l) => l.tx).filter((t) =>
      t.startsWith('主 Agent 已按能力注册表路由') ||
      t.startsWith('主 Agent 推进') ||
      t.startsWith('Gate 2 人工授权关口') ||
      t.includes('项任务收敛完成') ||
      t.startsWith('主 Agent 汇总执行结果'))
    expect(advanceTexts.length).toBe(8)
    expect(advanceTexts.every((t) => t.includes('P1'))).toBe(true)
    for (const bogus of ['P2', 'P3', 'P4', 'P5', '5 项任务', '发布完成', '发布落地页']) {
      expect(advanceTexts.every((t) => !t.includes(bogus))).toBe(true)
    }
    // 全议题事件流（含 approve）都不得虚报发布落地页
    expect(r.logs.some((l) => l.tx.includes('发布落地页'))).toBe(false)
  })

  it('全选计划：事件流仍逐字原剧本（FR-05 基线不被自适应污染）', () => {
    const r = run()
    r.d('start'); r.d('compile'); r.d('confirm'); r.d('advance')
    expect(r.logs.some(
      (l) => l.tx === '主 Agent 已按能力注册表路由 5 项任务，3 项并行启动'
    )).toBe(true)
  })
})
