<template>
  <div class="conversation-shell">
    <aside
      class="conversation-list"
      :class="[kind === 'assistant' ? 'session-list' : 'group-list', { collapsed: isCollapsed }]"
    >
      <header :class="kind === 'assistant' ? 'session-head' : 'gl-head'">
        <template v-if="!isCollapsed">
          <template v-if="kind === 'assistant'">
            <span class="session-title">会话列表</span>
            <button type="button" class="session-memory" title="全局记忆（跨议题偏好/术语/历史决策）" @click="openMemory">🧠</button>
            <button type="button" class="session-new" title="新建对话" @click="newSession">＋ 新建</button>
            <button type="button" class="session-collapse" title="收起侧边栏" @click="setCollapsed(true)">‹</button>
          </template>
          <template v-else>
            <span>群聊</span>
            <div class="gl-head-actions">
              <button type="button" class="gl-new" title="从团队新建群聊" @click="emit('new')">＋</button>
              <button type="button" class="gl-collapse" title="收起群聊列表" @click="setCollapsed(true)">‹</button>
            </div>
          </template>
        </template>
      </header>

      <template v-if="!isCollapsed">
        <div v-if="kind === 'assistant'" class="session-scroll">
          <div v-for="s in sortedSessions" :key="s.id" class="session-swipe">
            <button type="button" class="session-delete" aria-label="删除会话" @click="confirmDelete(s.id)">删除</button>
            <div
              class="session-item"
              :class="{ active: s.id === store.currentChatSessionId, swiping: swipeId === s.id || openId === s.id }"
              :style="itemStyle(s.id)"
              @pointerdown="onSwipeStart($event, s.id)"
              @pointermove="onSwipeMove($event, s.id)"
              @pointerup="onSwipeEnd($event, s.id)"
              @pointercancel="onSwipeEnd($event, s.id)"
              @click="onItemClick(s.id)"
            >
              <div class="session-body">
                <div class="session-name">
                  <span class="session-name-text">{{ s.name }}</span>
                  <span v-if="s.pinned" class="pin-icon" title="已置顶">📌</span>
                </div>
                <div class="session-preview">
                  {{ s.id === store.currentChatSessionId && store.chatLoading ? '正在回复...' : (s.preview || '开始你的第一句提问…') }}
                </div>
              </div>
              <button type="button" class="session-more" aria-label="会话设置" @click.stop="openMenu($event, s.id)">···</button>
            </div>
          </div>
        </div>
        <template v-else>
          <div v-if="!store.groupSessions.length" class="gl-empty">还没有群聊<br />去「AI 团队」创建一个</div>
          <ul v-else class="gl-items">
            <li
              v-for="g in store.groupSessions" :key="g.id"
              class="gl-item" :class="{ active: g.id === store.currentGroupId }"
              @click="switchGroup(g.id)"
            >
              <div class="gl-item-top">
                <span class="gl-avatar">👥</span>
                <span class="gl-name">{{ g.teamName }}</span>
                <button v-if="!isDingtalkGroup(g)" type="button" class="gl-del" title="删除群聊" @click.stop="store.deleteGroup(g.id)">×</button>
              </div>
              <div class="gl-preview">{{ g.preview || '开始聊天吧' }}</div>
            </li>
          </ul>
        </template>
        <div v-if="kind === 'assistant'" class="session-foot">左滑会话可删除 · ⋯ 可重命名/置顶</div>
      </template>
    </aside>

    <button
      v-if="isCollapsed"
      type="button"
      :class="kind === 'assistant' ? 'session-expand' : 'gl-expand'"
      :title="kind === 'assistant' ? '展开侧边栏' : '展开群聊列表'"
      @click="setCollapsed(false)"
    >›</button>

    <div v-if="kind === 'assistant' && menuFor" class="session-menu-backdrop" @click="menuFor = null">
      <div class="session-menu" :style="menuStyle" @click.stop>
        <button type="button" @click="menuRename"><span class="menu-ico">✎</span> 重命名</button>
        <button type="button" @click="menuPin"><span class="menu-ico">{{ menuPinned ? '⇩' : '↑' }}</span> {{ menuPinned ? '取消置顶' : '置顶' }}</button>
        <button type="button" class="menu-danger" @click="menuDelete"><span class="menu-ico">🗑</span> 删除</button>
      </div>
    </div>

    <div v-if="kind === 'assistant' && renameFor" class="confirm-mask" @click.self="renameFor = null">
      <div class="confirm-box">
        <div class="confirm-title">重命名会话</div>
        <input
          v-model="renameValue" class="rename-input" maxlength="40"
          placeholder="请输入会话名称" @keyup.enter="confirmRename"
        />
        <div class="confirm-actions">
          <button type="button" class="confirm-cancel" @click="renameFor = null">取消</button>
          <button type="button" class="confirm-ok rename-ok" @click="confirmRename">确定</button>
        </div>
      </div>
    </div>

    <div v-if="kind === 'assistant' && pendingDelete" class="confirm-mask" @click.self="cancelDelete">
      <div class="confirm-box">
        <div class="confirm-title">删除会话</div>
        <div class="confirm-text">删除后该会话的聊天记录将清空，无法恢复。</div>
        <div class="confirm-actions">
          <button type="button" class="confirm-cancel" @click="cancelDelete">取消</button>
          <button type="button" class="confirm-ok" @click.stop="doDelete">删除</button>
        </div>
      </div>
    </div>

    <div v-if="kind === 'assistant' && memoryOpen" class="confirm-mask" @click.self="closeMemory">
      <div class="confirm-box memory-box">
        <div class="confirm-title">全局记忆 <span class="memory-version">v{{ store.globalMemory.version || 0 }}</span></div>
        <div class="confirm-text memory-hint">跨议题长期记忆：写入偏好、术语、历史决策摘要，AI 在普通聊天、grill-me 访谈与专家议事时自动参考。保存会追加新版本，不覆盖历史。</div>
        <textarea
          v-model="memoryDraft" class="memory-input" maxlength="4000" rows="10"
          placeholder="例如：我们团队把「北极星指标」定义为周留存；预算沟通一律用人民币；历史决策：优先自研引擎而非外采。"
        ></textarea>
        <div class="memory-count">{{ memoryDraft.length }} / 4000</div>
        <div v-if="store.globalMemoryError" class="memory-error" role="alert">{{ store.globalMemoryError }}</div>
        <div class="confirm-actions">
          <button type="button" class="confirm-cancel" @click="closeMemory">取消</button>
          <button type="button" class="confirm-ok memory-ok" :disabled="memorySaving" @click.stop="saveMemory">{{ memorySaving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useMissionStore } from '@/stores/mission.js'

const props = defineProps({
  kind: { type: String, default: 'assistant' },
  collapsed: { type: Boolean, default: false }
})
const emit = defineEmits(['update:collapsed', 'new', 'switch'])
const store = useMissionStore()

const isDingtalkGroup = (g) => String(g?.id || '').startsWith('dingtalk:')

const GROUP_KEY = 'mission_group_list_collapsed'
const isCollapsed = ref(props.collapsed)
if (props.kind === 'group') {
  try { isCollapsed.value = localStorage.getItem(GROUP_KEY) === '1' } catch { /* localStorage 不可用时忽略 */ }
}
watch(() => props.collapsed, (v) => { if (v !== isCollapsed.value) isCollapsed.value = v })
onMounted(() => { if (props.kind === 'group') emit('update:collapsed', isCollapsed.value) })
function setCollapsed(v) {
  isCollapsed.value = v
  emit('update:collapsed', v)
  if (props.kind === 'group') {
    try { localStorage.setItem(GROUP_KEY, v ? '1' : '0') } catch { /* 同上 */ }
  }
}

const sortedSessions = computed(() => {
  const list = Array.isArray(store.aiSessions) ? store.aiSessions.slice() : []
  return list.sort((a, b) => {
    if (!!a.pinned !== !!b.pinned) return a.pinned ? -1 : 1
    return (a.createdAt || 0) - (b.createdAt || 0)
  })
})

const menuFor = ref(null)
const menuPos = ref({ top: 0, left: 0 })
const menuStyle = computed(() => ({ top: `${menuPos.value.top}px`, left: `${menuPos.value.left}px` }))
const menuPinned = computed(() => !!store.aiSessions.find((x) => x.id === menuFor.value)?.pinned)
const renameFor = ref(null)
const renameValue = ref('')
const pendingDelete = ref(null)
const memoryOpen = ref(false)
const memoryDraft = ref('')
const memorySaving = ref(false)

const SWIPE_OPEN = -76
const openId = ref(null)
const swipeId = ref(null)
const swipeX = ref(0)
let swipeStartX = 0
let swipeBase = 0
let swipeMoved = false

function onSwipeStart(e, id) {
  swipeId.value = id
  swipeStartX = e.clientX
  swipeBase = openId.value === id ? SWIPE_OPEN : 0
  swipeX.value = swipeBase
  swipeMoved = false
  if (openId.value && openId.value !== id) openId.value = null
}
function onSwipeMove(e, id) {
  if (swipeId.value !== id) return
  const dx = e.clientX - swipeStartX
  if (Math.abs(dx) > 4) swipeMoved = true
  swipeX.value = Math.max(SWIPE_OPEN, Math.min(0, swipeBase + dx))
}
function onSwipeEnd(e, id) {
  if (swipeId.value !== id) return
  swipeId.value = null
  if (swipeX.value < -36) { openId.value = id; swipeX.value = SWIPE_OPEN }
  else { openId.value = null; swipeX.value = 0 }
}
function itemStyle(id) {
  if (swipeId.value === id) return { transform: `translateX(${swipeX.value}px)` }
  if (openId.value === id) return { transform: `translateX(${SWIPE_OPEN}px)` }
  return null
}
function onItemClick(id) {
  if (swipeMoved) { swipeMoved = false; return }
  if (openId.value) { openId.value = null; return }
  switchSession(id)
}
function openMenu(e, id) {
  const x = e?.clientX ?? 0
  const y = e?.clientY ?? 0
  menuPos.value = {
    top: Math.max(4, Math.min(y, window.innerHeight - 112 - 8)),
    left: Math.max(4, Math.min(x, window.innerWidth - 148 - 8))
  }
  menuFor.value = id
  openId.value = null
  swipeX.value = 0
}
function menuRename() {
  const s = store.aiSessions.find((x) => x.id === menuFor.value)
  if (!s) return
  renameFor.value = s.id
  renameValue.value = s.name || ''
  menuFor.value = null
}
function confirmRename() {
  const name = String(renameValue.value || '').trim()
  if (!name) { store.showToast?.('名称不能为空'); return }
  if (renameFor.value) store.renameChatSession(renameFor.value, name)
  renameFor.value = null
  renameValue.value = ''
}
function menuPin() {
  const id = menuFor.value
  menuFor.value = null
  if (id) store.togglePinChatSession(id)
}
function menuDelete() {
  const id = menuFor.value
  menuFor.value = null
  if (id) confirmDelete(id)
}
function confirmDelete(id) {
  pendingDelete.value = id
  openId.value = null
  swipeX.value = 0
}
function cancelDelete() { pendingDelete.value = null }
function doDelete() {
  const id = pendingDelete.value
  if (!id) return
  try { store.deleteChatSession(id) }
  catch (e) { store.showToast?.(e?.message || '删除会话失败') }
  finally { pendingDelete.value = null; openId.value = null; swipeX.value = 0 }
}
function newSession() {
  store.newChatSession()
  emit('new')
}
function switchSession(id) {
  store.switchChatSession(id)
  emit('switch', id)
}
function switchGroup(id) {
  store.switchGroup(id)
  emit('switch', id)
}

function openMemory() {
  memoryDraft.value = store.globalMemory?.text || ''
  memoryOpen.value = true
  store.loadGlobalMemory().then(() => {
    if (memoryOpen.value) memoryDraft.value = store.globalMemory?.text || ''
  })
}
function closeMemory() { memoryOpen.value = false }
async function saveMemory() {
  if (memorySaving.value) return
  memorySaving.value = true
  const ok = await store.saveGlobalMemory(memoryDraft.value)
  memorySaving.value = false
  if (ok) memoryOpen.value = false
}
</script>

<style scoped>
.conversation-shell { display: contents; }
.conversation-list {
  --chat-brand: #8DB89E;
  --chat-brand-strong: #6F9C82;
  --chat-line: #E6EAF0;
  width: 228px; flex: 0 0 228px;
  display: flex; flex-direction: column;
  background: #fff; border-right: 1px solid var(--chat-line);
}
.conversation-list.collapsed { width: 0; flex-basis: 0; overflow: hidden; border-right: none; }
.session-head, .gl-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 14px 10px; border-bottom: 1px solid var(--chat-line); }
.session-collapse, .session-expand, .gl-collapse, .gl-expand {
  width: 24px; height: 24px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  border: 1px solid var(--chat-line); background: #fff; box-shadow: var(--sh-sm);
  color: var(--muted); cursor: pointer; font-size: 16px; line-height: 1; padding: 0;
}
.session-collapse:hover, .session-expand:hover, .gl-collapse:hover, .gl-expand:hover { color: var(--chat-brand-strong); }
.session-expand, .gl-expand { position: absolute; top: 14px; left: 8px; z-index: 2; }
.session-title { font-size: 13px; font-weight: 700; color: var(--ink); }
.session-new, .gl-new { border: none; background: transparent; color: var(--chat-brand-strong); cursor: pointer; font-size: 11px; }
.session-memory { border: none; background: transparent; cursor: pointer; font-size: 12px; line-height: 1; padding: 2px; }
.session-scroll, .gl-items { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; }
.session-swipe { position: relative; margin: 10px; overflow: hidden; border-radius: 8px; }
.session-delete {
  position: absolute; top: 0; right: 0; bottom: 0; width: 76px; border: none;
  background: #E26B6B; color: #fff; cursor: pointer; font-size: 12px; font-family: var(--sans);
}
.session-delete:hover { background: #D45454; }
.session-item {
  position: relative; z-index: 1; padding: 11px 12px; border-radius: 8px;
  background: #F0F7F3; border: 1px solid transparent; cursor: pointer;
  transition: transform .18s ease; touch-action: pan-y;
}
.session-item.swiping { transition: none; }
.session-item.active { border-color: var(--chat-brand); }
.session-name { display: flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 700; color: var(--ink); }
.session-name-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pin-icon { flex: 0 0 auto; font-size: 11px; }
.session-more {
  position: absolute; top: 8px; right: 8px; z-index: 2; width: 22px; height: 22px;
  display: flex; align-items: center; justify-content: center; border: none; border-radius: 6px;
  background: transparent; color: var(--muted); cursor: pointer; font-size: 14px; line-height: 1; padding: 0 0 4px;
}
.session-more:hover { background: rgba(0,0,0,.05); color: var(--chat-brand-strong); }
.session-body { padding-right: 22px; }
.session-preview { margin-top: 4px; font-size: 11px; color: var(--muted); }
.session-foot { padding: 12px 14px; font-size: 10px; color: var(--muted); border-top: 1px solid var(--chat-line); }
.gl-head-actions { display: flex; align-items: center; gap: 6px; }
.gl-empty { padding: var(--s4); text-align: center; color: var(--muted); font-size: var(--fs-11); line-height: 1.7; }
.gl-items { list-style: none; margin: 0; padding: 0; }
.gl-item { padding: 12px 14px; border-bottom: 1px solid var(--chat-line); cursor: pointer; }
.gl-item.active { background: #F0F7F3; }
.gl-item-top { display: flex; align-items: center; gap: 6px; }
.gl-avatar { font-size: 13px; }
.gl-name { font-size: 12px; font-weight: 700; color: var(--ink); }
.gl-del { margin-left: auto; border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 16px; }
.gl-preview { margin-top: 4px; font-size: var(--fs-10); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.confirm-mask {
  position: absolute; inset: 0; z-index: 20; display: flex; align-items: center; justify-content: center;
  background: rgba(20, 30, 28, .32);
}
.confirm-box {
  width: min(280px, calc(100% - 40px)); padding: 18px;
  background: #fff; border-radius: 10px; box-shadow: var(--sh-md, 0 8px 24px rgba(0,0,0,.15));
}
.confirm-title { font-size: 14px; font-weight: 700; color: var(--ink); }
.confirm-text { margin-top: 8px; font-size: 12px; line-height: 1.6; color: var(--muted); }
.confirm-actions { margin-top: 16px; display: flex; justify-content: flex-end; gap: 8px; }
.confirm-actions button { padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; font-family: var(--sans); }
.confirm-cancel { border: 1px solid var(--line); background: #fff; color: var(--ink); }
.confirm-ok { border: none; background: #E26B6B; color: #fff; }
.confirm-ok:hover { background: #D45454; }
.rename-ok { background: var(--chat-brand-strong); }
.rename-ok:hover { background: var(--chat-brand); }
.rename-input {
  margin-top: 10px; width: 100%; box-sizing: border-box; padding: 8px 10px;
  border: 1px solid var(--line); border-radius: 6px; font-size: 13px;
  font-family: var(--sans); color: var(--ink); background: #fff;
}
.rename-input:focus { outline: none; border-color: var(--chat-brand); }
.memory-box { width: min(560px, calc(100% - 40px)); }
.memory-version { font-size: 11px; font-weight: 500; color: var(--muted); margin-left: 6px; }
.memory-hint { margin-bottom: 10px; }
.memory-input {
  width: 100%; box-sizing: border-box; padding: 10px 12px; border: 1px solid var(--line);
  border-radius: 6px; resize: vertical; font-size: 12px; line-height: 1.6;
  font-family: var(--sans); color: var(--ink); background: #fff;
}
.memory-input:focus { outline: none; border-color: var(--chat-brand); }
.memory-count { margin-top: 4px; text-align: right; font-size: 11px; color: var(--muted); }
.memory-error { margin-top: 8px; font-size: 12px; color: #E26B6B; }
.memory-ok { background: var(--chat-brand-strong); }
.memory-ok:disabled { opacity: .5; cursor: not-allowed; }
.session-menu-backdrop { position: fixed; inset: 0; z-index: 30; }
.session-menu {
  position: fixed; z-index: 31; width: 148px; padding: 4px; background: #fff;
  border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--sh-md, 0 8px 24px rgba(0,0,0,.15));
}
.session-menu button {
  display: block; width: 100%; text-align: left; padding: 8px 10px; border: none; border-radius: 5px;
  background: transparent; cursor: pointer; font-size: 12px; font-family: var(--sans); color: var(--ink);
}
.session-menu button:hover { background: var(--paper-2); }
.session-menu .menu-danger { color: #D45454; }
.session-menu .menu-ico { display: inline-block; width: 16px; text-align: center; margin-right: 4px; }
</style>
