<template>
  <!-- L05 · OrchestratorHeader（容器；design.md 3.0.1 / FR-05 / FR-09）
       自身五态 N/A（容器不承载交互状态）；内部控件委托 C01 AppButton。
       「主 Agent 已按能力注册表路由 5 项任务，3 项并行启动」原文由事件流承载。 -->
  <section class="orch" aria-label="主 Agent 编排状态">
    <div class="orch-top">
      <div class="orch-id">
        <span class="orb"><svg><use href="#i-shield" /></svg></span>
        <div>
          <div class="orch-kicker mono">ORCHESTRATOR · 主 Agent</div>
          <h2 class="orch-title serif">编排执行</h2>
        </div>
      </div>
      <StatusBadge :kind="masterKind" :label="masterStatus" />
    </div>

    <div class="orch-stats">
      <div class="stat">
        <span class="stat-k">STEP</span>
        <span class="stat-v mono">{{ stepLabel }}</span>
      </div>
      <div class="stat">
        <span class="stat-k">整体进度</span>
        <span class="stat-v mono">{{ overallPct }}%</span>
      </div>
      <div class="stat">
        <span class="stat-k">管理任务</span>
        <span class="stat-v mono">{{ taskCount }} 项</span>
      </div>
      <div class="stat">
        <span class="stat-k">已收敛</span>
        <span class="stat-v mono">{{ doneCount }} / {{ taskCount }}</span>
      </div>
    </div>

    <ProgressBar :value="overallPct" label="整体编排进度" />

    <div class="orch-ops">
      <AppButton
        variant="accent"
        :disabled="advanceDisabled"
        :loading="advanceLoading"
        @click="emit('advance')"
      >{{ advanceLabel }}</AppButton>
      <AppButton
        variant="primary"
        :disabled="!allSettled || verified || deliberationPending"
        @click="emit('to-deliver')"
      >进入结果交付</AppButton>
    </div>
    <p v-if="gateOpen" class="orch-note">
      <svg class="mini"><use href="#i-lock" /></svg>Gate 2 已打开，等待人工授权后方可继续推进。
    </p>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'

const props = defineProps({
  execStep: { type: Number, default: 0 },
  execTotal: { type: Number, default: 8 },
  overallPct: { type: Number, default: 0 },
  taskCount: { type: Number, default: 0 },
  doneCount: { type: Number, default: 0 },
  allSettled: { type: Boolean, default: false },
  gateOpen: { type: Boolean, default: false },
  gateDone: { type: Boolean, default: false },
  verified: { type: Boolean, default: false },
  masterStatus: { type: String, default: '编排执行中' },
  advanceLoading: { type: Boolean, default: false },
  deliberationPending: { type: Boolean, default: false }
})
const emit = defineEmits(['advance', 'to-deliver'])

// FR-05：STEP 指示 min(execStep+1, 8)/8
const stepLabel = computed(() =>
  `${Math.min(props.execStep + 1, props.execTotal)} / ${props.execTotal}`
)
const execFinished = computed(() => props.execStep >= props.execTotal)
const advanceDisabled = computed(() =>
  props.gateOpen || execFinished.value || props.verified || props.deliberationPending
)
const advanceLabel = computed(() => {
  if (props.deliberationPending) return '等待专家议事'
  if (props.gateOpen) return '等待审批'
  if (execFinished.value) return '执行已完成'
  return '推进执行'
})
const masterKind = computed(() => {
  if (props.verified) return 'ok'
  if (props.gateOpen) return 'warn'
  return 'info'
})
</script>

<style scoped>
.orch {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  padding: var(--s4);
}
.orch-top { display: flex; align-items: center; justify-content: space-between; gap: var(--s3); }
.orch-id { display: flex; align-items: center; gap: var(--s3); }
.orb {
  width: 36px; height: 36px; flex: 0 0 auto;
  display: flex; align-items: center; justify-content: center;
  background: var(--accent-wash); color: var(--accent-strong);
  border-radius: var(--r-sm);
}
.orb svg { width: 20px; height: 20px; }
.orch-kicker { font-size: var(--fs-10); color: var(--muted); letter-spacing: 0.06em; }
.orch-title { font-size: var(--fs-19); font-weight: var(--fw-800); color: var(--ink); }
.orch-stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--s2);
  margin: var(--s4) 0 var(--s3);
}
.stat { display: flex; flex-direction: column; gap: 2px; }
.stat-k { font-size: var(--fs-11); color: var(--muted); }
.stat-v { font-size: var(--fs-14); font-weight: var(--fw-700); color: var(--ink); }
.orch-ops { display: flex; gap: var(--s2); margin-top: var(--s4); flex-wrap: wrap; }
.orch-note {
  display: flex; align-items: center; gap: var(--s1);
  font-size: var(--fs-11); color: var(--warn); margin-top: var(--s2);
}
.mini { width: 13px; height: 13px; }
@media (max-width: 640px) {
  .orch-stats { grid-template-columns: repeat(2, 1fr); }
  .orch-ops :deep(.app-btn) { flex: 1 1 100%; }
}
</style>
