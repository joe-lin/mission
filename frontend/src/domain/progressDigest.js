// A2 · 进度四要素汇总（What changed / What's next / Blockers / Evidence）。
// 纯函数：只读 store 快照，不写库、不改状态。tx 为自由文本、event kind 仅四类，
// 故四要素均为「基于现有事实的聚合/推断」，界面须标注来源，不得当作已核验结论。

const KINDS = new Set(['info', 'ok', 'warn', 'gate'])
const BLOCKED_STATES = new Set(['blocked', 'escalated'])
const NEXT_STATES = new Set(['queued', 'assigned', 'running'])

function asArray(v) {
  return Array.isArray(v) ? v : []
}

function asText(v) {
  return typeof v === 'string' ? v.trim() : ''
}

// 取最近一条满足条件的事件（store.events 按时间正序，末尾最新）。
function latestEvent(events, predicate) {
  const list = asArray(events)
  for (let i = list.length - 1; i >= 0; i -= 1) {
    if (predicate(list[i])) return list[i]
  }
  return null
}

// 从 Step 4 artifact 里找派发任务列表（兼容 tasks / dispatch）。
function step4Tasks(step4) {
  const artifact = (step4 && step4.artifact) || {}
  return asArray(artifact.tasks)
}

/**
 * 生成进度四要素摘要。
 * @param {object} s - store 快照，字段均可缺省（缺省时对应段给出「暂无」提示）。
 * @returns {{changed:string, next:string, blockers:string[], evidence:string[], inferred:boolean}}
 */
export function progressDigest(s) {
  const snap = s || {}
  const events = asArray(snap.events).filter((e) => e && KINDS.has(e.kind))
  const plan = asArray(snap.plan)
  const tasks = snap.tasks && typeof snap.tasks === 'object' ? snap.tasks : {}
  const steps = asArray(snap.flowSteps)
  const step4 = steps.find((x) => x && Number(x.step_no) === 4) || null

  // What changed：最近一条 ok 事件 + Step 4 已完成子任务数。
  const okEvent = latestEvent(events, (e) => e.kind === 'ok')
  const doneTasks = step4Tasks(step4).filter((t) => t && t.status === 'done').length
  let changed = ''
  if (okEvent && asText(okEvent.tx)) changed = asText(okEvent.tx)
  if (doneTasks > 0) {
    changed += (changed ? '；' : '') + `Step 4 已执行 ${doneTasks} 项子任务`
  }
  if (!changed) changed = '暂无进展记录'

  // What's next：已验收优先；否则取待办/在跑状态的第一项 DoD。
  const nextItem = plan.find((p) => {
    if (!p || p.on === false) return false
    const status = (tasks[p.id] && tasks[p.id].status) || 'queued'
    return NEXT_STATES.has(status)
  })
  let next = ''
  if (snap.verified) {
    next = '议题已验收，暂无待办'
  } else if (nextItem) {
    next = `${nextItem.id} ${asText(nextItem.title) || '未命名任务'}`
    if (asText(nextItem.dod)) next += ` · ${asText(nextItem.dod)}`
  } else {
    next = '暂无待办任务'
  }

  // Blockers：warn 事件 + 阻塞/升级态任务；均为推断，去重后截断。
  const blockers = []
  const warnEvent = latestEvent(events, (e) => e.kind === 'warn')
  if (warnEvent && asText(warnEvent.tx)) blockers.push(asText(warnEvent.tx))
  plan.forEach((p) => {
    if (!p || p.on === false) return
    const status = (tasks[p.id] && tasks[p.id].status) || ''
    if (BLOCKED_STATES.has(status)) {
      blockers.push(`${p.id} ${asText(p.title) || '未命名任务'} · ${status}`)
    }
  })
  step4Tasks(step4).forEach((t) => {
    if (t && (t.status === 'failed' || t.status === 'blocked')) {
      blockers.push(`${asText(t.code) || '子任务'} · ${t.status}`)
    }
  })

  // Evidence：Step 4 成功子任务的 answer 摘要 + run_id；标注来自审计、非独立核验。
  const evidence = step4Tasks(step4)
    .filter((t) => t && t.status === 'done')
    .slice(0, 3)
    .map((t) => {
      const ans = asText(t.answer).slice(0, 120)
      const rid = asText(t.run_id)
      const head = asText(t.code) || '子任务'
      return rid ? `${head} · ${ans} · ${rid}` : `${head} · ${ans}`
    })
    .filter(Boolean)

  return {
    changed,
    next,
    blockers: [...new Set(blockers)].slice(0, 5),
    evidence,
    inferred: true
  }
}
