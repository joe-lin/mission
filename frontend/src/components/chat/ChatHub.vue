<template>
  <section class="chat-hub" aria-label="聊天">
    <div class="hub-body">
      <UnifiedConversationList
        :collapsed="listCollapsed"
        @update:collapsed="listCollapsed = $event"
        @new="focusInput"
        @switch="focusInput"
      />
      <button
        v-if="listCollapsed"
        type="button"
        class="hub-list-expand"
        title="展开会话列表"
        @click="listCollapsed = false"
      >›</button>
      <main class="hub-main" :class="{ 'with-list-expand': listCollapsed }">
        <ChatWorkspace v-if="scope === 'assistant'" embedded :list-collapsed="listCollapsed" />
        <GroupChat v-else embedded :list-collapsed="listCollapsed" />
      </main>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import ChatWorkspace from '@/components/chat/ChatWorkspace.vue'
import UnifiedConversationList from '@/components/chat/UnifiedConversationList.vue'
import GroupChat from '@/components/agents/GroupChat.vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const scope = computed(() => (store.chatScope === 'group' ? 'group' : 'assistant'))
const listCollapsed = ref(false)

function focusInput() {
  nextTick(() => {
    document.querySelector('.chat-input, .gm-input')?.focus()
  })
}
</script>

<style scoped>
.chat-hub {
  /* 单聊 / 群聊共用同一套聊天色板与交互口径 */
  --chat-brand: #8DB89E;
  --chat-brand-strong: #6F9C82;
  --chat-bg: #F5F7FA;
  --chat-line: #E6EAF0;
  --chat-send: #409EFF;
  --chat-stop: #F56C6C;
  position: relative;
  display: flex; flex-direction: column;
  height: calc(100vh - 58px); min-height: 520px;
  background: var(--chat-bg); font-family: var(--sans);
}
.hub-body { flex: 1; min-height: 0; display: flex; position: relative; }
.hub-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.hub-list-expand {
  position: absolute; top: 14px; left: 8px; z-index: 30;
  width: 26px; height: 26px; border-radius: 50%;
  border: 1px solid var(--chat-line); background: #fff; color: var(--chat-brand-strong);
  box-shadow: var(--sh-sm, 0 1px 4px rgba(0,0,0,.12));
  cursor: pointer; font-size: 16px; line-height: 1; padding: 0;
}
.hub-list-expand:hover { background: #EAF5EF; }
</style>
