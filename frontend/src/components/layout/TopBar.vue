<template>
  <!-- L02 · TopBar（顶栏 56px；标题 + 议题缩写 + 状态 chip + 重放）
       FR-08：验收后状态「已验收 · 已关闭」；FR-11 重放走 dispatch('reset')。 -->
  <header class="top-bar">
    <div class="brand">
      <svg class="logo-mark"><use href="#i-shield" /></svg>
      <span class="logo-text serif">{{ title }}</span>
    </div>
    <div class="topic-abbr" :title="store.topic">{{ store.topicAbbr }}</div>
    <div class="state-slot">
      <StatusBadge :kind="chip.kind" :label="chip.label" />
      <AppButton variant="ghost" size="sm" @click="store.dispatch('reset')">
        <svg class="mini"><use href="#i-refresh" /></svg>重放
      </AppButton>
    </div>
  </header>
</template>

<script setup>
import { computed } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import StatusBadge from '@/components/common/StatusBadge.vue'
import AppButton from '@/components/common/AppButton.vue'

const store = useMissionStore()
const title = import.meta.env.VITE_APP_TITLE || 'MISSION CONTROL'

const chip = computed(() => {
  if (store.verified) return { kind: 'ok', label: '已验收 · 已关闭' }
  if (store.gateOpen) return { kind: 'warn', label: '等待审批 · Gate 2' }
  if (store.missionId) return { kind: 'ok', label: `议题 #${store.missionId} · 阶段 ${store.stage}/5` }
  return { kind: 'info', label: `阶段 ${store.stage} / 5` }
})
</script>

<style scoped>
.top-bar {
  height: var(--top-h);
  display: flex;
  align-items: center;
  gap: var(--s4);
  padding: 0 var(--s4);
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}
.brand { display: flex; align-items: center; gap: var(--s2); flex: 0 0 auto; }
.logo-mark { width: 20px; height: 20px; color: var(--accent-strong); }
.logo-text { font-size: var(--fs-19); font-weight: var(--fw-800); color: var(--ink); letter-spacing: 0.02em; }
.topic-abbr {
  flex: 1 1 auto; min-width: 0;
  font-size: var(--fs-13); color: var(--muted);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.state-slot { flex: 0 0 auto; display: flex; align-items: center; gap: var(--s2); }
.mini { width: 13px; height: 13px; }
@media (max-width: 640px) {
  .topic-abbr { display: none; }
  .logo-text { font-size: var(--fs-14); }
}
</style>
