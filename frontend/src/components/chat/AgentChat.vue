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

    <nav class="chat-tabs" aria-label="聊天视图">
      <button type="button" :class="{ active: chatTab === 'dialogue' }" @click="chatTab = 'dialogue'">对话</button>
      <button type="button" :class="{ active: chatTab === 'cases' }" @click="switchToCases">案例分析</button>
    </nav>

    <template v-if="chatTab === 'dialogue'">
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
                <span>{{ m.role === 'user' ? '我' : (displayAgentName(m.agentName || '') || agentName) }}</span>
                <span v-if="m.source === 'dingtalk'" class="msg-source">来自钉钉{{ m.source_user_name ? ' · ' + m.source_user_name : '' }}</span>
                <time v-if="m.at" class="msg-time">{{ formatTime(m.at) }}</time>
              </div>
              <div class="bubble left-bubble" :class="{ 'has-card': !!(m.workflow_card || m.approval_card || m.decision_card) }">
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
                  <div v-if="m.workflow_card.review?.prompt" class="wf-review">
                    <div class="wf-review-head">
                      审核要求
                      <span v-if="m.workflow_card.review.risk_level" class="wf-risk">风险：{{ m.workflow_card.review.risk_level }}</span>
                    </div>
                    <div class="wf-review-prompt">{{ m.workflow_card.review.prompt }}</div>
                    <div v-if="m.workflow_card.review.preview" class="wf-review-preview">{{ m.workflow_card.review.preview }}</div>
                  </div>
                  <div v-if="m.workflow_card.feedback" class="wf-review-feedback">上次驳回：{{ m.workflow_card.feedback }}</div>
                  <button v-if="m.workflow_card.run_id" type="button" class="wf-card-run mono wf-card-link"
                          title="打开工作流实例"
                          @click="store.openWorkflowRun(m.workflow_card.workflow_id, m.workflow_card.run_id)">
                    {{ m.workflow_card.run_id }}
                  </button>
                  <div v-if="m.workflow_card.status === 'waiting' && m.workflow_card.node_id" class="wf-card-actions">
                    <button type="button" class="wf-card-btn is-approve" :disabled="cardBusy === i" @click="decideCard(i, 'approve')">通过</button>
                    <div class="wf-reject-row">
                      <input v-model="cardReasons[i]" type="text" class="wf-reason-input"
                             placeholder="驳回原因（可选，支持带原因重跑）"
                             :disabled="cardBusy === i" @keyup.enter="decideCard(i, 'reject')" />
                      <button type="button" class="wf-card-btn is-reject" :disabled="cardBusy === i" @click="decideCard(i, 'reject')">驳回</button>
                    </div>
                  </div>
                </div>
                <div v-if="m.approval_card" class="wf-card approval-card">
                  <div class="wf-card-head">
                    <span class="wf-card-title">工具审批</span>
                    <span class="wf-card-status" :class="'is-' + m.approval_card.status">{{ approvalStatus(m.approval_card.status) }}</span>
                  </div>
                  <div class="wf-card-summary">
                    {{ m.approval_card.tool_name }}
                    <span v-if="m.approval_card.risk_level" class="wf-risk">风险：{{ m.approval_card.risk_level }}</span>
                  </div>
                  <div v-if="m.approval_card.arguments" class="wf-review-preview">{{ formatToolArgs(m.approval_card.arguments) }}</div>
                  <div v-if="m.approval_card.covered_fields" class="wf-card-summary">
                    核对字段：{{ m.approval_card.covered_fields.join('、') }}
                    <span v-if="m.approval_card.ignored_fields && m.approval_card.ignored_fields.length">
                      · 不核对易变字段：{{ m.approval_card.ignored_fields.join('、') }}
                    </span>
                    <span v-if="m.approval_card.canonical_version"> · 规范 v{{ m.approval_card.canonical_version }}</span>
                  </div>
                  <div v-if="m.approval_card.status === 'waiting'" class="wf-card-actions">
                    <select v-model="toolScopes[i]" class="wf-scope-select" :disabled="toolBusy === i">
                      <option value="once">仅本次</option>
                      <option value="session">本会话</option>
                      <option value="always">始终允许</option>
                    </select>
                    <input v-model="toolReasons[i]" type="text" class="wf-reason-input"
                           placeholder="拒绝原因（可选）" :disabled="toolBusy === i" />
                    <button type="button" class="wf-card-btn is-approve" :disabled="toolBusy === i" @click="decideToolCard(i, 'approve')">通过</button>
                    <button type="button" class="wf-card-btn is-reject" :disabled="toolBusy === i" @click="decideToolCard(i, 'reject')">拒绝</button>
                  </div>
                </div>
                <div v-if="m.decision_card" class="wf-card approval-card decision-card">
                  <div class="wf-card-head">
                    <span class="wf-card-title">要我定什么</span>
                    <span class="wf-card-status" :class="'is-' + m.decision_card.status">{{ decisionStatus(m.decision_card.status) }}</span>
                  </div>
                  <div class="wf-card-summary">{{ m.decision_card.question }}</div>
                  <div v-if="m.decision_card.context" class="wf-card-summary">怎么了：{{ m.decision_card.context }}</div>
                  <div v-if="m.decision_card.suggestion" class="wf-card-summary">建议：{{ m.decision_card.suggestion }}</div>
                  <div v-if="m.decision_card.status === 'decided'" class="wf-card-summary">
                    已选：{{ m.decision_card.option_label || m.decision_card.option }}
                  </div>
                  <div v-else-if="m.decision_card.status === 'waiting'" class="wf-card-actions">
                    <button
                      v-for="opt in (m.decision_card.options || [])" :key="opt.id"
                      type="button" class="wf-card-btn"
                      :class="opt.recommended ? 'is-approve' : 'is-reject'"
                      :disabled="decisionBusy === i"
                      @click="respondDecisionCard(i, opt.id)"
                    >{{ opt.id }}. {{ opt.label }}</button>
                  </div>
                </div>
                <template v-if="!m.workflow_card && !m.approval_card && !m.decision_card">
                  <img v-if="m.image" :src="m.image" class="msg-image" alt="AI 返回图片" @click="previewSrc = m.image" />
                  <a v-if="m.file" :href="m.file.url" :download="m.file.name" class="msg-file">📎 {{ m.file.name }} <small v-if="m.file.size">{{ formatSize(m.file.size) }}</small></a>
                </template>
                <!-- 终态结论消息（workflow_result_for）也要显示正文；进度卡只显示卡片，不重复状态文本 -->
                <div v-if="m.text && (!m.workflow_card && !m.approval_card && !m.decision_card || m.workflow_result_for)" class="md-content">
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
                    <div v-if="m.dingtalk_delivery && m.dingtalk_delivery.delivered === false" class="msg-delivery-hint">
                      钉钉未送达：{{ m.dingtalk_delivery.error === 'no_session_webhook' ? '需在钉钉 @bot 刷新会话地址' : (m.dingtalk_delivery.error || '投递失败') }}
                    </div>
                </div>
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
      <!-- 三个工具面板（互斥）：上传附件 / 技能 / 连接，与群聊同款结构与样式 -->
      <div v-if="attachMenuOpen" class="gm-tool-menu" role="group" aria-label="添加附件">
        <button type="button" class="gam-item" @click="triggerImageUpload"><span>🖼️</span>上传图片</button>
        <button type="button" class="gam-item" @click="triggerFileUpload"><span>📎</span>上传文件</button>
      </div>
      <div v-if="skillMenuOpen" class="gm-tool-menu" role="group" aria-label="技能列表">
        <div class="gam-head">技能 <small>点击插入到光标位置</small></div>
        <input v-model="skillQuery" class="gam-search" type="search" placeholder="搜索技能名称" aria-label="搜索技能" />
        <button v-for="s in filteredSkills" :key="s.id" type="button" class="gam-item" @click="toggleSkill(s.id)">
          <span>{{ skillIcon(s.id) }}</span>
          <span class="gam-item-body"><b>{{ s.label }}</b><small>{{ s.desc }}</small></span>
        </button>
        <div v-if="!filteredSkills.length" class="gam-empty">无匹配技能</div>
      </div>
      <div v-if="connectMenuOpen" class="gm-tool-menu" role="group" aria-label="已连接的能力">
        <div class="gam-head">连接 <small>当前已挂载的能力</small></div>
        <input v-model="connectQuery" class="gam-search" type="search" placeholder="搜索连接名称" aria-label="搜索连接" />
        <div v-for="c in filteredConnections" :key="c.id" class="gam-static">
          <span>{{ c.icon }}</span><span class="gam-item-body"><b>{{ c.label }}</b><small>{{ c.desc }}</small></span><em>已连接</em>
        </div>
        <div v-if="!filteredConnections.length" class="gam-empty">无匹配连接</div>
      </div>

      <div class="input-wrap">
        <input ref="imageInputRef" type="file" accept="image/*" class="hidden-file" @change="onImageSelected" />
        <input ref="fileInputRef" type="file" class="hidden-file" @change="onFileSelected" />
        <!-- 富文本输入区：技能 chip 直接嵌入光标位置（workbuddy 同款） -->
        <div
          ref="editorRef"
          class="chat-input skill-editor"
          contenteditable="true"
          role="textbox"
          aria-multiline="true"
          :data-placeholder="agentMode ? '与该智能体一对一对话…（可直接粘贴图片）' : '输入消息，或用技能按钮在光标处插入技能；Enter 发送'"
          @input="draft = onInput()"
          @click="onEditorClickWrap"
          @keydown="onKeydown"
          @paste="onPaste"
          @compositionstart="isComposing = true"
          @compositionend="onCompositionEnd"
        ></div>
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
            <span v-if="store.pendingChatSends.length" class="pending-send-count" title="待当前回复完成后依次发送">
              待发送 {{ store.pendingChatSends.length }}
            </span>
            <span class="word-limit">{{ draft.length }} / 2000</span>
            <button
              type="button"
              class="send-btn"
              title="发送"
              :disabled="!draft.trim() && !hasAttachmentChips"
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
    </template>

    <CaseAnalysisView v-else />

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
import { MissionRepository } from '@/services/repository.js'
import { useSkillEditor } from '@/composables/useSkillEditor.js'
import CaseAnalysisView from '@/components/chat/CaseAnalysisView.vue'

defineProps({
  workspace: { type: Boolean, default: false }
})

const store = useMissionStore()
const chatTab = ref('dialogue')
function switchToCases() {
  // 加载由 CaseAnalysisView.onMounted 统一负责，避免重复请求同一批链路。
  chatTab.value = 'cases'
}
const draft = ref('')
const msgScrollRef = ref(null)
const msgBottomRef = ref(null)
const hasAttachmentChips = ref(false)
const imageInputRef = ref(null)
const fileInputRef = ref(null)
const previewSrc = ref('')
const cardBusy = ref(-1)
const cardReasons = ref({})
const toolBusy = ref(-1)
const decisionBusy = ref(-1)
const toolReasons = ref({})
const toolScopes = ref({})
let cardTimer = null

function cardStatus(status) {
  return ({
    running: '进行中', waiting: '待审批', succeeded: '已完成',
    failed: '失败', cancelled: '已取消', rejected: '已驳回',
  })[status] || status || ''
}

async function decideCard(index, decision) {
  cardBusy.value = index
  const reason = decision === 'reject' ? String(cardReasons.value[index] || '').trim() : ''
  try {
    await store.decideWorkflowCard(index, decision, reason)
    if (decision === 'reject') cardReasons.value[index] = ''
  } finally { cardBusy.value = -1 }
}

function approvalStatus(status) {
  return ({ waiting: '待审批', approved: '已通过', rejected: '已拒绝' })[status] || status || ''
}

function formatToolArgs(args) {
  try { return JSON.stringify(args || {}, null, 2) }
  catch (e) { return String(args || '') }
}

async function decideToolCard(index, decision) {
  toolBusy.value = index
  const reason = String(toolReasons.value[index] || '').trim()
  const scope = String(toolScopes.value[index] || 'once')
  try {
    await store.decideToolApprovalCard(index, decision, reason, scope)
    toolReasons.value[index] = ''
  } finally { toolBusy.value = -1 }
}

function decisionStatus(status) {
  return ({ waiting: '待你决定', decided: '已决定' })[status] || status || ''
}

async function respondDecisionCard(index, option) {
  const card = store.chatMessages[index]?.decision_card
  if (!card?.decision_id) return
  decisionBusy.value = index
  try {
    const out = await MissionRepository.respondDecision(card.decision_id, {
      option, token: card.confirm_token || '',
    })
    if (out?.status === 'decided') {
      store.chatMessages[index].decision_card = {
        ...card, status: 'decided', option,
        option_label: out.decision?.option_label || option,
      }
    } else {
      store.showToast(`决定未记录：${out?.reason || '请重新登录后再试'}`, 'error')
    }
  } catch (e) {
    store.showToast(`决定提交失败：${e.message}`, 'error')
  } finally { decisionBusy.value = -1 }
}

const TERMINAL_RUN_STATUSES = new Set(['succeeded', 'failed', 'cancelled', 'rejected'])
let cardRefreshBusy = false
let cardRefreshCursor = 0
function refreshWorkflowCards(activeOnly = false) {
  if (store.authBlocked || cardRefreshBusy) return
  // 后端运行状态是唯一权威：首次进入对齐一次终态卡；定时轮询只跟活跃卡，
  // 且每轮最多 8 条并轮转，避免历史卡片多时每 5 秒发出几十上百个请求拖垮页面。
  const indices = []
  store.chatMessages.forEach((m, i) => {
    const card = m?.workflow_card
    if (!card?.workflow_id || !card?.run_id) return
    if (!activeOnly || !TERMINAL_RUN_STATUSES.has(String(card.status || ''))) indices.push(i)
  })
  if (!indices.length) return
  const batch = indices.length > 8
    ? Array.from({ length: 8 }, (_, k) => indices[(cardRefreshCursor + k) % indices.length])
    : indices
  cardRefreshCursor = (cardRefreshCursor + batch.length) % indices.length
  cardRefreshBusy = true
  Promise.all(batch.map((i) => store.refreshWorkflowCard(i))).finally(() => {
    cardRefreshBusy = false
  })
}

// 用户消息由 store.sendChat 统一入列并随会话保存，不再用本地 pending 副本，
// 避免「首条重复」和「请求返回后用户消息消失」两类问题。
const visibleMessages = computed(() => store.chatMessages)

// 输入区左下角三个工具面板（上传附件 / 技能 / 连接），互斥打开（与群聊一致）。
const attachMenuOpen = ref(false)
const skillMenuOpen = ref(false)
const connectMenuOpen = ref(false)
// 技能/连接面板的按名称搜索词；每次关闭面板时清空，避免下次打开残留过滤。
const skillQuery = ref('')
const connectQuery = ref('')
function closeToolMenus() {
  attachMenuOpen.value = false; skillMenuOpen.value = false; connectMenuOpen.value = false
  skillQuery.value = ''; connectQuery.value = ''
}
// 点击工具面板与按钮之外的任意位置，关闭已打开的面板（含技能列表）。
function onDocClick(e) {
  if (!attachMenuOpen.value && !skillMenuOpen.value && !connectMenuOpen.value) return
  if (e.target?.closest?.('.gm-tool-menu, .gm-tools')) return
  closeToolMenus()
}
onMounted(() => document.addEventListener('click', onDocClick))
onUnmounted(() => document.removeEventListener('click', onDocClick))
function toggleToolMenu(which) {
  const map = { attach: attachMenuOpen, skill: skillMenuOpen, connect: connectMenuOpen }
  const target = map[which]
  if (!target) return
  const willOpen = !target.value
  closeToolMenus()
  target.value = willOpen
}

// 技能下拉与后端 /agents/capabilities 同源，避免前端显示的和模型看到的清单不一致。
// capability 拉取失败时退回清单（名称/描述/icon 与后端 manifest 对齐），保证菜单仍可用。
const FALLBACK_SKILLS = [
  { id: 'grill-me', icon: '🔥', label: 'grill-me', desc: '按设计树逐轮追问，直到边界条件全部明确' },
  { id: 'wechat-publisher', icon: '📣', label: 'wechat-publisher', desc: '把含 Mermaid 的 Markdown 文章一键排版并发布到微信公众号（草稿箱/群发）' },
  { id: 'frontend-design', icon: '🎨', label: 'frontend-design', desc: '创建高设计质量的前端页面/组件，遵循独特字体、配色与动效等设计原则' },
  { id: 'workflow', icon: '⚡', label: 'workflow', desc: '把入参已明确的任务交给 Mission 后台工作流执行；入参缺失时先在对话里追问，不得直接启动工作流。' },
  { id: 'skill-creator', icon: '◇', label: 'skill-creator', desc: '创建新技能或更新现有技能，扩展 agent 的专用知识、工作流与工具' },
  { id: 'grilling', icon: '🔥', label: 'grilling', desc: '对方案/决策逐轮施压式追问，直到边界条件明确' },
  { id: 'toutiao-publisher-maxpro', icon: '📰', label: 'toutiao-publisher-maxpro', desc: '通过 Playwright 自动将文章发布到今日头条创作者平台' },
]
const skills = computed(() => {
  const list = (store.capabilityManifests?.skills || [])
    .filter(s => s.enabled !== false)
    .map(s => ({ id: s.name, label: s.name, desc: s.description || '', icon: s.icon || '' }))
  return list.length ? list : FALLBACK_SKILLS
})
const filteredSkills = computed(() => {
  const q = skillQuery.value.trim().toLowerCase()
  const list = skills.value
  return q ? list.filter(s => s.label.toLowerCase().includes(q) || s.id.toLowerCase().includes(q)) : list
})
const connections = [
  { id: 'web_search', icon: '🔍', label: '联网搜索', desc: 'web_search · 按需自动调用' },
  { id: 'stock_data_search', icon: '📈', label: '股票数据检索', desc: 'stock_data_search · 网页检索非实时行情 · 按需自动调用' },
]
const filteredConnections = computed(() => {
  const q = connectQuery.value.trim().toLowerCase()
  return q ? connections.filter(c => c.label.toLowerCase().includes(q) || c.id.toLowerCase().includes(q)) : connections
})
function skillIcon(id) {
  return skills.value.find((s) => s.id === id)?.icon || '⚡'
}
// 富文本技能编辑器：chip 嵌入光标位置，发送时提取结构化 skills。
const {
  editorRef, isComposing, getText: editorText, getSkills: editorSkills,
  insertChip, getAttachments: editorAttachments, insertAttachmentChip,
  onEditorClick, clear: clearEditor, onInput,
} = useSkillEditor(skillIcon)
function toggleSkill(id) {
  closeToolMenus()
  insertChip(id)
}
function syncAttachState() {
  hasAttachmentChips.value = !!editorRef.value?.querySelector?.('[data-attachment]')
}
async function addAttachment(payload) {
  await insertAttachmentChip(payload)
  syncAttachState()
}
function onEditorClickWrap(e) {
  onEditorClick(e)
  nextTick(syncAttachState)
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
  return displayAgentName(cur?.agentName || cur?.name) || 'Mission'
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
  readAsDataURL(file, (url) => addAttachment({ kind: 'image', url }))
}
function onFileSelected(e) {
  const file = e?.target?.files?.[0]
  if (e?.target) e.target.value = ''
  if (!file) return
  readAsDataURL(file, (url) => {
    addAttachment({
      kind: 'file',
      file: { name: file.name, type: file.type || 'application/octet-stream', size: file.size, url },
    })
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
    addAttachment({ kind: 'image', url })
    store.showToast?.('已在光标处插入图片')
  })
}

let submitting = false
async function submit() {
  // 同步锁只防同一次点击重复触发；chatLoading 在途时改为排队，不再静默丢弃用户消息。
  if (submitting) return
  // 以富文本 DOM 实时值为准：正文含 chip 的技能名，结构化 skills 单独提取。
  const raw = editorText()
  let text = raw
  const chips = editorSkills()
  let skill = chips[0] || null // 单轮主技能；多个 chip 时第一个作为主 skill 传给 agent
  // 兼容行首 /xxx 文本写法（旧习惯）：命中则作为技能，前缀不作为正文发送。
  const skillMatch = raw.match(/^\/([\w-]+)\b\s*([\s\S]*)$/)
  if (skillMatch && skills.value.some((s) => s.id === skillMatch[1])) {
    if (!skill) skill = skillMatch[1]
    text = skillMatch[2].trim()
  } else if (chips.length) {
    // 去掉 chip 文本后若只剩空白，保留技能占位，避免空消息
    text = text.trim()
  }
  const attachments = editorAttachments()
  if (!text && !attachments.image && !attachments.file && !skill) return
  // 工作流也是 Mission 可调度的技能：不在此处直连启动，统一交给后端 Agent 判断与澄清。
  // 技能名只走结构化 body.skill，不改写用户原文。
  const message = text || (attachments.image ? '[图片]' : attachments.file ? '[文件]' : '')
  lastPayload = {
    message,
    image: attachments.image || null,
    file: attachments.file || null,
    skill
  }
  clearEditor(); draft.value = ''; syncAttachState()
  closeToolMenus()
  // LLM 限流等长回复期间，用户继续发送的消息进入 store 队列，回复结束后按序发出。
  if (store.chatLoading) {
    store.enqueueChatSend({ ...lastPayload, sessionId: store.currentChatSessionId || '' })
    store.showToast?.('已加入发送队列，等待当前回复完成后依次发送', 'info')
    return
  }
  submitting = true
  abortController = new AbortController()
  // store.sendChat 会同步把用户消息与回复写入 chatMessages，这里无需本地乐观副本。
  try {
    await store.sendChat(message, lastPayload.image, abortController.signal, skill, lastPayload.file)
    nextTick(scrollToBottom)
  } finally {
    submitting = false
    store.flushPendingChatSends()
  }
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
  if (store.chatLoading) {
    store.enqueueChatSend({ ...payload, sessionId: store.currentChatSessionId || '' })
    store.showToast?.('已加入发送队列，等待当前回复完成后依次发送', 'info')
    return
  }
  abortController = new AbortController()
  Promise.resolve(store.sendChat(payload.message, payload.image, abortController.signal, payload.skill, payload.file))
    .finally(() => store.flushPendingChatSends())
}

// 消息列表变更后滚到底部：deep 覆盖历史异步替换、工作流卡片原位更新（长度不变），
// flush:'post' 等 DOM 真正渲染完再滚，chatLoading/phase 变化会改变「正在输入」气泡高度。
watch(
  [visibleMessages, () => store.chatLoading, () => store.chatPhase],
  () => nextTick(scrollToBottom),
  { deep: true, flush: 'post' }
)

onMounted(() => {
  nextTick(scrollToBottom)
  refreshWorkflowCards()
  store.flushPendingChatSends()
  cardTimer = setInterval(() => refreshWorkflowCards(true), 5000)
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
.wf-review {
  margin: 0 12px 8px; padding: 8px 10px; border-radius: 6px;
  background: var(--chat-hover, #f7f9fc); border: 1px solid var(--chat-line, #e6eaf0);
}
.wf-review-head {
  display: flex; justify-content: space-between; gap: 8px;
  font-size: 11px; font-weight: 700; color: #92400e;
}
.wf-risk { font-weight: 500; color: #b45309; }
.wf-review-prompt { margin-top: 4px; font-size: 12px; color: #374151; line-height: 1.5; }
.wf-review-preview {
  margin-top: 6px; max-height: 88px; overflow: auto;
  font-size: 11px; color: #6b7280; white-space: pre-wrap; word-break: break-word;
}
.wf-review-feedback {
  margin: 0 12px 8px; padding: 6px 10px; border-left: 3px solid #c53030;
  background: #fdecec; color: #9b2c2c; font-size: 11px; line-height: 1.5;
}
.wf-card-actions {
  display: flex; gap: 8px; padding: 10px 12px;
  border-top: 1px solid var(--chat-line, #e6eaf0);
}
.wf-reject-row { flex: 2; display: flex; gap: 6px; min-width: 0; }
.wf-scope-select {
  flex: 0 0 82px; padding: 5px 4px; border: 1px solid var(--line, #e2e8f0);
  border-radius: 6px; font-size: 11px; background: var(--surface); color: var(--text);
}
.wf-reason-input {
  flex: 1; min-width: 0; padding: 5px 8px; border: 1px solid var(--line, #e2e8f0);
  border-radius: 6px; font-size: 11px; background: var(--surface); color: var(--text);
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
.chat-tabs {
  flex: 0 0 auto;
  display: flex; gap: var(--s2); padding: 6px var(--s4) 0;
  border-bottom: 1px solid var(--line);
}
.chat-tabs button {
  background: transparent; border: none; border-bottom: 2px solid transparent;
  padding: 6px 12px; cursor: pointer; font-size: var(--fs-12); color: var(--muted);
}
.chat-tabs button.active { border-bottom-color: var(--accent); color: var(--ink); font-weight: var(--fw-600); }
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
.msg-list { max-width: none; margin: 0; }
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
.msg-source { font-size: var(--fs-10); color: var(--chat-brand-strong); }
.msg-delivery-hint { margin-top: 6px; font-size: var(--fs-10); color: var(--bad); }
.msg-content-wrap { max-width: calc(100% - 40px); min-width: 0; }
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
  position: relative; max-width: none; margin: 0;
  display: flex; flex-direction: column; gap: var(--s2);
  padding: var(--s3);
  background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r-lg);
  transition: border-color .2s, box-shadow .2s;
}
.input-wrap:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--focus-ring-wash); }
.chat-input {
  width: 100%; box-sizing: border-box; min-height: 84px; max-height: 200px; overflow-y: auto;
  background: transparent; color: var(--ink); border: none; outline: none;
  font-family: var(--sans); font-size: var(--fs-13); line-height: 1.6; padding: 4px 2px;
  white-space: pre-wrap; word-break: break-word;
}
.chat-input.disabled { opacity: .6; }
.chat-input:empty::before { content: attr(data-placeholder); color: var(--muted); pointer-events: none; }
/* 技能/附件 chip 由 document.createElement 动态插入，没有 scoped 的 data-v 属性，
   必须用 :deep 穿透 scoped，否则背景 / 隐藏关闭按钮 / hover 全部不生效。 */
:deep(.skill-chip-inline) {
  display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; margin: 0 2px 0 0;
  border: 1px solid #cfe6d6; border-radius: var(--r-full);
  background: #eef7f1; color: #3f6b52;
  font-size: var(--fs-11); line-height: 1.5; vertical-align: baseline; user-select: none;
}
:deep(.sci-icon) { font-size: 11px; line-height: 1; }
:deep(.sci-name) { font-family: var(--mono, monospace); font-weight: 600; }
:deep(.sci-x) {
  width: 14px; height: 14px; display: none; align-items: center; justify-content: center;
  margin-right: 2px; border-radius: 50%; background: transparent; color: #6f8c79;
  font-size: 13px; font-weight: 400; line-height: 1; cursor: pointer;
}
:deep(.skill-chip-inline:hover .sci-icon) { display: none; }
:deep(.skill-chip-inline:hover .sci-x) { display: inline-flex; }
:deep(.sci-x:hover) { background: transparent; color: var(--bad, #F56C6C); }
/* 附件 chip：与技能 chip 同款光标插入交互 */
:deep(.attachment-chip-inline) {
  display: inline-flex; align-items: center; gap: 4px; padding: 1px 5px 1px 4px; margin: 0 1px;
  border: 1px solid var(--chat-line, #e6eaf0); border-radius: var(--r-full);
  background: var(--paper-2); color: var(--text); font-size: var(--fs-11);
  line-height: 1.5; vertical-align: baseline; user-select: none; max-width: 220px;
}
:deep(.aci-icon) { width: 15px; height: 15px; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; }
:deep(.aci-icon img) { width: 15px; height: 15px; object-fit: cover; border-radius: 3px; }
:deep(.aci-name) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
:deep(.aci-x) {
  width: 14px; height: 14px; display: inline-flex; align-items: center; justify-content: center;
  margin-left: 2px; border-radius: 50%; background: transparent; color: var(--muted);
  font-size: 13px; font-weight: 400; line-height: 1; cursor: pointer;
}
:deep(.aci-x:hover) { background: var(--bad, #F56C6C); color: #fff; }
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
.skill-btn, .connect-btn { background: var(--paper-2); color: var(--chat-brand-strong, #6F9C82); }
.skill-btn:hover, .skill-btn.open, .connect-btn:hover, .connect-btn.open { background: var(--chat-brand, #8DB89E); color: #fff; }
.word-limit { flex: 0 0 auto; font-size: var(--fs-11); color: var(--muted); align-self: center; }
.pending-send-count { flex: 0 0 auto; font-size: var(--fs-11); color: var(--accent-strong); background: var(--accent-wash); border-radius: 999px; padding: 2px 8px; align-self: center; }
.send-btn {
  flex: 0 0 auto; width: 36px; height: 36px; border: none; border-radius: var(--r-full);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  background: var(--chat-send, var(--accent)); color: #fff;
}
.send-btn:hover { filter: brightness(1.05); }
.send-btn:disabled { opacity: .45; cursor: not-allowed; }
/* 附件预览：与群聊窗口一致 */
.gm-attach-preview { display: flex; flex-wrap: wrap; gap: var(--s2); max-width: none; margin: 0 0 var(--s2); }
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
.gam-search { width: calc(100% - 16px); margin: 2px 8px 6px; padding: 5px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--ink); font-family: var(--sans); font-size: var(--fs-12); outline: none; }
.gam-search:focus { border-color: var(--chat-brand-strong, #6F9C82); }
.gam-empty { padding: 8px 10px; font-size: var(--fs-11, 11px); color: var(--muted); }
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
