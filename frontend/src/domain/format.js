// ============================================================================
// format.js —— esc / stamp / percent / labelOf / 时钟格式化（arch.md §6）。
// 不得拼接 HTML 字符串回视图（改由 Vue 模板渲染）；v-html 在本项目禁用。
// ============================================================================

// HTML 转义（仅用于纯文本节点的兜底，组件默认走 Vue 自动转义）
export function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

// 分钟计数 → HH:MM（prd.md clock 为分钟计数，如 542 → 09:02）
export function clockToTime(min) {
  const m = ((min % 1440) + 1440) % 1440
  const h = Math.floor(m / 60)
  const mm = m % 60
  return `${String(h).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
}

// D4：后端 event_log.created_at（UTC 'YYYY-MM-DD HH:MM:SS'）→ 带时区 ISO。
// 兼容历史毫秒串（YYYY-MM-DD HH:MM:SS.mmm）；event_log.tm 列受 CHECK 限制只能是 HH:MM，
// 真实时刻由 created_at 承载。
export function toUtcIso(raw) {
  if (!raw || typeof raw !== 'string') return null
  const m = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})(?:\.\d{1,6})?$/.exec(raw)
  return m ? `${m[1]}T${m[2]}Z` : null
}

// 日志 / 审计时间线统一展示格式：本机时区 YYYY-MM-DD HH:MM:SS。
// 后端新数据统一为 UTC 'YYYY-MM-DD HH:MM:SS'；兼容历史毫秒串与带 T/Z 的 ISO 串。
export function formatLogTime(raw) {
  if (!raw) return ''
  const s = String(raw).trim()
  const m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d{1,6})?(Z|[+-]\d{2}:?\d{2})?$/.exec(s)
  if (!m) return s
  const iso = m[3] ? s.replace(' ', 'T') : `${m[1]}T${m[2]}Z`
  return formatGeneratedAt(iso) || s
}

// datetime-local 输入（本地时间字符串）→ 项目标准 UTC 时间戳 'YYYY-MM-DD HH:MM:SS'。
// 与后端 _now() / event.created_at 同格式，避免 timer 链路里混入带 T/.000Z 的 ISO 串。
export function toUtcStamp(localInput) {
  if (!localInput) return ''
  const d = new Date(localInput)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())} `
    + `${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}`
}

// 后端 due_at / next_due_at 是 UTC 'YYYY-MM-DD HH:MM:SS'（无时区标识）。
// 绝不能交给 new Date() 按浏览器本地时区解释；统一补 Z 后再解析。
export function utcStampToDate(stamp) {
  if (!stamp || typeof stamp !== 'string') return null
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/.test(stamp)
  const iso = stamp.replace(' ', 'T') + (hasTz ? '' : 'Z')
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

// toUtcStamp 的逆运算：项目标准 UTC 时间戳 → datetime-local 所需的本地时间串。
// 兼容 ISO（带 T/Z）与标准空格格式；用于编辑自动化任务时把下次触发时间回填表单。
export function fromUtcStamp(stamp) {
  const d = utcStampToDate(stamp)
  if (!d) return ''
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}

// D4：服务端真实生成时刻（UTC ISO）→ 本机时区字符串。
// mode='time' 只给 HH:MM（左侧时钟列）；默认给含年月日的完整日期时间。
// 无效值回空串，调用方据此回落到离线基线逐字 tm，不改写 fixtures。
export function formatGeneratedAt(iso, mode = 'full') {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n) => String(n).padStart(2, '0')
  const hhmm = `${p(d.getHours())}:${p(d.getMinutes())}`
  if (mode === 'time') return hhmm
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${hhmm}:${p(d.getSeconds())}`
}

// 把任意文本里内嵌的 ISO 时间戳（带 Z / ±HH:MM 时区）统一替换为本地时间格式，
// 与列表行、步骤列保持一致（YYYY-MM-DD HH:MM:SS）。用于事件详情正文等自由文本，
// 这些文本来自后端/模型输出，里面可能夹着 UTC ISO 串（如 2026-12-19T14:32:00.000Z）。
// 只匹配带时区标识的 ISO 串，避免误伤业务数据里不带时区的日期。
const ISO_IN_TEXT = /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})/g

export function formatEmbeddedTimestamps(text) {
  const s = String(text == null ? '' : text)
  return s.replace(ISO_IN_TEXT, (iso) => formatGeneratedAt(iso) || iso)
}

// 四舍五入百分比
export function percent(value) {
  const n = Number(value) || 0
  return `${Math.round(n)}%`
}

// 通用标签查询：从 [{id,name}] 列表取 name，缺省回退 id
export function labelOf(list, id) {
  const hit = (list || []).find((x) => x.id === id)
  return hit ? hit.name : id
}

// 生成一条事件流条目（stamp 注入 tm 与 seq）。clock 为当前分钟计数。
export function stamp(seq, clock, kind, tx) {
  return {
    seq,
    tm: clockToTime(clock),
    kind, // info / ok / warn / gate
    tx
  }
}
