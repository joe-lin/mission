#!/usr/bin/env node
// ============================================================================
// scripts/check-tokens.mjs —— design.md V2 Token 机检（arch.md §12:361 / A-PLAN T14）
//
// 一次性执行、非常驻进程、不依赖 cwd、不依赖第三方包。
// 用法（工程根）：node scripts/check-tokens.mjs
//
// 四条断言（design.md §9 V2 / 附录 A 437 行）：
//   ① 期望值输入 = 附录 A 26 条（ROW）+ 附录 A.1 11 条（IDROW）+ 附录 B 18 项
//      （BROW 四列表 + EXPECT 拆分，BROW 只作用于 sectionB）；进入断言前先跑
//      三组正则的文档自检（编号连续、每行至少 1 span、第 5–7 行项数 2/2/1）。
//   ② 实际值输入 = tokens.scss 的 :root 块（CSS 正则）+ domain/registry.js
//      身份色表；按变量名 / 身份 ID 求交，逐项断言相等且编号连续。
//   ③ 越界断言 = 实现中字号 / 字重 / 间距 / 圆角 / 阴影 / 过渡数值 ⊆
//      附录 B 允许集合（不做集合相等）；组件内无集合外 hex 或 rgba()。
//   ④ 职责断言 = tokens-vars.scss 不含 :root；global.scss 只
//      @use './tokens.scss' 一次；element-overrides.scss 只映射 --el-*
//      且覆盖 design.md §2.4 全部行。
//
// 口径说明（避免把注释 / 缩写 / 小数写法误判为缺陷）：
//  · V2④ 判的是「不含 :root 选择器 / 不引入 !important 声明」，注释里的
//    说明文字（如「无 :root、无 CSS 输出」）不是声明，须先剥离注释再判。
//  · 附录 B 的变量名在「项目」列（第 3 列），期望值在第 4 列；仅「项目」
//    列含单一 --* 变量名且第 4 列只有 1 个 span 的行做逐值比对（design.md 486）。
//  · 过渡值按 design.md 484 归一：剥离 s 单位后归一为数值，`.2s` → 0.2
//    应落在第 17 行 [0.18, 0.22] 区间内，不得因前导点丢失而误判。
//  · §2.4 第一列存在三种缩写：`{3,5,7,8,9}` 数字后缀、`{,-light,-lighter}`
//    带前导空项的后缀、`--el-xxx-base / small / round` 共享前缀斜杠列举。
//
// 路径基准（design.md 439 行）：相对 scripts/ 上溯到 frontend/，基线 docs/ 再上溯
// 一级到工程根（docs/ 已由 frontend/docs/ 迁至仓库根，2026-11-16），不依赖 cwd。
// 用 fileURLToPath(import.meta.url) 而非 import.meta.dirname —— 后者在 Node 18
// 为 undefined，path.resolve(undefined,…) 会抛 ERR_INVALID_ARG_TYPE
// （A-PLAN §5「Node 18 环境跑机检」风险项的修复之一），前者全版本可用。
// ============================================================================
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
// PRD/设计/架构/评审基线已由 frontend/docs/ 迁至仓库根 docs/（2026-11-16），
// 故基线目录在 frontend/ 的上一级（工程根）。
const DOCS = path.join(ROOT, '..', 'docs')
const SRC = path.join(ROOT, 'src')
const read = (p) => fs.readFileSync(p, 'utf8')
const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '')

let PASS = 0
let FAIL = 0
const failList = []
function ck(name, cond, detail = '') {
  if (cond) { PASS++; console.log(`  ok   ${name}`) }
  else { FAIL++; const d = `${name}${detail ? ` — ${detail}` : ''}`; failList.push(d); console.log(`  FAIL ${d}`) }
}
const H = (t) => console.log(`\n===== ${t} =====`)

// —— 正则（逐字复制 design.md 附录 A / A.1 / B 的 fenced block）——
const ROW = /^\|\s*(\d+)\s*\|\s*`(--[\w-]+)`\s*\|\s*`([^`]+)`\s*\|\s*$/gm
const IDROW = /^\|\s*(\d+)\s*\|\s*`((?:role|agent):[a-z]+)`\s*\|\s*`(#[0-9A-Fa-f]{6})`\s*\|\s*$/gm
const BROW = /^\|[ \t]*(\d+)[ \t]*\|[ \t]*([^|]+?)[ \t]*\|[ \t]*([^|]+?)[ \t]*\|[ \t]*(.+?)[ \t]*\|[ \t]*$/gm
const EXPECT = /`([^`]+)`/g
const CSSVAR = /^\s*(--[\w-]+)\s*:\s*([^;]+);/gm

const design = read(path.join(DOCS, 'design.md'))
const tokensScss = read(path.join(SRC, 'styles/tokens.scss'))
const tokensVars = read(path.join(SRC, 'styles/tokens-vars.scss'))
const globalScss = read(path.join(SRC, 'styles/global.scss'))
const elementOverrides = read(path.join(SRC, 'styles/element-overrides.scss'))
const registry = read(path.join(SRC, 'domain/registry.js'))

function walk(dir, exts, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name)
    if (e.isDirectory()) walk(p, exts, out)
    else if (exts.some((x) => e.name.endsWith(x))) out.push(p)
  }
  return out
}
const vueFiles = walk(SRC, ['.vue'])

// ==========================================================================
H('0 · 文档自检（design.md 用自身正则验证输入，防止「写了判据却假通过」）')
// ==========================================================================
const rowsA = [...design.matchAll(ROW)].map((m) => ({ n: Number(m[1]), name: m[2], val: m[3] }))
const rowsA1 = [...design.matchAll(IDROW)].map((m) => ({ n: Number(m[1]), id: m[2], val: m[3] }))

// 段落界定：^## 附录 B 到下一个 ^## 或文末（design.md 473 行，两道防线之一）
const bStart = design.search(/^## 附录 B/m)
const tail = bStart >= 0 ? design.slice(bStart) : ''
const nextH2 = tail.search(/\n## /m)
const sectionB = nextH2 >= 0 ? tail.slice(0, nextH2 + 1) : tail
const rowsB = [...sectionB.matchAll(BROW)].map((m) => ({
  n: Number(m[1]), cat: m[2].trim(), item: m[3].trim(), cell: m[4].trim(),
  spans: [...m[4].matchAll(EXPECT)].map((x) => x[1])
}))

const seq = (rows) => rows.every((r, i) => r.n === i + 1)
ck('sectionB 由 ^## 附录 B 行首定位成功', bStart >= 0)
ck('附录 A · ROW 扫全文得 26 条且编号连续 1..26',
  rowsA.length === 26 && seq(rowsA), `实得 ${rowsA.length}`)
ck('附录 A.1 · IDROW 扫全文得 11 条且编号连续 1..11',
  rowsA1.length === 11 && seq(rowsA1), `实得 ${rowsA1.length}`)
ck('附录 B · BROW 扫 sectionB 得 18 行且编号连续 1..18',
  rowsB.length === 18 && seq(rowsB), `实得 ${rowsB.length}`)
ck('三组每行至少 1 个 code span',
  [...rowsA, ...rowsA1].every((r) => r.val) && rowsB.every((r) => r.spans.length >= 1))

// 附录 B 第 5–7 行：唯一 span，按 / 拆项数依次 2 / 2 / 1（design.md 475 行）
const b567 = rowsB.filter((r) => r.n >= 5 && r.n <= 7)
const splitSpans = b567.map((r) => (r.spans.length === 1 ? r.spans[0].split('/').map((x) => x.trim()) : []))
ck('附录 B 第 5–7 行各恰有 1 个 span', b567.length === 3 && b567.every((r) => r.spans.length === 1))
ck('附录 B 第 5–7 行拆分项数 2 / 2 / 1',
  JSON.stringify(splitSpans.map((x) => x.length)) === '[2,2,1]',
  JSON.stringify(splitSpans.map((x) => x.length)))
ck('附录 B 第 6 行顺序 25px / 21px 不可对调',
  splitSpans[1]?.[0] === '25px' && splitSpans[1]?.[1] === '21px',
  JSON.stringify(splitSpans[1]))
ck('附录 A 变量名无重复', new Set(rowsA.map((r) => r.name)).size === rowsA.length)
ck('附录 A.1 身份 ID 无重复', new Set(rowsA1.map((r) => r.id)).size === rowsA1.length)

// ==========================================================================
H('1 · 断言② 双输入求交（期望值 vs 实际值，逐字节相等 + 编号连续）')
// ==========================================================================
const rootMatch = tokensScss.match(/:root\s*\{([\s\S]*?)\}/)
const rootBlock = rootMatch ? rootMatch[1] : ''
const cssMap = new Map([...rootBlock.matchAll(CSSVAR)].map((m) => [m[1], m[2].trim()]))
ck('tokens.scss :root 块可被 CSS 正则解析', cssMap.size > 0, `实得 ${cssMap.size} 个变量`)

rowsA.forEach((r) => {
  ck(`附录 A #${String(r.n).padStart(2, '0')} ${r.name} 逐字节相等`,
    cssMap.get(r.name) === r.val, `期望=${r.val} 实际=${cssMap.get(r.name)}`)
})

// 实际值输入 B：registry.js 的 ROLES / AGENTS 身份色（按类别:ID 复合键）
function colorTable(blockName, prefix) {
  const start = registry.indexOf(`export const ${blockName} = [`)
  if (start < 0) return new Map()
  const end = registry.indexOf(']', start)
  const body = registry.slice(start, end)
  const out = new Map()
  for (const m of body.matchAll(/\{\s*id:\s*'([a-z]+)'[^}]*?color:\s*'(#[0-9A-Fa-f]{6})'/g)) {
    out.set(`${prefix}:${m[1]}`, m[2])
  }
  return out
}
const roleColors = colorTable('ROLES', 'role')
const agentColors = colorTable('AGENTS', 'agent')
ck('registry.js ROLES 解析出 6 条身份色', roleColors.size === 6, `实得 ${roleColors.size}`)
ck('registry.js AGENTS 解析出 5 条身份色', agentColors.size === 5, `实得 ${agentColors.size}`)
const idMap = new Map([...roleColors, ...agentColors])
rowsA1.forEach((r) => {
  ck(`附录 A.1 #${String(r.n).padStart(2, '0')} ${r.id} 逐字节相等`,
    idMap.get(r.id) === r.val, `期望=${r.val} 实际=${idMap.get(r.id)}`)
})

// 「实现中不存在期望集合外的颜色 --*」：按附录 A 语境，只对值为字面颜色
// （hex / rgba）的变量做集合外断言；非颜色变量（字族 / 字阶 / 间距…）由
// 附录 B 的越界断言覆盖，不在此重复判定（design.md 395 行）。
const isColor = (v) => /^#[0-9A-Fa-f]{3,8}$/.test(v) || /^rgba\s*\(/.test(v)
const colorVars = [...cssMap.entries()].filter(([, v]) => isColor(v)).map(([k]) => k)
const extraColors = colorVars.filter((k) => !rowsA.some((r) => r.name === k))
ck('实现中无附录 A 集合外的颜色 --* 变量', extraColors.length === 0, extraColors.join(', '))

// 附录 B 带单一变量名的行：变量名在「项目」列（第 3 列），期望值取第 4 列唯一
// span，按变量名与 :root 逐字比对（design.md 486：字族串 / 阴影串 /
// cubic-bezier / 固定尺寸为整体字符串）。第 9 / 11 行是集合项，第 5–7 行改列
// V4 人工走查，均不参与逐值比对。
const namedRows = rowsB.filter((r) => {
  const names = [...r.item.matchAll(EXPECT)].map((x) => x[1])
  return names.length === 1 && /^--[\w-]+$/.test(names[0]) && r.spans.length === 1
})
ck('附录 B 带单一变量名项目已识别（8 行：#1-3 / #13-16 / #18）',
  namedRows.length === 8, `实得 ${namedRows.length} → ${namedRows.map((r) => r.n).join(',')}`)
namedRows.forEach((r) => {
  const name = [...r.item.matchAll(EXPECT)][0][1]
  const want = r.spans[0]
  const got = cssMap.get(name)
  ck(`附录 B #${r.n} ${name} 逐字节相等`, got === want, `期望=${want} 实际=${got}`)
})

// ==========================================================================
H('2 · 断言③ 越界断言（实际值 ⊆ 附录 B 允许集合）')
// ==========================================================================
const numericSet = (rowN) => {
  const r = rowsB.find((x) => x.n === rowN)
  if (!r) return []
  return r.spans.flatMap((sp) => sp.split('/').map((x) => x.trim())
    .map((x) => x.replace(/(px|s|%)$/, '').trim())
    .filter((x) => /^-?[\d.]+(?:–-?[\d.]+)?$/.test(x)))
    .flatMap((x) => {
      const m = x.match(/^([\d.]+)–([\d.]+)$/)
      return m ? { range: [Number(m[1]), Number(m[2])] } : { value: Number(x) }
    })
}
const inSet = (n, set) => set.some((e) => e.range ? (n >= e.range[0] && n <= e.range[1]) : e.value === n)

const FONT_SIZE = numericSet(4)
const FONT_WEIGHT = numericSet(8)
const SPACING = [...numericSet(9), ...numericSet(10)]
const RADIUS = [...numericSet(11), ...numericSet(12)]
const TRANSITION = numericSet(17)

ck('附录 B 允许集合解析：字号 15 / 字重 6 / 间距 20 / 圆角 12 / 过渡 4',
  FONT_SIZE.length === 15 && FONT_WEIGHT.length === 6 && SPACING.length === 20 &&
  RADIUS.length === 12 && TRANSITION.length === 4,
  `${FONT_SIZE.length}/${FONT_WEIGHT.length}/${SPACING.length}/${RADIUS.length}/${TRANSITION.length}`)

// 从 tokens.scss :root 与 tokens-vars.scss 的 $* 提取六类字面数值，按变量名前缀分类。
// 0 放行（无间距）；小数用 /-?(?:\d+\.?\d*|\.\d+)/ 保留前导点，`.2s` → 0.2
// 才能正确落入第 17 行 [0.18, 0.22] 区间（design.md 484 归一口径）。
function collectNumbers(text, mode) {
  const out = []
  const re = mode === 'css' ? CSSVAR : /^\s*(\$[\w-]+)\s*:\s*([^;]+);/gm
  for (const m of text.matchAll(re)) {
    const name = m[1]
    const val = m[2].trim()
    const nums = [...val.matchAll(/-?(?:\d+\.?\d*|\.\d+)/g)].map((x) => Number(x[0]))
    let bucket = null
    if (/^--fs-/.test(name)) bucket = 'size'
    else if (/^--fw-/.test(name)) bucket = 'weight'
    else if (/^--s\d/.test(name) || /^\$s\d/.test(name)) bucket = 'spacing'
    else if (/^--r-/.test(name) || /^\$r-/.test(name)) bucket = 'radius'
    else if (/^--sh-/.test(name)) bucket = 'shadow'
    else if (/^--t-/.test(name)) bucket = 'transition'
    if (bucket) nums.forEach((n) => out.push({ name, n, bucket }))
  }
  return out
}
const numbers = [...collectNumbers(rootBlock, 'css'), ...collectNumbers(tokensVars, 'scss')]
const buckets = {
  size: FONT_SIZE, weight: FONT_WEIGHT, spacing: SPACING,
  radius: RADIUS, transition: TRANSITION
}
for (const [bucket, allowed] of Object.entries(buckets)) {
  const items = numbers.filter((x) => x.bucket === bucket && x.n !== 0)
  const bad = items.filter((x) => !inSet(x.n, allowed))
  ck(`tokens :root / $* 的 ${bucket} 数值 ⊆ 允许集合（${items.length} 项）`,
    bad.length === 0, bad.map((x) => `${x.name}=${x.n}`).join(', '))
}

// 组件内字面颜色 / rgba / v-html 红线（design.md V2③ / §8）
const allowedHex = new Set([
  ...rowsA.map((r) => r.val.toLowerCase()),
  ...rowsA1.map((r) => r.val.toLowerCase()),
  ...(registry.match(/#[0-9A-Fa-f]{6}/g) || []).map((x) => x.toLowerCase())
].filter((x) => /^#[0-9a-f]{3,8}$/.test(x)))
const badHex = []
const badRgba = []
for (const f of vueFiles) {
  const txt = read(f)
  for (const m of txt.matchAll(/#[0-9a-fA-F]{3,8}\b/g)) {
    if (!allowedHex.has(m[0].toLowerCase())) badHex.push(`${path.relative(ROOT, f)}:${m[0]}`)
  }
  if (/rgba\s*\(/.test(txt)) badRgba.push(path.relative(ROOT, f))
}
ck('组件内无集合外 hex（V2③）', badHex.length === 0, badHex.slice(0, 8).join(', '))
ck('组件内零 rgba()（V2③）', badRgba.length === 0, badRgba.join(', '))
ck('组件内零 v-html 指令（R 红线）', vueFiles.every((f) => !/v-html\s*=/.test(read(f))))

// ==========================================================================
H('3 · 断言④ 四份 SCSS 职责 + Element 映射覆盖 §2.4 全部行')
// ==========================================================================
// 注释里的说明文字不是声明，先剥离（design.md V2④ 判的是选择器 / 声明）
const varsCode = stripComments(tokensVars)
const elCode = stripComments(elementOverrides)
ck('tokens-vars.scss 不含 :root 选择器', !/:root\s*\{/.test(varsCode) && !/:root/.test(varsCode))
ck("global.scss 只 @use './tokens.scss' 一次",
  (globalScss.match(/@use\s+'[^']+'/g) || []).join(',') === "@use './tokens.scss'")
ck('element-overrides.scss 只映射 --el-*（无自有 --* 变量定义）',
  [...elCode.matchAll(CSSVAR)].every((m) => m[1].startsWith('--el-')))
ck('element-overrides.scss 不含 !important 声明', !/!important/.test(elCode))

// §2.4 第一列三种缩写展开（design.md 114–126 行）
function expandEl(span) {
  const brace = span.match(/^(--el-[\w-]*?)\{([^}]*)\}([\w-]*)$/)
  if (brace) {
    const base = brace[1]
    return brace[2].split(',').map((s) => base + s.trim() + brace[3])
  }
  if (span.includes('/')) {
    const parts = span.split('/').map((x) => x.trim())
    const first = parts[0]
    const prefix = first.slice(0, first.lastIndexOf('-') + 1)
    return [first, ...parts.slice(1).filter((x) => !x.startsWith('--el-')).map((x) => prefix + x)]
  }
  return [span]
}
const section24Rows = design.split('\n').filter((l) => /^\|\s*`--el-/.test(l))
const elVars = new Set()
for (const l of section24Rows) {
  const firstCol = l.split('|')[1] || ''
  for (const m of firstCol.matchAll(EXPECT)) expandEl(m[1].trim()).forEach((v) => elVars.add(v))
}
const declared = new Set([...elCode.matchAll(CSSVAR)].map((m) => m[1]))
const missingEl = [...elVars].filter((v) => !declared.has(v))
ck(`§2.4 映射表 ${elVars.size} 个 --el-* 变量全部落地`,
  elVars.size >= 20 && missingEl.length === 0, missingEl.join(', '))

// ==========================================================================
console.log(`\n===== 汇总 =====\nPASS=${PASS}  FAIL=${FAIL}`)
if (failList.length) {
  console.log('\n失败项：')
  failList.forEach((x, i) => console.log(`  ${i + 1}. ${x}`))
}
process.exitCode = FAIL === 0 ? 0 : 1
