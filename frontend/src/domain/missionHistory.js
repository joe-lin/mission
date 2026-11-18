// 历史提案列表 / 编排轮次的展示模型（domain 纯函数层）
//
// 后端两个只读端点：
//   GET /missions              → { items, total, limit, offset }（最近一轮结论摘要）
//   GET /missions/{id}/flows   → { mission_id, source, total, flows[] }（全部轮次）
// 本模块只产出渲染所需的纯数据：状态文案、语义色 kind、时间缩略、结论摘要。
// 约束：domain/ 不 import Vue / Pinia / 组件；LLM 文本不拼 HTML（ADR-011 禁 v-html）。

const asText = (v) => (typeof v === 'string' ? v : v == null ? '' : String(v))
const asInt = (v) => {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

// DB 存 "2026-11-16 02:25:34" → 列表只展示 "11-16 02:25"
export function shortTime(v) {
  const s = asText(v)
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/)
  return m ? `${m[2]}-${m[3]} ${m[4]}:${m[5]}` : s
}

export function verdictKind(status) {
  const s = asText(status).toUpperCase()
  if (s === 'PASS') return 'ok'
  if (s === 'REJECTED' || s === 'FAILED') return 'bad'
  if (s === 'PENDING') return 'info'
  return 'default'
}

export function verdictLabel(status) {
  const s = asText(status).toUpperCase()
  if (s === 'PASS') return '验收通过'
  if (s === 'REJECTED') return '验收驳回'
  if (s === 'FAILED') return '运行失败'
  if (s === 'PENDING') return '演练结论'
  return '未验收'
}

function flowStatus(status) {
  const s = asText(status).toLowerCase()
  if (s === 'completed') return { kind: 'info', label: '编排完成' }
  if (s === 'failed') return { kind: 'bad', label: '编排失败' }
  if (s === 'in_progress') return { kind: 'info', label: '编排中' }
  return { kind: 'default', label: '未编排' }
}

export function missionHistoryView(payload) {
  const p = payload && typeof payload === 'object' ? payload : {}
  const items = Array.isArray(p.items) ? p.items : []
  return {
    total: asInt(p.total),
    limit: asInt(p.limit) || 50,
    offset: asInt(p.offset),
    items: items.map((m) => {
      const row = m && typeof m === 'object' ? m : {}
      const verdict = asText(row.verdict_status).toUpperCase()
      const fs = flowStatus(row.flow_status)
      // 有结论时按结论着色；无结论但 verified=1 时显示已验收（老数据只有布尔位）。
      const state = verdict
        ? { kind: verdictKind(verdict), label: verdictLabel(verdict) }
        : asInt(row.verified) === 1
          ? { kind: 'ok', label: '已验收' }
          : fs
      return {
        id: asInt(row.id),
        topic: asText(row.topic),
        stage: asInt(row.stage),
        maxStage: asInt(row.max_stage),
        createdAt: shortTime(row.created_at),
        statusKind: state.kind,
        statusLabel: state.label,
        verdictStatus: verdict,
        verdictKind: verdictKind(verdict),
        verdictLabel: verdict ? verdictLabel(verdict) : '',
        summary: asText(row.verdict_summary),
        flowId: asText(row.flow_id),
        stepsDone: asInt(row.steps_done),
        deleteMode: asText(row.delete_mode) === 'hard' ? 'hard' : 'soft'
      }
    })
  }
}

// 退回记录归一（T2）：把审计里的 truncate 行变成可展示的退回链。
function rollbackView(list) {
  return (Array.isArray(list) ? list : []).map((r) => {
    const row = r && typeof r === 'object' ? r : {}
    const from = Number(row.from_step) || 0
    const kind = asText(row.kind) === 'rollback' ? 'rollback' : 'rerun'
    return {
      fromStep: from,
      stepLabel: from ? `Step ${from}` : '',
      reason: asText(row.reason),
      actorRef: asText(row.actor_ref),
      at: shortTime(row.at),
      kind,
      label: kind === 'rollback' ? '退回' : '重跑'
    }
  })
}

export function flowRoundsView(payload) {
  const p = payload && typeof payload === 'object' ? payload : {}
  const flows = Array.isArray(p.flows) ? p.flows : []
  return {
    missionId: asInt(p.mission_id),
    total: asInt(p.total) || flows.length,
    rounds: flows.map((f, idx) => {
      const row = f && typeof f === 'object' ? f : {}
      const report = row.final_report && typeof row.final_report === 'object'
        ? row.final_report : {}
      const verdict = row.verdict && typeof row.verdict === 'object'
        ? row.verdict : report
      const status = asText(verdict.status).toUpperCase()
      const issues = Array.isArray(verdict.issues)
        ? verdict.issues.map((x) => asText(x)).filter(Boolean)
        : []
      return {
        // flows 是最近在前；显示时按时间正序编号，最新一轮额外标注。
        roundNo: flows.length - idx,
        isLatest: idx === 0,
        flowId: asText(row.flow_id),
        mode: asText(row.mode) === 'live' ? '真实接口' : '本地演练',
        status: asText(row.status),
        stepsDone: asInt(row.steps_done),
        startedAt: shortTime(row.started_at),
        completedAt: shortTime(row.completed_at),
        verdictStatus: status,
        verdictKind: verdictKind(status),
        verdictLabel: verdictLabel(status),
        summary: asText(verdict.summary),
        reason: asText(row.reason),
        issues,
        rollbacks: rollbackView(row.rollbacks)
      }
    })
  }
}
