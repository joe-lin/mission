// ============================================================================
// tests/fixtures.spec.js —— V8 事实快照比对（design.md §9 V8 / arch.md §12:360）
//
// 判据：从 prd.md 第 2 节 Markdown 表格提取字段，与 domain/fixtures.js 常量
//   逐字断言，不依赖浏览器；四类字段 = 议题原文 / DISCUSSION 4 条 /
//   P1–P5 契约 / EXEC_STEPS 8 条日志。STEP 7 白名单例外做**路径分支断言**：
//   仅在 gateDone=false 或 escalated 分支生效，授权通过路径逐字保留原文。
//
// 期望值一律从 docs/prd.md 现场解析，禁止在此文件内硬编码事实基线
//   （否则「比对」退化为两份常量互相点头，失去防漂移能力）。
// ============================================================================
import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import * as F from '@/domain/fixtures.js'
import * as E from '@/domain/engine.js'
import { createInitialState } from '@/domain/state.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
// PRD/设计/架构/评审基线已由 frontend/docs/ 迁至仓库根 docs/（2026-11-16）。
const prd = fs.readFileSync(path.join(ROOT, '..', 'docs/prd.md'), 'utf8')
const lines = prd.split('\n')

const strip = (v) => v.trim().replace(/^`|`$/g, '').trim()
const cols = (l) => l.split('|').map((x) => x.trim())
const rowOf = (prefix) => lines.find((l) => l.startsWith(prefix))
const fieldOf = (label) => strip(cols(rowOf(`| ${label} `))[3])

const ROLE_NAME = { 产品经理: 'pm', 法务: 'legal', 工程师: 'eng', 评审员: 'review' }
const STANCE_NAME = { 支持: 'support', 条件: 'cond', 反对: 'against', 收敛: 'close' }

function parseWrites(col) {
  const out = {}
  if (col === '无' || !col) return out
  for (const seg of col.split('、')) {
    const m = seg.trim().match(/^((?:P\d+)(?:\/P\d+)*)\s+([a-z]+)\s+(\d+)$/)
    if (m) for (const id of m[1].split('/')) out[id] = [m[2], Number(m[3])]
  }
  return out
}

describe('V8 · §2.1 议题与约束逐字一致', () => {
  it('topic / budget / deadline / forbid 四项与 prd 表格逐字相等', () => {
    expect(F.TOPIC_DEFAULT).toBe(fieldOf('议题描述'))
    expect(F.BUDGET_DEFAULT).toBe(fieldOf('预算上限'))
    expect(F.DEADLINE_DEFAULT).toBe(fieldOf('交付周期'))
    expect(F.FORBID_DEFAULT).toBe(fieldOf('禁止事项'))
  })

  it('起始时钟 9*60+2 = 542（→ 09:02）', () => {
    expect(F.CLOCK_DEFAULT).toBe(9 * 60 + 2)
    expect(F.CLOCK_DEFAULT).toBe(542)
    expect(rowOf('| 事件流起始时钟')).toContain('9*60+2')
  })

  it('默认召集 4 位角色逐字一致', () => {
    expect(F.ROLES_DEFAULT).toEqual(['pm', 'eng', 'review', 'legal'])
    expect(rowOf('| 默认召集角色')).toContain("['pm','eng','review','legal']")
  })
})

describe('V8 · §2.2 枚举与注册表真实 ID', () => {
  it('角色 6 位、最少召集 2 位', () => {
    expect(rowOf('| 角色')).toContain('`pm` / `eng` / `review` / `legal` / `design` / `data`')
    expect(rowOf('| 角色')).toContain('6 位，最少召集 2 位')
  })
  it('权限级别 external 描述逐字一致', () => {
    expect(rowOf('| 权限级别')).toContain('发布 / 通知 / 写库，须人工授权')
  })
  it('任务状态 7 种、done 与 escalated 均视为已收敛', () => {
    expect(rowOf('| 任务状态')).toContain('7 种')
    expect(rowOf('| 任务状态')).toContain('`done` 与 `escalated` 均视为「已收敛」')
  })
})

describe('V8 · §2.3 圆桌议事 4 条发言与共识原文', () => {
  const dRows = lines.filter((l) => /^\| 09:\d\d \| /.test(l)).map(cols)

  it('prd 表格恰有 4 条发言，fixture 亦为 4 条', () => {
    expect(dRows).toHaveLength(4)
    expect(F.DISCUSSION).toHaveLength(4)
  })

  F.DISCUSSION.forEach((d, i) => {
    it(`第 ${i + 1} 条（${d.tm}）时间/角色/立场/原文逐字一致`, () => {
      const c = dRows[i]
      expect(d.tm).toBe(c[1])
      expect(d.role).toBe(ROLE_NAME[c[2]])
      expect(d.stance).toBe(STANCE_NAME[c[3]])
      expect(d.tx).toBe(c[4])
    })
  })

  it('共识原文逐字一致', () => {
    const tx = (rowOf('- 共识原文：').match(/`([^`]+)`/) || [])[1]
    expect(F.CONSENSUS.tx).toBe(tx)
  })

  it('共识元数据 4 位角色 / 86% / 5 轮收敛', () => {
    expect(rowOf('- 共识元数据：')).toContain('参与 4 位角色')
    expect(rowOf('- 共识元数据：')).toContain('共识度 86%')
    expect(rowOf('- 共识元数据：')).toContain('5 轮收敛')
    expect(F.CONSENSUS.meta).toEqual({ roles: 4, degree: '86%', rounds: 5 })
  })
})

describe('V8 · §2.4 PLAN_SEED 5 行九字段逐字一致', () => {
  const pRows = lines.filter((l) => /^\| P[1-5] \|/.test(l)).map(cols)

  it('prd 与 fixture 均为 5 行', () => {
    expect(pRows).toHaveLength(5)
    expect(F.PLAN_SEED).toHaveLength(5)
  })

  F.PLAN_SEED.forEach((p, i) => {
    it(`${p.id} 九字段（id/title/type/deps/dod/level/agent/parallel/fail）逐字一致`, () => {
      const c = pRows[i]
      const deps = JSON.parse(strip(c[4]).replace(/'/g, '"'))
      expect(p.id).toBe(c[1])
      expect(p.title).toBe(c[2])
      expect(p.type).toBe(strip(c[3]))
      expect(p.deps).toEqual(deps)
      expect(p.dod).toBe(c[5])
      expect(p.level).toBe(strip(c[6]))
      expect(p.agent).toBe(strip(c[7]))
      expect(p.parallel).toBe(c[8] === 'true')
      expect(p.fail).toBe(c[9])
    })
  })

  it('唯一 external 任务为 P5（FR-13 / BR-13 前提）', () => {
    expect(F.PLAN_SEED.filter((p) => p.level === 'external').map((p) => p.id)).toEqual(['P5'])
  })
})

describe('V8 · §2.5 EXEC_STEPS 8 条日志与状态回写逐字一致', () => {
  const sRows = lines.filter((l) => /^\| [1-8] \| (info|ok|warn|gate) \|/.test(l)).map(cols)

  it('prd 与 fixture 均为 8 步', () => {
    expect(sRows).toHaveLength(8)
    expect(F.EXEC_STEPS).toHaveLength(8)
  })

  F.EXEC_STEPS.forEach((st, i) => {
    it(`STEP ${st.step} 日志原文 / kind / gate / writes 逐字一致`, () => {
      const c = sRows[i]
      const gate = c[5] && c[5].includes('Gate 2') ? 'Gate 2' : null
      expect(st.step).toBe(Number(c[1]))
      expect(st.kind).toBe(c[2])
      expect(st.tx).toBe(c[4])
      expect(st.gate).toBe(gate)
      expect(st.writes).toEqual(parseWrites(c[3]))
    })
  })

  it('STEP 6 触发 Gate 2、STEP 7 日志原文含「P5 发布完成」', () => {
    expect(F.EXEC_STEPS[5].gate).toBe('Gate 2')
    expect(F.EXEC_STEPS[6].tx).toBe('P4 事件字典就绪；P5 发布完成')
  })

  it('§2.6 autoTotal = 3 + EXEC_STEPS.length + 3 = 14', () => {
    expect(lines.find((l) => l.startsWith('- `autoTotal()'))).toContain('= 14')
    expect(E.AUTO_TOTAL).toBe(3 + F.EXEC_STEPS.length + 3)
  })
})

describe('V8 · STEP 7 白名单例外的路径分支断言（design.md 唯一例外）', () => {
  const whitelistLine = lines.find((l) => l.includes('v0.3 条件化日志白名单例外'))
  const ALT = 'P4 事件字典就绪；P5 未获授权，跳过发布'

  function toGate() {
    let s = createInitialState()
    const logs = []
    const d = (a, p = {}) => { const r = E.applyAction(s, a, p); s = r.state; logs.push(...r.logs); return r }
    d('start'); d('compile'); d('confirm')
    for (let i = 0; i < 6; i++) d('advance')
    return { d, logs, get s() { return s } }
  }

  it('prd §2.5 白名单段落逐字声明了生效条件（gateDone=false / escalated）', () => {
    expect(whitelistLine).toContain('gateDone=false')
    expect(whitelistLine).toContain('escalated')
    expect(whitelistLine).toContain('唯一白名单例外')
  })

  it('替换文案与 prd 表格中的 code span 逐字一致', () => {
    const m = prd.match(/`P4 事件字典就绪；P5 未获授权，跳过发布`/)
    expect(m).toBeTruthy()
    expect(m[0].slice(1, -1)).toBe(ALT)
  })

  it('授权通过路径（gateDone=true）：STEP 7 逐字保留原文，不做替换', () => {
    const g = toGate()
    g.d('approve')
    g.d('advance')
    expect(g.logs.some((l) => l.tx === F.EXEC_STEPS[6].tx)).toBe(true)
    expect(g.logs.some((l) => l.tx === ALT)).toBe(false)
  })

  it('拒绝路径（escalated）：STEP 7 替换为 ALT 且 kind=warn，全文无「发布完成」', () => {
    const g = toGate()
    g.d('reject')
    g.d('advance'); g.d('advance')
    const alt = g.logs.find((l) => l.tx === ALT)
    expect(alt).toBeTruthy()
    expect(alt.kind).toBe('warn')
    expect(g.logs.some((l) => l.tx.includes('发布完成'))).toBe(false)
  })

  it('Escape 取消路径（gateDone=false）：同样替换且 P5 不得为 done', () => {
    const g = toGate()
    g.d('gate-cancel')
    g.d('advance'); g.d('advance')
    expect(g.logs.find((l) => l.tx === ALT)).toBeTruthy()
    expect(g.logs.some((l) => l.tx.includes('发布完成'))).toBe(false)
    expect(E.taskOf(g.s, 'P5').status).not.toBe('done')
  })

  it('白名单仅作用于 STEP 7：其余 7 条日志在拒绝路径仍逐字保留', () => {
    const g = toGate()
    g.d('reject')
    g.d('advance'); g.d('advance')
    const others = F.EXEC_STEPS.filter((st) => st.step !== 7 && st.step <= 8)
    others.forEach((st) => expect(g.logs.some((l) => l.tx === st.tx)).toBe(true))
  })
})
