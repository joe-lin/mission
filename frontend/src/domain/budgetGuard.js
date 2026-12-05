// A1 · 预算一等契约：token 计量 + 触顶判定（纯函数，不换算金额、不引价目表）。
// 口径：budget 是展示文本（如 ¥20,000）；token 用量来自 #6 的交付记录。
// 「触顶」= 已用 token ≥ 用户设定的 token 上限；不承诺服务端强制，仅前端提示/软阻断。

function asText(v) {
  return typeof v === 'string' ? v.trim() : ''
}

function asNumber(v, fallback = 0) {
  const n = Number(v)
  return Number.isFinite(n) && n >= 0 ? n : fallback
}

/**
 * 解析预算展示文本为可读的大小写（仅展示，不参与触顶计算）。
 * @returns {{raw:string, amount:number|null, currency:string}}
 */
export function parseBudget(text) {
  const raw = asText(text)
  if (!raw) return { raw: '', amount: null, currency: '' }
  const currency = raw.includes('¥') ? '¥' : raw.includes('$') ? '$' : ''
  const digits = raw.replace(/[^0-9.]/g, '')
  const amount = digits ? Number(digits) : null
  return {
    raw,
    amount: Number.isFinite(amount) ? amount : null,
    currency
  }
}

/**
 * 预算计量视图：给出已用 token、上限、占比与触顶级别。
 * @param {object} snapshot - { budget, tokenUsed, tokenLimit }
 * @returns {{budget:string, tokenUsed:number, tokenLimit:number, ratio:number,
 *            level:'none'|'warn'|'over', note:string}}
 */
export function budgetMeter(snapshot) {
  const s = snapshot || {}
  const tokenUsed = asNumber(s.tokenUsed, 0)
  const tokenLimit = asNumber(s.tokenLimit, 0)
  const ratio = tokenLimit > 0 ? tokenUsed / tokenLimit : 0
  let level = 'none'
  if (tokenLimit > 0 && tokenUsed >= tokenLimit) level = 'over'
  else if (tokenLimit > 0 && ratio >= 0.8) level = 'warn'
  const note = tokenLimit <= 0
    ? '未设定 token 上限，仅展示已用用量'
    : level === 'over'
      ? `已用 ${tokenUsed} token 达到上限 ${tokenLimit}，继续将发起真实出域调用`
      : level === 'warn'
        ? `已用 ${tokenUsed} token，达上限 ${tokenLimit} 的 ${Math.round(ratio * 100)}%`
        : `已用 ${tokenUsed} / ${tokenLimit} token`
  return {
    budget: asText(s.budget),
    tokenUsed,
    tokenLimit,
    ratio: Math.round(ratio * 100) / 100,
    level,
    note
  }
}

/**
 * L2 软阻断判定：live 调用前，若触顶则需二次确认。
 * @param {object} snapshot - 同 budgetMeter
 * @returns {{needsConfirm:boolean, message:string}}
 */
export function budgetSoftBlock(snapshot) {
  const m = budgetMeter(snapshot)
  if (m.level !== 'over') return { needsConfirm: false, message: '' }
  return {
    needsConfirm: true,
    message: `预算 token 已触顶（${m.tokenUsed}/${m.tokenLimit}）。\n继续将发起真实出域 LLM 调用，确定仍要运行吗？`
  }
}
