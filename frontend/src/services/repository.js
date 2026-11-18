// ============================================================================
// repository.js —— Repository 契约 + 适配器（arch.md §7）。
// 统一包裹：所有 adapter 返回 { code, data, message }；调用方只消费 data。
// v2 后端服务采用原生 fetch（不引入 axios，arch.md §2 / ADR-012）。
// HTTP 适配器为默认；LocalFixtureAdapter 供离线/测试回退。
// ============================================================================
import { TOPIC_DEFAULT, BUDGET_DEFAULT, DEADLINE_DEFAULT, FORBID_DEFAULT, ROLES_DEFAULT } from '@/domain/fixtures.js'

const BASE = import.meta.env.VITE_API_BASE || '/api/v1'
const ACTOR_REF = import.meta.env.VITE_ACTOR_REF || 'user:joe'

// 统一请求：解析信封、区分 HTTP 层错误与业务错误（code !== 0）。
async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        'X-Actor-Ref': ACTOR_REF,
        ...(options.headers || {})
      },
      ...options
    })
  } catch (e) {
    const err = new Error('网络不可达，请确认后端已启动')
    err.retryable = true
    throw err
  }

  let body = null
  try {
    body = await res.json()
  } catch {
    /* 非空响应体忽略 */
  }

  if (!res.ok) {
    const message = (body && body.message) || `HTTP ${res.status}`
    const err = new Error(message)
    err.retryable = res.status >= 500
    err.payload = body
    throw err
  }

  if (body && typeof body.code === 'number' && body.code !== 0) {
    const err = new Error(body.message || '业务错误')
    err.retryable = false
    err.payload = body
    throw err
  }

  // 非空 / 非 JSON 响应体解析失败时 body 为 null：归一化为安全信封，
  // 避免调用方 `r.data` 在 null 上取属性抛 TypeError（F07 错误模型健壮性）。
  return body || { code: 0, data: null, message: '' }
}

// —— v2 后端适配器（B06 / B07）——
export const HttpBackendAdapter = {
  async getTemplates() {
    const r = await request('/templates')
    return r.data || []
  },
  async getTemplate(code) {
    const r = await request(`/templates/${encodeURIComponent(code)}`)
    return r.data || null
  },
  async createMission(payload) {
    const r = await request('/missions', { method: 'POST', body: JSON.stringify(payload) })
    return r.data
  },
  async getMission(id) {
    const r = await request(`/missions/${id}`)
    return r.data
  },
  async updateMission(id, payload) {
    const r = await request(`/missions/${id}`, { method: 'PUT', body: JSON.stringify(payload) })
    return r.data
  },
  // Gate 1 计划确认派发：只传启用项 code，服务端幂等落 queued task_runtime。
  // items：可选，传前端确认的**全量**计划项（服务端据此 upsert plan_item，
  // 实现「计划按议题动态生成」）；不传则只按 codes 建 runtime。
  async confirmPlan(id, codes, items) {
    const r = await request(`/missions/${id}/plan/confirm`, {
      method: 'POST', body: JSON.stringify({ codes, ...(items ? { items } : {}) })
    })
    return r.data || null
  },
  // 按议题 + 议事共识生成计划项草稿（不落库）：mode=dry_run 走规则草拟，
  // mode=live 需一次性票据（approval_ref），经服务端 runner → guard 调用 LLM。
  async generatePlan(id, payload = {}) {
    const r = await request(`/missions/${id}/plan/generate`, {
      method: 'POST', body: JSON.stringify(payload)
    })
    return r.data || null
  },
  async appendEvent(id, entry) {
    const r = await request(`/missions/${id}/events`, { method: 'POST', body: JSON.stringify(entry) })
    return r.data
  },
  // F04 / B09：Gate 2 决策历史（append-only）；后端返回数组，非数组响应归零。
  async getGates(id) {
    const r = await request(`/missions/${id}/gates`)
    return Array.isArray(r.data) ? r.data : []
  },
  // F04 / B09：Gate 2 决策写库（当前仅接撤销）。② A 后 actor_ref 由服务端
  // 统一签发，请求体只传 decision / reason；返回 GateDecisionOut.data。
  async postGateDecision(id, decision, payload = {}) {
    const r = await request(`/missions/${id}/gates`, {
      method: 'POST',
      body: JSON.stringify({
        decision,
        reason: payload.reason || null
      })
    })
    return r.data || null
  },

  // —— D4 · 动态议事（ADR §4）——
  // ① A 议事专用授权：服务端签发一次性票据，前端不持有任何密钥。
  async authorizeDeliberation(id, roles = []) {
    const r = await request(`/missions/${id}/deliberation/authorize`, {
      method: 'POST',
      body: JSON.stringify({ roles })
    })
    return r.data || null
  },
  // 逐角色 RunSpec → 真实接口生成；失败 / 总闸关 / dry_run 返回非 dynamic。
  async requestDeliberation(id, payload) {
    const r = await request(`/missions/${id}/deliberation`, {
      method: 'POST',
      body: JSON.stringify(payload)
    })
    return r.data || null
  },
  // 刷新复原：服务端无动态段时返回 source='fixture'，调用方回落离线基线。
  async getDeliberation(id) {
    const r = await request(`/missions/${id}/deliberation`)
    return r.data && typeof r.data.source === 'string'
      ? r.data
      : { source: 'fixture', discussion: [], consensus: null, in_progress: false, progress: null }
  },
  // —— D4 · 真实执行（ADR §4）——
  // ② A 执行专用授权：服务端签发一次性票据，前端不持有密钥。
  async authorizeExecution(id, tasks = []) {
    const r = await request(`/missions/${id}/execution-authorize`, {
      method: 'POST',
      body: JSON.stringify({ tasks })
    })
    return r.data || null
  },
  async revokeExecution(id, approvalRef) {
    const r = await request(`/missions/${id}/execution-revoke`, {
      method: 'POST',
      body: JSON.stringify({ approval_ref: approvalRef })
    })
    return r.data || null
  },
  // 推进 1 步；executionAuth 透传则走真实执行（需先 authorizeExecution 取得票据）。
  async advanceMission(id, executionAuth = null) {
    const r = await request(`/missions/${id}/advance`, {
      method: 'POST',
      body: JSON.stringify(executionAuth ? { execution_auth: executionAuth } : {})
    })
    return r.data || null
  },

  // —— Mission Control · 5 步 Agent 编排 ——
  // 票据复用 D4 议事专用授权（authorizeDeliberation）；产物只写 audit_log。
  async runMissionFlow(id, payload) {
    const r = await request(`/missions/${id}/flow`, {
      method: 'POST',
      body: JSON.stringify({
        approval_ref: payload.approvalRef || '',
        execution_approval_ref: payload.executionApprovalRef || '',
        mode: payload.mode || 'dry_run',
        topic: payload.topic || '',
        resume: !!payload.resume,
        flow_id: payload.flowId || '',
        restart_from: payload.restartFrom || 0,
        retry_tasks: payload.retryTasks || [],
        rollback_reason: payload.rollbackReason || ''
      })
    })
    return r.data || null
  },
  // 刷新复原：服务端从 append-only 审计重建最近一轮 5 步产物。
  async getMissionFlow(id) {
    const r = await request(`/missions/${id}/flow`)
    return r.data && typeof r.data.source === 'string'
      ? r.data
      : { source: 'none', flow_id: '', status: '', steps: [], final_report: null }
  },
  // 历史提案列表：只读，带最近一轮验收结论摘要。
  async listMissions(params = {}) {
    const q = new URLSearchParams()
    if (params.limit) q.set('limit', String(params.limit))
    if (params.offset) q.set('offset', String(params.offset))
    const suffix = q.toString() ? `?${q}` : ''
    const r = await request(`/missions${suffix}`)
    return r.data && Array.isArray(r.data.items)
      ? r.data
      : { items: [], total: 0, limit: 50, offset: 0 }
  },
  // 历史提案：按 flow_id 回溯该议题的全部编排轮次与当时结论。
  async getMissionFlowRounds(id) {
    const r = await request(`/missions/${id}/flows`)
    return r.data && Array.isArray(r.data.flows)
      ? r.data
      : { source: 'none', mission_id: id, total: 0, flows: [] }
  },
  // #6 交付记录：requirement_id 别名 + 结论 + token 用量（只读）。
  async getDeliveryRecord(id) {
    const r = await request(`/missions/${id}/delivery`)
    return r.data || null
  },
  // #7 待我处理：跨议题聚合 gate_open==1（只读）。
  async getPendingGates(params = {}) {
    const q = new URLSearchParams()
    if (params.includeArchived) q.set('include_archived', 'true')
    const suffix = q.toString() ? `?${q}` : ''
    const r = await request(`/gates/pending${suffix}`)
    return r.data && Array.isArray(r.data.items)
      ? r.data
      : { items: [], total: 0 }
  },
  // 删除：服务端按审计/闸门记录自动分流物理删或软删归档。
  async deleteMission(id) {
    const r = await request(`/missions/${id}`, { method: 'DELETE' })
    return r.data
  }
}

// —— v1 本地夹具适配器（arch.md §7.1）：不联网，仅包装 fixtures ——
export const LocalFixtureAdapter = {
  async getTemplates() {
    return []
  },
  async getTemplate() {
    return null
  },
  async createMission(payload) {
    return {
      id: 1,
      version: 1,
      ...payload,
      seq: 1,
      gate_open: 0,
      gate_done: 0,
      gate_manual: 0,
      verified: 0,
      auto: 0,
      auto_running: 0,
      auto_paused_by_gate: 0,
      auto_steps: 0,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    }
  },
  async getMission() {
    return null
  },
  async updateMission() {
    return null
  },
  // 离线夹具不落库：confirm 的 queued runtime 只在内存，返回 null 不假装已持久化。
  async confirmPlan() {
    return null
  },
  // 离线夹具无后端生成能力：返回 null，调用方保留 fixtures 的 PLAN_SEED 基线。
  async generatePlan() {
    return null
  },
  async appendEvent() {
    return { id: 1, version: 1, seq: 1, tm: '09:02', kind: 'ok', tx: '本地事件' }
  },
  // 离线夹具不含 Gate 2 决策记录，保持审计空态（见 §11.2）。
  async getGates() {
    return []
  },
  // 离线夹具不产生审计行：返回 null，调用方不得据此宣称「已写库留痕」。
  async postGateDecision() {
    return null
  },
  // D4：离线夹具不签发票据、不生成动态内容，一律回落 fixtures 基线。
  async authorizeDeliberation() {
    return null
  },
  async requestDeliberation() {
    return { source: 'fixture', discussion: [], consensus: null }
  },
  async getDeliberation() {
    return { source: 'fixture', discussion: [], consensus: null, in_progress: false, progress: null }
  },
  // D4 真实执行：离线夹具不签发票据、不触发真实调用，回落 fixtures 基线。
  async authorizeExecution() {
    return null
  },
  async revokeExecution() {
    return null
  },
  async advanceMission() {
    return null
  },
  // 离线夹具不跑编排、不写审计：返回 none，不假装已完成 5 步。
  async runMissionFlow() {
    return null
  },
  async getMissionFlow() {
    return { source: 'none', flow_id: '', status: '', steps: [], final_report: null }
  },
  // 离线夹具不落库：历史列表为空，不假装存在已完结提案。
  async listMissions() {
    return { items: [], total: 0, limit: 50, offset: 0 }
  },
  async getMissionFlowRounds(id) {
    return { source: 'none', mission_id: id, total: 0, flows: [] }
  },
  // 离线夹具无服务端交付审计：空态，不伪造已导出记录。
  async getDeliveryRecord() {
    return null
  },
  // 离线夹具无服务端跨议题数据：收件箱空态。
  async getPendingGates() {
    return { items: [], total: 0 }
  },
  async deleteMission() {
    return null
  }
}

// 默认启用 HTTP 适配器（v2 后端目标）。离线回退时改为 LocalFixtureAdapter。
export const MissionRepository = HttpBackendAdapter

// 默认议题模板（B06 接口空数据时 Stage01 的回退默认值，来自 fixtures）
export const DEFAULT_INTAKE = {
  topic: TOPIC_DEFAULT,
  budget: BUDGET_DEFAULT,
  deadline: DEADLINE_DEFAULT,
  forbid: FORBID_DEFAULT,
  roles: [...ROLES_DEFAULT]
}
