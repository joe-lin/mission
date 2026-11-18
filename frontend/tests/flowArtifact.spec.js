// Mission Control · 编排产物展示模型（domain/flowArtifact.js）单测
//
// 判据：五步产物各自归一为语义化 view model；未知结构有兜底不丢产物；
// markdown 表格被剥离成表格而不是退化成段落。

import { describe, it, expect } from 'vitest'
import {
  flowArtifactView,
  parseMdTables,
  parseMdBlocks,
  inlineSegments,
  stepReuseView,
  acceptanceView,
  flowDeliveryView
} from '@/domain/flowArtifact.js'

describe('flowArtifactView · 五步归一', () => {
  it('Step1 约束：目标/约束成列表，议题成标题文本', () => {
    const v = flowArtifactView(1, {
      topic: '「小ai导购」上线前准备',
      goals: ['完成竞品调研'],
      constraints: ['需在上线前完成']
    })
    expect(v.kind).toBe('constraints')
    expect(v.topic).toBe('「小ai导购」上线前准备')
    expect(v.goals).toEqual(['完成竞品调研'])
    expect(v.constraints).toEqual(['需在上线前完成'])
  })

  it('Step2 议事：调研/合规/技术三块分离，合规未通过可辨', () => {
    const v = flowArtifactView(2, {
      research: {
        competitors: ['淘宝问问', '京东言犀'],
        market_gap: '缺中立比价',
        recommendations: ['聚焦 3C 品类']
      },
      compliance: {
        risk_items: ['爬取竞品评论可能违反个保法'],
        passed: false,
        fix_suggestions: ['只采公开合法渠道']
      },
      tech: '## 总体结论\n整体可行'
    })
    expect(v.kind).toBe('deliberation')
    expect(v.research.competitors).toHaveLength(2)
    expect(v.research.marketGap).toBe('缺中立比价')
    expect(v.compliance.passed).toBe(false)
    expect(v.compliance.risks).toHaveLength(1)
    expect(v.compliance.fixes[0]).toBe('只采公开合法渠道')
    expect(v.tech.hasContent).toBe(true)
  })

  it('Step3 计划：任务表含代号/标题/依赖', () => {
    const v = flowArtifactView(3, {
      tasks: [
        { code: 'T01', title: '定位品类', deps: [] },
        { code: 'T03', title: '官方数据源接入', deps: ['T01'] }
      ],
      deadline: '上线前',
      owner: '项目组'
    })
    expect(v.kind).toBe('plan')
    expect(v.tasks[1].deps).toEqual(['T01'])
    expect(v.tasks[0].deps).toEqual([])
    expect(v.deadline).toBe('上线前')
  })

  it('Step4 派发：统计与任务状态标签归一', () => {
    const v = flowArtifactView(4, {
      execution_result: '共 3 项任务',
      tasks: [
        {
          code: 'T01', title: 'A', status: 'done', answer: '完成', wave: 1,
          agent: '子任务执行官-T01', model: 'hy', at: '2026-11-18 10:00:00',
          elapsed_ms: 2345, run_id: 'run-1'
        },
        { code: 'T02', title: 'B', status: 'failed', reason: '超时', wave: 1 },
        { code: 'T03', title: 'C', status: 'blocked', wave: 2 }
      ],
      summary: { total: 3, done: 1, failed: 1, blocked: 1 }
    })
    expect(v.kind).toBe('dispatch')
    expect(v.summary).toEqual({ total: 3, done: 1, failed: 1, blocked: 1 })
    expect(v.tasks[0].statusLabel).toBe('已完成')
    expect(v.tasks[0].statusKind).toBe('ok')
    // 第一梯队 #4：任务级调用轨迹字段（旧数据缺字段兜底为 0/空）
    expect(v.tasks[0].agent).toBe('子任务执行官-T01')
    expect(v.tasks[0].model).toBe('hy')
    expect(v.tasks[0].at).toBe('2026-11-18 10:00:00')
    expect(v.tasks[0].elapsedMs).toBe(2345)
    expect(v.tasks[0].runId).toBe('run-1')
    expect(v.tasks[1].elapsedMs).toBe(0)
    expect(v.tasks[1].agent).toBe('')
    expect(v.tasks[1].statusKind).toBe('bad')
    // 失败任务的 reason 是失败原因，不混入交付内容（走 hint 通道）
    expect(v.tasks[1].answer).toBe('')
    expect(v.tasks[1].hint).toBe('超时')
    expect(v.tasks[2].statusKind).toBe('warn')
  })

  it('Step5 验收：PASS/REJECTED 映射到语义色，issues 成列表', () => {
    const pass = flowArtifactView(5, { status: 'PASS', summary: '达标', issues: [] })
    expect(pass.statusKind).toBe('ok')
    const rej = flowArtifactView(5, { status: 'REJECTED', summary: '不达标', issues: ['缺交付物'] })
    expect(rej.statusKind).toBe('bad')
    expect(rej.issues).toEqual(['缺交付物'])
  })

  it('未知结构走兜底：raw 保留产物文本，不抛错', () => {
    const v = flowArtifactView(9, { 神秘字段: 1 })
    expect(v.kind).toBe('raw')
    expect(v.text).toContain('神秘字段')
  })

  it('step 未知但内容可辨时按特征兜底，不丢产物', () => {
    const v = flowArtifactView(0, { status: 'PASS', summary: 'x', issues: [] })
    expect(v.kind).toBe('verdict')
  })

  it('畸形输入不抛错', () => {
    expect(() => flowArtifactView(1, null)).not.toThrow()
    expect(() => flowArtifactView(3, { tasks: 'not-an-array' })).not.toThrow()
    expect(flowArtifactView(3, { tasks: 'not-an-array' }).tasks).toEqual([])
  })
})

describe('markdown 解析', () => {
  const MD = [
    '## 总体结论',
    '',
    '整体技术可行。',
    '',
    '| 模块 | 可行性 |',
    '|---|---|',
    '| 对话引擎 | 高 |',
    '| 比价层 | 中 |',
    '',
    '- 要点一',
    '- 要点二'
  ].join('\n')

  it('parseMdTables 抽出表头与数据行', () => {
    const tables = parseMdTables(MD)
    expect(tables).toHaveLength(1)
    expect(tables[0].header).toEqual(['模块', '可行性'])
    expect(tables[0].rows).toEqual([
      ['对话引擎', '高'],
      ['比价层', '中']
    ])
  })

  it('parseMdBlocks 产出标题/段落/列表，且不含表格行', () => {
    const blocks = parseMdBlocks(MD)
    const types = blocks.map((b) => b.type)
    expect(types).toContain('h')
    expect(types).toContain('p')
    expect(types).toContain('ul')
    const texts = blocks.map((b) => b.text || (b.items || []).join('')).join('\n')
    expect(texts).not.toContain('| 模块 |')
  })

  it('Step2 的技术评估把表格从正文块剥离（不渲染成带竖线的段落）', () => {
    const v = flowArtifactView(2, { tech: MD })
    expect(v.tech.tables).toHaveLength(1)
    const joined = v.tech.blocks.map((b) => b.text || (b.items || []).join('')).join('\n')
    expect(joined).not.toContain('|---')
    expect(joined).not.toContain('| 对话引擎 |')
  })
})

describe('子任务 answer 的展示模型', () => {
  const ANS = [
    '# T1 交付: 竞品数据源白名单（公开渠道/授权API）',
    '',
    '--- ## 一、交付物',
    '',
    '1. 竞品调研合规覆盖 ✅ **状态**：基础包已就位',
    '   - **一、** 数据源白名单（类别|允许来源）',
    '',
    '## 二、验收口径',
    '',
    '**结论**：本 Agent 为只读分析。'
  ].join('\n')

  const one = (answer) =>
    flowArtifactView(4, {
      summary: { total: 1, done: 1, failed: 0, blocked: 0 },
      tasks: [{ code: 'T1', title: '数据源授权申请', status: 'done', answer, wave: 1 }]
    }).tasks[0]

  it('折叠态摘要剥掉「T1 交付：」固定前缀且不含 ** 强调标记', () => {
    const t = one(ANS)
    expect(t.headline).toBe('竞品数据源白名单（公开渠道/授权API）')
    expect(t.headline).not.toContain('**')
    expect(t.headline).not.toContain('交付')
  })

  it('产出摘要的首块不进正文（折叠行与正文不重复）', () => {
    const t = one(ANS)
    expect(t.blocks.some((b) => (b.text || '').includes('T1 交付'))).toBe(true)
    expect(t.bodyBlocks.some((b) => (b.text || '').includes('T1 交付'))).toBe(false)
  })

  it('摘要与任务标题一字不差时不重复展示', () => {
    const same = flowArtifactView(4, {
      summary: { total: 1, done: 1, failed: 0, blocked: 0 },
      tasks: [{ code: 'T01', title: '竞品数据源白名单（公开渠道/授权API）', status: 'done', answer: ANS }]
    }).tasks[0]
    expect(same.headline).toBe('')
  })

  it('「--- ## 标题」同行写法拆成分隔线 + 标题', () => {
    const t = one(ANS)
    const kinds = t.blocks.map((b) => b.type)
    expect(kinds).toContain('hr')
    const heads = t.blocks.filter((b) => b.type === 'h').map((b) => b.text)
    expect(heads).toContain('一、交付物')
  })

  it('正文块带 segments：**加粗** 被拆成 bold 段（供模板用 <strong>）', () => {
    const t = one(ANS)
    const p = t.blocks.find((b) => b.type === 'p')
    expect(p.segments.some((s) => s.bold && s.text === '结论')).toBe(true)
    const li = t.blocks.find((b) => b.type === 'ol')
    expect(li.itemSegments[0].some((s) => s.bold)).toBe(true)
  })

  it('列表项按层级归入 ol / ul', () => {
    const t = one(ANS)
    expect(t.blocks.some((b) => b.type === 'ol' && b.items.length >= 1)).toBe(true)
  })

  it('空 answer 不炸：headline 空、blocks 空', () => {
    const t = one('')
    expect(t.headline).toBe('')
    expect(t.blocks).toEqual([])
  })

  it('inlineSegments 正确拆 **强调**', () => {
    expect(inlineSegments('前置 **重点** 后置')).toEqual([
      { text: '前置 ', bold: false },
      { text: '重点', bold: true },
      { text: ' 后置', bold: false }
    ])
    expect(inlineSegments('未闭合 **强调')).toEqual([
      { text: '未闭合 **强调', bold: false }
    ])
  })
})

describe('失败原因的人话映射与重跑标志', () => {
  const task = (t) =>
    flowArtifactView(4, { summary: { total: 1, done: 0, failed: 1, blocked: 0 }, tasks: [t] }).tasks[0]

  it('execution_not_expired 映射为可读说明与处置建议', () => {
    const t = task({ code: 'T08', title: 'X', status: 'failed', reason: 'execution_not_expired' })
    expect(t.canRetry).toBe(true)
    expect(t.hint).toContain('票据已过期')
    expect(t.hint).toContain('重新授权')
    expect(t.hint).not.toContain('execution_not_expired')
  })

  it('未识别的失败原因原样透出（不丢信息）', () => {
    const t = task({ code: 'T09', title: 'X', status: 'failed', reason: 'some_new_guard_rule' })
    expect(t.hint).toBe('some_new_guard_rule')
  })

  it('非失败任务无重跑标志与提示', () => {
    const t = task({ code: 'T01', title: 'X', status: 'done', answer: 'ok' })
    expect(t.canRetry).toBe(false)
    expect(t.hint).toBe('')
  })
})

describe('stepReuseView · 步骤级沿用标记（T2）', () => {
  it('无退回记录 → 本轮新生成', () => {
    expect(stepReuseView({ step_no: 2 }, [])).toEqual({ kind: 'fresh', label: '本轮新生成' })
    expect(stepReuseView({ step_no: 2 }, null)).toEqual({ kind: 'fresh', label: '本轮新生成' })
  })

  it('以最后一次退回为界：界前沿用、界含及之后重跑', () => {
    const rollbacks = [
      { from_step: 3, reason: '第一次' },
      { from_step: 5, reason: '第二次' }
    ]
    // 最后一次退到 Step 5 → 1..4 沿用，5 重跑
    expect(stepReuseView({ step_no: 1 }, rollbacks).kind).toBe('reused')
    expect(stepReuseView({ step_no: 4 }, rollbacks).kind).toBe('reused')
    expect(stepReuseView({ step_no: 5 }, rollbacks).kind).toBe('fresh')
    expect(stepReuseView({ step_no: 1 }, rollbacks).label).toBe('沿用待复核')
  })

  it('退回 Step 3 时，Step 1-2 沿用、Step 3 起重跑', () => {
    const rb = [{ from_step: 3 }]
    expect(stepReuseView({ step_no: 2 }, rb).kind).toBe('reused')
    expect(stepReuseView({ step_no: 3 }, rb).kind).toBe('fresh')
  })

  it('脏数据不抛错', () => {
    expect(stepReuseView(null, null).kind).toBe('fresh')
    expect(stepReuseView({}, [{ from_step: 'bad' }]).kind).toBe('fresh')
  })
})

describe('acceptanceView · Step 5 确定性机检证据（第一梯队 #1）', () => {
  it('三条断言全过 → present + ok，标签可读', () => {
    const v = acceptanceView({
      ok: true,
      checks: [
        { id: 'status_enum', ok: true, detail: 'status=PASS' },
        { id: 'issues_guard', ok: true, detail: 'issues=0' },
        { id: 'dispatch_guard', ok: true, detail: 'failed=0' }
      ]
    })
    expect(v.present).toBe(true)
    expect(v.ok).toBe(true)
    expect(v.checks).toHaveLength(3)
    expect(v.checks[0].label).toBe('验收结论合法（PASS / REJECTED）')
    expect(v.checks.every((c) => c.ok)).toBe(true)
  })

  it('机检未通过 → ok=false，失败断言保留原文 detail', () => {
    const v = acceptanceView({
      ok: false,
      checks: [{ id: 'issues_guard', ok: false, detail: 'issues=1 status=PASS' }]
    })
    expect(v.present).toBe(true)
    expect(v.ok).toBe(false)
    expect(v.checks[0].ok).toBe(false)
    expect(v.checks[0].detail).toBe('issues=1 status=PASS')
  })

  it('旧数据缺字段 → present=false，不崩、不误报通过', () => {
    expect(acceptanceView(null).present).toBe(false)
    expect(acceptanceView({}).present).toBe(false)
    expect(acceptanceView(undefined).ok).toBe(false)
  })
})

describe('flowDeliveryView · 编排口径的结果交付（同屏口径一致）', () => {
  const step4 = (tasks) => [{ step_no: 4, artifact: {
    tasks,
    summary: {
      total: tasks.length,
      done: tasks.filter((t) => t.status === 'done').length,
      failed: tasks.filter((t) => t.status === 'failed').length,
      blocked: 0
    }
  } }]

  it('14 项全 done → 达成度 100%，无未完成项', () => {
    const tasks = Array.from({ length: 14 }, (_, i) => ({
      code: `T${String(i + 1).padStart(2, '0')}`, title: `任务${i + 1}`, status: 'done'
    }))
    const v = flowDeliveryView(step4(tasks))
    expect(v.present).toBe(true)
    expect(v.total).toBe(14)
    expect(v.doneCount).toBe(14)
    expect(v.achievement).toBe(100)
    expect(v.unfinished).toHaveLength(0)
    expect(v.deliverables).toHaveLength(14)
  })

  it('混合 done/failed → 达成度按 done/total，未完成项含失败者', () => {
    const v = flowDeliveryView(step4([
      { code: 'T01', title: 'A', status: 'done' },
      { code: 'T02', title: 'B', status: 'done' },
      { code: 'T03', title: 'C', status: 'failed' }
    ]))
    expect(v.achievement).toBe(67)
    expect(v.unfinished).toHaveLength(1)
    expect(v.unfinished[0]).toMatchObject({ code: 'T03', status: 'failed', label: '失败' })
  })

  it('无 Step 4 artifact → present=false，界面回退本地引擎态', () => {
    expect(flowDeliveryView([]).present).toBe(false)
    expect(flowDeliveryView([{ step_no: 1, artifact: {} }]).present).toBe(false)
    expect(flowDeliveryView(null).deliverables).toEqual([])
  })
})
