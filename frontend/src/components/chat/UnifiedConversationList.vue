<template>
  <aside class="conv-shell" :class="{ collapsed: isCollapsed }" aria-label="会话列表">
    <template v-if="!isCollapsed">
      <header class="conv-head">
        <span class="conv-title">会话</span>
        <button type="button" class="conv-memory" title="全局记忆（跨会话偏好/术语/历史决策）" @click="openMemory">🧠</button>
        <button type="button" class="conv-new" title="新建对话" @click="onNew">＋</button>
        <button type="button" class="conv-collapse" title="收起会话列表" @click="setCollapsed(true)">‹</button>
      </header>

      <div class="conv-scroll">
        <div v-for="item in items" :key="item.key" class="conv-row" :class="{ active: item.active }" @click="openItem(item)">
          <span class="conv-avatar" :class="item.kind">{{ avatarText(item) }}</span>
          <div class="conv-body">
            <div class="conv-line1">
              <span class="conv-name" :title="item.kind === 'assistant' ? '双击可重命名' : item.name" @dblclick.stop="openRename(item)">{{ item.name }}</span>
              <time class="conv-date">{{ formatDate(item.at) }}</time>
            </div>
            <div class="conv-preview">{{ item.active && store.chatLoading && item.kind === 'assistant' ? '正在回复...' : (item.preview || '你们已经是好友了') }}</div>
          </div>
          <div class="conv-actions">
            <button v-if="item.kind === 'assistant'" type="button" class="conv-rename" title="重命名会话" @click.stop="openRename(item)">✎</button>
            <button type="button" class="conv-del" title="删除会话" @click.stop="confirmDelete(item)">×</button>
          </div>
        </div>
        <div v-if="!items.length" class="conv-empty">还没有会话，点 ＋ 新建</div>
      </div>
    </template>

    <div v-if="renameFor" class="conv-mask" @click.self="closeRename">
      <div class="conv-dialog">
        <div class="conv-dialog-title">重命名会话</div>
        <input
          ref="renameInput" v-model="renameDraft" class="rename-input" maxlength="40"
          placeholder="请输入会话名称" @keyup.enter="confirmRename"
        />
        <div class="conv-dialog-actions">
          <button type="button" class="dialog-cancel" @click="closeRename">取消</button>
          <button type="button" class="dialog-primary" :disabled="!renameDraft.trim()" @click="confirmRename">确定</button>
        </div>
      </div>
    </div>

    <div v-if="pendingDelete" class="conv-mask" @click.self="pendingDelete = null">
      <div class="conv-dialog">
        <div class="conv-dialog-title">删除会话</div>
        <div class="conv-dialog-text">删除后该会话的聊天记录将清空，无法恢复。</div>
        <div class="conv-dialog-actions">
          <button type="button" class="dialog-cancel" @click="pendingDelete = null">取消</button>
          <button type="button" class="dialog-danger" @click="doDelete">删除</button>
        </div>
      </div>
    </div>

    <div v-if="memoryOpen" class="conv-mask" @click.self="closeMemory">
      <div class="conv-dialog memory-dialog">
        <div class="conv-dialog-title">全局记忆 <span class="memory-version">v{{ store.globalMemory?.version || 0 }}</span></div>
        <div class="conv-dialog-text memory-hint">跨会话长期记忆：写入偏好、术语、历史决策摘要，AI 在普通聊天与智能体问答时自动参考。保存会追加新版本，不覆盖历史。</div>
        <textarea
          v-model="memoryDraft" class="memory-input" maxlength="4000" rows="10"
          placeholder="例如：我们团队把「北极星指标」定义为周留存；预算沟通一律用人民币；用户身份：Joe，负责 Mission 项目。"
        ></textarea>
        <div class="memory-count">{{ memoryDraft.length }} / 4000</div>
        <div v-if="store.globalMemoryError" class="memory-error" role="alert">{{ store.globalMemoryError }}</div>
        <div class="conv-dialog-actions">
          <button type="button" class="dialog-cancel" @click="closeMemory">取消</button>
          <button type="button" class="dialog-primary" :disabled="memorySaving" @click.stop="saveMemory">{{ memorySaving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useMissionStore } from '@/stores/mission.js'

const props = defineProps({
  collapsed: { type: Boolean, default: false }
})
const emit = defineEmits(['update:collapsed', 'new', 'switch'])
const store = useMissionStore()
const isCollapsed = ref(props.collapsed)
watch(() => props.collapsed, (v) => { isCollapsed.value = v })

onMounted(() => {
  if (!store.groupSessions.length) store.loadGroupSessions?.()
  if (!store.aiSessions.length) store.loadChatSessions?.()
})

function setCollapsed(v) {
  isCollapsed.value = v
  emit('update:collapsed', v)
}

const items = computed(() => {
  const assistants = (Array.isArray(store.aiSessions) ? store.aiSessions : []).map((s) => ({
    key: `a:${s.id}`, kind: 'assistant', id: s.id, name: s.name || '新对话',
    preview: s.preview || '', at: s.updatedAt || s.createdAt || 0,
    active: s.id === store.currentChatSessionId
  }))
  const groups = (Array.isArray(store.groupSessions) ? store.groupSessions : []).map((g) => ({
    key: `g:${g.id}`, kind: 'group', id: g.id, name: g.teamName || '群聊',
    preview: g.preview || '', at: g.updatedAt || g.createdAt || 0,
    active: g.id === store.currentGroupId
  }))
  return [...assistants, ...groups].sort((a, b) => (b.at || 0) - (a.at || 0))
})

function avatarText(item) {
  if (item.kind === 'group') return '👥'
  return (item.name || 'A').trim().slice(0, 1).toUpperCase()
}
function formatDate(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return ''
  const now = new Date()
  if (d.toDateString() === now.toDateString()) {
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  }
  return `${d.getMonth() + 1}/${String(d.getDate()).padStart(2, '0')}/${String(d.getFullYear()).slice(2)}`
}

function openItem(item) {
  if (item.kind === 'group') {
    store.setChatScope('group')
    store.switchGroup(item.id)
  } else {
    store.setChatScope('assistant')
    store.switchChatSession(item.id)
  }
  emit('switch', item)
}
function onNew() {
  store.setChatScope('assistant')
  store.newChatSession()
  emit('new')
}

const renameFor = ref(null)
const renameDraft = ref('')
const renameInput = ref(null)
function openRename(item) {
  if (item.kind !== 'assistant') return
  renameFor.value = item.id
  renameDraft.value = item.name || ''
  nextTick(() => renameInput.value?.select?.())
}
function closeRename() { renameFor.value = null }
function confirmRename() {
  const name = String(renameDraft.value || '').trim()
  if (!name) { store.showToast?.('名称不能为空'); return }
  if (renameFor.value) store.renameChatSession(renameFor.value, name)
  closeRename()
}

const pendingDelete = ref(null)
function confirmDelete(item) { pendingDelete.value = item }
function doDelete() {
  const item = pendingDelete.value
  if (!item) return
  try {
    if (item.kind === 'group') store.deleteGroup(item.id)
    else store.deleteChatSession(item.id)
  } catch (e) { store.showToast?.(e?.message || '删除会话失败') }
  pendingDelete.value = null
}

// 全局记忆：与旧 ConversationList 保持一致，读写走 store → /memory。
const memoryOpen = ref(false)
const memoryDraft = ref('')
const memorySaving = ref(false)
function openMemory() {
  memoryDraft.value = store.globalMemory?.text || ''
  memoryOpen.value = true
  store.loadGlobalMemory?.().then(() => {
    if (memoryOpen.value) memoryDraft.value = store.globalMemory?.text || ''
  })
}
function closeMemory() { memoryOpen.value = false }
async function saveMemory() {
  if (memorySaving.value) return
  memorySaving.value = true
  const ok = await store.saveGlobalMemory(memoryDraft.value)
  memorySaving.value = false
  if (ok) {
    memoryOpen.value = false
    store.showToast?.('全局记忆已保存', 'success')
  }
}
</script>

<style scoped>
.conv-shell {
  --conv-brand: #8DB89E;
  --conv-strong: #6F9C82;
  --conv-line: #E6EAF0;
  position: relative;
  width: 268px; flex: 0 0 268px;
  display: flex; flex-direction: column;
  background: #fff; border-right: 1px solid var(--conv-line);
}
.conv-shell.collapsed { width: 0; flex-basis: 0; overflow: visible; border-right: none; }
.conv-head { display: flex; align-items: center; gap: 6px; padding: 14px 10px 10px; border-bottom: 1px solid var(--conv-line); }
.conv-title { flex: 1; font-size: 13px; font-weight: 700; color: var(--ink); padding-left: 4px; }
.conv-new, .conv-collapse {
  width: 28px; height: 28px; flex: 0 0 auto; display: flex; align-items: center; justify-content: center;
  border-radius: 50%; border: none; background: #EAF5EF; color: var(--conv-strong);
  cursor: pointer; font-size: 18px; line-height: 1; padding: 0;
}
.conv-collapse { background: #fff; border: 1px solid var(--conv-line); font-size: 16px; }
.conv-new:hover { background: #DCEEE4; }
.conv-scroll { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; }
.conv-row {
  position: relative; display: flex; align-items: center; gap: 10px;
  margin: 2px 8px; padding: 10px; border-radius: 9px; cursor: pointer;
  transition: background .15s ease;
}
.conv-row:hover { background: #F6F9F7; }
.conv-row.active { background: #EAF5EF; }
.conv-avatar {
  width: 34px; height: 34px; flex: 0 0 34px; display: flex; align-items: center; justify-content: center;
  border-radius: 50%; background: #F0DFC4; color: #7A5C33; font-size: 13px; font-weight: 700;
}
.conv-avatar.group { background: #E4EEF7; font-size: 16px; }
.conv-body { flex: 1; min-width: 0; }
.conv-line1 { display: flex; align-items: baseline; gap: 6px; }
.conv-name { flex: 1; min-width: 0; font-size: 12px; font-weight: 700; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv-date { flex: 0 0 auto; font-size: 10px; color: var(--muted); }
.conv-preview { margin-top: 3px; font-size: 11px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv-actions { flex: 0 0 auto; display: flex; align-items: center; gap: 2px; }
.conv-rename, .conv-del {
  flex: 0 0 auto; width: 20px; height: 20px; border: none; border-radius: 5px;
  background: transparent; color: var(--muted); cursor: pointer; line-height: 1; padding: 0;
}
.conv-del { font-size: 16px; }
.conv-del:hover { background: #FBE9E9; color: #D45454; }
.conv-rename { font-size: 13px; opacity: 0; transition: opacity .15s ease; }
.conv-row:hover .conv-rename, .conv-row.active .conv-rename { opacity: 1; }
.conv-rename:hover { background: #EAF5EF; color: var(--conv-strong); }
.rename-input {
  width: 100%; box-sizing: border-box; margin-top: 12px; padding: 8px 10px;
  border: 1px solid var(--conv-line); border-radius: 8px; background: #FCFDFC; color: var(--ink);
  font-family: var(--sans); font-size: 13px; line-height: 1.5;
}
.rename-input:focus { outline: none; border-color: var(--conv-strong); }
.conv-empty { padding: 32px 14px; text-align: center; color: var(--muted); font-size: 11px; }
.conv-mask {
  position: absolute; inset: 0; z-index: 20; display: flex; align-items: center; justify-content: center;
  background: rgba(20, 30, 28, .32);
}
.conv-dialog {
  width: min(300px, calc(100% - 32px)); padding: 18px; background: #fff;
  border-radius: 10px; box-shadow: var(--sh-md, 0 8px 24px rgba(0,0,0,.15));
}
.conv-dialog-title { font-size: 14px; font-weight: 700; color: var(--ink); }
.conv-dialog-text { margin-top: 8px; font-size: 12px; line-height: 1.6; color: var(--muted); }
.conv-dialog-actions { margin-top: 16px; display: flex; justify-content: flex-end; gap: 8px; }
.conv-dialog-actions button { padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; font-family: var(--sans); }
.dialog-cancel { border: 1px solid var(--line); background: #fff; color: var(--ink); }
.dialog-danger { border: none; background: #E26B6B; color: #fff; }
.dialog-primary { border: none; background: var(--conv-strong); color: #fff; }
.dialog-primary:disabled { opacity: .5; cursor: not-allowed; }

.conv-memory {
  width: 28px; height: 28px; flex: 0 0 auto; display: flex; align-items: center; justify-content: center;
  border-radius: 50%; border: none; background: transparent; cursor: pointer; font-size: 14px; line-height: 1; padding: 0;
}
.conv-memory:hover { background: #F0F4F2; }
.memory-dialog { width: min(420px, calc(100% - 32px)); }
.memory-version { font-size: 11px; font-weight: 400; color: var(--muted); }
.memory-hint { line-height: 1.6; }
.memory-input {
  width: 100%; box-sizing: border-box; margin-top: 12px; padding: 10px; resize: vertical;
  border: 1px solid var(--conv-line); border-radius: 8px; background: #FCFDFC; color: var(--ink);
  font-family: var(--sans); font-size: 12px; line-height: 1.6;
}
.memory-input:focus { outline: none; border-color: var(--conv-strong); }
.memory-count { margin-top: 4px; text-align: right; font-size: 10px; color: var(--muted); }
.memory-error { margin-top: 8px; font-size: 11px; color: #D45454; }
</style>
