<template>
  <section class="agent-chat" :class="{ 'is-workspace': workspace }" aria-labelledby="chat-title">
    <header class="chat-head">
      <div class="chat-heading">
        <span class="chat-logo" aria-hidden="true">{{ agentMode ? '🤖' : 'M' }}</span>
        <div>
          <h2 id="chat-title" class="chat-title">{{ agentMode ? `与 ${agentName} 对话` : 'Mission · 需求访谈' }}</h2>
          <p class="chat-sub">{{ agentMode ? '一对一单聊 · 该智能体以其人设与工具作答。' : 'grill-me 协议：逐轮追问，聊透后由你确认；确认前不会召集专家。' }}</p>
        </div>
      </div>
      <span v-if="!agentMode" class="phase-tag">{{ phaseWord }}</span>
    </header>

    <!-- 欢迎页：与群聊空态一致，仅提示，不给快捷提问 -->
    <div v-if="!visibleMessages.length" class="welcome">
      <div class="welcome-brand">{{ agentMode ? `与 ${agentName} 对话` : '把议题聊透，再开始执行' }}</div>
      <div class="welcome-desc">{{ agentMode ? '直接提问即可，该智能体会根据你的人设与工具回答。' : 'Mission 会围绕目标、边界、预算、期限和验收逐轮追问。' }}</div>
    </div>

    <!-- 消息列表 -->
    <div v-else ref="msgScrollRef" class="msg-scroll">
      <div class="msg-list">
        <div
          v-for="(m, i) in visibleMessages"
          :key="i"
          class="msg-wrap"
          :class="isUser(m) ? 'msg-right' : 'msg-left'"
        >
          <div v-if="!isUser(m)" class="msg-left-inner">
            <span class="avatar bot-avatar" aria-hidden="true">
              <svg viewBox="0 0 1024 1024" width="20" height="20">
                <path d="M273.536 736H800a64 64 0 0 0 64-64V256a64 64 0 0 0-64-64H224a64 64 0 0 0-64 64v570.88zM296 800 147.968 918.4A32 32 0 0 1 96 893.44V256a128 128 0 0 1 128-128h576a128 128 0 0 1 128 128v416a128 128 0 0 1-128 128z" fill="currentColor" />
                <path d="M512 499.2a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m192 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m-384 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4" fill="currentColor" />
              </svg>
            </span>
            <div class="msg-content-wrap">
              <div class="msg-meta">
                <span>{{ m.role === 'user' ? '我' : (m.agentName || agentName || 'Mission') }}</span>
                <time v-if="m.at" class="msg-time">{{ formatTime(m.at) }}</time>
              </div>
              <div class="bubble left-bubble" :class="{ 'has-card': !!m.workflow_card }">
                <div v-if="m.workflow_card" class="wf-card">
                  <div class="wf-card-head">
                    <button type="button" class="wf-card-title wf-card-link"
                            :disabled="!m.workflow_card.workflow_id || !m.workflow_card.run_id"
                            title="打开工作流实例"
                            @click="store.openWorkflowRun(m.workflow_card.workflow_id, m.workflow_card.run_id)">
                      {{ m.workflow_card.title }}
                    </button>
                    <span class="wf-card-status" :class="'is-' + m.workflow_card.status">{{ cardStatus(m.workflow_card.status) }}</span>
                  </div>
                  <div class="wf-card-summary">{{ m.workflow_card.summary }}</div>
                  <button v-if="m.workflow_card.run_id" type="button" class="wf-card-run mono wf-card-link"
                          title="打开工作流实例"
                          @click="store.openWorkflowRun(m.workflow_card.workflow_id, m.workflow_card.run_id)">
                    {{ m.workflow_card.run_id }}
                  </button>
                  <div v-if="m.workflow_card.status === 'waiting' && m.workflow_card.node_id" class="wf-card-actions">
                    <button type="button" class="wf-card-btn is-approve" :disabled="cardBusy === i" @click="decideCard(i, 'approve')">通过</button>
                    <button type="button" class="wf-card-btn is-reject" :disabled="cardBusy === i" @click="decideCard(i, 'reject')">驳回</button>
                  </div>
                </div>
                <template v-if="!m.workflow_card">
                  <img v-if="m.image" :src="m.image" class="msg-image" alt="AI 返回图片" @click="previewSrc = m.image" />
                  <a v-if="m.file" :href="m.file.url" :download="m.file.name" class="msg-file">📎 {{ m.file.name }} <small v-if="m.file.size">{{ formatSize(m.file.size) }}</small></a>
                  <div v-if="m.text" class="md-content">
                    <template v-for="(b, bi) in view(m).blocks" :key="bi">
                      <h4 v-if="b.type === 'h'" class="md-h">
                        <span v-for="(seg, si) in b.segments" :key="si" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                      </h4>
                      <p v-else-if="b.type === 'p'" class="md-p">
                        <span v-for="(seg, si) in b.segments" :key="si" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                      </p>
                      <hr v-else-if="b.type === 'hr'" class="md-hr" />
                      <ul v-else-if="b.type === 'ul'" class="md-list">
                        <li v-for="(segItem, ii) in b.itemSegments" :key="ii">
                          <span v-for="(seg, si) in segItem" :key="si" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                        </li>
                      </ul>
                      <ol v-else-if="b.type === 'ol'" class="md-list">
                        <li v-for="(segItem, ii) in b.itemSegments" :key="ii">
                          <span v-for="(seg, si) in segItem" :key="si" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                        </li>
                      </ol>
                      <p v-else class="md-p">{{ b.text }}</p>
                    </template>
                    <p v-if="!view(m).blocks.length" class="md-p">{{ m.text }}</p>
                    <table v-for="(tb, ti) in view(m).tables" :key="'t' + ti" class="md-table">
                      <thead><tr><th v-for="(h, hi) in tb.header" :key="hi">{{ h }}</th></tr></thead>
                      <tbody>
                        <tr v-for="(row, ri) in tb.rows" :key="ri">
                          <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </template>
              </div>
            </div>
          </div>

          <div v-else class="msg-right-inner">
            <div class="msg-content-wrap">
              <div class="msg-meta is-right">
                <span>我</span>
                <time v-if="m.at" class="msg-time">{{ formatTime(m.at) }}</time>
              </div>
              <div class="bubble right-bubble">
                <img v-if="m.image" :src="m.image" class="msg-image" alt="用户上传图片" @click="previewSrc = m.image" />
                <a v-if="m.file" :href="m.file.url" :download="m.file.name" class="msg-file">📎 {{ m.file.name }} <small v-if="m.file.size">{{ formatSize(m.file.size) }}</small></a>
                <span v-if="m.text">{{ m.text }}</span>
              </div>
            </div>
            <span class="avatar user-avatar" aria-hidden="true">😀</span>
          </div>
        </div>

        <!-- 正在输入：与群聊一致的点状动画 + 文案 -->
        <div v-if="store.chatLoading" class="msg-wrap msg-left">
          <div class="msg-left-inner">
            <span class="avatar bot-avatar" aria-hidden="true">
              <svg viewBox="0 0 1024 1024" width="20" height="20">
                <path d="M273.536 736H800a64 64 0 0 0 64-64V256a64 64 0 0 0-64-64H224a64 64 0 0 0-64 64v570.88zM296 800 147.968 918.4A32 32 0 0 1 96 893.44V256a128 128 0 0 1 128-128h576a128 128 0 0 1 128 128v416a128 128 0 0 1-128 128z" fill="currentColor" />
                <path d="M512 499.2a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m192 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m-384 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4" fill="currentColor" />
              </svg>
            </span>
            <div class="msg-content-wrap">
              <div class="bubble left-bubble gm-typing">
                <div class="loading-dots"><span></span><span></span><span></span></div>
                <span class="typing-text">{{ agentMode ? `${agentName} 正在输入…` : 'Mission 正在输入…' }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 发送失败：气泡内提示 + 点击重试（对齐群聊） -->
        <div v-else-if="store.chatError" class="msg-wrap msg-left">
          <div class="msg-left-inner">
            <span class="avatar bot-avatar" aria-hidden="true">
              <svg viewBox="0 0 1024 1024" width="20" height="20">
                <path d="M273.536 736H800a64 64 0 0 0 64-64V256a64 64 0 0 0-64-64H224a64 64 0 0 0-64 64v570.88zM296 800 147.968 918.4A32 32 0 0 1 96 893.44V256a128 128 0 0 1 128-128h576a128 128 0 0 1 128 128v416a128 128 0 0 1-128 128z" fill="currentColor" />
                <path d="M512 499.2a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m192 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4m-384 0a51.2 51.2 0 1 1 0-102.4 51.2 51.2 0 0 1 0 102.4" fill="currentColor" />
              </svg>
            </span>
            <div class="msg-content-wrap">
              <div class="bubble left-bubble failed-bubble">
                <span class="failed-text">{{ store.chatError }}</span>
                <button type="button" class="failed-retry" @click="retry">⟳ 重试</button>
              </div>
            </div>
          </div>
        </div>

        <div ref="msgBottomRef" class="bottom-spacer"></div>
      </div>
    </div>

    <!-- 底部输入栏：与群聊窗口同一套三工具按钮 + 弹出面板 + 附件预览 -->
    <div class="input-bar">
      <!-- 附件预览：与群聊一致 -->
      <div v-if="pendingImage || pendingFile" class="gm-attach-preview">
        <div v-if="pendingImage" class="gm-preview-thumb">
          <img :src="pendingImage" alt="待发送图片" />
          <button type="button" class="gm-preview-remove" title="移除图片" @click="pendingImage = ''">×</button>
        </div>
        <div v-if="pendingFile" class="gm-preview-file">
          📎 {{ pendingFile.name }} <small>{{ formatSize(pendingFile.size) }}</small>
          <button type="button" class="gm-preview-remove" title="移除文件" @click="pendingFile = null">×</button>
        </div>
      </div>

      <!-- 三个工具面板（互斥）：上传附件 / 技能 / 连接，与群聊同款结构与样式 -->
      <div v-if="attachMenuOpen" class="gm-tool-menu" role="group" aria-label="添加附件">
        <button type="button" class="gam-item" @click="triggerImageUpload"><span>🖼️</span>上传图片</button>
        <button type="button" class="gam-item" @click="triggerFileUpload"><span>📎</span>上传文件</button>
      </div>
      <div v-if="skillMenuOpen" class="gm-tool-menu" role="group" aria-label="技能列表">
        <div class="gam-head">技能 <small>点击插入到输入框</small></div>
        <button v-for="s in skills" :key="s.id" type="button" class="gam-item" @click="insertSkill(s.id)">
          <span>{{ s.id === 'grill-me' ? '🔥' : '⚡' }}</span>
          <span class="gam-item-body"><b>{{ s.label }}</b><small>{{ s.desc }}</small></span>
        </button>
      </div>
      <div v-if="connectMenuOpen" class="gm-tool-menu" role="group" aria-label="已连接的能力">
        <div class="gam-head">连接 <small>当前已挂载的能力</small></div>
        <div class="gam-static"><span>🔍</span><span class="gam-item-body"><b>联网搜索</b><small>web_search · 按需自动调用</small></span><em>已连接</em></div>
        <div class="gam-static"><span>📈</span><span class="gam-item-body"><b>股票数据检索</b><small>stock_data_search · 网页检索非实时行情 · 按需自动调用</small></span><em>已连接</em></div>
      </div>

      <div class="input-wrap">
        <input ref="imageInputRef" type="file" accept="image/*" class="hidden-file" @change="onImageSelected" />
        <input ref="fileInputRef" type="file" class="hidden-file" @change="onFileSelected" />
        <textarea
          ref="inputRef"
          v-model="draft"
          rows="3"
          class="chat-input"
          maxlength="2000"
          :placeholder="agentMode ? '与该智能体一对一对话…（可直接粘贴图片）' : '输入 / 唤起技能；Enter 发送（可粘贴图片）'"
          :disabled="store.chatLoading"
          @keydown="onKeydown"
          @paste="onPaste"
          @compositionstart="isComposing = true"
          @compositionend="onCompositionEnd"
        ></textarea>
        <div class="gm-input-actions">
          <div class="gm-tools">
            <button type="button" class="tool-btn plus-btn" :class="{ open: attachMenuOpen }" title="上传附件" @click="toggleToolMenu('attach')">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" fill="none" /></svg>
            </button>
            <button type="button" class="tool-btn skill-btn" :class="{ open: skillMenuOpen }" title="技能" @click="toggleToolMenu('skill')">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 2l1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9L12 2zm6 12l.8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8L18 14z" fill="currentColor" /></svg>
            </button>
            <button type="button" class="tool-btn connect-btn" :class="{ open: connectMenuOpen }" title="连接" @click="toggleToolMenu('connect')">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" fill="none" /></svg>
            </button>
          </div>
          <div class="gm-input-actions-right">
            <span class="word-limit">{{ draft.length }} / 2000</span>
            <button
              type="button"
              class="send-btn"
              title="发送"
              :disabled="(!draft.trim() && !pendingImage && !pendingFile) || store.chatLoading"
              @click="submit()"
            >
              <svg viewBox="0 0 1024 1024" width="16" height="16" aria-hidden="true">
                <path d="m64 448 832-320-128 704-446.08-243.328L832 192 242.816 545.472zm256 512V657.024L512 768z" fill="currentColor" />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 图片预览：与群聊一致 -->
    <div v-if="previewSrc" class="image-modal" @click.self="previewSrc = ''">
      <img :src="previewSrc" alt="图片预览" />
      <button type="button" class="image-modal-close" @click="previewSrc = ''">×</button>
    </div>

  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { answerView } from '@/domain/flowArtifact.js'
import { useMissionStore } from '@/stores/mission.js'

defineProps({
  workspace: { type: Boolean, default: false }
})

const store = useMissionStore()
const draft = ref('')
const msgScrollRef = ref(null)
const msgBottomRef = ref(null)
const inputRef = ref(null)
const pendingImage = ref('')
const pendingFile = ref(null)
const imageInputRef = ref(null)
const fileInputRef = ref(null)
const previewSrc = ref('')
const cardBusy = ref(-1)
let cardTimer = null
const TERMINAL_CARD_STATUSES = ['succeeded', 'failed', 'cancelled', 'rejected']

function cardStatus(status) {
  return ({
    running: '进行中', waiting: '待审批', succeeded: '已完成',
    failed: '失败', cancelled: '已取消', rejected: '已驳回',
  })[status] || status || ''
}

async function decideCard(index, decision) {
  cardBusy.value = index
  try { await store.decideWorkflowCard(index, decision) }
  finally { cardBusy.value = -1 }
}

function refreshWorkflowCards() {
  store.chatMessages.forEach((m, i) => {
    const card = m?.workflow_card
    if (card?.workflow_id && card?.run_id && !TERMINAL_CARD_STATUSES.includes(card.status)) {
      store.refreshWorkflowCard(i)
    }
  })
}

// 用户消息由 store.sendChat 统一入列并随会话保存，不再用本地 pending 副本，
// 避免「首条重复」和「请求返回后用户消息消失」两类问题。
const visibleMessages = computed(() => store.chatMessages)

// 输入法组词中：此时按 Enter 是"选字/确认候选"，不能当作发送（与群聊一致的三重保险）。
const isComposing = ref(false)

// 输入区左下角三个工具面板（上传附件 / 技能 / 连接），互斥打开（与群聊一致）。
const attachMenuOpen = ref(false)
const skillMenuOpen = ref(false)
const connectMenuOpen = ref(false)
function closeToolMenus() {
  attachMenuOpen.value = false; skillMenuOpen.value = false; connectMenuOpen.value = false
}
function toggleToolMenu(which) {
  const map = { attach: attachMenuOpen, skill: skillMenuOpen, connect: connectMenuOpen }
  const target = map[which]
  if (!target) return
  const willOpen = !target.value
  closeToolMenus()
  target.value = willOpen
}

const skills = [
  { id: 'grill-me', label: 'grill-me', desc: '深度需求访谈，层层追问厘清目标与约束' },
  { id: 'workflow', label: 'workflow', desc: '把共识交给工作流推进落地（/workflow -name 工作流ID -text "需求"）' }
]
// 技能是把 slash 指令插入输入框（与群聊一致），用户确认后再发送。
function insertSkill(id) {
  closeToolMenus()
  const token = `/${id} `
  const live = inputRef.value?.value ?? draft.value
  draft.value = `${live}${live && !/\s$/.test(live) ? ' ' : ''}${token}`
  nextTick(() => {
    const el = inputRef.value
    if (el) { el.focus(); const caret = el.value.length; el.setSelectionRange(caret, caret) }
  })
}

let abortController = null
let lastPayload = null

// 当前会话绑定智能体时为一对一单聊（走 /agents/chat 指定人设）。
const agentMode = computed(() => {
  const cur = store.aiSessions.find((s) => s.id === store.currentChatSessionId)
  return !!(cur && (cur.agent_id || cur.agentId))
})
function displayAgentName(name) {
  const s = String(name || '').trim()
  return s === '主 Agent（Mission）' || s === '主 Agent' || s === '主Agent' ? 'Mission' : s
}
const agentName = computed(() => {
  const cur = store.aiSessions.find((s) => s.id === store.currentChatSessionId)
  return displayAgentName(cur?.agentName || cur?.name) || '智能体'
})

const phaseWord = computed(() => ({
  intake: '需求访谈',
  deliberation_review: '结论确认',
  planning: '计划落地'
}[store.chatPhase] || '需求访谈'))

function isUser(msg) {
  return msg && msg.role === 'user'
}

function formatTime(ts) {
  if (!ts) return ''
  // 后端 _now() 写的是 UTC 无时区字符串（YYYY-MM-DD HH:mm:ss），
  // 直接 new Date 会按浏览器本地时区解析，显示比真实时间差一个时区。
  const raw = String(ts)
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$/.test(raw)
    ? `${raw.replace(' ', 'T')}Z` : raw
  const d = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  if (Number.isNaN(d.getTime())) return raw.slice(0, 16) || ''
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function formatSize(n) {
  const size = Number(n) || 0
  return size < 1024 ? `${size} B` : size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB` : `${(size / 1024 / 1024).toFixed(1)} MB`
}

function view(msg) {
  return answerView(msg && msg.text ? msg.text : '')
}

function scrollToBottom() {
  const el = msgScrollRef.value
  if (el) el.scrollTop = el.scrollHeight
  else msgBottomRef.value?.scrollIntoView?.()
}

function onKeydown(e) {
  // 输入法组词中按 Enter 是选字，不是发送（与群聊一致）。
  if (isComposing.value || e.isComposing || e.keyCode === 229) return
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() }
}
function onCompositionEnd() { isComposing.value = false }

// 上传附件（data URL 存审计，零新增表/列）；图片/文件二选一，与群聊一致。
const MAX_ATTACH_BYTES = 2 * 1024 * 1024
function triggerImageUpload() { closeToolMenus(); imageInputRef.value?.click() }
function triggerFileUpload() { closeToolMenus(); fileInputRef.value?.click() }
function readAsDataURL(file, done) {
  if (!file) return
  if (file.size > MAX_ATTACH_BYTES) { store.showToast('文件请小于 2MB'); return }
  const reader = new FileReader()
  reader.onload = () => {
    const url = String(reader.result || '')
    if (url.length > 4_000_000) { store.showToast('文件过大，请压缩后重试'); return }
    done(url)
  }
  reader.readAsDataURL(file)
}
function onImageSelected(e) {
  const file = e?.target?.files?.[0]
  if (e?.target) e.target.value = ''
  if (!file || !file.type.startsWith('image/')) return
  readAsDataURL(file, (url) => { pendingImage.value = url; pendingFile.value = null })
}
function onFileSelected(e) {
  const file = e?.target?.files?.[0]
  if (e?.target) e.target.value = ''
  if (!file) return
  readAsDataURL(file, (url) => {
    pendingFile.value = { name: file.name, type: file.type || 'application/octet-stream', size: file.size, url }
    pendingImage.value = ''
  })
}
// 直接粘贴剪贴板图片（Ctrl/⌘+V）：只拦截图片项，普通文本粘贴保持原行为。
function onPaste(e) {
  const items = Array.from(e?.clipboardData?.items || [])
  const imageItem = items.find((item) => String(item.type || '').startsWith('image/'))
  if (!imageItem) return
  const file = imageItem.getAsFile?.()
  if (!file) return
  e.preventDefault?.()
  readAsDataURL(file, (url) => {
    pendingImage.value = url
    pendingFile.value = null
    store.showToast?.('已添加剪贴板图片')
  })
}

async function submit() {
  if (store.chatLoading) return
  // 以 DOM 实时值为准：composition 结束时 v-model 可能还没同步（与群聊一致）。
  const live = inputRef.value?.value ?? draft.value
  const raw = live.trim()
  let text = raw
  let skill = null
  // 解析 /grill-me 前缀：命中则显式唤起技能，前缀本身不作为正文发送。
  const skillMatch = raw.match(/^\/([\w-]+)\b\s*([\s\S]*)$/)
  if (skillMatch && skills.some((s) => s.id === skillMatch[1])) {
    skill = skillMatch[1]
    text = skillMatch[2].trim()
  }
  // 智能体单聊：不承载主 Agent 的 grill-me / workflow 技能，斜杠前缀按普通文本处理。
  if (agentMode.value) skill = null
  if (!text && !pendingImage.value && !pendingFile.value) {
    if (!agentMode.value && skill === 'workflow') {
      const msg = '请在 /workflow 后填写要交给工作流的需求/共识'
      store.appendWorkflowChatMessages(null, [
        { role: 'user', text: raw },
        { role: 'assistant', agentName: '工作流', text: msg }
      ])
      store.showToast(msg)
      draft.value = ''
    }
    return
  }
  if (!agentMode.value && skill === 'workflow') {
    const context = (store.chatMessages || []).slice(-12)
      .map((m) => `${m.role === 'user' ? '用户' : 'Agent'}：${m.text || ''}`).join('\n')
    draft.value = ''
    await store.launchWorkflowFromChat(`/workflow ${text}`, { context })
    return
  }
  const message = text || (pendingImage.value ? '[图片]' : '[文件]')
  lastPayload = {
    message,
    image: pendingImage.value || null,
    file: pendingFile.value || null,
    skill
  }
  draft.value = ''
  pendingImage.value = ''
  pendingFile.value = null
  closeToolMenus()
  abortController = new AbortController()
  // store.sendChat 会同步把用户消息与回复写入 chatMessages，这里无需本地乐观副本。
  await store.sendChat(message, lastPayload.image, abortController.signal, skill, lastPayload.file)
  nextTick(scrollToBottom)
}

function retry() {
  // 优先用 store 里当前会话记录的失败消息（切会话/刷新后仍可重试）。
  const failed = store.aiSessions.find((s) => s.id === store.currentChatSessionId)?.failedTurn
  const payload = failed
    ? { message: failed.message, image: failed.image, file: failed.file, skill: failed.skill }
    : lastPayload
  if (!payload) return
  lastPayload = payload
  // 失败的用户消息已在 store 列表中；重试前移除最后一条匹配消息，避免重复显示。
  const msgs = store.chatMessages
  for (let i = msgs.length - 1; i >= 0; i--) {
    const m = msgs[i]
    if (m.role === 'user' && m.text === payload.message) { msgs.splice(i, 1); break }
  }
  store.chatError = null
  abortController = new AbortController()
  store.sendChat(payload.message, payload.image, abortController.signal, payload.skill, payload.file)
}

watch(
  () => [visibleMessages.value.length, store.chatLoading, store.chatPhase],
  () => nextTick(scrollToBottom)
)

onMounted(() => {
  nextTick(scrollToBottom)
  refreshWorkflowCards()
  cardTimer = setInterval(refreshWorkflowCards, 5000)
})
onUnmounted(() => {
  if (cardTimer) { clearInterval(cardTimer); cardTimer = null }
})
</script>

<style scoped>
.bubble.has-card { padding: 0; overflow: hidden; border: none; background: transparent; }
.wf-card {
  min-width: 260px; max-width: 100%; border: 1px solid var(--chat-line, #e6eaf0);
  border-radius: 10px; background: #fff; overflow: hidden;
}
.wf-card-head {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 9px 12px; background: #f6f8fa; border-bottom: 1px solid var(--chat-line, #e6eaf0);
}
.wf-card-title {
  font-size: 13px; color: var(--ink, #1f2937); font-weight: 700;
  border: none; background: transparent; padding: 0; text-align: left;
}
.wf-card-link { cursor: pointer; }
.wf-card-link:hover:not(:disabled) { color: var(--chat-brand-strong, #2563eb); text-decoration: underline; }
.wf-card-link:disabled { cursor: default; opacity: 1; }
.wf-card-status {
  font-size: 11px; padding: 2px 7px; border-radius: 10px; white-space: nowrap;
  background: #eef2f6; color: #5b6675;
}
.wf-card-status.is-running { background: #e8f1ff; color: #2563eb; }
.wf-card-status.is-waiting { background: #fff3e0; color: #b45309; }
.wf-card-status.is-succeeded { background: #e7f6ed; color: #15803d; }
.wf-card-status.is-failed, .wf-card-status.is-rejected { background: #fdecec; color: #c53030; }
.wf-card-summary { padding: 10px 12px; font-size: 12px; color: #374151; line-height: 1.5; }
.wf-card-run {
  display: block; width: 100%; border: none; background: transparent;
  text-align: left; padding: 0 12px 8px; font-size: 10px; color: #9aa4b2;
  font-family: var(--mono, monospace); word-break: break-all;
}
.wf-card-actions {
  display: flex; gap: 8px; padding: 10px 12px;
  border-top: 1px solid var(--chat-line, #e6eaf0);
}
.wf-card-btn {
  flex: 1; padding: 6px 10px; border-radius: 6px; border: 1px solid transparent;
  font-size: 12px; cursor: pointer;
}
.wf-card-btn.is-approve { background: #2f855a; color: #fff; }
.wf-card-btn.is-reject { background: #fff; color: #c53030; border-color: #f2b8b8; }
.wf-card-btn:disabled { opacity: .5; cursor: not-allowed; }

.agent-chat {
  display: flex;
  flex-direction: column;
  min-height: 520px;
  max-height: 640px;
  overflow: hidden;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  margin-bottom: var(--s4);
}
.chat-head {
  flex: 0 0 auto;
  display: flex; align-items: center; justify-content: space-between; gap: var(--s3);
  padding: var(--s3) var(--s4);
  border-bottom: 1px solid var(--line);
}
.chat-heading { display: flex; align-items: center; gap: var(--s3); min-width: 0; }
.chat-logo {
  width: 36px; height: 36px; flex: 0 0 auto;
  display: flex; align-items: center; justify-content: center;
  border-radius: var(--r-full); color: var(--surface);
  background: var(--accent); font-size: var(--fs-13); font-weight: var(--fw-700);
}
.chat-title { font-size: var(--fs-13); font-weight: var(--fw-700); color: var(--ink); }
.chat-sub { margin-top: 2px; font-size: var(--fs-11); color: var(--muted); }
.phase-tag {
  flex: 0 0 auto; padding: 3px 9px; border-radius: var(--r-full);
  background: var(--paper-2); color: var(--ink-soft); font-size: var(--fs-11);
}
.welcome {
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: var(--s6) var(--s4); text-align: center;
}
.welcome-brand { font-size: var(--fs-16); font-weight: var(--fw-700); color: var(--ink); }
.welcome-desc { margin-top: var(--s2); font-size: var(--fs-11); color: var(--muted); }
.msg-scroll { flex: 1; overflow-y: auto; padding: var(--s3); background: var(--chat-bg, var(--paper-2)); }
.msg-list { max-width: 900px; margin: 0 auto; }
.msg-wrap { margin-bottom: var(--s3); }
.msg-left-inner, .msg-right-inner { display: flex; align-items: flex-start; gap: 8px; }
.msg-right-inner { justify-content: flex-end; }
.avatar {
  width: 30px; height: 30px; flex: 0 0 30px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%; background: var(--surface); color: var(--chat-brand-strong, #6F9C82);
  font-size: 16px; font-weight: var(--fw-700);
}
.bot-avatar { background: var(--surface); }
.user-avatar { background: var(--surface); }
/* 与群聊一致：发送者名 + 时间元信息 */
.msg-meta { font-size: var(--fs-10); color: var(--muted); margin-bottom: 3px; display: flex; align-items: baseline; gap: 6px; }
.msg-meta.is-right { justify-content: flex-end; }
.msg-time { font-size: var(--fs-10); color: var(--muted); opacity: .75; font-variant-numeric: tabular-nums; }
.msg-content-wrap { max-width: 72%; min-width: 0; }
.bubble {
  padding: 8px 12px;
  border-radius: 10px; font-size: var(--fs-12); line-height: 1.6;
  white-space: pre-wrap; word-break: break-word;
}
.left-bubble {
  background: var(--surface); color: var(--ink);
  border: 1px solid var(--chat-line, var(--line));
}
.right-bubble {
  background: var(--chat-brand, #8DB89E); color: #fff;
}
.md-h { margin: var(--s2) 0 var(--s1); font-size: var(--fs-12); font-weight: var(--fw-700); }
.md-p { margin: var(--s1) 0; }
.md-hr { border: none; border-top: 1px solid var(--line); margin: var(--s2) 0; }
.md-list { margin: var(--s1) 0; padding-left: 18px; }
.md-table { width: 100%; border-collapse: collapse; margin: var(--s2) 0; border: 1px solid var(--line); }
.md-table th, .md-table td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line); }
.md-table th { background: var(--surface); font-weight: var(--fw-700); }
.is-bold { font-weight: var(--fw-700); }
.msg-file { display: inline-flex; align-items: center; gap: 4px; margin-top: 6px; padding: 5px 10px; border-radius: 8px; background: rgba(255,255,255,.7); color: inherit; text-decoration: none; word-break: break-all; }
.msg-file small { opacity: .7; }
.left-bubble .msg-file { background: var(--paper-2); color: var(--chat-brand-strong, #6F9C82); }
.failed-bubble { border: 1px solid var(--bad-line); background: var(--bad-bg); color: var(--bad); }
.failed-text { font-size: var(--fs-12, 12px); color: var(--bad); }
.failed-retry {
  display: inline-block; margin-left: 8px; padding: 1px 8px;
  font-size: var(--fs-10); color: var(--bad); background: transparent;
  border: 1px solid var(--bad-line); border-radius: var(--r-sm); cursor: pointer;
  font-family: var(--sans);
}
.failed-retry:hover:not(:disabled) { background: var(--surface); }
.gm-typing { color: var(--muted); font-style: italic; }
.typing-text { font-size: var(--fs-11); vertical-align: middle; }
.loading-dots { display: inline-flex; gap: 5px; margin-right: 8px; vertical-align: middle; }
.loading-dots span {
  width: 7px; height: 7px; border-radius: var(--r-full); background: var(--muted);
  animation: dot-bounce 1.2s infinite ease-in-out;
}
.loading-dots span:nth-child(2) { animation-delay: .15s; }
.loading-dots span:nth-child(3) { animation-delay: .3s; }
@keyframes dot-bounce { 0%, 60%, 100% { transform: translateY(0); opacity: .5; } 30% { transform: translateY(-5px); opacity: 1; } }
.bottom-spacer { height: var(--s2); }
.input-bar { flex: 0 0 auto; padding: var(--s3) var(--s4) var(--s4); border-top: 1px solid var(--line); background: var(--surface); position: relative; }
.input-wrap {
  position: relative; max-width: 900px; margin: 0 auto;
  display: flex; flex-direction: column; gap: var(--s2);
  padding: var(--s3);
  background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r-lg);
  transition: border-color .2s, box-shadow .2s;
}
.input-wrap:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--focus-ring-wash); }
.chat-input {
  width: 100%; box-sizing: border-box; min-height: 84px; max-height: 200px; resize: vertical;
  background: transparent; color: var(--ink); border: none; outline: none;
  font-family: var(--sans); font-size: var(--fs-13); line-height: 1.6; padding: 4px 2px;
}
.chat-input::placeholder { color: var(--muted); }
.gm-input-actions { display: flex; align-items: center; justify-content: space-between; }
.gm-input-actions-right { display: flex; align-items: center; gap: var(--s3); }
.gm-tools { flex: 0 0 auto; display: flex; align-items: center; gap: 4px; }
.hidden-file { display: none; }
.tool-btn {
  width: 30px; height: 30px; padding: 0; border: none; border-radius: var(--r-full);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  background: transparent; color: var(--muted); transition: background .15s, color .15s, filter .15s;
}
.tool-btn:hover, .tool-btn.open { background: var(--paper-2); color: var(--chat-brand-strong, #6F9C82); }
.plus-btn { background: var(--chat-brand, #8DB89E); color: #fff; }
.plus-btn:hover, .plus-btn.open { background: var(--chat-brand, #8DB89E); color: #fff; filter: brightness(1.05); }
.plus-btn.open svg { transform: rotate(45deg); }
.plus-btn svg { transition: transform .15s; }
.skill-btn { color: var(--chat-brand-strong, #6F9C82); }
.connect-btn { color: var(--chat-brand-strong, #6F9C82); }
.word-limit { flex: 0 0 auto; font-size: var(--fs-11); color: var(--muted); align-self: center; }
.send-btn {
  flex: 0 0 auto; width: 36px; height: 36px; border: none; border-radius: var(--r-full);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  background: var(--chat-send, var(--accent)); color: #fff;
}
.send-btn:hover { filter: brightness(1.05); }
.send-btn:disabled { opacity: .45; cursor: not-allowed; }
/* 附件预览：与群聊窗口一致 */
.gm-attach-preview { display: flex; flex-wrap: wrap; gap: var(--s2); max-width: 900px; margin: 0 auto var(--s2); }
.gm-preview-thumb { position: relative; }
.gm-preview-thumb img { width: 64px; height: 64px; object-fit: cover; border-radius: 8px; border: 1px solid var(--line); }
.gm-preview-file {
  display: inline-flex; align-items: center; gap: 6px; padding: 8px 30px 8px 10px; position: relative;
  border: 1px solid var(--line); border-radius: 8px; background: var(--paper-2);
  color: var(--ink); font-size: var(--fs-11); max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.gm-preview-file small { color: var(--muted); }
.gm-preview-remove {
  position: absolute; top: -6px; right: -6px; width: 18px; height: 18px; padding: 0;
  border: none; border-radius: 50%; background: var(--bad, #F56C6C); color: #fff;
  font-size: 13px; line-height: 18px; cursor: pointer; text-align: center;
}
/* 三工具面板：与群聊窗口一致 */
.gm-tool-menu {
  position: absolute; bottom: calc(100% + 6px); left: var(--s4); z-index: 20;
  display: flex; flex-direction: column; min-width: 180px; max-width: 280px;
  padding: 4px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 8px; box-shadow: 0 -8px 24px rgba(0,0,0,.1);
}
.gam-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding: 6px 10px; font-size: var(--fs-12); font-weight: 700; color: var(--ink); }
.gam-head small { font-size: var(--fs-10); font-weight: 400; color: var(--muted); }
.gam-item {
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 10px;
  border: none; border-radius: 6px; background: transparent; color: var(--ink);
  font-family: var(--sans); font-size: var(--fs-12); cursor: pointer; text-align: left;
}
.gam-item:hover { background: var(--paper-2); }
.gam-item > span:first-child { font-size: 16px; }
.gam-item-body { display: flex; flex-direction: column; min-width: 0; }
.gam-item-body b { font-size: var(--fs-12); font-weight: 600; }
.gam-item-body small { font-size: var(--fs-10); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gam-static { display: flex; align-items: center; gap: 8px; padding: 8px 10px; }
.gam-static > span:first-child { font-size: 16px; }
.gam-static em { flex: 0 0 auto; margin-left: auto; font-size: var(--fs-10); font-style: normal; color: var(--chat-brand-strong, #6F9C82); }
.msg-image { display: block; max-width: 240px; max-height: 200px; border-radius: var(--r-sm); cursor: zoom-in; margin-bottom: var(--s2); object-fit: cover; }
.image-modal {
  position: fixed; inset: 0; z-index: 50; display: flex; align-items: center; justify-content: center;
  background: rgba(0,0,0,.7);
}
.image-modal img { max-width: 86vw; max-height: 86vh; border-radius: var(--r-md); }
.image-modal-close { position: absolute; top: 24px; right: 32px; border: none; background: transparent; color: #fff; font-size: 28px; cursor: pointer; }

/* 工作区模式：对齐 uni-stockweb chat 的整体配色与留白 */
.agent-chat.is-workspace {
  height: 100%; min-height: 0; max-height: none; margin: 0;
  border: none; border-radius: 0; box-shadow: none;
  background: var(--chat-bg, #F5F7FA);
}
.is-workspace .chat-head { display: none; }
.is-workspace .welcome { background: transparent; }
.is-workspace .input-bar { background: #fff; }
.is-workspace .input-wrap { background: var(--chat-bg, #F5F7FA); border-color: var(--chat-line, #E6EAF0); }
.is-workspace .input-wrap:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--focus-ring-wash); }
</style>
