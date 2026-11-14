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
  async appendEvent(id, entry) {
    const r = await request(`/missions/${id}/events`, { method: 'POST', body: JSON.stringify(entry) })
    return r.data
  },
  // F04 / B09：Gate 2 决策历史（append-only）；后端返回数组，非数组响应归零。
  async getGates(id) {
    const r = await request(`/missions/${id}/gates`)
    return Array.isArray(r.data) ? r.data : []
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
  async appendEvent() {
    return { id: 1, version: 1, seq: 1, tm: '09:02', kind: 'ok', tx: '本地事件' }
  },
  // 离线夹具不含 Gate 2 决策记录，保持审计空态（见 §11.2）。
  async getGates() {
    return []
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
