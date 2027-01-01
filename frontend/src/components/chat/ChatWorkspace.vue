<template>
  <div class="chat-workspace" :class="{ 'is-embedded': embedded }">
    <ConversationList
      v-if="!embedded"
      kind="assistant"
      :collapsed="standaloneCollapsed"
      @update:collapsed="standaloneCollapsed = $event"
      @new="focusInput"
      @switch="focusInput"
    />

    <!-- 聊天主区 -->
    <main class="chat-main" :class="{ 'with-expand': embedded ? listCollapsed : standaloneCollapsed }">
      <div class="chat-crumb">
        <span>{{ embedded ? currentSessionName : '首页 / AI 助手' }}</span>
        <span v-if="binding" class="dt-badge" :title="`钉钉会话 ${binding.conversation_id}`">
          钉钉已绑定 · {{ binding.mode === 'assist' ? '监听+回复' : '仅监听' }}
        </span>
        <button v-if="store.currentChatSessionId" type="button" class="dt-bind-btn" @click="openBind">
          {{ binding ? '管理钉钉绑定' : '绑定钉钉会话' }}
        </button>
      </div>
      <AgentChat workspace />

      <!-- 聊天窗口 session ↔ 钉钉会话绑定弹窗 -->
      <div v-if="bindOpen" class="confirm-mask" @click.self="closeBind">
        <div class="confirm-box dt-bind-box">
          <div class="confirm-title">{{ binding ? '钉钉会话绑定' : '绑定钉钉会话' }}</div>
          <div class="confirm-text">
            绑定后，该钉钉会话的消息会同步到本聊天窗口；聊天回复也会回投到同一钉钉会话。
          </div>
          <template v-if="!binding">
            <div class="dt-field">
              <label for="dt-cid">钉钉会话</label>
              <div class="dt-picker" ref="pickerWrap">
                <input
                  id="dt-cid"
                  class="dt-input"
                  :value="cidDisplay"
                  :title="conversationId"
                  placeholder="搜索最近会话，或粘贴 cid 开头的会话 ID"
                  autocomplete="off"
                  maxlength="160"
                  @focus="onCidFocus"
                  @input="onCidInput"
                  @blur="pickerFocused = false"
                  @keydown.esc="pickerOpen = false"
                />
                <div v-if="pickerOpen && filteredChannels.length" class="dt-suggest" role="listbox">
                  <button
                    v-for="c in filteredChannels" :key="c.conversation_id"
                    type="button" class="dt-suggest-item" role="option"
                    @mousedown.prevent="pickChannel(c)"
                  >
                    <span class="dt-suggest-row">
                      <span class="dt-suggest-name">{{ channelLabel(c) }}</span>
                      <span
                        v-if="c.bound"
                        class="dt-bound-badge"
                        :title="boundTip(c)"
                      >{{ boundLabel(c) }}</span>
                      <span class="dt-suggest-cid">{{ c.conversation_id }}</span>
                    </span>
                    <span v-if="c.last_text" class="dt-suggest-text">
                      {{ c.last_sender ? `${c.last_sender}：` : '' }}{{ c.last_text }}
                    </span>
                  </button>
                </div>
              </div>
              <p class="dt-help">
                不用找 ID：在钉钉群或单聊里 @机器人 发一条消息，几秒后这里就会出现该会话；
                也可以直接粘贴 cid 开头的会话 ID。
              </p>
            </div>
            <div class="dt-field">
              <label for="dt-bot">Bot 标识（可选）</label>
              <input id="dt-bot" v-model.trim="botId" class="dt-input" placeholder="用于区分不同机器人" maxlength="128" />
            </div>
            <div class="dt-field">
              <label>入站模式</label>
              <div class="dt-modes">
                <label><input v-model="mode" type="radio" value="relay" /> 仅监听消息（监控场景）</label>
                <label><input v-model="mode" type="radio" value="assist" /> 监听并由 AI 回复</label>
              </div>
            </div>
          </template>
          <div v-else class="dt-current">
            当前绑定：<b>{{ binding.channel }}</b><br />
            模式：{{ binding.mode === 'assist' ? '监听并由 AI 回复' : '仅监听消息' }}
            <span v-if="binding.bot_id"> · Bot：{{ binding.bot_id }}</span>
          </div>
          <div v-if="store.dingtalkBindingError" class="memory-error">{{ store.dingtalkBindingError }}</div>
          <div class="confirm-actions">
            <button type="button" class="confirm-cancel" @click="closeBind">关闭</button>
            <button v-if="binding" type="button" class="confirm-ok" :disabled="store.dingtalkBindingBusy" @click="unbind">解绑</button>
            <button v-else type="button" class="rename-ok" :disabled="store.dingtalkBindingBusy || !conversationId" @click="submitBind">绑定</button>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AgentChat from '@/components/chat/AgentChat.vue'
import ConversationList from '@/components/chat/ConversationList.vue'
import { useMissionStore } from '@/stores/mission.js'

defineProps({
  embedded: { type: Boolean, default: false },
  listCollapsed: { type: Boolean, default: false }
})
const store = useMissionStore()
const standaloneCollapsed = ref(false)
const currentSessionName = computed(() => (
  store.aiSessions.find((s) => s.id === store.currentChatSessionId)?.name || 'AI 助手'
))
const binding = computed(() => store.dingtalkBinding)
const bindOpen = ref(false)
const conversationId = ref('')
const botId = ref('')
const mode = ref('relay')

// —— 会话联想（参考 openworker ChannelPicker：单一输入框 + 聚焦弹最近会话）——
const pickerWrap = ref(null)
const pickerOpen = ref(false)
const pickerFocused = ref(false)
const pickedNames = ref({}) // cid -> 展示名（选中或回显时记忆，失焦显示名而非 cid）

const filteredChannels = computed(() => {
  const q = conversationId.value.trim().toLowerCase()
  const rows = store.dingtalkRecentChannels || []
  if (!q) return rows
  return rows.filter((c) =>
    (c.conversation_id || '').toLowerCase().includes(q)
    || (c.title || '').toLowerCase().includes(q)
    || (c.last_sender || '').toLowerCase().includes(q)
    || (c.last_text || '').toLowerCase().includes(q)
  )
})

function channelLabel(c) {
  if (c.title) return c.title
  if (c.chat_type === '1') return `单聊 · ${c.last_sender || '私聊'}`
  return c.conversation_id
}

function boundLabel(c) {
  const sid = c.bound_session_id || ''
  if (sid && sid === store.currentChatSessionId) return '本会话'
  const s = store.aiSessions.find((x) => x.id === sid)
  return s ? `已绑定：${s.name}` : '已绑定其他会话'
}
function boundTip(c) {
  return boundLabel(c) === '本会话' ? '当前聊天窗口已绑定该会话' : '该钉钉会话已绑定其他聊天窗口，再次绑定将转移'
}

const cidDisplay = computed(() => {
  if (pickerFocused.value) return conversationId.value
  const known = pickedNames.value[conversationId.value]
    || (store.dingtalkRecentChannels || []).find((c) => c.conversation_id === conversationId.value)
  return known ? (typeof known === 'string' ? known : channelLabel(known)) : conversationId.value
})

function onCidFocus() { pickerFocused.value = true; pickerOpen.value = true }
function onCidInput(e) {
  conversationId.value = String(e.target.value || '').trim()
  pickerOpen.value = true
}
function pickChannel(c) {
  conversationId.value = c.conversation_id
  pickedNames.value = { ...pickedNames.value, [c.conversation_id]: channelLabel(c) }
  pickerOpen.value = false
  pickerFocused.value = false
}
// 点击弹窗其它区域时收起联想列表（mousedown + wrap 判定，避免先于选项触发）
function _onDocMouseDown(e) {
  if (pickerWrap.value && !pickerWrap.value.contains(e.target)) pickerOpen.value = false
}
watch(pickerOpen, (open) => {
  if (open) document.addEventListener('mousedown', _onDocMouseDown)
  else document.removeEventListener('mousedown', _onDocMouseDown)
})
onBeforeUnmount(() => document.removeEventListener('mousedown', _onDocMouseDown))

watch(() => store.currentChatSessionId, () => { bindOpen.value = false })

onMounted(async () => {
  if (!store.aiSessions.length) {
    // 刷新/首屏：从持久化目录恢复会话、当前会话历史与钉钉绑定
    await store.loadChatSessions()
    return
  }
  // 重挂载时先用内存会话历史兜底：后端历史查询偶发超时，避免切回来瞬间闪空
  const cur = store.aiSessions.find(s => s.id === store.currentChatSessionId)
  if (cur?.messages?.length && !store.chatMessages.length) {
    store.chatMessages = cur.messages.slice()
  }
  store.loadChatHistory('ungrouped', store.currentChatSessionId || '')
  if (store.currentChatSessionId) void store.loadDingtalkChatBinding(store.currentChatSessionId)
})

async function openBind() {
  bindOpen.value = true
  store.dingtalkBindingError = ''
  conversationId.value = binding.value?.conversation_id || ''
  botId.value = binding.value?.bot_id || ''
  mode.value = binding.value?.mode || 'relay'
  await store.loadDingtalkChatBinding(store.currentChatSessionId || '')
  await store.loadDingtalkRecentChannels()
  if (binding.value) {
    conversationId.value = binding.value.conversation_id
    botId.value = binding.value.bot_id || ''
    mode.value = binding.value.mode || 'relay'
  }
}
function closeBind() { bindOpen.value = false; store.dingtalkBindingError = '' }
async function submitBind() {
  try {
    await store.bindDingtalkChatSession({
      sessionId: store.currentChatSessionId || '',
      conversationId: conversationId.value,
      botId: botId.value,
      mode: mode.value,
    })
    closeBind()
  } catch { /* 错误已写入 store.dingtalkBindingError，在弹窗内展示 */ }
}
async function unbind() {
  try {
    await store.unbindDingtalkChatSession(store.currentChatSessionId || '')
    closeBind()
  } catch { /* 错误已写入 store.dingtalkBindingError */ }
}

function focusInput() {
  nextTick(() => document.querySelector('.chat-main .chat-input')?.focus())
}
</script>

<style scoped>
.chat-workspace {
  --chat-brand: #8DB89E;
  --chat-brand-strong: #6F9C82;
  --chat-bg: #F5F7FA;
  --chat-line: #E6EAF0;
  --chat-send: #409EFF;
  --chat-stop: #F56C6C;
  position: relative;
  display: flex;
  height: calc(100vh - 58px);
  min-height: 520px;
  overflow: hidden;
  background: var(--chat-bg);
  font-family: var(--sans);
}
.chat-workspace.is-embedded { height: 100%; min-height: 0; }

.session-list {
  width: 228px; flex: 0 0 228px;
  display: flex; flex-direction: column;
  background: #fff; border-right: 1px solid var(--chat-line);
}
.session-list.collapsed { width: 0; flex-basis: 0; overflow: hidden; border-right: none; }
.session-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 14px 10px; border-bottom: 1px solid var(--chat-line); }
.session-collapse, .session-expand {
  width: 24px; height: 24px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  border: 1px solid var(--chat-line); background: #fff; box-shadow: var(--sh-sm);
  color: var(--muted); cursor: pointer; font-size: 16px; line-height: 1; padding: 0;
}
.session-collapse:hover, .session-expand:hover { color: var(--chat-brand-strong); }
.session-expand {
  position: absolute; top: 14px; left: 8px; z-index: 2;
}
.session-title { font-size: 13px; font-weight: 700; color: var(--ink); }
.session-new { border: none; background: transparent; color: var(--chat-brand-strong); cursor: pointer; font-size: 11px; }
.session-memory { border: none; background: transparent; cursor: pointer; font-size: 12px; line-height: 1; padding: 2px; }
.session-scroll { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; }
.session-swipe { position: relative; margin: 10px; overflow: hidden; border-radius: 8px; }
.session-delete {
  position: absolute; top: 0; right: 0; bottom: 0; width: 76px;
  border: none; background: #E26B6B; color: #fff; cursor: pointer;
  font-size: 12px; font-family: var(--sans);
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
  position: absolute; top: 8px; right: 8px; z-index: 2;
  width: 22px; height: 22px; display: flex; align-items: center; justify-content: center;
  border: none; border-radius: 6px; background: transparent; color: var(--muted);
  cursor: pointer; font-size: 14px; line-height: 1; padding: 0 0 4px;
}
.session-more:hover { background: rgba(0,0,0,.05); color: var(--chat-brand-strong); }
.session-body { padding-right: 22px; }
.session-preview { margin-top: 4px; font-size: 11px; color: var(--muted); }
.session-foot { padding: 12px 14px; font-size: 10px; color: var(--muted); border-top: 1px solid var(--chat-line); }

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
.confirm-actions button {
  padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; font-family: var(--sans);
}
.confirm-cancel { border: 1px solid var(--line); background: #fff; color: var(--ink); }
.confirm-ok { border: none; background: #E26B6B; color: #fff; }
.confirm-ok:hover { background: #D45454; }
.rename-ok { background: var(--chat-brand-strong); }
.rename-ok:hover { background: var(--chat-brand); }
.rename-input {
  margin-top: 10px; width: 100%; box-sizing: border-box;
  padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px;
  font-size: 13px; font-family: var(--sans); color: var(--ink); background: #fff;
}
.rename-input:focus { outline: none; border-color: var(--chat-brand); }

/* 全局记忆弹窗 */
.memory-box { width: min(560px, calc(100% - 40px)); }
.memory-version { font-size: 11px; font-weight: 500; color: var(--muted); margin-left: 6px; }
.memory-hint { margin-bottom: 10px; }
.memory-input {
  width: 100%; box-sizing: border-box; padding: 10px 12px;
  border: 1px solid var(--line); border-radius: 6px; resize: vertical;
  font-size: 12px; line-height: 1.6; font-family: var(--sans); color: var(--ink); background: #fff;
}
.memory-input:focus { outline: none; border-color: var(--chat-brand); }
.memory-count { margin-top: 4px; text-align: right; font-size: 11px; color: var(--muted); }
.memory-error { margin-top: 8px; font-size: 12px; color: #E26B6B; }
.memory-ok { background: var(--chat-brand-strong, #6F9C82); }
.memory-ok:disabled { opacity: .5; cursor: not-allowed; }

.session-menu-backdrop { position: fixed; inset: 0; z-index: 30; }
.session-menu {
  position: fixed; z-index: 31; width: 148px; padding: 4px;
  background: #fff; border: 1px solid var(--line); border-radius: 8px;
  box-shadow: var(--sh-md, 0 8px 24px rgba(0,0,0,.15));
}
.session-menu button {
  display: block; width: 100%; text-align: left; padding: 8px 10px;
  border: none; border-radius: 5px; background: transparent; cursor: pointer;
  font-size: 12px; font-family: var(--sans); color: var(--ink);
}
.session-menu button:hover { background: var(--paper-2); }
.session-menu .menu-danger { color: #D45454; }
.session-menu .menu-ico { display: inline-block; width: 16px; text-align: center; margin-right: 4px; }

.chat-main { flex: 1; min-width: 0; display: flex; flex-direction: column; background: var(--chat-bg); }
.chat-crumb { flex: 0 0 auto; display: flex; align-items: center; gap: 10px; padding: 12px 24px; font-size: 11px; color: var(--muted); background: #fff; border-bottom: 1px solid var(--chat-line); }
.chat-main.with-expand .chat-crumb { padding-left: 44px; }
.dt-badge { font-size: 10px; padding: 2px 7px; border: 1px solid var(--chat-brand); border-radius: 99px; color: var(--chat-brand-strong); }
.dt-bind-btn { margin-left: auto; border: 1px solid var(--chat-line); border-radius: 6px; background: transparent; color: var(--chat-brand-strong); cursor: pointer; font-size: 11px; font-family: var(--sans); padding: 4px 10px; }
.dt-bind-btn:hover { border-color: var(--chat-brand); }
.dt-bind-box { width: min(440px, calc(100% - 40px)); }
.dt-field { margin-top: 10px; font-size: 12px; color: var(--ink); }
.dt-field > label { display: block; margin-bottom: 4px; font-weight: 600; }
.dt-input { width: 100%; box-sizing: border-box; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: 12px; font-family: var(--sans); color: var(--ink); background: transparent; }
.dt-input:focus { outline: none; border-color: var(--chat-brand); }
.dt-modes { display: flex; flex-direction: column; gap: 6px; }
.dt-current { margin-top: 10px; font-size: 12px; line-height: 1.6; color: var(--muted); word-break: break-all; }
.dt-picker { position: relative; }
.dt-suggest {
  position: absolute; left: 0; right: 0; top: calc(100% + 4px); z-index: 40;
  max-height: 220px; overflow-y: auto; border-radius: 8px;
  border: 1px solid var(--line); background: #fff; box-shadow: 0 8px 24px rgba(15, 23, 42, .12);
}
.dt-suggest-item { display: block; width: 100%; text-align: left; border: 0; background: transparent; cursor: pointer; padding: 7px 10px; }
.dt-suggest-item:hover { background: var(--chat-bg, #F5F7FA); }
.dt-suggest-row { display: flex; align-items: center; gap: 6px; min-width: 0; }
.dt-suggest-name { font-size: 12px; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dt-suggest-cid { margin-left: auto; font-size: 10px; color: var(--muted); flex-shrink: 0; }
.dt-suggest-text { display: block; margin-top: 2px; font-size: 11px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dt-bound-badge {
  flex-shrink: 0; font-style: normal; font-size: 10px; line-height: 1;
  padding: 3px 5px; border-radius: 4px; background: #EEF2F7; color: var(--muted);
}
.dt-help { margin: 6px 0 0; font-size: 11px; line-height: 1.5; color: var(--muted); }
</style>
