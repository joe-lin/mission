<template>
  <!-- L01 · App 应用根容器（design.md 3.0.1） -->
  <div class="app">
    <SvgSymbols />
    <TopBar />

    <!-- F03 · 刷新复原横幅（loading / error+重试 / empty 三态；ready 不显示） -->
    <div v-if="store.recoveryStatus==='loading'" class="recovery-bar is-loading" role="status">
      <span class="recovery-spin" aria-hidden="true"></span>
      <span>正在从服务端恢复议题…</span>
    </div>
    <div v-else-if="store.recoveryStatus==='error'" class="recovery-bar is-error" role="alert">
      <svg class="mini"><use href="#i-alert" /></svg>
      <span>{{ store.error || '恢复议题失败' }}</span>
      <button class="recovery-retry" type="button" @click="store.retryResume()">重试</button>
    </div>
    <div v-else-if="store.recoveryStatus==='empty'" class="recovery-bar is-empty">
      未找到该议题（可能已删除），已回到初始状态。
    </div>

    <div class="rail-row">
      <StageRail />
      <ModeBar />
    </div>
    <main class="workbench">
      <section class="stage-main">
        <Stage01Intake v-if="store.stage === 1" />
        <Stage02Deliberation v-else-if="store.stage === 2" />
        <Stage03Plan v-else-if="store.stage === 3" />
        <Stage04Execution v-else-if="store.stage === 4" />
        <Stage05Delivery v-else-if="store.stage === 5" />
      </section>
      <FleetPanel />
    </main>

    <!-- C13 / C14 全局层：闸门弹层与 Toast -->
    <GateModal
      :open="store.gateModalOpen"
      :impact="store.gateImpact"
      :audit="store.gateAudit"
      :gate-done="store.gateDone"
      :focus-seq="store.gateFocusSeq"
      @approve="store.dispatch('approve')"
      @reject="store.dispatch('reject')"
      @cancel="store.dispatch('gate-cancel')"
      @revoke="store.revokeGate()"
    />
    <ToastHost />
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import { useAutoRunner } from '@/composables/useAutoRunner.js'
import SvgSymbols from '@/components/common/SvgSymbols.vue'
import TopBar from '@/components/layout/TopBar.vue'
import StageRail from '@/components/layout/StageRail.vue'
import ModeBar from '@/components/layout/ModeBar.vue'
import FleetPanel from '@/components/layout/FleetPanel.vue'
import GateModal from '@/components/common/GateModal.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import Stage01Intake from '@/components/stages/Stage01Intake.vue'
import Stage02Deliberation from '@/components/stages/Stage02Deliberation.vue'
import Stage03Plan from '@/components/stages/Stage03Plan.vue'
import Stage04Execution from '@/components/stages/Stage04Execution.vue'
import Stage05Delivery from '@/components/stages/Stage05Delivery.vue'

const store = useMissionStore()
useAutoRunner() // 注入 runner 钩子 + onUnmounted 清理（BR-10）
onMounted(() => {
  store.loadTemplates()
  // F03：刷新后从 URL ?m=<id> 重组服务端状态（不落 localStorage 快照）
  const m = new URLSearchParams(window.location.search).get('m')
  if (m) store.resumeMission(m)
})
</script>

<style scoped>
.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.rail-row {
  display: flex;
  align-items: stretch;
}
.rail-row > :first-child {
  flex: 1 1 auto;
}
.workbench {
  display: flex;
  gap: var(--s4);
  padding: var(--s4);
  align-items: flex-start;
}
.stage-main {
  flex: 1 1 auto;
  min-width: 0;
}

/* —— F03 · 刷新复原横幅（三态；样式仅引用 design.md 附录 A/B token，禁止写死色值）—— */
.recovery-bar {
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: var(--s2) var(--s4);
  font-size: var(--fs-12);
  line-height: 1.6;
  border-bottom: 1px solid var(--line);
}
.is-loading { background: var(--paper-2); color: var(--muted); }
.is-error { background: var(--bad-bg); color: var(--bad); }
.is-empty { background: var(--paper-2); color: var(--muted); }
.recovery-spin {
  width: 14px; height: 14px; flex: 0 0 auto;
  border: 2px solid var(--line-strong);
  border-top-color: var(--accent-strong);
  border-radius: var(--r-full);
  animation: recovery-spin .8s linear infinite;
}
@keyframes recovery-spin { to { transform: rotate(360deg); } }
.mini { width: 14px; height: 14px; flex: 0 0 auto; }
.recovery-retry {
  margin-left: auto;
  height: 30px;
  padding: 0 var(--s3);
  background: var(--surface);
  border: 1px solid var(--bad-line);
  border-radius: var(--r-sm);
  color: var(--bad);
  font-size: var(--fs-12);
  font-family: var(--sans);
  cursor: pointer;
}
.recovery-retry:hover { background: var(--bad); color: var(--surface); }
@media (prefers-reduced-motion: reduce) {
  .recovery-spin { animation: none; }
}
</style>
