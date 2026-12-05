// Mission Control · 5 步编排产物的**结构化展示模型**（domain 纯函数层）
//
// 为什么需要它：编排产物原本以 JSON.stringify 直陈（<pre> 倾倒），用户要读
//   「8 个竞品 / 6 条合规风险 / 14 条任务」，却只能在一坨 JSON 里翻。本模块把
//   每步 artifact 归一为语义化 view model，由 Vue 模板渲染（ADR-011 禁 v-html，
//   插值一律走模板自动转义，LLM 文本不拼 HTML）。
//
// 约束：domain/ 不得 import Vue / Pinia / 组件 —— 本文件只产出纯数据。
// 兜底：任何不认识的结构都落到 { kind: 'raw' }，由调用方按纯文本渲染，
//       永不抛错、永不吞掉产物。
//
// 结构对照（后端 agent/runtime/mission_flow.py）：
//   Step1 MissionConstraints { topic, goals[], constraints[] }
//   Step2 { research{competitors[],market_gap,recommendations[]},
//           compliance{risk_items[],passed,fix_suggestions[]}, tech }
//   Step3 ExecutionPlan { tasks[{code,title,deps[]}], deadline, owner }
//   Step4 { execution_result, tasks[{code,title,status,answer,run_id,wave}],
//           summary{total,done,failed,blocked}, dispatch, source }
//   Step5 FinalReport { status, summary, issues[] }

const asList = (v) => (Array.isArray(v) ? v.filter((x) => x !== null && x !== undefined) : [])
const asText = (v) => (typeof v === 'string' ? v : v == null ? '' : String(v))

// ── 轻量 Markdown 表格解析（技术评估是 markdown 文本，含 | 表格）─────
// 只处理「表头 + 分隔行 + 数据行」这一种结构，够用且不引第三方依赖。
// 表格的识别与行范围计算被 parseMdTables / parseMdBlocks / techView 共用，
// 保证「表格行不会同时出现在正文块里」这一口径只有一处实现。
function _scanTables(lines) {
  const tables = []
  const tableLines = new Set()
  for (let i = 0; i + 1 < lines.length; i += 1) {
    // markdown 表格结构：表头行 → 分隔行(|---|) → 数据行…
    const sep = lines[i + 1]
    if (!sep.includes('-')) continue
    if (!/^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$/.test(sep)) continue
    if (!lines[i].includes('|')) continue
    const header = splitRow(lines[i])
    const body = []
    let j = i + 2
    while (j < lines.length && lines[j].includes('|') && lines[j].trim() !== '') {
      body.push(splitRow(lines[j]))
      j += 1
    }
    tables.push({ header, rows: body })
    for (let k = i; k < j; k += 1) tableLines.add(k)
    i = j - 1
  }
  return { tables, tableLines }
}

export function parseMdTables(text) {
  return _scanTables(asText(text).split('\n')).tables
}

function splitRow(line) {
  let s = asText(line).trim()
  if (s.startsWith('|')) s = s.slice(1)
  if (s.endsWith('|')) s = s.slice(0, -1)
  return s.split('|').map((c) => c.trim())
}

// ── 行内强调：**加粗** → 分段，交模板用 <strong> 渲染（禁 v-html）────
export function inlineSegments(text) {
  const src = asText(text)
  const out = []
  let i = 0
  while (i < src.length) {
    const start = src.indexOf('**', i)
    if (start === -1) {
      out.push({ text: src.slice(i), bold: false })
      break
    }
    const end = src.indexOf('**', start + 2)
    if (end === -1) {
      out.push({ text: src.slice(i), bold: false })
      break
    }
    if (start > i) out.push({ text: src.slice(i, start), bold: false })
    out.push({ text: src.slice(start + 2, end), bold: true })
    i = end + 2
  }
  return out.filter((s) => s.text !== '')
}

// Markdown 正文 → 段落块（标题 / 列表项 / 普通段落 / 分隔线），供模板逐块渲染。
// 表格行整体跳过（表格由 parseMdTables 单独产出），避免表格退化成带竖线的段落。
// 文本块额外产出 segments（**加粗** 分段），模板用 <strong> 渲染，不用 v-html。
export function parseMdBlocks(text) {
  const allLines = asText(text).split('\n')
  const { tableLines } = _scanTables(allLines)
  const lines = allLines.filter((_, idx) => !tableLines.has(idx))
  const blocks = []
  let para = []
  let list = null
  const flushPara = () => {
    if (para.length) {
      blocks.push({
        type: 'p',
        text: para.join(' ').trim(),
        segments: inlineSegments(para.join(' ').trim())
      })
      para = []
    }
  }
  const flushList = () => {
    if (list && list.items.length) {
      blocks.push({
        type: list.type,
        items: list.items,
        itemSegments: list.items.map((it) => inlineSegments(it))
      })
    }
    list = null
  }
  // 队列式消费：行首分隔线后可能还跟着内容（LLM 常写「--- ## 一、交付物」），
  // 拆成 hr + 剩余内容，剩余内容重新入队按普通行处理。
  const queue = lines.slice()
  let qi = 0
  while (qi < queue.length) {
    const trimmed = queue[qi].trim()
    qi += 1
    if (!trimmed) {
      flushPara()
      flushList()
      continue
    }
    const hr = /^(-{3,}|\*{3,}|_{3,})\s*(.*)$/.exec(trimmed)
    if (hr) {
      flushPara()
      flushList()
      blocks.push({ type: 'hr' })
      const rest = hr[2].trim()
      if (rest) queue.splice(qi, 0, rest)
      continue
    }
    const cnSec = /^([一二三四五六七八九十百]+)\s*[、.．]\s*(\S.*)$/.exec(trimmed)
    if (cnSec && trimmed.length <= 30) {
      // 中文序号分节（「一、复核定位」）——子 Agent 常用这种无 # 的分节写法，
      // 独占一行且较短，按二级标题处理，比当普通段落更贴合作者意图。
      flushPara()
      flushList()
      blocks.push({
        type: 'h',
        level: 2,
        text: trimmed,
        segments: inlineSegments(trimmed)
      })
      continue
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(trimmed)
    if (h) {
      flushPara()
      flushList()
      blocks.push({
        type: 'h',
        level: h[1].length,
        text: h[2],
        segments: inlineSegments(h[2])
      })
      continue
    }
    const ul = /^[-*+]\s+(.*)$/.exec(trimmed)
    if (ul) {
      flushPara()
      if (!list) list = { type: 'ul', items: [] }
      list.items.push(ul[1])
      continue
    }
    const ol = /^\d+[.)]\s+(.*)$/.exec(trimmed)
    if (ol) {
      flushPara()
      if (!list) list = { type: 'ol', items: [] }
      list.items.push(ol[1])
      continue
    }
    flushList()
    para.push(trimmed)
  }
  flushPara()
  flushList()
  return blocks
}

// 技术评估 = markdown 文本 → 标题 / 表格 / 列表 / 段落 的组合
// 表格必须先剥离，否则表格行会退化成普通段落（渲染出 | 竖线的原文）。
function techView(text) {
  return markdownView(text)
}

// 通用 markdown → 视图模型（标题/段落/列表/表格 + **加粗** segments）。
// 供 Step4 技术评估与执行页 TaskRow 的 AI 正文共用，避免两处各写一套解析。
export function markdownView(text) {
  const src = asText(text)
  const { tables } = _scanTables(src.split('\n'))
  return {
    blocks: parseMdBlocks(src),
    tables,
    hasContent: src.trim().length > 0
  }
}

// ── 各步 view model ────────────────────────────────────────────────
export function constraintsView(artifact) {
  const a = artifact || {}
  return {
    kind: 'constraints',
    topic: asText(a.topic),
    goals: asList(a.goals).map(asText).filter(Boolean),
    constraints: asList(a.constraints).map(asText).filter(Boolean)
  }
}

export function deliberationView(artifact) {
  const a = artifact || {}
  const r = a.research || {}
  const c = a.compliance || {}
  // 同源并前置：Step2 artifact 可能携带 D4 圆桌议事（与顶部 Stage02 页面同源）。
  // 字段口径与 deliberation.read() 的 DTO 逐字一致，避免两处展示各写一套解析。
  const d4 = a.deliberation
  const hasDeliberation = !!(d4 && d4.source === 'dynamic' && Array.isArray(d4.discussion) && d4.discussion.length)
  const discussion = hasDeliberation ? d4.discussion.map((s) => ({
    role: asText(s && s.role),
    stance: asText(s && s.stance),
    tx: asText(s && s.tx),
    at: asText(s && s.at)
  })) : []
  const dc = hasDeliberation ? (d4.consensus || {}) : {}
  const consensus = hasDeliberation ? {
    tx: asText(dc.tx),
    meta: {
      roles: Number((dc.meta && dc.meta.roles) || 0),
      degree: asText(dc.meta && dc.meta.degree),
      rounds: Number((dc.meta && dc.meta.rounds) || 0)
    },
    verdict: dc.verdict || null
  } : null
  return {
    kind: 'deliberation',
    hasDeliberation,
    discussion,
    consensus,
    research: {
      competitors: asList(r.competitors).map(asText).filter(Boolean),
      marketGap: asText(r.market_gap),
      recommendations: asList(r.recommendations).map(asText).filter(Boolean)
    },
    compliance: {
      passed: c.passed !== false,
      risks: asList(c.risk_items).map(asText).filter(Boolean),
      fixes: asList(c.fix_suggestions).map(asText).filter(Boolean)
    },
    tech: techView(a.tech)
  }
}

export function planView(artifact) {
  const a = artifact || {}
  const tasks = asList(a.tasks).map((t) => ({
    code: asText(t && t.code),
    title: asText(t && t.title),
    deps: asList(t && t.deps).map(asText).filter(Boolean)
  }))
  return {
    kind: 'plan',
    tasks,
    deadline: asText(a.deadline),
    owner: asText(a.owner),
    // 产物统一（A 方案）：plan_item=用户确认的唯一事实源；llm_fallback=未落库时兜底。
    source: asText(a.source)
  }
}

const DISPATCH_STATUS = {
  done: { label: '已完成', kind: 'ok' },
  failed: { label: '失败', kind: 'bad' },
  blocked: { label: '阻塞', kind: 'warn' },
  running: { label: '执行中', kind: 'info' },
  queued: { label: '待执行', kind: 'default' }
}

// 失败原因：后端 guard 返回的是校验名（如 execution_not_expired），直接显示
// 用户看不懂。这里映射成人话 + 处置建议；未识别的原样透出（不丢信息）。
const FAIL_REASON = {
  execution_not_expired:
    '执行票据已过期（单轮派发耗时超出票据有效期），需重新授权后再重跑',
  execution_authorization_unused:
    '执行票据已被本轮消费，需重新签发票据后重跑',
  execution_authorization_bound:
    '执行票据与本议题不匹配，需重新签发票据后重跑',
  execution_not_revoked: '执行授权已被撤销，需重新授权后重跑',
  execution_authorization_expired: '执行授权已过期，需重新授权后重跑'
}

export function failureHint(reason) {
  const raw = asText(reason)
  if (!raw) return ''
  const key = raw.split(/[:;]/)[0].trim()
  return FAIL_REASON[key] || raw
}

// 子任务 answer 是子 Agent 返回的长 markdown（交付清单 / 分节 / 加粗要点）。
// 展示策略：折叠态只给一句话摘要（headline），展开态给结构化正文（bodyBlocks）。
// 执行页 TaskRow 与 Step4 编排卡片共用这一份解析，避免两处各写一套 JSON/markdown 猜测。
// 去重两条：
//   ① 子 Agent 固定前缀「T10 交付：」是废话，剥掉；
//   ② 产出 headline 的那个块不再进正文 —— 否则折叠行与正文首标题一字不差地重复。
export function answerView(answer) {
  const src = asText(answer)
  if (!src.trim()) return { headline: '', blocks: [], bodyBlocks: [], tables: [], isJson: false }
  // 子 Agent 可能返回一整段 JSON（而非 markdown），此时 parseMdBlocks 会把整段当
  // 一个文本块 → headline 变成一大坨带转义的原文（截图「产出物清单」右侧）。
  // 识别 JSON：支持嵌套容器（{task:{...}} / {result:{...}}），优先取描述产出结果的
  // 字段（status/decision/summary…），其次 title；绝不把 JSON 原文当 headline。
  if (/^\s*[{[]/.test(src)) {
    try {
      const obj = JSON.parse(src)
      if (obj && typeof obj === 'object') {
        const container = ['task', 'result', 'output', 'data', 'answer']
          .map((k) => obj[k]).find((v) => v && typeof v === 'object' && !Array.isArray(v))
        const src2 = container || obj
        const enumStatus = new Set(['done', 'failed', 'blocked', 'queued', 'reused', 'running', 'escalated'])
        const isText = (v) => typeof v === 'string' && v.trim()
          && !enumStatus.has(v.trim().toLowerCase())
          && !/^[a-z0-9_]+$/i.test(v.trim())  // 跳过 read_only_analysis 这类技术值
        // status 只有在明显是描述性文本（含中文/标点/空格且较长）时才优先；
        // 否则按 decision/summary/... /title 顺序取。
        const statusText = isText(src2.status) && src2.status.trim().length >= 8 ? src2.status : null
        const pick = statusText || ['decision', 'summary', 'conclusion', 'headline', 'result', 'title']
          .map((k) => src2[k]).find(isText)
        // 找到人话字段就用它；找不到也给占位，不走 markdown 分支（否则整段 JSON 又成 headline）
        const headline = pick ? String(pick).trim().slice(0, 120) : '结构化产出'
        return { headline, blocks: [], bodyBlocks: [], tables: [], isJson: true }
      }
    } catch {
      // 后端 answer[:500] 会截断 JSON → JSON.parse 失败。用正则从残缺 JSON 里抠
      // 字段做可读展示：headline 取人话字段，正文按字段逐行呈现，绝不显示原文 JSON。
      // 值可能未闭合引号（answer[:500] 正截断在值中间）→ 不要求尾部引号，
      // 捕获到下一个键、末尾引号或字符串结束为止。
      const fields = [...src.matchAll(/"([a-zA-Z_]+)"\s*:\s*"([^",}]{2,})/g)]
        .filter((x) => !/^[a-z0-9_]+$/i.test(x[2].trim()))
      const headField = ['decision', 'summary', 'conclusion', 'status', 'title']
        .map((k) => fields.find((f) => f[1] === k)).find(Boolean)
      const headline = headField ? headField[2].trim().slice(0, 120) : '结构化产出'
      const bodyFields = headField ? fields.filter((f) => f !== headField) : fields
      const blocks = bodyFields.map((f) => ({
        type: 'p', segments: [{ text: `${f[1]}: ${f[2].trim()}`, bold: false }]
      }))
      return { headline, blocks, bodyBlocks: blocks, tables: [], isJson: true }
    }
  }
  const { tables } = _scanTables(src.split('\n'))
  const blocks = parseMdBlocks(src)
  // 摘要：优先取首个标题（常见形如「T1 交付: …」），否则取首个非列表文本块。
  // 用 segments 拼纯文本，避免把 ** 强调标记漏到界面上。
  const plain = (b) => (b && b.segments ? b.segments.map((s) => s.text).join('') : '')
  // 摘要取**首个非列表块**（标题或段落）——子 Agent 常把「T10 交付: xxx」
  // 写成普通文本行（无 # 前缀），若只找标题会取到下一节的分节标题。
  const idx = blocks.findIndex((b) => b.type === 'h' || b.type === 'p')
  let headline = idx >= 0 ? plain(blocks[idx]) : ''
  // 剥「T10 交付：」「T10 交付物：」这类固定前缀；若剥完为空则保留原文。
  const stripped = headline.replace(/^\s*[A-Za-z]*\d*\s*(交付物|交付|输出|成果)\s*[:：]\s*/, '')
  if (stripped.trim()) headline = stripped.trim()
  const cut = headline.indexOf('。')
  if (cut > 20) headline = `${headline.slice(0, cut + 1)}…`
  if (headline.length > 120) headline = `${headline.slice(0, 120)}…`
  const bodyBlocks = idx >= 0 ? blocks.filter((_, i) => i !== idx) : blocks
  return { headline, blocks, bodyBlocks, tables, isJson: false }
}

export function dispatchView(artifact) {
  const a = artifact || {}
  const s = a.summary || {}
  const tasks = asList(a.tasks).map((t) => {
    const status = asText(t && t.status) || 'queued'
    const meta = DISPATCH_STATUS[status] || DISPATCH_STATUS.queued
    const failed = status === 'failed'
    // 失败任务的 reason 是**失败原因**而非交付内容：不能混进 answer/摘要，
    // 否则界面上会出现裸校验名（execution_not_expired）这种用户读不懂的文本。
    // 原因单独走 hint（人话映射）。
    const raw = asText(t && t.answer)
    const ans = answerView(raw)
    const title = asText(t && t.title)
    // 摘要与任务标题一字不差时不再重复展示（左边已经有标题行了）。
    const redundant = !!ans.headline && (
      title === ans.headline ||
      (title.includes(ans.headline) && ans.headline.length >= title.length * 0.6)
    )
    return {
      code: asText(t && t.code),
      title,
      status,
      statusLabel: meta.label,
      statusKind: meta.kind,
      answer: raw,
      // 失败任务的失败原因（人话）与可重跑标志
      hint: failed ? failureHint(asText(t && t.reason)) : '',
      canRetry: failed,
      headline: redundant ? '' : ans.headline,
      blocks: ans.blocks,
      bodyBlocks: ans.bodyBlocks,
      tables: ans.tables,
      wave: Number(t && t.wave) || 0,
      reused: !!(t && t.reused),
      runId: asText(t && t.run_id),
      // 第一梯队 #4：任务级调用轨迹（后端 Step 4 artifact 记录，旧数据缺字段时兜底）。
      agent: asText(t && t.agent),
      model: asText(t && t.model),
      at: asText(t && t.at),
      elapsedMs: Number(t && t.elapsed_ms) || 0
    }
  })
  return {
    kind: 'dispatch',
    summary: {
      total: Number(s.total) || 0,
      done: Number(s.done) || 0,
      failed: Number(s.failed) || 0,
      blocked: Number(s.blocked) || 0
    },
    tasks,
    report: asText(a.execution_result),
    dispatch: asText(a.dispatch),
    source: asText(a.source)
  }
}

// 结果交付页「编排口径」视图（domain 纯函数）：
// 走完 5 步编排后，目标达成度 / 未完成项 / 产出物清单应统一从 Step 4 的真实子任务
// 派生，与验收报告同源，避免同屏出现「验收 PASS 但达成度 0%」的两套口径。
// 本地引擎态（store.plan/tasks）仅保留给 Stage 01–04 的本地推进模式。
// present=false 表示本议题未走编排（无 Step 4 artifact），界面应回退本地引擎态。
export function flowDeliveryView(flowSteps, confirmedCodes = null) {
  const steps = Array.isArray(flowSteps) ? flowSteps : []
  const step4 = steps.find((s) => Number(s && s.step_no) === 4)
  const artifact = step4 && step4.artifact
  if (!artifact || typeof artifact !== 'object') {
    return { present: false, achievement: 0, doneCount: 0, total: 0, unfinished: [], deliverables: [] }
  }
  const view = dispatchView(artifact)
  // 口径对齐（截图 bug）：Step4 artifact 可能是 confirm 前生成的旧产物，按 is_on=1
  // 全量派发（5 项）；而「保留计划」按已确认的 task_runtime（2 项）。传入 confirmedCodes
  // 时以它为权威过滤，并对过滤后的任务**重算** total/done（不能用旧 summary 的 5/5）。
  // 不传 codes 时保持旧行为（兼容独立调用/测试）。
  let tasks = view.tasks
  if (Array.isArray(confirmedCodes) && confirmedCodes.length > 0 && tasks.length > 0) {
    const confirmed = new Set(confirmedCodes.map(String))
    const filtered = tasks.filter((t) => confirmed.has(String(t.code)))
    // code 体系不一致（如老数据 plan 用 P<n>、artifact 用 T<n>）时过滤结果为空，
    // 此时回退全量，避免误显示 0 项 —— 宁可保留旧口径也不误导。
    if (filtered.length > 0) tasks = filtered
  }
  const total = tasks.length
  const doneCount = tasks.filter((t) => t.status === 'done').length
  const achievement = total > 0 ? Math.round((doneCount / total) * 100) : 0
  const unfinished = tasks
    .filter((t) => t.status !== 'done')
    .map((t) => ({ code: t.code, title: t.title, status: t.status, label: t.statusLabel }))
  const deliverables = tasks.map((t) => ({
    code: t.code,
    title: t.title,
    status: t.status,
    label: t.statusLabel,
    // headline 可能与 title 重合被 dispatchView 清空；兜底用状态标签（如「完成」），
    // 避免产出物清单右侧空白，也绝不回退到原始 JSON answer。
    headline: t.headline || t.statusLabel || '完成'
  }))
  return { present: true, achievement, doneCount, total, unfinished, deliverables }
}

export function verdictView(artifact) {
  const a = artifact || {}
  const status = asText(a.status) || 'PENDING'
  return {
    kind: 'verdict',
    status,
    statusLabel: status,
    statusKind: status === 'PASS' ? 'ok' : status === 'REJECTED' ? 'bad' : 'info',
    summary: asText(a.summary),
    issues: asList(a.issues).map(asText).filter(Boolean)
  }
}

// ── 统一入口：按 step_no 选渲染器 ─────────────────────────────────
export function flowArtifactView(stepNo, artifact) {
  const a = artifact && typeof artifact === 'object' ? artifact : {}
  try {
    switch (Number(stepNo)) {
      case 1:
        return constraintsView(a)
      case 2:
        return deliberationView(a)
      case 3:
        return planView(a)
      case 4:
        return dispatchView(a)
      case 5:
        return verdictView(a)
      default:
        break
    }
    // step 未知但内容像某一步时按特征兜底，避免产物白丢。
    if (a.tasks && a.summary) return dispatchView(a)
    if (a.research || a.compliance) return deliberationView(a)
    if (a.competitors) return deliberationView({ research: a })
    if (a.status && a.issues) return verdictView(a)
    if (a.goals || a.constraints) return constraintsView(a)
    if (a.deadline || a.owner) return planView(a)
    return { kind: 'raw', text: safeJson(a) }
  } catch (e) {
    return { kind: 'raw', text: safeJson(a) }
  }
}

function safeJson(obj) {
  try {
    return JSON.stringify(obj, null, 2)
  } catch (e) {
    return String(obj)
  }
}

// Step 5 确定性验收机检证据视图（第一梯队 #1，domain 纯函数）：
// 把后端 acceptance_checks() 的结构化结果归一为可渲染列表；旧数据缺字段时
// 落入 ok=false 且 checks 为空，界面不崩、不误报「已通过」。
const CHECK_LABELS = {
  status_enum: '验收结论合法（PASS / REJECTED）',
  issues_guard: '无遗留问题方可判通过',
  dispatch_guard: '子任务无失败/阻塞方可判通过'
}

export function acceptanceView(acceptance) {
  const a = acceptance && typeof acceptance === 'object' ? acceptance : {}
  const checks = asList(a.checks).map((c) => ({
    id: asText(c && c.id),
    ok: !!(c && c.ok),
    label: CHECK_LABELS[asText(c && c.id)] || asText(c && c.id),
    detail: asText(c && c.detail)
  }))
  return {
    present: !!a.checks && checks.length > 0,
    ok: !!a.ok,
    checks
  }
}

// 步骤级「沿用待复核」判定（domain 纯函数，T2）：
// 以**最后一次**退回的 from_step 为界——之前的步骤被沿用，含该步及之后是本轮重跑。
// 与后端 _collect_flow_steps 的作废口径同源，不自行维护另一套状态。
export function stepReuseView(step, rollbacks) {
  const s = step && typeof step === 'object' ? step : {}
  const no = Number(s.step_no) || 0
  const list = Array.isArray(rollbacks) ? rollbacks : []
  if (!list.length || !no) return { kind: 'fresh', label: '本轮新生成' }
  const last = list[list.length - 1]
  const from = Number(last && last.from_step) || 0
  return no < from
    ? { kind: 'reused', label: '沿用待复核' }
    : { kind: 'fresh', label: '本轮新生成' }
}
