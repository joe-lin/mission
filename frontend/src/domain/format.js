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
// event_log.tm 列受表 CHECK 限制只能是 HH:MM，真实时刻由 created_at 承载。
export function toUtcIso(raw) {
  if (!raw || typeof raw !== 'string') return null
  const m = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})$/.exec(raw)
  return m ? `${m[1]}T${m[2]}Z` : null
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
