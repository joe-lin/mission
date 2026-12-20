<template>
  <section v-if="store.authBlocked" class="automation-view auth-required" role="region" aria-label="自动化">
    <div class="auth-required-box">
      <h2 class="auto-title">需要登录</h2>
      <p class="auto-sub">自动化模块登录后可用，请先登录。</p>
    </div>
  </section>
  <section v-else class="automation-view" role="region" aria-label="自动化">
    <header class="auto-head">
      <div>
        <h2 class="auto-title">自动化</h2>
        <p class="auto-sub">让 Agent 按时间主动醒来：一次性跟进与周期任务统一由事件收件箱驱动。</p>
      </div>
      <input v-model="query" class="auto-search" type="search" placeholder="搜索自动化..." aria-label="搜索自动化" />
    </header>

    <div class="cat-bar" role="group" aria-label="分类筛选">
      <button type="button" class="cat-pill" :class="{ active: category === 'all' }" @click="category = 'all'">全部</button>
      <button
        v-for="c in categories" :key="c.key" type="button" class="cat-pill"
        :class="{ active: category === c.key }" @click="category = c.key"
      >{{ c.label }}</button>
      <span class="cat-spacer"></span>
      <button type="button" class="cat-pill is-mine" :class="{ active: showMine }" @click="showMine = !showMine">
        我的自动化 <span class="cat-count">{{ store.timers.length }}</span>
      </button>
    </div>

    <p v-if="store.timersError" class="auto-empty is-error" role="alert">{{ store.timersError }}</p>
    <p v-else-if="store.timersLoading && !store.timers.length" class="auto-empty">正在加载自动化…</p>

    <template v-else>
      <!-- 已创建的自动化 -->
      <section v-if="showMine" class="auto-section" aria-label="我的自动化">
        <h3 class="section-title">我的自动化</h3>
        <p v-if="!store.timers.length" class="auto-empty">还没有自动化，从下面的模板创建一个吧。</p>
        <div v-else class="card-grid">
          <article v-for="t in store.timers" :key="t.timer_id" class="auto-card is-active">
            <span class="card-icon" aria-hidden="true">{{ t.kind === 'schedule' ? '⟳' : '⏱' }}</span>
            <div class="card-main">
              <div class="card-title-row">
                <h4 class="card-name">{{ t.prompt || t.timer_id }}</h4>
                <span class="card-badge" :class="t.kind === 'schedule' ? 'is-schedule' : 'is-followup'">
                  {{ t.kind === 'schedule' ? '周期' : '一次性' }}
                </span>
              </div>
              <p class="card-desc">{{ t.kind === 'schedule' ? `每 ${formatInterval(t.interval_s)} 触发` : '到点触发一次' }} · 下次 {{ formatDue(t.next_due_at || t.due_at) }}</p>
              <p class="card-id mono">{{ t.timer_id }}</p>
            </div>
            <div class="card-foot">
              <AppButton variant="primary" size="sm" @click="onCancel(t)">取消</AppButton>
            </div>
          </article>
        </div>
      </section>

      <!-- 模板卡片 -->
      <section v-else class="auto-section" aria-label="自动化模板">
        <div v-if="!filtered.length" class="auto-empty">没有匹配的模板，换个关键词或分类试试。</div>
        <div v-else class="card-grid">
          <article v-for="tpl in filtered" :key="tpl.id" class="auto-card">
            <span class="card-icon" aria-hidden="true">{{ tpl.icon }}</span>
            <div class="card-main">
              <div class="card-title-row">
                <h4 class="card-name">{{ tpl.name }}</h4>
                <span class="card-badge" :class="tpl.kind === 'schedule' ? 'is-schedule' : 'is-followup'">
                  {{ tpl.kind === 'schedule' ? '周期' : '一次性' }}
                </span>
              </div>
              <p class="card-desc">{{ tpl.desc }}</p>
              <span class="tag">{{ CATEGORY_LABELS[tpl.category] }}</span>
            </div>
            <div class="card-foot">
              <AppButton variant="accent" size="sm" @click="onCreate(tpl)">创建</AppButton>
            </div>
          </article>
        </div>
      </section>
    </template>

    <!-- 创建弹窗 -->
    <div v-if="createOpen" class="modal-mask" @click.self="createOpen = false">
      <div class="modal-box" role="dialog" aria-modal="true" aria-label="创建自动化">
        <div class="modal-title">创建自动化 · {{ selected?.name }}</div>
        <p class="modal-desc">{{ selected?.desc }}</p>
        <label class="field">
          <span>类型</span>
          <select v-model="form.kind" class="field-input">
            <option value="follow_up">一次性（follow-up）</option>
            <option value="schedule">周期（schedule）</option>
          </select>
        </label>
        <label class="field">
          <span>{{ form.kind === 'schedule' ? '首次触发时间' : '触发时间' }}</span>
          <input v-model="form.dueAt" class="field-input" type="datetime-local" />
        </label>
        <label v-if="form.kind === 'schedule'" class="field">
          <span>间隔（分钟）</span>
          <input v-model.number="form.intervalMin" class="field-input" type="number" min="1" />
        </label>
        <label class="field">
          <span>提醒内容</span>
          <input v-model="form.prompt" class="field-input" maxlength="200" :placeholder="selected?.prompt" />
        </label>
        <div class="modal-actions">
          <AppButton variant="ghost" size="sm" @click="createOpen = false">取消</AppButton>
          <AppButton variant="accent" size="sm" :disabled="submitting" @click="submit">{{ submitting ? '创建中…' : '创建' }}</AppButton>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import { toUtcStamp } from '@/domain/format.js'
import AppButton from '@/components/common/AppButton.vue'

const store = useMissionStore()
const query = ref('')
const category = ref('all')
const showMine = ref(false)
const createOpen = ref(false)
const submitting = ref(false)
const selected = ref(null)

const form = reactive({ kind: 'follow_up', dueAt: '', intervalMin: 60, prompt: '' })

onMounted(() => { if (!store.authBlocked) store.loadTimers() })

const CATEGORY_LABELS = { work: '工作', life: '生活' }
const templates = [
  { id: 'meeting-prep', icon: '🔔', name: '会议提醒 + 准备', desc: '在会议提前提醒，并整理背景资料', category: 'work', kind: 'follow_up', prompt: '提醒 upcoming 会议并整理背景资料' },
  { id: 'daily-brief', icon: '📄', name: '每日工作简报', desc: '每天早上汇总进展、待办和风险', category: 'work', kind: 'schedule', prompt: '生成今日工作简报：汇总进展、待办和风险' },
  { id: 'competitor-monitor', icon: '👁', name: '竞品 / 行业监测', desc: '持续监测，有变化就提醒我', category: 'work', kind: 'schedule', prompt: '监测竞品与行业动态，有重要变化就提醒' },
  { id: 'expert-research', icon: '🔬', name: '专家团队研究', desc: '组建智能体小队，深入调研一个问题', category: 'work', kind: 'follow_up', prompt: '组建专家小队深入调研指定问题' },
  { id: 'deck-report', icon: '📊', name: '制作演示文稿 / 报告', desc: '产出可发布的演示文稿或报告', category: 'work', kind: 'follow_up', prompt: '制作演示文稿或报告' },
  { id: 'build-tool', icon: '🌐', name: '搭建网页 / 工具', desc: '为特定用途搭建一个小型网页或实用工具', category: 'work', kind: 'follow_up', prompt: '搭建网页或实用工具' },
  { id: 'split-tasks', icon: '📥', name: '拆解并分配任务', desc: '将项目拆分为任务并跟踪负责人', category: 'work', kind: 'follow_up', prompt: '拆解项目任务并跟踪负责人' },
  { id: 'reply-in-tone', icon: '🎯', name: '以我的口吻回复', desc: '让 AI 分身草拟回复，有风险的内容由我确认', category: 'work', kind: 'follow_up', prompt: '以我的口吻草拟回复' },
  { id: 'stock-research', icon: '📈', name: '投资 / 市场研究', desc: '与金融专家共同研究一项策略', category: 'work', kind: 'schedule', prompt: '研究市场与投资策略' },
  { id: 'inbox-followup', icon: '✉️', name: '收件箱整理与跟进', desc: '汇总消息、标出需要回复的内容', category: 'life', kind: 'schedule', prompt: '整理收件箱并标出需要回复的内容' },
  { id: 'timezone-relay', icon: '🌍', name: '跨时区接力', desc: '跨时区替你消息并记录决策', category: 'life', kind: 'follow_up', prompt: '跨时区接力消息并记录决策' }
]

const categories = computed(() => [
  { key: 'work', label: CATEGORY_LABELS.work },
  { key: 'life', label: CATEGORY_LABELS.life }
])
const filtered = computed(() => templates.filter((t) => {
  if (category.value !== 'all' && t.category !== category.value) return false
  const q = query.value.trim().toLowerCase()
  return !q || `${t.name} ${t.desc}`.toLowerCase().includes(q)
}))

function defaultDueAt() {
  const d = new Date(Date.now() + 60 * 60 * 1000)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

function onCreate(tpl) {
  if (store.authBlocked) return
  selected.value = tpl
  form.kind = tpl.kind
  form.dueAt = defaultDueAt()
  form.intervalMin = tpl.kind === 'schedule' ? 1440 : 60
  form.prompt = ''
  createOpen.value = true
}

async function submit() {
  if (store.authBlocked || !selected.value || !form.dueAt) return
  submitting.value = true
  try {
    const body = {
      timer_id: `${selected.value.id}-${Date.now().toString(36)}`,
      kind: form.kind,
      due_at: toUtcStamp(form.dueAt),
      prompt: form.prompt.trim() || selected.value.prompt,
      mission_id: store.missionId ?? null
    }
    if (form.kind === 'schedule') body.interval_s = Math.max(1, Number(form.intervalMin) || 60) * 60
    const out = await store.createTimer(body)
    if (out) { createOpen.value = false; showMine.value = true }
  } finally {
    submitting.value = false
  }
}

async function onCancel(t) {
  if (store.authBlocked) return
  await store.removeTimer(t.timer_id)
}

function formatInterval(seconds) {
  const s = Number(seconds) || 0
  if (s >= 86400 && s % 86400 === 0) return `${s / 86400} 天`
  if (s >= 3600 && s % 3600 === 0) return `${s / 3600} 小时`
  if (s >= 60) return `${Math.round(s / 60)} 分钟`
  return `${s} 秒`
}

function formatDue(value) {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
.automation-view { padding: var(--s5); max-width: 1180px; margin: 0 auto; }
.automation-view.auth-required { display: flex; align-items: center; justify-content: center; min-height: 320px; }
.auth-required-box { text-align: center; padding: var(--s6); color: var(--muted); }
.auth-required-box .auto-title { margin-bottom: 8px; }
.auto-head { display: flex; align-items: center; justify-content: space-between; gap: var(--s4); margin-bottom: var(--s4); }
.auto-title { font-size: 20px; font-weight: 650; color: var(--ink); margin: 0 0 4px; }
.auto-sub { font-size: 13px; color: var(--muted); margin: 0; }
.auto-search { width: 280px; padding: 9px 12px; border: 1px solid var(--line); border-radius: var(--r-md); background: var(--surface); color: var(--ink); font-size: 13px; }
.cat-bar { display: flex; align-items: center; gap: var(--s2); margin-bottom: var(--s4); border-bottom: 1px solid var(--line); padding-bottom: var(--s3); }
.cat-pill { padding: 6px 14px; border: 1px solid transparent; border-radius: var(--r-full); background: transparent; color: var(--muted); font-size: 13px; cursor: pointer; }
.cat-pill:hover { background: var(--surface); color: var(--ink); }
.cat-pill.active { background: var(--ink); color: #fff; }
.cat-pill.is-mine.active { background: #1f9d55; color: #fff; }
.cat-spacer { flex: 1; }
.cat-count { display: inline-block; min-width: 18px; padding: 0 5px; margin-left: 4px; border-radius: var(--r-full); background: rgba(127,127,127,.18); font-size: 11px; }
.auto-section { margin-bottom: var(--s5); }
.section-title { font-size: 14px; font-weight: 600; color: var(--ink); margin: 0 0 var(--s3); }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: var(--s3); }
.auto-card { display: flex; gap: var(--s3); padding: var(--s4); border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-sm); }
.auto-card.is-active { border-color: #1f9d55; }
.card-icon { flex: none; width: 36px; height: 36px; display: grid; place-items: center; border-radius: var(--r-md); background: rgba(31,157,85,.10); font-size: 18px; }
.card-main { min-width: 0; flex: 1; }
.card-title-row { display: flex; align-items: center; gap: var(--s2); }
.card-name { font-size: 14px; font-weight: 600; color: var(--ink); margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.card-badge { flex: none; font-size: 11px; padding: 2px 7px; border-radius: var(--r-full); }
.card-badge.is-schedule { background: rgba(31,157,85,.12); color: #1f9d55; }
.card-badge.is-followup { background: rgba(90,120,200,.12); color: #4a6fd4; }
.card-desc { font-size: 12px; color: var(--muted); margin: 6px 0; line-height: 1.5; }
.card-id { font-size: 11px; color: var(--muted); margin: 4px 0 0; overflow: hidden; text-overflow: ellipsis; }
.tag { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: var(--r-full); background: var(--surface); border: 1px solid var(--line); color: var(--muted); }
.card-foot { flex: none; align-self: flex-end; }
.auto-empty { padding: var(--s6); text-align: center; color: var(--muted); font-size: 13px; }
.auto-empty.is-error { color: #c0392b; }
.modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.35); display: grid; place-items: center; z-index: 50; }
.modal-box { width: min(440px, 92vw); padding: var(--s5); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-lg); }
.modal-title { font-size: 16px; font-weight: 650; color: var(--ink); margin-bottom: 6px; }
.modal-desc { font-size: 12px; color: var(--muted); margin: 0 0 var(--s4); }
.field { display: block; margin-bottom: var(--s3); }
.field > span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; }
.field-input { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: var(--r-md); background: var(--paper); color: var(--ink); font-size: 13px; }
.modal-actions { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s4); }
</style>
