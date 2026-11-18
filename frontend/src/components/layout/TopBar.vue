<template>
  <!-- L02 · TopBar（顶栏 56px；标题 + 工作区 Tab + 议题缩写 + 状态 chip + 重放）
       FR-08：验收后状态「已验收 · 已关闭」；FR-11 重放走 dispatch('reset')。
       历史提案是顶栏独立 Tab：只读服务端审计，不覆盖当前议题引擎态。 -->
  <header class="top-bar">
    <div class="brand">
      <svg class="logo-mark"><use href="#i-shield" /></svg>
      <span class="logo-text serif">{{ title }}</span>
    </div>
    <nav class="view-tabs" role="tablist" aria-label="工作区切换">
      <button
        class="view-tab"
        :class="{ 'is-active': store.topView === 'mission' }"
        type="button" role="tab"
        :aria-selected="store.topView === 'mission'"
        @click="store.setTopView('mission')"
      >当前议题</button>
      <button
        class="view-tab"
        :class="{ 'is-active': store.topView === 'history' }"
        type="button" role="tab"
        :aria-selected="store.topView === 'history'"
        @click="store.setTopView('history')"
      >历史提案</button>
      <button
        class="view-tab"
        :class="{ 'is-active': store.topView === 'review' }"
        type="button" role="tab"
        :aria-selected="store.topView === 'review'"
        @click="store.setTopView('review')"
      >待我处理<span v-if="store.pendingGatesTotal" class="review-badge">{{ store.pendingGatesTotal }}</span></button>
    </nav>
    <!-- 当前视图的上下文：与左侧 Tab 明确归属，不再是一段悬空的裸文本 -->
    <div v-if="store.topView === 'mission'" class="topic-context" :title="store.topic">
      <span class="topic-context-label">议题</span>
      <span class="topic-context-text">{{ store.topicAbbr }}</span>
      <span v-if="store.missionId" class="topic-context-id">#{{ store.missionId }}</span>
    </div>
    <div v-else-if="store.topView === 'review'" class="topic-context is-history">
      <span class="topic-context-label">待办</span>
      <span class="topic-context-text">跨议题人工审批 · 共 {{ store.pendingGatesTotal }} 项</span>
    </div>
    <div v-else class="topic-context is-history">
      <span class="topic-context-label">历史</span>
      <span class="topic-context-text">服务端审计事实源 · 共 {{ store.historyTotal }} 条</span>
    </div>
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
.view-tabs { display: flex; align-items: center; gap: var(--s1); flex: 0 0 auto; }
.view-tab {
  height: 28px; padding: 0 var(--s2);
  background: transparent; border: 1px solid transparent;
  border-radius: var(--r-sm);
  font-family: var(--sans); font-size: var(--fs-12);
  color: var(--muted); cursor: pointer;
  transition: color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
}
.view-tab:hover { color: var(--ink); }
.view-tab.is-active {
  color: var(--accent-strong);
  background: var(--paper-2);
  border-color: var(--line);
  font-weight: var(--fw-600);
}
.review-badge {
  display: inline-block; margin-left: var(--s1);
  min-width: 16px; padding: 0 4px;
  font-family: var(--mono); font-size: var(--fs-11);
  line-height: 16px; text-align: center;
  color: var(--warn); background: var(--warn-bg);
  border-radius: 8px;
}
.logo-mark { width: 20px; height: 20px; color: var(--accent-strong); }
.logo-text { font-size: var(--fs-19); font-weight: var(--fw-800); color: var(--ink); letter-spacing: 0.02em; }
.topic-context {
  flex: 0 1 auto; min-width: 0; max-width: 360px;
  display: flex; align-items: center; gap: var(--s2);
  height: 28px; padding: 0 var(--s2);
  background: var(--paper-2); border: 1px solid var(--line);
  border-radius: var(--r-sm);
}
.topic-context.is-history { background: transparent; }
.topic-context-label {
  flex: 0 0 auto; font-size: var(--fs-11);
  font-weight: var(--fw-700); color: var(--accent-strong);
}
.topic-context-text {
  flex: 1 1 auto; min-width: 0;
  font-size: var(--fs-12); color: var(--ink);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.topic-context-id {
  flex: 0 0 auto; font-family: var(--mono);
  font-size: var(--fs-11); color: var(--muted);
}
.state-slot { flex: 0 0 auto; display: flex; align-items: center; gap: var(--s2); margin-left: auto; }
.mini { width: 13px; height: 13px; }
@media (max-width: 640px) {
  .topic-context-text { display: none; }
  .logo-text { font-size: var(--fs-14); }
}
</style>
