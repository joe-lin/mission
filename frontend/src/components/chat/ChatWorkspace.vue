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
      <div class="chat-crumb">{{ embedded ? currentSessionName : '首页 / AI 助手' }}</div>
      <AgentChat workspace />
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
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

onMounted(() => {
  if (!store.aiSessions.length) store.loadChatSessions()
  // 重挂载时先用内存会话历史兜底：后端历史查询偶发超时，避免切回来瞬间闪空
  const cur = store.aiSessions.find(s => s.id === store.currentChatSessionId)
  if (cur?.messages?.length && !store.chatMessages.length) {
    store.chatMessages = cur.messages.slice()
  }
  store.loadChatHistory('ungrouped', store.currentChatSessionId || '')
})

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
.chat-crumb { flex: 0 0 auto; padding: 12px 24px; font-size: 11px; color: var(--muted); background: #fff; border-bottom: 1px solid var(--chat-line); }
.chat-main.with-expand .chat-crumb { padding-left: 44px; }
</style>
