<template>
  <section class="group-view" :class="{ 'is-embedded': embedded }" role="region" aria-label="团队群聊">
    <ConversationList
      v-if="!embedded"
      kind="group"
      :collapsed="standaloneCollapsed"
      @update:collapsed="standaloneCollapsed = $event"
      @new="$emit('new')"
    />

    <!-- 聊天主区 -->
    <div class="group-main" :class="{ 'with-list-expand': embedded ? listCollapsed : standaloneCollapsed }">
      <template v-if="!group">
        <div class="gm-empty">从左侧选择一个群聊，或点 ＋ 从 AI 团队新建。</div>
      </template>
      <template v-else>
        <header class="gm-head">
          <div>
            <b>{{ group.teamName }}</b>
            <span class="gm-member-count">{{ group.members.length }} 位成员</span>
          </div>
          <button
            v-if="failedCount > 0"
            type="button" class="gm-retry-all" :disabled="store.groupSending"
            :title="`重试本群全部 ${failedCount} 条发送失败的消息`"
            @click="store.retryAllFailedMessages()"
          >⟳ 重试全部失败（{{ failedCount }}）</button>
        </header>
        <!-- 成员条：点成员 = @它发言；× 移出；＋ 从智能体目录添加 -->
        <div class="gm-members" role="group" aria-label="群成员（点击 @ 发言）">
          <div v-for="m in group.members" :key="m.id" class="gm-member-wrap">
            <button
              type="button" class="gm-member" :class="{ mentioned: mentionedAgents.some((x) => x.id === m.id) }"
              :title="`@ ${m.name}`" @click="toggleMention(m)"
            >
              <span>{{ m.avatar || '🤖' }}</span>
              <small>{{ m.name }}</small>
            </button>
            <button type="button" class="gm-member-del" :title="`将 ${m.name} 移出群聊`" @click="removeMember(m)">×</button>
          </div>
          <button type="button" class="gm-member gm-main-agent" :class="{ mentioned: !mentionedAgent }" @click="toggleMain">
            <span>🧭</span><small>Mission</small>
          </button>
          <button type="button" class="gm-add-member" title="从智能体目录添加成员入群" @click="openAddMember">＋ 添加成员</button>
        </div>

        <div class="gm-messages" ref="msgsEl">
          <p v-if="!group.messages.length" class="gm-hint">在群里发消息。点上方成员可 @TA 指定其发言；不 @ 则 Mission 回答。</p>
          <div v-for="(m, i) in group.messages" :key="i" class="gm-msg" :class="m.role === 'user' ? 'is-user' : 'is-agent'">
            <span class="gm-msg-avatar" aria-hidden="true">{{ m.role === 'user' ? '😀' : (memberAvatar(m.agentId) || '🧭') }}</span>
            <div class="gm-msg-body">
              <div class="gm-msg-meta">
                <span>{{ m.role === 'user' ? '我' : (displayAgentName(m.agentName || memberName(m.agentId)) || 'Mission') }}</span>
                <time v-if="m.at" class="gm-msg-time">{{ formatTime(m.at) }}</time>
              </div>
              <div class="gm-bubble" :class="{ 'is-failed': isFailed(m) }">
                <!-- 与单聊一致的 markdown 渲染：标题/列表/分割线/表格/加粗 -->
                <div v-if="m.text && m.role !== 'user'" class="md-content">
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
                <span v-else-if="m.text">{{ m.text }}</span>
                <img v-if="m.image" :src="m.image" class="gm-msg-image" alt="聊天图片" @click="previewSrc = m.image" />
                <a v-if="m.file" :href="m.file.url" :download="m.file.name" class="gm-msg-file">
                  📎 {{ m.file.name }} <small v-if="m.file.size">{{ formatSize(m.file.size) }}</small>
                </a>
                <button
                  v-if="isFailed(m)" type="button" class="gm-retry-one"
                  :disabled="store.groupSending" title="按原内容重新发送这条"
                  @click="store.retryFailedMessage(i)"
                >⟳ 重试</button>
              </div>
            </div>
          </div>
          <div v-if="store.groupSending" class="gm-msg is-agent">
            <span class="gm-msg-avatar">⏳</span>
            <div class="gm-msg-body">
              <div class="gm-bubble gm-typing">
                <div class="loading-dots"><span></span><span></span><span></span></div>
                <span class="typing-text">{{ displayAgentName(store.groupSpeakingName || typingName) }} 正在输入…</span>
              </div>
            </div>
          </div>
        </div>

        <div class="gm-compose">
          <!-- 附件预览（图片缩略图 / 文件卡片） -->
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
          <!-- 输入区左下角三个工具按钮的弹出面板（互斥） -->
          <div v-if="attachMenuOpen" class="gm-tool-menu" role="group" aria-label="添加附件">
            <button type="button" class="gam-item" @click="triggerImageUpload"><span>🖼️</span>上传图片</button>
            <button type="button" class="gam-item" @click="triggerFileUpload"><span>📎</span>上传文件</button>
          </div>
          <div v-if="skillMenuOpen" class="gm-tool-menu" role="group" aria-label="技能列表">
            <div class="gam-head">技能 <small>点击插入到光标位置</small></div>
            <input v-model="skillQuery" class="gam-search" type="search" placeholder="搜索技能名称" aria-label="搜索技能" />
            <button v-for="s in filteredSkills" :key="s.id" type="button" class="gam-item" @click="toggleSkill(s.id)">
              <span>{{ s.icon }}</span>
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
          <!-- 输入区布局对齐 AI 助手页：圆角容器 + 左侧工具按钮 + 单行 textarea + 字数 + 圆形发送按钮 -->
          <div class="input-wrap">
            <!-- 输入 @ 时弹出成员候选（微信群式）；@ 目标以输入框文本为准，不另设提示 chip -->
            <div v-if="mentionOpen" class="mention-menu" role="listbox" aria-label="选择要 @ 的智能体">
              <div class="mm-head">选择要 @ 的成员 <small>↑↓ 选择 · Enter 确认 · Esc 关闭</small></div>
              <button
                v-for="(c, i) in mentionCandidates" :key="c.id"
                type="button" role="option" :aria-selected="i === mentionIndex"
                class="mm-item" :class="{ active: i === mentionIndex }"
                @mouseenter="mentionIndex = i" @mousedown.prevent="pickMention(c)"
              >
                <span class="mm-avatar">{{ c.avatar }}</span>
                <span class="mm-name">{{ c.name }}</span>
                <span class="mm-role">{{ c.roleCode || (c.id === '__main__' ? '主控' : '智能体') }}</span>
              </button>
              <div v-if="!mentionCandidates.length" class="mm-empty">没有匹配的成员</div>
            </div>
            <!-- 第一行：留给用户输入内容（富文本技能 chip 嵌入光标位置，workbuddy 同款） -->
            <input ref="imageInputRef" type="file" accept="image/*" class="hidden-file" @change="onImageSelected" />
            <input ref="fileInputRef" type="file" class="hidden-file" @change="onFileSelected" />
            <div
              ref="editorRef"
              class="gm-input skill-editor"
              contenteditable="true"
              role="textbox"
              aria-multiline="true"
              data-placeholder="输入 @ 选择成员对话；不 @ 则 Mission 回答（可粘贴图片）"
              @input="onEditorInputWrap" @click="onEditorClick" @keydown="onKeydown" @paste="onPaste"
              @compositionstart="isComposing = true" @compositionend="onCompositionEnd"
            ></div>
            <!-- 第二行：工具按钮（左） + 字数与发送（右） -->
            <div class="gm-input-actions">
              <div class="gm-tools">
                <button type="button" class="tool-btn plus-btn" :class="{ open: attachMenuOpen }" title="上传附件" @click="toggleToolMenu('attach')">
                  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                    <path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" fill="none" />
                  </svg>
                </button>
                <button type="button" class="tool-btn skill-btn" :class="{ open: skillMenuOpen }" title="技能" @click="toggleToolMenu('skill')">
                  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                    <path d="M12 2l1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9L12 2zm6 12l.8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8L18 14z" fill="currentColor" />
                  </svg>
                </button>
                <button type="button" class="tool-btn connect-btn" :class="{ open: connectMenuOpen }" title="连接" @click="toggleToolMenu('connect')">
                  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                    <path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" fill="none" />
                  </svg>
                </button>
              </div>
              <div class="gm-input-actions-right">
                <span class="word-limit">{{ draft.length }} / 2000</span>
                <button
                  type="button" class="send-btn" title="发送"
                  :disabled="(!draft.trim() && !pendingImage && !pendingFile) || store.groupSending" @click="send"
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
    </div>

    <!-- 添加 agent 入群：来源为智能体目录（内置角色 + 自定义智能体） -->
    <div v-if="addOpen" class="gm-modal-mask" @click.self="closeAddMember">
      <div class="gm-modal" role="dialog" aria-modal="true" aria-label="添加智能体入群">
        <div class="gm-modal-title">添加智能体到「{{ group?.teamName }}」</div>
        <input v-model="addQuery" class="gm-modal-search" type="search" placeholder="搜索智能体（内置 / 自定义）" />
        <p class="gm-modal-note">来自智能体目录：注册表中的内置角色 + 你创建的智能体。入群后即可 @TA 发言。</p>
        <div v-if="!addCandidates.length" class="gm-modal-empty">{{ store.catalogLoading ? '正在加载目录…' : '没有匹配的智能体' }}</div>
        <div v-else class="gm-pick-list">
          <button
            v-for="a in addCandidates" :key="a.id" type="button"
            class="gm-pick-item" :class="{ picked: addSelected.includes(a.id) }"
            :disabled="isMember(a.id)" @click="toggleAdd(a.id)"
          >
            <span class="gp-avatar">{{ a.avatar || '🤖' }}</span>
            <span class="gp-info"><b>{{ a.name }}</b><small>{{ a.description || a.category_label || '智能体' }}</small></span>
            <span class="gp-state">{{ isMember(a.id) ? '已在群' : (addSelected.includes(a.id) ? '已选' : '添加') }}</span>
          </button>
        </div>
        <div class="gm-modal-actions">
          <span class="gm-modal-count">已选 {{ addSelected.length }} 位</span>
          <button type="button" class="gm-modal-btn" @click="closeAddMember">取消</button>
          <button type="button" class="gm-modal-btn is-primary" :disabled="!addSelected.length" @click="confirmAdd">添加到群</button>
        </div>
      </div>
    </div>

    <!-- 图片放大预览：与单聊窗口一致 -->
    <div v-if="previewSrc" class="gm-image-modal" @click.self="previewSrc = ''">
      <img :src="previewSrc" alt="图片预览" />
      <button type="button" class="gm-image-modal-close" @click="previewSrc = ''">×</button>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import ConversationList from '@/components/chat/ConversationList.vue'
import { answerView } from '@/domain/flowArtifact.js'
import { useMissionStore } from '@/stores/mission.js'
import { useSkillEditor } from '@/composables/useSkillEditor.js'

defineEmits(['new'])
defineProps({
  embedded: { type: Boolean, default: false },
  listCollapsed: { type: Boolean, default: false }
})
const store = useMissionStore()
const standaloneCollapsed = ref(false)
const draft = ref('')
const previewSrc = ref('')
const msgsEl = ref(null)

// 输入区左下角三个工具面板（上传附件 / 技能 / 连接），互斥打开。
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
function toggleToolMenu(which) {
  const map = { attach: attachMenuOpen, skill: skillMenuOpen, connect: connectMenuOpen }
  const target = map[which]
  if (!target) return
  const willOpen = !target.value
  closeToolMenus()
  target.value = willOpen
}
// 点击工具面板与按钮之外的任意位置，关闭已打开的面板（含技能列表）。
function onDocClick(e) {
  if (!attachMenuOpen.value && !skillMenuOpen.value && !connectMenuOpen.value) return
  if (e.target?.closest?.('.gm-tool-menu, .gm-tools')) return
  closeToolMenus()
}
onMounted(() => document.addEventListener('click', onDocClick))
onUnmounted(() => document.removeEventListener('click', onDocClick))
const skills = [
  { id: 'grill-me', icon: '🔥', label: 'grill-me', desc: '深度需求访谈，层层追问厘清目标与约束' },
  { id: 'workflow', icon: '⚡', label: 'workflow', desc: '把群内共识交给工作流推进落地（/workflow -name 工作流ID -text "需求"）' },
  { id: 'skill-creator', icon: '◇', label: 'skill-creator', desc: '创建新技能或更新现有技能，扩展 agent 的专用知识、工作流与工具' },
  { id: 'frontend-design', icon: '🎨', label: 'frontend-design', desc: '生成有设计感、生产级的前端界面，避免千篇一律的 AI 风格' },
]
const filteredSkills = computed(() => {
  const q = skillQuery.value.trim().toLowerCase()
  return q ? skills.filter(s => s.label.toLowerCase().includes(q) || s.id.toLowerCase().includes(q)) : skills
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
  return skills.find((s) => s.id === id)?.icon || '⚡'
}
// 富文本技能编辑器：chip 嵌入光标位置，发送时提取结构化 skills。
const {
  editorRef, isComposing, getText: editorText, getSkills: editorSkills,
  insertChip, onEditorClick, clear: clearEditor, onInput, focusEnd, setText,
} = useSkillEditor(skillIcon)
function toggleSkill(id) {
  closeToolMenus()
  insertChip(id)
}
// 输入事件：先同步 draft（字数统计），再刷新 @ 提及检测。
function onEditorInputWrap() {
  draft.value = onInput()
  onDraftInput()
}

// 上传附件（data URL 存审计，零新增表/列）；图片/文件二选一，与主聊天一致。
const pendingImage = ref('')
const pendingFile = ref(null)
const imageInputRef = ref(null)
const fileInputRef = ref(null)
const MAX_ATTACH_BYTES = 2 * 1024 * 1024

function triggerImageUpload() { closeToolMenus(); imageInputRef.value?.click() }
function triggerFileUpload() { closeToolMenus(); fileInputRef.value?.click() }
function formatSize(n) {
  const size = Number(n) || 0
  return size < 1024 ? `${size} B` : size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB` : `${(size / 1024 / 1024).toFixed(1)} MB`
}
function formatTime(at) {
  if (!at) return ''
  // 消息 at 是 UTC 字符串（YYYY-MM-DD HH:mm:ss）或 ISO 串，先补时区再转本地。
  const raw = String(at)
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$/.test(raw)
    ? `${raw.replace(' ', 'T')}Z` : raw
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
function view(msg) {
  return answerView(msg && msg.text ? msg.text : '')
}
function readAsDataURL(file, done) {
  if (!file) return
  if (file.size > MAX_ATTACH_BYTES) { store.showToast?.('文件请小于 2MB'); return }
  const reader = new FileReader()
  reader.onload = () => {
    const url = String(reader.result || '')
    if (url.length > 4_000_000) { store.showToast?.('文件过大，请压缩后重试'); return }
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

// @ 提及下拉
const mentionOpen = ref(false)
const mentionQuery = ref('')
const mentionIndex = ref(0)
const mentionAnchor = ref(-1)   // 文本中 @ 的位置

const mentionCandidates = computed(() => {
  if (!group.value) return []
  const q = mentionQuery.value.toLowerCase()
  const list = [
    { id: '__all__', name: 'all', avatar: '📢', roleCode: '全体成员' },
    { id: '__main__', name: 'Mission', avatar: '🧭', roleCode: '主控' },
    ...group.value.members.map((m) => ({ ...m, roleCode: m.roleCode || '智能体' }))
  ]
  return list.filter((c) => !q || c.name.toLowerCase().includes(q) || (c.roleCode || '').toLowerCase().includes(q))
})

const group = computed(() => store.groupSessions.find((s) => s.id === store.currentGroupId) || null)

// 添加 agent 入群：候选来自智能体目录（后端注册表内置角色 + 自定义智能体）
const addOpen = ref(false)
const addQuery = ref('')
const addSelected = ref([])
const addCandidates = computed(() => {
  const q = addQuery.value.trim().toLowerCase()
  return (store.agentCatalog?.agents || []).filter((a) =>
    !q || `${a.name || ''} ${a.description || ''} ${a.category_label || ''}`.toLowerCase().includes(q)
  )
})
function isMember(id) { return !!group.value?.members?.some((m) => m.id === id) }
function openAddMember() {
  addQuery.value = ''
  addSelected.value = []
  addOpen.value = true
  if (!(store.agentCatalog?.agents || []).length) store.loadCatalogs()
}
function closeAddMember() { addOpen.value = false; addSelected.value = [] }
function toggleAdd(id) {
  if (isMember(id)) return
  const i = addSelected.value.indexOf(id)
  if (i >= 0) addSelected.value.splice(i, 1)
  else addSelected.value.push(id)
}
function confirmAdd() {
  store.addGroupMembers(addSelected.value.slice())
  closeAddMember()
}
function removeMember(m) {
  store.removeGroupMember(m.id)
  // 草稿里对该成员的 @ 一并清理，避免出现"@了已退群成员"的幽灵目标
  if (m.name) draft.value = draft.value.split(`@${m.name}`).join('').replace(/\s{2,}/g, ' ').trim()
}

// @ 目标完全以输入文本为准：匹配所有 `@成员名`，长名字优先并消费已匹配片段，
// 避免短名前缀误判；同一成员多次 @ 只回复一次。
function detectMentionsFromText(text) {
  if (!group.value || !text) return []
  const members = [...group.value.members]
    .filter((m) => m.name)
    .sort((a, b) => (b.name.length || 0) - (a.name.length || 0))
  // @all：唤起全体成员（Mission 不在 members 里，天然排除）；边界排除 @allen 这类名字前缀。
  if (/(^|[^\w])@all(?=$|[^\w])/.test(text)) return group.value.members.filter((m) => m.name)
  const consumed = []
  for (const m of members) {
    const token = `@${m.name}`
    let from = 0
    while (from < text.length) {
      const at = text.indexOf(token, from)
      if (at < 0) break
      const end = at + token.length
      // 该区间若已被更长的名字消费，则跳过（如 @pro 与 @product）
      if (!consumed.some(([s, e]) => s < end && at < e)) consumed.push([at, end])
      from = end
    }
  }
  const names = consumed
    .map(([start]) => {
      const slice = text.slice(start)
      return members.find((m) => slice.startsWith(`@${m.name}`))
    })
    .filter(Boolean)
  const seen = new Set()
  return names.filter((m) => (seen.has(m.id) ? false : (seen.add(m.id), true)))
    .sort((a, b) => {
      const ai = text.indexOf(`@${a.name}`)
      const bi = text.indexOf(`@${b.name}`)
      return ai - bi
    })
}
const mentionedAgents = computed(() => detectMentionsFromText(draft.value))
const mentionedAgent = computed(() => mentionedAgents.value[0] || null)
function isFailed(m) { return !!(m && (m.failed || /^\[发送失败\]/.test(String(m.text || '')))) }
const failedCount = computed(() => (group.value?.messages || []).filter(isFailed).length)
const typingName = computed(() => (
  mentionedAgents.value.length ? mentionedAgents.value.map((m) => m.name).join('、') : 'Mission'
))

// 把 draft 写回富文本 DOM 并把光标移到末尾（contenteditable 不响应 v-model）。
function applyDraftToEditor() {
  setText(draft.value)
  focusEnd()
}
// 点成员条：把 @名称 插入输入框末尾（不再用独立 chip 表示）。再次点击则移除。
function insertMention(m) {
  if (!m) return
  const token = `@${m.name} `
  if (draft.value.includes(token.trim())) {
    draft.value = draft.value.replace(token.trim(), '').replace(/\s{2,}/g, ' ').trim()
  } else {
    draft.value = `${draft.value}${draft.value && !/\s$/.test(draft.value) ? ' ' : ''}${token}`
  }
  applyDraftToEditor()
}
function toggleMention(m) { insertMention(m) }
function toggleMain() {
  // 点 Mission = 移除文本里所有 @成员名（回到 Mission 回答）
  if (!group.value) return
  for (const m of group.value.members) {
    if (m.name) draft.value = draft.value.split(`@${m.name}`).join('')
  }
  draft.value = draft.value.replace(/\s{2,}/g, ' ').trim()
  applyDraftToEditor()
}
function displayAgentName(name) {
  const s = String(name || '').trim()
  return s === '主 Agent（Mission）' || s === '主 Agent' || s === '主Agent' ? 'Mission' : s
}
function memberName(id) { return group.value?.members.find((m) => m.id === id)?.name || '' }
function memberAvatar(id) { return group.value?.members.find((m) => m.id === id)?.avatar || '' }

// 检测光标前的 @查询：仅在 @ 位于开头或空白之后时触发，避免邮箱误判。
function onDraftInput() {
  const text = draft.value
  // 取文本里最后一个 @ 到末尾的一段（群聊里 @ 通常在末尾输入）；不依赖光标位置，
  // 兼容 selectionStart 不可用的环境。要求 @ 后是纯查询词（无空白/嵌套 @）即可；
  // @ 前可以是任意字符（中文里「帮我看看@竞品」很常见，不能要求前面是空白）。
  const at = text.lastIndexOf('@')
  if (at < 0) { closeMention(); return }
  const q = text.slice(at + 1)
  if (/[\s@]/.test(q)) { closeMention(); return }
  mentionAnchor.value = at
  mentionQuery.value = q
  mentionIndex.value = 0
  mentionOpen.value = true
}
function closeMention() {
  mentionOpen.value = false
  mentionAnchor.value = -1
  mentionQuery.value = ''
}
function pickMention(c) {
  const at = mentionAnchor.value
  if (at < 0) return
  const beforePick = draft.value.slice(0, at)
  const after = ''   // @查询段在文本末尾，选中后整体替换
  draft.value = `${beforePick}@${c.name} ${after}`
  closeMention()
  applyDraftToEditor()
}
function onCompositionEnd(e) {
  isComposing.value = false
  // 组词完成后再用最终文本刷新 @ 检测（组词中的 @查询 可能是拼音）。
  onDraftInput(e)
}
function onKeydown(e) {
  // 输入法组词中按 Enter 是选字，不是发送；也不触发 @ 候选的键盘操作。
  if (isComposing.value || e.isComposing || e.keyCode === 229) return
  if (mentionOpen.value) {
    if (e.key === 'ArrowDown') { e.preventDefault(); mentionIndex.value = (mentionIndex.value + 1) % Math.max(1, mentionCandidates.value.length); return }
    if (e.key === 'ArrowUp') { e.preventDefault(); mentionIndex.value = (mentionIndex.value - 1 + mentionCandidates.value.length) % Math.max(1, mentionCandidates.value.length); return }
    if (e.key === 'Enter' || e.key === 'Tab') {
      e.preventDefault()
      const c = mentionCandidates.value[mentionIndex.value]
      if (c) pickMention(c)
      return
    }
    if (e.key === 'Escape') { e.preventDefault(); closeMention(); return }
  }
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
}

async function send() {
  // 以富文本 DOM 实时值为准：正文文本与结构化技能 chip 分别提取。
  let text = editorText()
  const chips = editorSkills()
  const attachments = pendingImage.value ? { image: pendingImage.value }
    : pendingFile.value ? { file: pendingFile.value } : null
  let skill = chips[0] || '' // 第一个 chip 作为主技能传给 agent
  // 兼容历史行首 /xxx 文本写法。
  const skillMatch = text.match(/^\/([\w-]+)\b\s*([\s\S]*)$/)
  if (skillMatch && skills.some((s) => s.id === skillMatch[1])) {
    if (!skill) skill = skillMatch[1]
    text = skillMatch[2].trim()
  }
  if ((!text && !attachments && !skill) || store.groupSending) return
  // 把技能名拼进正文：聊天记录可读，后端 detect_requested_skills 也能从文本识别。
  const skillText = chips.length ? `利用技能/${chips.join('、')} ` : ''
  const bodyText = `${skillText}${text}`.trim()
  const wfMatch = bodyText.match(/^\/workflow\s*([\s\S]*)$/)
  if (wfMatch) {
    const req = wfMatch[1].trim()
    if (!req) {
      const msg = '请在工作流技能旁填写要交给工作流的需求/共识'
      store.appendWorkflowChatMessages(group.value?.id, [
        { role: 'user', text: bodyText },
        { role: 'assistant', agentName: '工作流', text: msg }
      ])
      store.showToast(msg)
      closeMention(); closeToolMenus(); clearEditor(); draft.value = ''
      return
    }
    closeMention(); closeToolMenus(); clearEditor(); draft.value = ''
    pendingImage.value = ''; pendingFile.value = null
    await store.launchWorkflowFromChat(`/workflow ${req}`, { groupId: group.value?.id, skill })
    return
  }
  closeMention()
  closeToolMenus()
  // @ 目标也从同一份实时文本解析（支持多人）：store 会为每位被 @ 的成员各请求一次、各回一条。
  const mentions = detectMentionsFromText(bodyText)
  const agentId = mentions[0]?.id || ''
  const agentIds = mentions.map((m) => m.id)
  const message = bodyText || (attachments?.image ? '[图片]' : attachments?.file ? '[文件]' : '')
  clearEditor(); draft.value = ''
  pendingImage.value = ''
  pendingFile.value = null
  // store 在首个 await 之前已同步 push 用户消息：此处先发起请求，等 DOM 渲染后立即滚动，
  // 让用户发出的内容马上可见，不必等 LLM 回复完成（每条回复到达后再滚一次）。
  const sending = store.sendGroupMessage(message, agentId, attachments, agentIds, skill)
  await nextTick()
  scrollBottom()
  await sending
  await nextTick()
  scrollBottom()
}
function scrollBottom() {
  const el = msgsEl.value
  if (el) el.scrollTop = el.scrollHeight
}
// post-flush：等新消息 DOM 真正渲染完再滚，否则 scrollHeight 还是旧值、滚不到底部。
watch(() => group.value?.messages?.length, scrollBottom, { flush: 'post' })
// "正在输入"气泡出现/消失也会改变高度，同样需要跟随滚动。
watch(() => store.groupSending, () => nextTick(scrollBottom))
watch(() => store.currentGroupId, () => {
  draft.value = ''; clearEditor(); closeMention(); closeToolMenus()
  pendingImage.value = ''; pendingFile.value = null
  nextTick(scrollBottom)
})
</script>

<style scoped>
.group-view { position: relative; display: flex; height: 100vh; min-height: 480px; box-sizing: border-box; padding: var(--s3); gap: var(--s3); }
.group-view.is-embedded { height: 100%; min-height: 0; padding: 0; gap: 0; }
.group-list { width: 250px; flex: 0 0 250px; display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-sm); overflow: hidden; }
.group-list.collapsed { width: 0; flex-basis: 0; overflow: hidden; border: none; }
.gl-head { display: flex; align-items: center; justify-content: space-between; padding: var(--s3); border-bottom: 1px solid var(--line); font-size: var(--fs-13); font-weight: 700; color: var(--ink); }
.gl-head-actions { display: flex; align-items: center; gap: 6px; }
.gl-new { border: none; background: var(--chat-brand, #8DB89E); color: #fff; width: 24px; height: 24px; border-radius: 50%; cursor: pointer; font-size: 16px; line-height: 1; }
.gl-collapse, .gl-expand {
  width: 24px; height: 24px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  border: 1px solid var(--line); background: var(--surface); box-shadow: var(--sh-sm);
  color: var(--muted); cursor: pointer; font-size: 16px; line-height: 1; padding: 0;
}
.gl-collapse:hover, .gl-expand:hover { color: var(--chat-brand-strong, #6F9C82); }
.gl-expand { position: absolute; top: calc(var(--s3) + 8px); left: calc(var(--s3) + 4px); z-index: 2; }
.group-main.with-list-expand { margin-left: 28px; }
.gl-empty { padding: var(--s4); text-align: center; color: var(--muted); font-size: var(--fs-11); line-height: 1.7; }
.gl-items { list-style: none; margin: 0; padding: 0; overflow: auto; }
.gl-item { padding: var(--s3); border-bottom: 1px solid var(--line); cursor: pointer; }
.gl-item.active { background: var(--paper-2, #F3EFE9); }
.gl-item:hover { background: var(--paper-2, #F3EFE9); }
.gl-item-top { display: flex; align-items: center; gap: 6px; }
.gl-avatar { width: 28px; height: 28px; border-radius: 8px; background: var(--paper-2, #F3EFE9); display: inline-flex; align-items: center; justify-content: center; }
.gl-name { font-size: var(--fs-12); color: var(--ink); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gl-del { margin-left: auto; border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 16px; }
.gl-preview { margin-top: 4px; font-size: var(--fs-10); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.group-main { flex: 1; display: flex; flex-direction: column; min-width: 0; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-sm); overflow: hidden; }
.gm-empty { margin: auto; color: var(--muted); font-size: var(--fs-12); }
.gm-head { display: flex; align-items: center; justify-content: space-between; padding: var(--s3); border-bottom: 1px solid var(--line); }
.gm-head b { font-size: var(--fs-13); color: var(--ink); }
.gm-member-count { font-size: var(--fs-10); color: var(--muted); margin-left: 8px; }
.gm-retry-all { font-size: var(--fs-11); color: var(--bad); background: transparent; border: 1px solid var(--bad-line); border-radius: var(--r-sm); padding: 3px 10px; cursor: pointer; }
.gm-retry-all:hover:not(:disabled) { background: var(--bad-bg); }
.gm-retry-all:disabled { opacity: .5; cursor: not-allowed; }
.gm-members { display: flex; align-items: flex-start; gap: 6px; padding: var(--s2) var(--s3); border-bottom: 1px solid var(--line); overflow-x: auto; }
.gm-member-wrap { position: relative; flex: 0 0 auto; }
.gm-member-del {
  position: absolute; top: -2px; right: -2px; width: 16px; height: 16px; padding: 0;
  border: none; border-radius: 50%; background: var(--bad, #F56C6C); color: #fff;
  font-size: 11px; line-height: 16px; text-align: center; cursor: pointer;
  opacity: 0; transition: opacity .15s;
}
.gm-member-wrap:hover .gm-member-del, .gm-member-del:focus { opacity: 1; }
.gm-add-member {
  flex: 0 0 auto; align-self: center; padding: 6px 10px; white-space: nowrap;
  border: 1px dashed var(--chat-brand, #8DB89E); border-radius: 999px;
  background: transparent; color: var(--chat-brand-strong, #6F9C82);
  font-size: var(--fs-11); font-family: var(--sans); cursor: pointer;
}
.gm-add-member:hover { background: var(--paper-2, #F3EFE9); }
.gm-member { flex: 0 0 auto; display: flex; flex-direction: column; align-items: center; gap: 2px; width: 52px; padding: 4px; border: 1px solid transparent; border-radius: 8px; background: transparent; cursor: pointer; }
.gm-member:hover { background: var(--paper-2, #F3EFE9); }
.gm-member.mentioned { border-color: var(--chat-brand, #8DB89E); background: var(--paper-2, #F3EFE9); }
.gm-member span { font-size: 18px; }
.gm-member small { font-size: var(--fs-10); color: var(--muted); max-width: 48px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gm-messages { flex: 1; overflow: auto; padding: var(--s3); background: var(--chat-bg, var(--paper-2, #F3EFE9)); }
.gm-hint { text-align: center; color: var(--muted); font-size: var(--fs-11); margin: var(--s4) 0; }
.gm-msg { display: flex; gap: 8px; margin-bottom: var(--s3); align-items: flex-start; }
.gm-msg.is-user { flex-direction: row-reverse; }
.gm-msg-avatar { width: 30px; height: 30px; flex: 0 0 30px; border-radius: 50%; background: var(--surface); display: flex; align-items: center; justify-content: center; font-size: 16px; }
.gm-msg-body { max-width: calc(100% - 40px); }
.gm-msg-meta { font-size: var(--fs-10); color: var(--muted); margin-bottom: 3px; display: flex; align-items: baseline; gap: 6px; }
.gm-msg.is-user .gm-msg-meta { justify-content: flex-end; }
.gm-msg-time { font-size: var(--fs-10); color: var(--muted); opacity: .75; font-variant-numeric: tabular-nums; }
.gm-bubble { padding: 8px 12px; border-radius: 10px; background: var(--surface); color: var(--ink); font-size: var(--fs-12); line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.gm-msg.is-user .gm-bubble { background: var(--chat-brand, #8DB89E); color: #fff; }
.gm-bubble.is-failed { border: 1px solid var(--bad-line); background: var(--bad-bg); color: var(--bad); }
.gm-retry-one { display: inline-block; margin-left: 8px; padding: 1px 8px; font-size: var(--fs-10); color: var(--bad); background: transparent; border: 1px solid var(--bad-line); border-radius: var(--r-sm); cursor: pointer; }
.gm-retry-one:hover:not(:disabled) { background: var(--surface); }
.gm-retry-one:disabled { opacity: .5; cursor: not-allowed; }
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
.md-h { margin: var(--s2) 0 var(--s1); font-size: var(--fs-12); font-weight: var(--fw-700); }
.md-p { margin: var(--s1) 0; }
.md-hr { border: none; border-top: 1px solid var(--line); margin: var(--s2) 0; }
.md-list { margin: var(--s1) 0; padding-left: 18px; }
.md-table { width: 100%; border-collapse: collapse; margin: var(--s2) 0; border: 1px solid var(--line); }
.md-table th, .md-table td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line); }
.md-table th { background: var(--surface); font-weight: var(--fw-700); }
.is-bold { font-weight: var(--fw-700); }
.gm-msg-image { display: block; max-width: 240px; max-height: 200px; border-radius: 8px; margin-top: 6px; object-fit: cover; }
.gm-msg-file { display: inline-flex; align-items: center; gap: 4px; margin-top: 6px; padding: 5px 10px; border-radius: 8px; background: rgba(255,255,255,.7); color: inherit; text-decoration: none; word-break: break-all; }
.gm-msg:not(.is-user) .gm-msg-file { background: var(--paper-2); color: var(--chat-brand-strong, #6F9C82); }
.gm-msg-file small { opacity: .7; }
.gm-compose { border-top: 1px solid var(--line); padding: var(--s3) var(--s4) var(--s4); background: var(--surface); position: relative; }
/* 附件预览 */
.gm-attach-preview { display: flex; flex-wrap: wrap; gap: var(--s2); max-width: 900px; margin: 0 auto var(--s2); }
.gm-preview-thumb { position: relative; }
.gm-preview-thumb img { width: 64px; height: 64px; object-fit: cover; border-radius: 8px; border: 1px solid var(--line); }
.gm-preview-file { display: inline-flex; align-items: center; gap: 6px; padding: 8px 30px 8px 10px; position: relative; border: 1px solid var(--line); border-radius: 8px; background: var(--paper-2); color: var(--ink); font-size: var(--fs-11); max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gm-preview-file small { color: var(--muted); }
.gm-preview-remove { position: absolute; top: -6px; right: -6px; width: 18px; height: 18px; padding: 0; border: none; border-radius: 50%; background: var(--bad, #F56C6C); color: #fff; font-size: 13px; line-height: 18px; cursor: pointer; text-align: center; }
/* 输入区左下角三个工具按钮的弹出面板（上传 / 技能 / 连接） */
.gm-tool-menu { position: absolute; bottom: calc(100% + 6px); left: var(--s4); z-index: 20; display: flex; flex-direction: column; min-width: 180px; max-width: 280px; padding: 4px; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; box-shadow: 0 -8px 24px rgba(0,0,0,.1); }
.gam-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding: 6px 10px; font-size: var(--fs-12); font-weight: 700; color: var(--ink); }
.gam-head small { font-size: var(--fs-10); font-weight: 400; color: var(--muted); }
.gam-search { width: calc(100% - 16px); margin: 2px 8px 6px; padding: 5px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--ink); font-family: var(--sans); font-size: var(--fs-12); outline: none; }
.gam-search:focus { border-color: var(--chat-brand-strong, #6F9C82); }
.gam-empty { padding: 8px 10px; font-size: var(--fs-11, 11px); color: var(--muted); }
.gam-item { display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 10px; border: none; border-radius: 6px; background: transparent; color: var(--ink); font-family: var(--sans); font-size: var(--fs-12); cursor: pointer; text-align: left; }
.gam-item:hover { background: var(--paper-2); }
.gam-item > span:first-child { font-size: 16px; }
.gam-item-body { display: flex; flex-direction: column; min-width: 0; }
.gam-item-body b { font-size: var(--fs-12); font-weight: 600; }
.gam-item-body small { font-size: var(--fs-10); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gam-static { display: flex; align-items: center; gap: 8px; padding: 8px 10px; }
.gam-static > span:first-child { font-size: 16px; }
.gam-static em { flex: 0 0 auto; margin-left: auto; font-size: var(--fs-10); font-style: normal; color: var(--chat-brand-strong, #6F9C82); }
.hidden-file { display: none; }
/* 输入区布局对齐 AI 助手页 AgentChat.vue */
.input-wrap {
  position: relative; max-width: 900px; margin: 0 auto;
  display: flex; flex-direction: column; gap: var(--s2);
  padding: var(--s3);
  background: var(--paper-2); border: 1px solid var(--line); border-radius: var(--r-lg);
  transition: border-color .2s, box-shadow .2s;
}
.input-wrap:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px var(--focus-ring-wash); }
/* 第一行：放大的输入区 */
.gm-input {
  width: 100%; box-sizing: border-box; min-height: 84px; max-height: 200px; overflow-y: auto;
  background: transparent; color: var(--ink); border: none; outline: none;
  font-family: var(--sans); font-size: var(--fs-13); line-height: 1.6; padding: 4px 2px;
  white-space: pre-wrap; word-break: break-word;
}
.gm-input:empty::before { content: attr(data-placeholder); color: var(--muted); pointer-events: none; }
/* 技能 chip 由 document.createElement 动态插入，没有 scoped 的 data-v 属性，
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
/* 技能菜单选中态 */
.gam-active { background: var(--paper-2); }
.gam-active-mark { margin-left: auto; padding: 1px 6px; border-radius: var(--r-full); background: var(--chat-brand, #8DB89E); color: #fff; font-size: var(--fs-10); font-style: normal; }
/* 第二行：功能按钮与发送 */
.gm-input-actions { display: flex; align-items: center; justify-content: space-between; }
.gm-input-actions-right { display: flex; align-items: center; gap: var(--s3); }
/* 三个工具按钮横排：上传（绿色实心）/ 技能 / 连接 */
.gm-tools { flex: 0 0 auto; display: flex; align-items: center; gap: 4px; }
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
.send-btn {
  flex: 0 0 auto; width: 36px; height: 36px; border: none; border-radius: var(--r-full);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  background: var(--chat-send, var(--accent)); color: #fff;
}
.send-btn:hover { filter: brightness(1.05); }
.send-btn:disabled { opacity: .45; cursor: not-allowed; }
/* @ 提及候选菜单（输入框上方弹出，宽度与输入框对齐） */
.mention-menu {
  position: absolute; bottom: calc(100% + 8px); left: 0; right: 0; z-index: 20;
  max-height: 260px; overflow: auto; box-sizing: border-box;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
  box-shadow: 0 -8px 24px rgba(0,0,0,.1); padding: 4px;
}
.mm-head { display: flex; justify-content: space-between; align-items: center; padding: 6px 8px; font-size: var(--fs-10); color: var(--muted); border-bottom: 1px solid var(--line); }
.mm-head small { font-size: var(--fs-10); opacity: .8; }
.mm-item { display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 8px; border: none; border-radius: 6px; background: transparent; cursor: pointer; text-align: left; font-family: var(--sans); }
.mm-item:hover, .mm-item.active { background: var(--paper-2, #F3EFE9); }
.mm-avatar { width: 26px; height: 26px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; background: var(--paper-2, #F3EFE9); font-size: 15px; }
.mm-name { font-size: var(--fs-12); color: var(--ink); font-weight: 600; }
.mm-role { margin-left: auto; font-size: var(--fs-10); color: var(--muted); }
.mm-empty { padding: 12px; text-align: center; font-size: var(--fs-11); color: var(--muted); }
/* 添加 agent 入群弹窗 */
.gm-modal-mask { position: fixed; inset: 0; z-index: 90; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.35); }
.gm-modal {
  width: min(520px, calc(100% - 40px)); max-height: 86vh; box-sizing: border-box;
  display: flex; flex-direction: column; padding: var(--s4);
  border-radius: var(--r-md, 10px); background: var(--surface); box-shadow: 0 16px 48px rgba(0,0,0,.2);
}
.gm-modal-title { font-size: var(--fs-14); font-weight: 700; color: var(--ink); margin-bottom: var(--s3); }
.gm-modal-search {
  padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px;
  font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: var(--surface);
}
.gm-modal-search:focus { outline: none; border-color: var(--chat-brand); }
.gm-modal-note { margin: var(--s2) 0; font-size: var(--fs-10); color: var(--muted); line-height: 1.5; }
.gm-pick-list { display: flex; flex-direction: column; gap: 6px; overflow: auto; min-height: 60px; max-height: 46vh; }
.gm-pick-item {
  display: flex; align-items: center; gap: var(--s2); width: 100%; padding: 8px 10px;
  border: 1px solid var(--line); border-radius: 8px; background: var(--surface);
  text-align: left; cursor: pointer; font-family: var(--sans);
}
.gm-pick-item:hover:not(:disabled), .gm-pick-item.picked { border-color: var(--chat-brand); background: var(--paper-2); }
.gm-pick-item:disabled { cursor: default; opacity: .6; }
.gp-avatar { flex: 0 0 auto; width: 28px; height: 28px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; background: var(--paper-2, #F3EFE9); font-size: 16px; }
.gp-info { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.gp-info b { font-size: var(--fs-12); color: var(--ink); }
.gp-info small { font-size: var(--fs-10); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gp-state { flex: 0 0 auto; font-size: var(--fs-10); color: var(--chat-brand-strong, #6F9C82); }
.gm-modal-empty { padding: 20px; text-align: center; font-size: var(--fs-11); color: var(--muted); }
.gm-modal-actions { display: flex; align-items: center; justify-content: flex-end; gap: var(--s2); margin-top: var(--s3); }
.gm-modal-count { margin-right: auto; font-size: var(--fs-10); color: var(--muted); }
.gm-modal-btn { padding: 6px 14px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--ink); font-size: var(--fs-11); font-family: var(--sans); cursor: pointer; }
.gm-modal-btn.is-primary { border-color: var(--chat-brand, #8DB89E); background: var(--chat-brand, #8DB89E); color: #fff; }
.gm-modal-btn.is-primary:disabled { opacity: .45; cursor: not-allowed; }
/* 图片放大预览：与单聊窗口一致 */
.gm-msg-image { cursor: zoom-in; }
.gm-image-modal { position: fixed; inset: 0; z-index: 50; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.7); }
.gm-image-modal img { max-width: 86vw; max-height: 86vh; border-radius: var(--r-md); }
.gm-image-modal-close { position: absolute; top: 24px; right: 32px; border: none; background: transparent; color: #fff; font-size: 28px; cursor: pointer; }
</style>
