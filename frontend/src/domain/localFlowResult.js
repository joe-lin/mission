// 本地引擎「5 步编排面板」结果视图（纯函数，不依赖 store/组件）。
//
// 背景：顶部 5 阶段按钮走本地 engine（见 A-PLAN 2026-11-19 回退记录），
// 当议题没跑过 flow 引擎时 flowSteps 为空，编排面板只剩「本地流程已完成」
// 状态标签、没有实际执行结果。本模块从本地引擎状态派生每步的可读结果，
// 尤其 Step 4「编排执行」要把 P1/P2… 子任务的状态/进度/产出展示出来。
// flow 产物（flowArtifactView）仍优先；本视图只在无对应 flow 产物时使用。
// Step4 子任务正文与编排面板/执行页共用 answerView，避免三处各写一套解析。
import { answerView } from './flowArtifact.js'

const STATUS = {
  queued: { label: '待派发', kind: 'default' },
  assigned: { label: '已派发', kind: 'info' },
  running: { label: '执行中', kind: 'info' },
  review: { label: '待授权', kind: 'warn' },
  blocked: { label: '阻塞', kind: 'warn' },
  done: { label: '已完成', kind: 'ok' },
  escalated: { label: '已转人工', kind: 'bad' }
}
export function localStatus(status) {
  return STATUS[status] || { label: status || '未知', kind: 'default' }
}

/**
 * 返回第 n 步的本地结果视图（无结果时返回 null）。
 * @param {number} n 步骤号 1..5
 * @param {object} s 本地引擎状态切片：{ topic,budget,deadline,forbid,roles,
 *   discussion, consensus, activePlan, taskOf(id), overallPct, doneCount,
 *   flowSteps }（flowSteps 用于判定是否已有真实产物）
 */
export function localStepResult(n, s) {
  const steps = Array.isArray(s.flowSteps) ? s.flowSteps : []
  if (steps.some((x) => Number(x && x.step_no) === n)) return null // 有真实产物，交由 flowArtifact
  const plan = Array.isArray(s.activePlan) ? s.activePlan : []
  const taskOf = typeof s.taskOf === 'function' ? s.taskOf : () => null

  if (n === 1) {
    return {
      kind: 'intake',
      fields: [
        ['议题', s.topic], ['预算', s.budget], ['截止期', s.deadline],
        ['禁止项', s.forbid], ['专家', Array.isArray(s.roles) ? s.roles.join('、') : '']
      ].filter(([, v]) => v != null && v !== '')
    }
  }
  if (n === 2) {
    const roles = Array.isArray(s.discussion) ? s.discussion : []
    const tx = s.consensus && (s.consensus.tx || s.consensus.text)
    return {
      kind: 'deliberation',
      speakers: roles.length,
      consensus: tx || '',
      meta: s.consensus && s.consensus.meta
    }
  }
  if (n === 3) {
    return {
      kind: 'plan',
      tasks: plan.map((p) => ({ code: p.id, title: p.title, deps: p.deps || [] }))
    }
  }
  if (n === 4) {
    const tasks = plan.map((p) => {
      const rt = taskOf(p.id) || {}
      const st = localStatus(rt.status)
      const rawAnswer = typeof rt.answer === 'string' ? rt.answer : ''
      const ans = answerView(rawAnswer)
      return {
        code: p.id,
        title: p.title,
        status: rt.status || 'queued',
        statusLabel: st.label,
        statusKind: st.kind,
        progress: typeof rt.progress === 'number' ? rt.progress : 0,
        note: rt.note || '',
        answer: rawAnswer,
        // 与 Step4 编排卡片同口径：headline/blocks/tables/isJson 由 domain 层产出，
        // 模板只做结构化渲染，不再倾倒 markdown 或 JSON 原文。
        headline: ans.headline,
        blocks: ans.blocks,
        bodyBlocks: ans.bodyBlocks,
        tables: ans.tables,
        isJson: ans.isJson,
        out: typeof rt.out === 'number' ? rt.out : 0
      }
    })
    const done = tasks.filter((t) => t.status === 'done').length
    return {
      kind: 'dispatch',
      tasks,
      done,
      total: tasks.length,
      overallPct: typeof s.overallPct === 'number' ? s.overallPct : 0
    }
  }
  if (n === 5) {
    return {
      kind: 'delivery',
      overallPct: typeof s.overallPct === 'number' ? s.overallPct : 0,
      doneCount: typeof s.doneCount === 'number' ? s.doneCount : 0,
      total: plan.length
    }
  }
  return null
}
