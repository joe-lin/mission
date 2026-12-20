<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useMissionStore } from '../../stores/mission'
import MissionRepository from '../../services/repository'
import { toUtcIso, formatGeneratedAt, formatEmbeddedTimestamps } from '../../domain/format.js'
import StatusBadge from '../common/StatusBadge.vue'
import AppButton from '../common/AppButton.vue'

const store = useMissionStore()
const expandedKey = ref('')
const detailTab = ref('timeline')
const viewTab = ref('events') // events | cases
const currentCaseLabel = computed(() =>
  store.currentCaseKey === expandedKey.value ? (store.currentCase?.label || '') : ''
)

function switchView(tab) {
  viewTab.value = tab
  if (tab === 'cases') store.fetchCases()
}

function refreshAll() {
  const listRefresh = viewTab.value === 'cases' ? store.fetchCases() : store.fetchEvents()
  return Promise.all([listRefresh, store.fetchUsage()])
}

// ===== 刷新模式：auto（按间隔轮询）/ manual（仅手动点刷新）=====
const MODE_KEY = 'mission_event_inbox_refresh_mode'
const INTERVAL_KEY = 'mission_event_inbox_refresh_interval'
const intervalOptions = [5, 10, 15, 30, 60]

function readSetting(key, fallback) {
  try { return localStorage.getItem(key) ?? fallback } catch { return fallback }
}
function writeSetting(key, value) {
  try { localStorage.setItem(key, String(value)) } catch { /* localStorage 不可用时忽略 */ }
}

const savedMode = readSetting(MODE_KEY, 'manual')
const refreshMode = ref(savedMode === 'auto' ? 'auto' : 'manual')
const savedInterval = Number(readSetting(INTERVAL_KEY, '15'))
const refreshInterval = ref(intervalOptions.includes(savedInterval) ? savedInterval : 15)

let refreshTimer = null

function stopAutoRefresh() {
  if (refreshTimer !== null) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}

function startAutoRefresh() {
  stopAutoRefresh()
  if (refreshMode.value !== 'auto') return
  // 有请求在飞时跳过，避免轮询叠加导致重复拉取。
  refreshTimer = setInterval(() => {
    if (store.eventsLoading || store.casesLoading) return
    if (document.visibilityState === 'hidden') return
    refreshAll()
  }, refreshInterval.value * 1000)
}

function setRefreshMode(mode) {
  refreshMode.value = mode === 'auto' ? 'auto' : 'manual'
  writeSetting(MODE_KEY, refreshMode.value)
}

function setRefreshInterval(seconds) {
  const n = Number(seconds)
  if (!intervalOptions.includes(n)) return
  refreshInterval.value = n
  writeSetting(INTERVAL_KEY, n)
}

watch([refreshMode, refreshInterval], startAutoRefresh)

async function markCase(key, label) {
  const current = store.currentCaseKey === key
    ? store.currentCase
    : store.cases.find((c) => c.event_id === key)
  if (current && current.label === label) return
  const note = window.prompt(label === 'goodcase' ? '标记为优秀案例，请填写原因（可选）：' : '标记为问题案例，请填写问题说明（可选）：', current?.note || '') ?? ''
  await store.markCase(key, label, note)
  store.showToast?.(label === 'goodcase' ? '已标记为优秀案例' : '已标记为问题案例', 'success')
}

// 后端存 UTC 字符串（无时区标识），统一转为本地时区显示。
function localTime(raw) {
  return formatGeneratedAt(toUtcIso(raw)) || raw || ''
}

const statusOptions = [
  { value: 'all', label: '全部' },
  { value: 'pending', label: '待处理' },
  { value: 'processing', label: '处理中' },
  { value: 'waiting', label: '待审批' },
  { value: 'done', label: '已完成' },
  { value: 'failed', label: '失败' },
  { value: 'dropped', label: '已丢弃' },
]

const actionLabels = {
  ingest: '事件入账', route: '命中分流规则', dispatch: '分派 Agent',
  agent_run: 'Agent 执行', ask: '需澄清', ask_answered: '已回答',
  agent_diff: '隔离改动 diff', diff_review: 'diff 审查',
  notify: '通知发出', approval_request: '发起审批', approval_decision: '审批决策',
  gate_waiting: '人工门等待', deploy: '上线', verify: '核对',
  status_change: '状态变更', resolve: 'Issue 解决', overdue: '超时提醒',
  linked: '关联 Issue', state_change: '状态变化', reopen: '重新打开', merged: '已合并',
}
const detailLabels = {
  source: '来源', type: '类型', subject: '主题', reason: '原因',
  agent_id: 'Agent ID', agent_name: 'Agent 名称', mode: '模式',
  rule: '命中规则', from: '原状态', to: '新状态',
  decision: '审批结果', action_type: '审批类型', approver_ref: '操作人',
  closed: '已关闭', error: '错误', status: '状态', result: '结果',
  closes_issue: '关闭 Issue', parent_event_id: '关联事件 ID', via: '来源动作',
}
const longDetailFields = new Set(['rule', 'reason', 'error', 'result'])

function actionLabel(action) {
  return actionLabels[action] || action
}

function statusKind(status) {
  const map = { pending: 'warn', processing: 'info', waiting: 'warn', done: 'ok', failed: 'bad', dropped: 'info' }
  return map[status] || 'info'
}

function stepSummary(step) {
  const detail = step.detail || {}
  const short = []
  const long = []
  for (const [key, value] of Object.entries(detail)) {
    if (value === null || value === undefined || value === '') continue
    const raw = typeof value === 'object' ? JSON.stringify(value) : String(value)
    const text = formatEmbeddedTimestamps(raw)
    const label = detailLabels[key] || key
    if (longDetailFields.has(key)) {
      long.push(`${label}:\n${text.slice(0, 800)}`)
    } else {
      short.push(`${label}=${text.length > 160 ? text.slice(0, 160) + '…' : text}`)
    }
  }
  return [...(short.length ? [short.join(' · ')] : []), ...long].join('\n') || '—'
}

function toggleExpand(key) {
  if (expandedKey.value === key) {
    expandedKey.value = ''
    store.fetchCase('')
    return
  }
  expandedKey.value = key
  detailTab.value = 'timeline'
  store.fetchTimeline(key)
  store.fetchCase(key)
}

function switchTab(tab) {
  detailTab.value = tab
  if (tab === 'approvals') store.fetchApprovals(expandedKey.value)
  if (tab === 'replay') store.fetchRunTimeline(expandedKey.value)
}

const TERMINAL_STATUSES = new Set(['done', 'failed', 'dropped'])
function approvalClosed(ev) {
  return TERMINAL_STATUSES.has(ev?.status)
}

// 待决策审批的 action_type；全是无终态决策记录时取第一条，避免硬编码 deploy。
function pendingApproval() {
  return store.approvals.find((a) =>
    ['', 'pending', 'waiting'].includes(String(a.decision || '').toLowerCase())
  ) || store.approvals[0]
}

const steerText = ref('')
const steerLoading = ref(false)
async function steer(ev) {
  const text = steerText.value.trim()
  if (!text || steerLoading.value) return
  steerLoading.value = true
  try {
    await store.steerEvent(ev.key, text)
    steerText.value = ''
    store.showToast('追问已追加到当前事件', 'info')
  } catch (e) {
    store.showToast(e.message || '追问失败', 'error')
  } finally {
    steerLoading.value = false
  }
}

async function decide(decision) {
  const pending = pendingApproval()
  if (!pending) return
  const reason = window.prompt('审批备注（可选）：') || ''
  await store.decideApproval(expandedKey.value, {
    action_type: pending.action_type || 'deploy', decision,
    approver_ref: 'user', reason,
  })
}

const diffOpen = ref({})
function toggleDiff(seq) { diffOpen.value = { ...diffOpen.value, [seq]: !diffOpen.value[seq] } }
function diffStep(step) {
  const detail = step?.detail || {}
  return step?.action === 'agent_diff' && String(detail.diff || '')
}
async function reviewDiff(step, decision) {
  const reason = window.prompt('审查备注（可选）：') || ''
  await MissionRepository.reviewDiff(expandedKey.value, {
    decision, seq: step.seq, approver_ref: 'user', reason,
  })
  store.showToast(decision === 'adopt' ? '已采纳 diff' : '已丢弃 diff', 'info')
  await store.fetchTimeline(expandedKey.value)
}

onMounted(() => {
  if (store.authBlocked) return
  store.fetchEvents()
  store.fetchCases()
  store.fetchUsage()
  startAutoRefresh()
})

onUnmounted(stopAutoRefresh)
</script>

<template>
  <section class="event-inbox" aria-label="事件收件箱">
    <header class="inbox-head">
      <div>
        <h3>事件箱</h3>
        <p class="inbox-sub">事件驱动处理链路 · 共 {{ store.eventsTotal }} 个事件</p>
      </div>
      <div class="refresh-controls">
        <div class="refresh-mode" role="group" aria-label="刷新模式">
          <button type="button" :class="{ active: refreshMode === 'manual' }" @click="setRefreshMode('manual')">手动</button>
          <button type="button" :class="{ active: refreshMode === 'auto' }" @click="setRefreshMode('auto')">自动</button>
        </div>
        <label v-if="refreshMode === 'auto'" class="refresh-interval">
          间隔
          <select :value="refreshInterval" aria-label="自动刷新间隔" @change="setRefreshInterval($event.target.value)">
            <option v-for="s in intervalOptions" :key="s" :value="s">{{ s }} 秒</option>
          </select>
        </label>
        <AppButton variant="ghost" size="sm" :loading="viewTab === 'cases' ? store.casesLoading : store.eventsLoading" @click="refreshAll">刷新</AppButton>
      </div>
    </header>

    <div class="usage-strip">
      <span class="usage-title">Token 用量</span>
      <span class="usage-scope">（当前筛选事件，共 {{ store.eventsTotal }} 个）</span>
      <span>调用 {{ store.usage?.total?.calls || 0 }}</span>
      <span>输入 {{ store.usage?.total?.prompt_tokens || 0 }}</span>
      <span>输出 {{ store.usage?.total?.completion_tokens || 0 }}</span>
      <span>合计 <b>{{ store.usage?.total?.total_tokens || 0 }}</b></span>
    </div>

    <div class="view-tabs">
      <button type="button" :class="{ active: viewTab === 'events' }" @click="switchView('events')">事件列表</button>
      <button type="button" :class="{ active: viewTab === 'cases' }" @click="switchView('cases')">
        案例库 <span class="case-count">{{ store.caseCounts?.all || 0 }}</span>
      </button>
    </div>

    <template v-if="viewTab === 'events'">
      <div class="inbox-filters">
        <div class="status-tabs">
          <button
            v-for="opt in statusOptions" :key="opt.value" type="button"
            :class="['status-tab', { active: store.eventsStatus === opt.value }]"
            @click="store.setEventStatusFilter(opt.value)"
          >{{ opt.label }}</button>
        </div>
        <input
          class="inbox-search" type="search" aria-label="搜索事件"
          placeholder="搜索事件 ID / 主题 / 正文"
          :value="store.eventsSearch" @change="store.setEventSearch($event.target.value)"
        />
      </div>

      <p v-if="store.eventsError" class="inbox-empty is-error" role="alert">{{ store.eventsError }}</p>
      <p v-else-if="store.eventsLoading && !store.events.length" class="inbox-empty">正在加载事件…</p>
      <p v-else-if="!store.events.length" class="inbox-empty">暂无事件</p>

      <ul v-else class="inbox-list">
        <li
          v-for="ev in store.events" :key="ev.key" class="inbox-item"
          :class="{ 'is-expanded': expandedKey === ev.key }"
          @click="toggleExpand(ev.key)"
        >
          <div class="inbox-row">
            <span class="inbox-caret" aria-hidden="true">{{ expandedKey === ev.key ? '▾' : '▸' }}</span>
            <span class="inbox-key mono" :title="ev.event_id">{{ ev.event_id }}</span>
            <span class="inbox-source">{{ ev.source }}</span>
            <span class="inbox-subject" :title="ev.subject || ev.tx">{{ ev.subject || ev.tx || ev.type }}</span>
            <StatusBadge :kind="statusKind(ev.status)" :label="ev.status" />
            <span class="inbox-time mono">{{ localTime(ev.created_at) }}</span>
          </div>

          <div v-if="expandedKey === ev.key" class="inbox-detail" @click.stop>
            <div class="detail-tabs">
              <button type="button" :class="{ active: detailTab === 'timeline' }" @click="switchTab('timeline')">处理过程</button>
              <button type="button" :class="{ active: detailTab === 'approvals' }" @click="switchTab('approvals')">审批记录</button>
              <button type="button" :class="{ active: detailTab === 'replay' }" @click="switchTab('replay')">运行回放</button>
              <button type="button" class="detail-close" @click="toggleExpand(ev.key)">收起</button>
            </div>

            <div v-if="!TERMINAL_STATUSES.has(ev.status)" class="steer-box" @click.stop>
              <input
                v-model="steerText" class="steer-input" type="text"
                :placeholder="`追问 / 追加指令到事件 ${ev.key}（并入当前处理轮次）`"
                @keyup.enter="steer(ev)"
              />
              <AppButton variant="ghost" size="sm" :loading="steerLoading" :disabled="!steerText.trim()" @click="steer(ev)">追加</AppButton>
            </div>

            <template v-if="detailTab === 'timeline'">
              <p v-if="store.timelineLoading" class="detail-empty">正在加载处理明细…</p>
              <p v-else-if="store.timelineError" class="detail-empty is-error" role="alert">{{ store.timelineError }}</p>
              <p v-else-if="!store.timeline.length" class="detail-empty">暂无处理记录</p>
              <ol v-else class="detail-timeline">
                <li v-for="step in store.timeline" :key="step.seq" class="detail-step">
                  <span class="step-at mono">{{ localTime(step.at) }}</span>
                  <span class="step-action">{{ actionLabel(step.action) }}</span>
                  <StatusBadge :kind="step.status === 'succeeded' ? 'ok' : step.status === 'failed' ? 'bad' : 'info'" :label="step.status" />
                  <span class="step-detail">{{ stepSummary(step) }}</span>
                  <div v-if="diffStep(step)" class="diff-block">
                    <button type="button" class="diff-toggle" @click="toggleDiff(step.seq)">
                      {{ diffOpen[step.seq] ? '收起 diff' : '查看完整 diff' }}
                      <small>（{{ (step.detail.diff_stat || '').slice(0, 120) || `${(step.detail.files || []).length} 个文件` }}）</small>
                    </button>
                    <pre v-if="diffOpen[step.seq]" class="diff-code">{{ step.detail.diff }}</pre>
                    <div class="diff-actions">
                      <button type="button" class="diff-adopt" @click="reviewDiff(step, 'adopt')">采纳到源仓库</button>
                      <button type="button" class="diff-discard" @click="reviewDiff(step, 'discard')">丢弃</button>
                    </div>
                  </div>
                </li>
              </ol>
              <div class="case-actions">
                <span class="case-actions-label">标记案例：</span>
                <AppButton
                  :variant="currentCaseLabel === 'goodcase' ? 'danger' : 'ghost'"
                  size="sm" :class="{ 'is-active': currentCaseLabel === 'goodcase' }"
                  @click="markCase(ev.key, 'goodcase')"
                >👍 优秀案例</AppButton>
                <AppButton
                  :variant="currentCaseLabel === 'badcase' ? 'danger' : 'ghost'"
                  size="sm" :class="{ 'is-active': currentCaseLabel === 'badcase' }"
                  @click="markCase(ev.key, 'badcase')"
                >👎 问题案例</AppButton>
              </div>
            </template>

            <template v-else-if="detailTab === 'replay'">
              <p v-if="store.runTimelineLoading" class="detail-empty">正在加载运行回放…</p>
              <p v-else-if="store.runTimelineError" class="detail-empty is-error" role="alert">{{ store.runTimelineError }}</p>
              <p v-else-if="!store.runTimeline.length" class="detail-empty">暂无运行记录</p>
              <ol v-else class="detail-timeline replay-timeline">
                <li v-for="step in store.runTimeline" :key="`${step.source}-${step.seq}`" class="detail-step">
                  <span class="step-at mono">{{ localTime(step.at) }}</span>
                  <span class="replay-source">{{ step.source === 'event' ? '事件' : '审计' }}</span>
                  <span class="step-action">{{ actionLabel(step.kind) }}</span>
                  <StatusBadge :kind="step.status === 'succeeded' ? 'ok' : step.status === 'failed' ? 'bad' : 'info'" :label="step.status || '—'" />
                  <span class="step-detail">{{ stepSummary({ detail: step.detail }) }}</span>
                </li>
              </ol>
            </template>

            <template v-else>
              <p v-if="store.approvalsLoading" class="detail-empty">正在加载审批记录…</p>
              <p v-else-if="!store.approvals.length" class="detail-empty">暂无审批记录</p>
              <ul v-else class="approval-list">
                <li v-for="a in store.approvals" :key="a.id" class="approval-item">
                  <span class="mono">{{ a.decided_at }}</span>
                  <span>{{ a.action_type }}</span>
                  <StatusBadge :kind="a.decision === 'approved' ? 'ok' : a.decision === 'rejected' ? 'bad' : 'info'" :label="a.decision" />
                  <span>{{ a.approver_ref }} {{ a.reason }}</span>
                </li>
              </ul>
              <div class="approval-actions" @click.stop>
                <template v-if="approvalClosed(ev)">
                  <span class="approval-closed-hint">事件已完结（{{ ev.status }}），无需审批</span>
                </template>
                <template v-else>
                  <AppButton variant="accent" size="sm" :disabled="!store.approvals.length" @click="decide('approved')">批准</AppButton>
                  <AppButton variant="ghost" size="sm" :disabled="!store.approvals.length" @click="decide('rejected')">拒绝</AppButton>
                </template>
              </div>
            </template>
          </div>
        </li>
      </ul>

      <footer v-if="store.eventsPages > 1" class="inbox-pager">
        <button type="button" :disabled="store.eventsPage <= 1" @click="store.setEventPage(store.eventsPage - 1)">上一页</button>
        <span>{{ store.eventsPage }} / {{ store.eventsPages }}</span>
        <button type="button" :disabled="store.eventsPage >= store.eventsPages" @click="store.setEventPage(store.eventsPage + 1)">下一页</button>
      </footer>
    </template>

    <template v-else>
      <div class="case-filters">
        <button
          v-for="opt in [{v:'all',l:'全部'},{v:'goodcase',l:'优秀案例'},{v:'badcase',l:'问题案例'}]" :key="opt.v"
          type="button" :class="['status-tab', { active: store.casesLabel === opt.v }]"
          @click="store.casesLabel = opt.v; store.fetchCases()"
        >{{ opt.l }} ({{ store.caseCounts?.[opt.v] || 0 }})</button>
      </div>
      <p v-if="store.casesError" class="inbox-empty is-error" role="alert">{{ store.casesError }}</p>
      <p v-else-if="store.casesLoading && !store.cases.length" class="inbox-empty">正在加载案例库…</p>
      <p v-else-if="!store.cases.length" class="inbox-empty">暂无案例，可在事件列表中展开事件并标记为优秀/问题案例</p>
      <ul v-else class="case-list">
        <li v-for="c in store.cases" :key="c.event_id" class="case-item">
          <div class="case-head">
            <span class="case-label" :class="c.label">{{ c.label === 'goodcase' ? '👍 优秀' : '👎 问题' }}</span>
            <span class="case-subject">{{ c.subject || c.event_id }}</span>
            <StatusBadge :kind="c.label === 'goodcase' ? 'ok' : 'bad'" :label="c.label" />
            <span class="case-time mono">{{ localTime(c.updated_at) }}</span>
          </div>
          <div class="case-meta">
            <span>事件: <span class="mono">{{ c.event_id }}</span></span>
            <span v-if="c.agent_id">Agent: {{ c.agent_id }}</span>
            <span v-if="c.rule_versions">规则版本: {{ c.rule_versions }}</span>
            <span v-if="c.cwd">目录: {{ c.cwd }}</span>
          </div>
          <p v-if="c.note" class="case-note">{{ c.note }}</p>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.event-inbox { padding: var(--s4); }
.inbox-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--s3); }
.inbox-head h3 { margin: 0; font-size: var(--fs-16); }
.inbox-sub { margin: var(--s1) 0 0; color: var(--muted); font-size: var(--fs-12); }
.refresh-controls { display: flex; align-items: center; gap: var(--s2); }
.refresh-mode { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.refresh-mode button { border: 0; background: transparent; color: var(--muted); padding: 4px 10px; font-size: var(--fs-11); cursor: pointer; }
.refresh-mode button.active { background: var(--accent-soft); color: var(--accent-strong); font-weight: var(--fw-600); }
.refresh-interval { display: inline-flex; align-items: center; gap: 4px; color: var(--muted); font-size: var(--fs-11); }
.refresh-interval select { border: 1px solid var(--line); border-radius: 6px; background: var(--paper, #fff); color: var(--ink); padding: 3px 6px; font-size: var(--fs-11); }
.usage-strip { display: flex; align-items: center; gap: var(--s3); flex-wrap: wrap; padding: 8px 12px; margin-bottom: var(--s3); border: 1px solid var(--line); border-radius: 8px; background: var(--paper-2, #F3EFE9); font-size: var(--fs-11); color: var(--muted); }
.usage-title { font-weight: var(--fw-600); color: var(--ink); }
.usage-scope { color: var(--muted); font-size: var(--fs-10); }
.usage-strip b { color: var(--accent-strong); }
.view-tabs { display: flex; gap: var(--s1); margin-bottom: var(--s3); border-bottom: 1px solid var(--line); }
.view-tabs button { border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--muted); padding: 6px 14px; font-size: var(--fs-13); cursor: pointer; }
.view-tabs button.active { border-bottom-color: var(--accent); color: var(--accent-strong); font-weight: var(--fw-600); }
.case-count { display: inline-block; min-width: 18px; padding: 0 5px; margin-left: 4px; border-radius: 9px; background: var(--accent-soft); color: var(--accent-strong); font-size: 10px; }
.case-actions { display: flex; align-items: center; gap: var(--s2); margin-top: var(--s3); padding-top: var(--s3); border-top: 1px dashed var(--line); }
.case-actions-label { font-size: var(--fs-12); color: var(--muted); }
.case-filters { display: flex; gap: var(--s1); margin-bottom: var(--s3); }
.case-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--s2); }
.case-item { border: 1px solid var(--line); border-radius: var(--r-sm); padding: var(--s3); background: var(--surface); }
.case-head { display: flex; align-items: center; gap: var(--s2); font-size: var(--fs-12); }
.case-label { font-weight: var(--fw-600); }
.case-label.goodcase { color: var(--ok); }
.case-label.badcase { color: var(--bad); }
.case-subject { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.case-time { color: var(--muted); font-size: 11px; }
.case-meta { display: flex; flex-wrap: wrap; gap: var(--s3); margin-top: var(--s2); font-size: 11px; color: var(--muted); }
.case-note { margin: var(--s2) 0 0; font-size: var(--fs-12); color: var(--ink); white-space: pre-wrap; }
.inbox-filters { display: flex; justify-content: space-between; gap: var(--s3); margin-bottom: var(--s3); }
.status-tabs { display: flex; gap: var(--s1); }
.status-tab { border: 1px solid var(--line); background: var(--surface); color: var(--muted); border-radius: var(--r-sm); padding: 4px 10px; font-size: var(--fs-12); cursor: pointer; }
.status-tab.active { background: var(--accent); color: #fff; }
.inbox-search { width: 260px; padding: 4px 10px; border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--surface); color: var(--ink); font-size: var(--fs-12); }
.inbox-empty { padding: var(--s6); text-align: center; color: var(--muted); }
.inbox-empty.is-error { color: var(--bad); }
.inbox-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--s2); }
.inbox-item { border: 1px solid var(--line); border-radius: var(--r-md); background: var(--surface); padding: var(--s3) var(--s4); cursor: pointer; }
.inbox-item.is-expanded { border-color: var(--accent-strong); }
.inbox-row { display: flex; align-items: center; gap: var(--s3); font-size: var(--fs-12); }
.inbox-caret { flex: 0 0 12px; color: var(--muted); }
.inbox-key { flex: 0 0 200px; overflow: hidden; text-overflow: ellipsis; }
.inbox-source { flex: 0 0 70px; color: var(--muted); }
.inbox-subject { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.inbox-time { color: var(--muted); }
.inbox-detail { margin-top: var(--s3); padding-top: var(--s3); border-top: 1px dashed var(--line); }
.steer-box { display: flex; gap: var(--s2); align-items: center; margin-bottom: var(--s2); padding: 8px; border: 1px solid var(--accent-soft); border-radius: 8px; background: var(--accent-soft, rgba(0,0,0,.02)); }
.steer-input { flex: 1 1 auto; min-width: 0; padding: 6px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); color: var(--ink); background: var(--surface); }
.detail-tabs { display: flex; gap: var(--s2); margin-bottom: var(--s2); }
.detail-tabs button { border: 0; background: transparent; color: var(--muted); cursor: pointer; font-size: var(--fs-12); }
.detail-tabs button.active { color: var(--accent-strong); font-weight: var(--fw-600); }
.detail-tabs .detail-close { margin-left: auto; }
.detail-empty { padding: var(--s3); color: var(--muted); font-size: var(--fs-12); }
.detail-empty.is-error { color: var(--bad); }
.detail-timeline { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--s2); }
.detail-step { display: flex; align-items: baseline; gap: var(--s2); font-size: var(--fs-12); }
.step-at { flex: 0 0 150px; color: var(--muted); font-size: var(--fs-11); }
.replay-source { flex: 0 0 32px; color: var(--muted); font-size: var(--fs-10); }
.step-action { flex: 0 0 100px; font-weight: var(--fw-600); }
.step-detail { flex: 1 1 auto; min-width: 0; color: var(--muted); white-space: pre-wrap; word-break: break-word; }
.diff-block { width: 100%; margin-top: 6px; }
.diff-toggle, .diff-adopt, .diff-discard {
  border: 1px solid var(--chat-line, #e6eaf0); background: #fff; border-radius: 5px;
  padding: 3px 8px; font-size: 11px; cursor: pointer; color: var(--ink, #1f2937);
}
.diff-toggle small { color: var(--muted, #6b7280); margin-left: 4px; }
.diff-code {
  max-height: 320px; overflow: auto; margin: 6px 0; padding: 8px;
  background: #0d1117; color: #c9d1d9; border-radius: 6px;
  font-family: var(--mono, monospace); font-size: 11px; line-height: 1.5;
  white-space: pre; word-break: normal;
}
.diff-actions { display: flex; gap: 6px; }
.diff-adopt { color: #15803d; border-color: #86efac; }
.diff-discard { color: #c53030; border-color: #f2b8b8; }
.approval-list { list-style: none; margin: 0; padding: 0; }
.approval-item { display: flex; gap: var(--s2); padding: var(--s2) 0; font-size: var(--fs-12); }
.approval-actions { display: flex; gap: var(--s2); margin-top: var(--s2); align-items: center; }
.approval-closed-hint { font-size: var(--fs-12); color: var(--muted); }
.inbox-pager { display: flex; justify-content: center; align-items: center; gap: var(--s3); margin-top: var(--s3); font-size: var(--fs-12); color: var(--muted); }
</style>
