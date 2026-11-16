<template>
  <!-- C07 宿主 · StageRail（五阶段轨道；locked = opacity .62 + not-allowed；done = 墨底编号；active = 朱橙圆底 + 下划线） -->
  <nav class="stage-rail" role="tablist" aria-label="五阶段轨道">
    <button
      v-for="s in stages"
      :key="s.id"
      class="stage-tab"
      :class="tabClass(s)"
      role="tab"
      :disabled="s.id > store.maxStage || (s.id > 2 && s.id !== store.stage && store.deliberationPending)"
      :aria-selected="s.id === store.stage"
      :aria-current="s.id === store.stage ? 'step' : null"
      @click="store.dispatch('goto', { id: s.id })"
    >
      <span class="num">{{ s.id }}</span>
      <span class="meta">
        <span class="name">{{ s.name }}</span>
        <span class="sub">{{ s.sub }}</span>
      </span>
    </button>
  </nav>
</template>

<script setup>
import { STAGES } from '@/domain/registry.js'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const stages = STAGES

function tabClass(s) {
  if (s.id === store.stage) return 'is-active'
  // 议事生成中，阶段 3–5 即使已解锁也按 locked 呈现（与 disabled 视觉一致）。
  if (s.id > 2 && store.deliberationPending) return 'is-locked'
  if (s.id <= store.maxStage) return 'is-done'
  return 'is-locked'
}
</script>

<style scoped>
.stage-rail {
  display: flex;
  align-items: stretch;
  gap: var(--s2);
  height: var(--rail-h);
  padding: 0 var(--s4);
  background: var(--surface);
  border-bottom: 1px solid var(--line);
  overflow-x: auto;
}
.stage-tab {
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: 0 var(--s3);
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  cursor: pointer;
  font-family: var(--sans);
  color: var(--ink-soft);
  transition: color var(--t-fast) var(--ease);
}
.stage-tab .num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: var(--r-full);
  background: var(--paper-2);
  color: var(--muted);
  font-size: var(--fs-12);
  font-weight: var(--fw-700);
  flex: 0 0 auto;
}
.stage-tab .meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.25;
}
.stage-tab .name {
  font-size: var(--fs-13);
  font-weight: var(--fw-600);
}
.stage-tab .sub {
  font-size: var(--fs-10);
  color: var(--muted);
}
.stage-tab.is-done .num {
  background: var(--ink);
  color: var(--paper);
}
.stage-tab.is-active {
  color: var(--ink);
  border-bottom-color: var(--accent);
}
.stage-tab.is-active .num {
  background: var(--accent-strong);
  color: var(--surface);
}
.stage-tab.is-active .name {
  color: var(--accent-strong);
}
.stage-tab.is-locked {
  opacity: 0.62;
  cursor: not-allowed;
}
</style>
