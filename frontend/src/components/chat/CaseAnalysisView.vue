<template>
  <section class="case-analysis" aria-label="案例分析">
    <div class="ca-head">
      <div>
        <h3 class="ca-title">案例分析</h3>
        <p class="ca-sub">复盘「需求 → 意图 → 工具/技能调用」链路，标记优秀 / 问题案例供后续分析。</p>
      </div>
      <button type="button" class="ca-refresh" :disabled="store.traceCasesLoading" @click="refresh">刷新</button>
    </div>

    <div class="ca-filters">
      <button
        v-for="opt in filters" :key="opt.v" type="button"
        :class="['status-tab', { active: store.traceLabel === opt.v }]"
        @click="store.traceLabel = opt.v; store.fetchTraceCases()"
      >{{ opt.l }} ({{ store.traceCaseCounts?.[opt.v] || 0 }})</button>
    </div>

    <p v-if="store.traceCasesError" class="ca-empty is-error" role="alert">{{ store.traceCasesError }}</p>
    <p v-else-if="store.traceCasesLoading && !store.traceCases.length" class="ca-empty">正在加载案例…</p>
    <p v-else-if="!store.traceCases.length" class="ca-empty">
      暂无标记案例。切换到「对话」页发起提问后，可在这里把一次请求标记为优秀 / 问题案例。
    </p>

    <div v-else class="ca-body">
      <ul class="ca-list">
        <li
          v-for="c in store.traceCases" :key="c.trace_id"
          :class="['ca-item', { active: selected === c.trace_id }]"
          @click="selectCase(c)"
        >
          <div class="ca-item-head">
            <span class="ca-label" :class="c.label">{{ c.label === 'goodcase' ? '👍 优秀' : '👎 问题' }}</span>
            <span class="ca-msg">{{ caseMessage(c) }}</span>
          </div>
          <div class="ca-item-meta">
            <span v-if="casePayload(c).intent_name" class="ca-chip">意图: {{ casePayload(c).intent_name }}</span>
            <span v-if="casePayload(c).skill_names?.length" class="ca-chip">技能: {{ casePayload(c).skill_names.join(', ') }}</span>
            <span class="ca-time mono">{{ localTime(c.occurred_at) }}</span>
          </div>
          <p v-if="c.payload?.note" class="ca-note">{{ c.payload.note }}</p>
        </li>
      </ul>

      <div class="ca-detail">
        <template v-if="!selected">
          <p class="ca-empty">从左侧选择一个案例查看链路复盘。</p>
        </template>
        <template v-else>
          <div class="ca-detail-head">
            <div class="ca-detail-title">链路复盘 <span class="mono ca-tid">{{ selected }}</span></div>
            <div class="ca-actions">
              <span class="ca-actions-label">标记：</span>
              <button type="button" :class="['ca-mark', 'good', { active: currentLabel === 'goodcase' }]" @click="mark('goodcase')">👍 优秀案例</button>
              <button type="button" :class="['ca-mark', 'bad', { active: currentLabel === 'badcase' }]" @click="mark('badcase')">👎 问题案例</button>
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
const filters = [
  { v: 'all', l: '全部' }, { v: 'goodcase', l: '优秀案例' }, { v: 'badcase', l: '问题案例' },
]

onMounted(() => { store.fetchTraceCases() })

function refresh() { store.fetchTraceCases() }

function casePayload(c) { return c?.payload || {} }
function caseMessage(c) {
  const p = casePayload(c)
  return p.message || '（无需求摘要）'
}
function localTime(v) {
  if (!v) return ''
  const s = String(v).replace(' ', 'T')
  const d = new Date(s.endsWith('Z') ? s : s + 'Z')
  return isNaN(d.getTime()) ? String(v) : d.toLocaleString()
}

async function selectCase(c) {
  selected.value = c.trace_id
  currentLabel.value = c.label || ''
  currentMeta.value = {
    message: casePayload(c).message || '',
    intent_name: casePayload(c).intent_name || '',
    skill_names: casePayload(c).skill_names || [],
  }
  await store.fetchTraceChain(c.trace_id)
}

const chainSteps = computed(() => store.traceChain?.items || [])

function stepTime(step) { return localTime(step.occurred_at) }
function stepText(step) {
  const p = step.payload || {}
  if (step.action === 'chat_chain_summary') {
    const parts = []
    if (p.intent_name) parts.push(`意图: ${p.intent_name}`)
    if (p.tool_names?.length) parts.push(`工具: ${p.tool_names.join(', ')}`)
    if (p.skill_names?.length) parts.push(`技能: ${p.skill_names.join(', ')}`)
    if (p.workflow_ids?.length) parts.push(`工作流: ${p.workflow_ids.join(', ')}`)
    if (p.reply_summary) parts.push(`回复: ${p.reply_summary}`)
    return parts.join(' · ') || p.message || ''
  }
  if (step.action === 'skill_invocation') {
    return `技能: ${p.skill_name}（来源 ${p.source || 'unknown'}）`
  }
  if (step.action === 'agent_tool_call') {
    return `工具调用: ${p.tool_name || p.name || ''}`
  }
  if (step.action === 'intent_trace') {
    return `意图: ${p.intent_name || ''}${p.confidence != null ? ` (${p.confidence})` : ''}`
  }
  return p.message || p.skill_name || p.intent_name || JSON.stringify(p).slice(0, 160)
}

async function mark(label) {
  if (!selected.value) return
  const note = window.prompt('标记说明（可选）：', currentLabel.value === label ? (currentMeta.value.note || '') : '')
  if (note === null) return
  currentLabel.value = label
  await store.markTraceCase(selected.value, label, note || '', currentMeta.value)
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
