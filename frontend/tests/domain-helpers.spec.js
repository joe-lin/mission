// ============================================================================
// tests/domain-helpers.spec.js —— V1 领域层辅助函数单测
// （arch.md §12 / A-PLAN §4 V1；coverage.include = ['src/domain/**']）
//
// 分工：engine.spec.js 测状态机行为，fixtures.spec.js 测事实快照，
// 本文件测 format / registry / state 三个纯函数模块的全部导出与可达分支。
// 不构造畸形 state 去覆盖 engine.js 内部的冗余兜底分支（那些分支在
// createInitialState() 保证的完整输入下不可达，硬凑会写出无语义的用例）。
// ============================================================================
import { describe, it, expect } from 'vitest'
import { esc, clockToTime, percent, labelOf, stamp, formatGeneratedAt, toUtcIso } from '@/domain/format.js'
import {
  ROLES, AGENTS, TYPES, LEVELS, STANCES, STAGES, GATES, ROLE_IDS,
  isValidRole, roleById, roleName, roleColor,
  agentById, agentName, agentColor,
  typeById, typeName, agentForType,
  levelById, levelName, stanceById, stanceName, stageById, stageName
} from '@/domain/registry.js'
import { clonePlan, createInitialState, snapshotState } from '@/domain/state.js'
import { PLAN_SEED, TOPIC_DEFAULT } from '@/domain/fixtures.js'

describe('format.js · 文本 / 时钟 / 百分比 / 标签 / 事件戳', () => {
  it('esc：null 与 undefined 归空串，五种字符逐一转义，& 优先处理', () => {
    expect(esc(null)).toBe('')
    expect(esc(undefined)).toBe('')
    expect(esc('')).toBe('')
    expect(esc('<a href="x" title="y">A & B \' C</a>'))
      .toBe('&lt;a href=&quot;x&quot; title=&quot;y&quot;&gt;A &amp; B &#39; C&lt;/a&gt;')
    expect(esc(0)).toBe('0')
  })

  it('clockToTime：分钟计数转 HH:MM，跨日取模、负数回卷、补零', () => {
    expect(clockToTime(542)).toBe('09:02')
    expect(clockToTime(0)).toBe('00:00')
    expect(clockToTime(1439)).toBe('23:59')
    expect(clockToTime(1440)).toBe('00:00')
    expect(clockToTime(1441)).toBe('00:01')
    expect(clockToTime(-1)).toBe('23:59')
  })

  it('percent：四舍五入；非数值 / null / undefined 一律归 0%', () => {
    expect(percent(42.4)).toBe('42%')
    expect(percent(42.6)).toBe('43%')
    expect(percent(0)).toBe('0%')
    expect(percent('x')).toBe('0%')
    expect(percent(null)).toBe('0%')
    expect(percent(undefined)).toBe('0%')
  })

  it('labelOf：命中取 name，未命中与空列表回退 id', () => {
    expect(labelOf(ROLES, 'pm')).toBe('产品经理')
    expect(labelOf(ROLES, 'nope')).toBe('nope')
    expect(labelOf(null, 'x')).toBe('x')
    expect(labelOf(undefined, 'x')).toBe('x')
  })

  it('stamp：seq / tm / kind / tx 四字段齐备，tm 走 clockToTime', () => {
    expect(stamp(3, 542, 'ok', '已确认')).toEqual({ seq: 3, tm: '09:02', kind: 'ok', tx: '已确认' })
  })

  it('formatGeneratedAt：UTC ISO 按本机时区给 HH:MM / 含年月日完整时间；无效值回空串', () => {
    const iso = '2026-11-15T05:32:15Z'
    const d = new Date(iso)
    const p = (n) => String(n).padStart(2, '0')
    const hhmm = `${p(d.getHours())}:${p(d.getMinutes())}`
    expect(formatGeneratedAt(iso, 'time')).toBe(hhmm)
    expect(formatGeneratedAt(iso)).toBe(
      `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${hhmm}:${p(d.getSeconds())}`
    )
    expect(formatGeneratedAt('')).toBe('')
    expect(formatGeneratedAt(null)).toBe('')
    expect(formatGeneratedAt('not-a-date')).toBe('')
  })

  it('toUtcIso：后端 created_at 转带时区 ISO；畸形值回 null', () => {
    expect(toUtcIso('2026-11-15 05:29:59')).toBe('2026-11-15T05:29:59Z')
    expect(toUtcIso('2026-11-15 06:05:53')).toBe('2026-11-15T06:05:53Z')
    expect(toUtcIso('09:04')).toBeNull()
    expect(toUtcIso('2026-11-15T05:29:59Z')).toBeNull()
    expect(toUtcIso('')).toBeNull()
    expect(toUtcIso(null)).toBeNull()
    expect(toUtcIso(42)).toBeNull()
  })
})

describe('registry.js · 枚举规模与查询辅助（含未命中回退）', () => {
  it('七组常量规模固定（附录 A.1 身份色机检的实际值输入）', () => {
    expect(ROLES).toHaveLength(6)
    expect(AGENTS).toHaveLength(5)
    expect(TYPES).toHaveLength(5)
    expect(LEVELS).toHaveLength(3)
    expect(STANCES).toHaveLength(4)
    expect(STAGES).toHaveLength(5)
    expect(GATES).toEqual(['Gate 1', 'Gate 2', 'Gate 3'])
    expect(ROLE_IDS).toEqual(ROLES.map((r) => r.id))
  })

  it('isValidRole：白名单内 true，未知 false', () => {
    expect(isValidRole('pm')).toBe(true)
    expect(isValidRole('data')).toBe(true)
    expect(isValidRole('nope')).toBe(false)
  })

  it('byId 系查询：命中返回实体，未命中返回 null', () => {
    expect(roleById('pm')).toBe(ROLES[0])
    expect(roleById('nope')).toBeNull()
    expect(agentById('research')).toBe(AGENTS[0])
    expect(agentById('nope')).toBeNull()
    expect(typeById('build')).toBe(TYPES[2])
    expect(typeById('nope')).toBeNull()
    expect(levelById('read')).toBe(LEVELS[0])
    expect(levelById('nope')).toBeNull()
    expect(stanceById('support')).toBe(STANCES[0])
    expect(stanceById('nope')).toBeNull()
    expect(stageById(3)).toBe(STAGES[2])
    expect(stageById(99)).toBeNull()
  })

  it('name 系查询：命中取 name，未命中回退 id', () => {
    expect(roleName('pm')).toBe('产品经理')
    expect(roleName('nope')).toBe('nope')
    expect(agentName('research')).toBe('研究')
    expect(agentName('nope')).toBe('nope')
    expect(typeName('build')).toBe('工程构建')
    expect(typeName('nope')).toBe('nope')
    expect(levelName('external')).toBe('外部副作用')
    expect(levelName('nope')).toBe('nope')
    expect(stanceName('cond')).toBe('条件')
    expect(stanceName('nope')).toBe('nope')
    expect(stageName(5)).toBe('结果交付')
    expect(stageName(99)).toBe(99) // STAGES 的 id 是数字，回退 id 保持原类型
  })

  it('color 系查询：命中取身份色，未命中回退 var(--muted)', () => {
    expect(roleColor('pm')).toBe('#C2410C')
    expect(roleColor('nope')).toBe('var(--muted)')
    expect(agentColor('research')).toBe('#1E6091')
    expect(agentColor('nope')).toBe('var(--muted)')
  })

  it('agentForType：命中返回子 Agent id，未命中返回 null', () => {
    expect(agentForType('compliance')).toBe('legal')
    expect(agentForType('nope')).toBeNull()
  })
})

describe('state.js · 初始状态工厂与防御性快照', () => {
  it('clonePlan：逐行深拷贝 deps，on=true，绝不污染 PLAN_SEED', () => {
    const a = clonePlan()
    const b = clonePlan()
    expect(a).toHaveLength(PLAN_SEED.length)
    expect(a.every((p) => p.on === true)).toBe(true)
    expect(a[0].deps).not.toBe(PLAN_SEED[0].deps)
    a[0].deps.push('X')
    a[1].title = '被改过'
    expect(PLAN_SEED[0].deps).not.toContain('X')
    expect(PLAN_SEED[1].title).not.toBe('被改过')
    expect(b[0].deps).not.toContain('X')
  })

  it('createInitialState：默认值齐备，clock 不进引擎 state', () => {
    const s = createInitialState()
    expect(s.topic).toBe(TOPIC_DEFAULT)
    expect(s.plan).toHaveLength(PLAN_SEED.length)
    expect(s.taskOf).toBeUndefined()
    expect(s).not.toHaveProperty('clock')
    expect(s.stage).toBe(1)
    expect(s.maxStage).toBe(1)
    expect(s.gateOpen).toBe(false)
    expect(s.gateDone).toBe(false)
    expect(s.gateManual).toBe(false)
    expect(s.auto).toBe(false)
    expect(s.autoRunning).toBe(false)
    expect(s.autoSteps).toBe(0)
    expect(s.execStep).toBe(0)
    expect(s.seq).toBe(0)
    expect(s.tasks).toEqual({})
  })

  it('createInitialState(keep)：只保留 auto / gateManual；undefined 走 ?? 默认值', () => {
    const kept = createInitialState({ auto: true, gateManual: true })
    expect(kept.auto).toBe(true)
    expect(kept.gateManual).toBe(true)
    expect(kept.stage).toBe(1)
    const undef = createInitialState({ auto: undefined, gateManual: undefined })
    expect(undef.auto).toBe(false)
    expect(undef.gateManual).toBe(false)
    const zero = createInitialState({ auto: false, gateManual: false })
    expect(zero.auto).toBe(false)
  })

  it('snapshotState：roles / plan.deps / tasks 三层防御性拷贝，改副本不回写原状态', () => {
    const s = createInitialState()
    s.tasks.P1 = { status: 'running', progress: 30 }
    const snap = snapshotState(s)
    snap.roles.push('intruder')
    snap.plan[0].deps.push('Z')
    snap.tasks.P1.status = 'done'
    expect(s.roles).not.toContain('intruder')
    expect(s.plan[0].deps).not.toContain('Z')
    expect(s.tasks.P1.status).toBe('running')
    expect(snap.roles).not.toBe(s.roles)
    expect(snap.plan[0]).not.toBe(s.plan[0])
    expect(snap.tasks.P1).not.toBe(s.tasks.P1)
  })

  it('snapshotState：字段缺失时按 || 兜底为空集合，plan 项缺 deps 补空数组', () => {
    const empty = snapshotState({})
    expect(empty.roles).toEqual([])
    expect(empty.plan).toEqual([])
    expect(empty.tasks).toEqual({})
    const partial = snapshotState({ plan: [{ id: 'P1' }] })
    expect(partial.plan[0].deps).toEqual([])
    const nullish = snapshotState({ roles: null, plan: null, tasks: null })
    expect(nullish.roles).toEqual([])
    expect(nullish.plan).toEqual([])
    expect(nullish.tasks).toEqual({})
  })
})
