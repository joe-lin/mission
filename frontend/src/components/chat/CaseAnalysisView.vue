<template>
  <section class="case-analysis" aria-label="案例分析">
    <div class="ca-head">
      <div>
        <h3 class="ca-title">案例分析</h3>
        <p class="ca-sub">复盘「需求 → 意图 → 工具/技能调用」链路，标记优秀 / 问题案例供后续分析。</p>
      </div>
      <button type="button" class="ca-refresh" :disabled="store.traceChainLoading" @click="refresh">刷新</button>
    </div>

    <div class="ca-filters">
      <button
        v-for="opt in filters" :key="opt.v" type="button"
        :class="['status-tab', { active: chainLabel === opt.v }]"
        @click="chainLabel = opt.v"
      >{{ opt.l }} ({{ chainCounts[opt.v] }})</button>
    </div>

    <p v-if="store.traceChainError" class="ca-empty is-error" role="alert">{{ store.traceChainError }}</p>
    <p v-else-if="store.traceChainLoading && !store.traceChains.length" class="ca-empty">正在加载链路…</p>
    <p v-else-if="!store.traceChains.length" class="ca-empty">
      暂无聊天链路。切换到「对话」页发起提问后，这里会列出每次请求的链路，可直接标记 👍 优秀 / 👎 问题案例。
    </p>

    <div v-else class="ca-body">
      <ul class="ca-list">
        <li
          v-for="c in visibleChains" :key="c.trace_id"
          :class="['ca-item', { active: selected === c.trace_id }]"
          @click="selectChain(c)"
        >
          <div class="ca-item-head">
            <span v-if="c.case_label" class="ca-label" :class="c.case_label">{{ c.case_label === 'goodcase' ? '👍 优秀' : '👎 问题' }}</span>
            <span class="ca-msg">{{ chainMessage(c) }}</span>
          </div>
          <div class="ca-item-meta">
            <span v-if="chainPayload(c).intent_name" class="ca-chip">意图: {{ chainPayload(c).intent_name }}</span>
            <span v-if="chainPayload(c).skill_names?.length" class="ca-chip">技能: {{ chainPayload(c).skill_names.join(', ') }}</span>
            <span class="ca-time mono">{{ localTime(c.occurred_at) }}</span>
          </div>
          <div class="ca-item-actions" @click.stop>
            <button type="button" :class="['ca-mark', 'good', { active: c.case_label === 'goodcase' }]" @click.stop="mark(c, 'goodcase')">👍</button>
            <button type="button" :class="['ca-mark', 'bad', { active: c.case_label === 'badcase' }]" @click.stop="mark(c, 'badcase')">👎</button>
          </div>
          <p v-if="c.case_note" class="ca-note">{{ c.case_note }}</p>
        </li>
      </ul>

      <div class="ca-detail">
        <template v-if="!selected">
          <p class="ca-empty">从左侧选择一条链路查看复盘并标记。</p>
        </template>
        <template v-else>
          <div class="ca-detail-head">
            <div class="ca-detail-title">链路复盘 <span class="mono ca-tid">{{ selected }}</span></div>
            <div class="ca-actions">
              <span class="ca-actions-label">标记：</span>
              <button type="button" :class="['ca-mark', 'good', { active: currentLabel === 'goodcase' }]" @click="markSelected('goodcase')">👍 优秀案例</button>
              <button type="button" :class="['ca-mark', 'bad', { active: currentLabel === 'badcase' }]" @click="markSelected('badcase')">👎 问题案例</button>
            </div>
          </div>
          <p v-if="store.traceChainLoading" class="ca-empty">正在加载链路…</p>
          <ol v-else class="ca-timeline">
            <li v-for="(step, i) in chainSteps" :key="step.id || i" class="ca-step">
              <span class="ca-step-at mono">{{ stepTime(step) }}</span>
              <span class="ca-step-action">{{ step.action }}</span>
              <div class="ca-step-detail">{{ stepText(step) }}</div>
            </li>
          </ol>
        </template>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const selected = ref('')
const currentLabel = ref('')
const currentMeta = ref({})
const chainLabel = ref('all') // all | goodcase | badcase
const filters = [
  { v: 'all', l: '全部' }, { v: 'goodcase', l: '优秀案例' }, { v: 'badcase', l: '问题案例' },
]

onMounted(() => { store.fetchTraceChains() })

function refresh() { store.fetchTraceChains(true) }

function chainPayload(c) { return c?.payload || {} }
function chainMessage(c) { return chainPayload(c).message || '（无需求摘要）' }
const chainCounts = computed(() => ({
  all: store.traceChains.length,
  goodcase: store.traceChains.filter((c) => c.case_label === 'goodcase').length,
  badcase: store.traceChains.filter((c) => c.case_label === 'badcase').length,
}))
const visibleChains = computed(() => chainLabel.value === 'all'
  ? store.traceChains
  : store.traceChains.filter((c) => c.case_label === chainLabel.value))
function localTime(v) {
  if (!v) return ''
  const s = String(v).replace(' ', 'T')
  const d = new Date(s.endsWith('Z') ? s : s + 'Z')
  return isNaN(d.getTime()) ? String(v) : d.toLocaleString()
}

async function selectChain(c) {
  selected.value = c.trace_id
  currentLabel.value = c.case_label || ''
  currentMeta.value = {
    message: chainPayload(c).message || '',
    intent_name: chainPayload(c).intent_name || '',
    skill_names: chainPayload(c).skill_names || [],
  }
  await store.fetchTraceChain(c.trace_id)
}

const chainSteps = computed(() => store.traceChain?.items || [])

function stepTime(step) { return localTime(step.occurred_at) }
function actorLabel(ref) {
  const s = String(ref || '').trim()
  if (!s) return ''
  if (s.startsWith('user:')) {
    // 复盘链路按 actor_ref 隔离，能看到的基本都是当前登录用户自己的记录，
    // 直接用 /auth/me 的显示名替换 Logto sub，避免暴露 user id。
    const me = store.authUser || {}
    const isMe = me.actor_ref === s || (me.sub && s === `user:${me.sub}`)
    if (isMe) return me.name || me.username || String(s).slice(5)
    return String(s).slice(5)
  }
  return /^anon-[0-9a-f]+$/.test(s) ? '匿名用户' : s
}
function stepText(step) {
  const p = step.payload || {}
  const actor = actorLabel(step.actor_ref)
  if (step.action === 'chat_chain_summary') {
    const parts = []
    // 问答双方要一眼可辨：问 = 用户原话（提问者），答 = Agent 回复（回复者）。
    if (p.message) parts.push(`问${actor ? `（${actor}）` : ''}: ${p.message}`)
    if (p.reply_summary) parts.push(`答（${p.agent_name || 'Mission'}）: ${p.reply_summary}`)
    if (p.intent_name) parts.push(`意图: ${p.intent_name}`)
    if (p.tool_names?.length) parts.push(`工具: ${p.tool_names.join(', ')}`)
    if (p.skill_names?.length) parts.push(`技能: ${p.skill_names.join(', ')}`)
    if (p.workflow_ids?.length) parts.push(`工作流: ${p.workflow_ids.join(', ')}`)
    return parts.join(' · ')
  }
  if (step.action === 'skill_invocation') {
    return `技能: ${p.skill_name}（来源 ${p.source || 'unknown'}）`
  }
  if (step.action === 'agent_tool_call') {
    return `工具调用: ${p.tool_name || p.name || ''}${actor ? `（执行者 ${p.agent_name || actor}）` : ''}`
  }
  if (step.action === 'intent_trace') {
    return `意图: ${p.intent_name || ''}${p.confidence != null ? ` (${p.confidence})` : ''}`
  }
  if (step.action === 'case_label') {
    const who = actor ? `（${actor}）` : ''
    const q = p.message ? ` · 问: ${p.message}` : ''
    const note = p.note ? ` · 说明: ${p.note}` : ''
    return `标记${who}: ${p.label || ''}${q}${note}`
  }
  // 群聊审计行自带 role（user / agent 名），同样标出问答身份。
  if (p.role) {
    const who = p.role === 'user' ? (actor || '用户') : p.role
    return `${p.role === 'user' ? '问' : '答'}（${who}）: ${p.text || ''}`
  }
  return p.message || p.skill_name || p.intent_name || JSON.stringify(p).slice(0, 160)
}

function metaOf(c) {
  const p = chainPayload(c)
  return { message: p.message || '', intent_name: p.intent_name || '', skill_names: p.skill_names || [] }
}

async function submitMark(traceId, label, meta, currentNote = '') {
  const note = window.prompt('标记说明（可选）：', currentNote)
  if (note === null) return
  await store.markTraceCase(traceId, label, note || '', meta)
  currentLabel.value = label
}

async function mark(c, label) {
  await submitMark(c.trace_id, label, metaOf(c), c.case_label === label ? (c.case_note || '') : '')
}

async function markSelected(label) {
  if (!selected.value) return
  await submitMark(selected.value, label, currentMeta.value, currentLabel.value === label ? (currentMeta.value.note || '') : '')
}
</script>

<style scoped>
.case-analysis { display: flex; flex-direction: column; flex: 1 1 auto; min-height: 0; padding: 14px 18px; gap: 12px; box-sizing: border-box; }
.ca-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.ca-title { margin: 0; font-size: var(--fs-13); font-weight: 600; }
.ca-sub { margin: 4px 0 0; font-size: var(--fs-11); color: var(--text-2, var(--muted)); }
.ca-refresh { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-sm); color: var(--text); padding: 5px 12px; cursor: pointer; font-size: var(--fs-11); }
.ca-refresh:disabled { opacity: .5; cursor: default; }
.ca-filters { display: flex; gap: 8px; border-bottom: 1px solid var(--line); padding-bottom: 8px; }
.status-tab { background: transparent; border: 1px solid transparent; border-radius: var(--r-sm); padding: 4px 10px; cursor: pointer; font-size: var(--fs-11); color: var(--text-2, var(--muted)); }
.status-tab.active { background: var(--accent-soft, var(--paper-2)); border-color: var(--line); color: var(--accent); font-weight: 600; }
.ca-empty { margin: 8px 0; font-size: var(--fs-11); color: var(--muted); }
.ca-empty.is-error { color: var(--bad); }
.ca-body { display: grid; grid-template-columns: minmax(220px, 38%) 1fr; gap: 12px; flex: 1; min-height: 0; }
.ca-list { list-style: none; margin: 0; padding: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.ca-item { border: 1px solid var(--line); border-radius: var(--r-sm); padding: 8px 10px; cursor: pointer; background: var(--surface); }
.ca-item.active { border-color: var(--accent); background: var(--accent-soft, var(--paper-2)); }
.ca-item-head { display: flex; align-items: center; gap: 8px; }
.ca-label { font-size: var(--fs-11); font-weight: 600; white-space: nowrap; }
.ca-label.goodcase { color: var(--ok); }
.ca-label.badcase { color: var(--bad); }
.ca-msg { font-size: var(--fs-12); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ca-item-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; align-items: center; }
.ca-chip { font-size: var(--fs-11); background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r-sm); padding: 1px 6px; }
.ca-time { margin-left: auto; font-size: var(--fs-11); color: var(--muted); }
.ca-note { margin: 6px 0 0; font-size: var(--fs-11); color: var(--text-2, var(--muted)); }
.ca-detail { border: 1px solid var(--line); border-radius: var(--r-sm); padding: 10px 12px; overflow-y: auto; min-height: 0; }
.ca-detail-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.ca-detail-title { font-size: var(--fs-12); font-weight: 600; }
.ca-tid { font-size: var(--fs-11); color: var(--muted); margin-left: 6px; }
.ca-actions { display: flex; gap: 6px; align-items: center; }
.ca-actions-label { font-size: var(--fs-11); color: var(--muted); }
.ca-mark { background: transparent; border: 1px solid var(--line); border-radius: var(--r-sm); padding: 4px 8px; cursor: pointer; font-size: var(--fs-11); }
.ca-mark.good.active { border-color: var(--ok); color: var(--ok); }
.ca-mark.bad.active { border-color: var(--bad); color: var(--bad); }
.ca-timeline { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.ca-step { border-left: 2px solid var(--line); padding-left: 10px; }
.ca-step-at { font-size: var(--fs-11); color: var(--muted); }
.ca-step-action { display: inline-block; margin-left: 8px; font-size: var(--fs-11); font-weight: 600; color: var(--accent); }
.ca-step-detail { font-size: var(--fs-11); margin-top: 3px; line-height: 1.5; word-break: break-word; }
.mono { font-family: var(--mono, ui-monospace, monospace); }
</style>
