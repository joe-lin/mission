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
