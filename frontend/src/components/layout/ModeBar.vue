<template>
  <!-- C02 宿主 · ModeBar（FR-10 自动/分步双模式；design.md §3.1 ModeSwitch）
       role=switch + aria-checked；开关本身无 disabled（验收后仅一键运行 disabled）。
       auto=true 显示「外部副作用仍需人工授权」勾选项；进度「运行中 N / 14」。 -->
  <div class="mode-bar">
    <button
      class="mode-switch"
      :class="{ on: store.auto }"
      role="switch"
      :aria-checked="store.auto"
      aria-label="执行模式"
      @click="store.dispatch('toggle-auto')"
    >
      <!-- C02 基线 42×24 纯图形轨道（design.md:181）：状态由 aria-checked 与
           紧邻的 .mode-title 表达，轨道内不写文字——translateX(18px) 的 knob
           不脱离布局流，任何轨道内文字都会被圆点遮挡。 -->
      <span class="knob"></span>
    </button>

    <div class="mode-text">
      <span class="mode-title">{{ store.auto ? '自动执行模式' : '分步确认模式' }}</span>
      <span class="mode-desc">{{ modeDesc }}</span>
    </div>

    <label v-if="store.auto" class="gate-opt">
      <input
        type="checkbox"
        :checked="store.gateManual"
        @change="store.dispatch('toggle-gate-manual')"
      />
      外部副作用仍需人工授权
    </label>

    <span class="progress-note mono">{{ progressText }}</span>

    <AppButton
      variant="accent"
      size="sm"
      :disabled="!store.auto || store.verified || runDisabled || store.deliberationPending"
      @click="store.dispatch('auto-run')"
    >
      <svg class="mini"><use :href="runIcon" /></svg>{{ runLabel }}
    </AppButton>

    <AppButton
      variant="ghost"
      size="sm"
      @click="store.toggleFlowPanel()"
    >{{ store.flowPanelOpen ? '收起编排' : '5 步编排' }}</AppButton>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()

const modeDesc = computed(() => {
  if (store.verified) return '01–05 已全部完成，执行结果已同步给用户'
  if (store.auto) return '一键运行后按 14 步自动链推进，可随时暂停'
  return '每个环节完成后，由你手动点击「下一步」继续'
})
const progressText = computed(() => {
  if (store.verified) return `已完成 ${store.autoTotal} / ${store.autoTotal}`
  if (store.autoRunning) return `运行中 ${store.autoSteps} / ${store.autoTotal}`
  if (store.auto && store.autoSteps > 0) return `已暂停 · 待人工重新触发（${store.autoSteps} / ${store.autoTotal}）`
  return store.auto ? `手动逐环节触发（0 / ${store.autoTotal}）` : '手动逐环节触发'
})
// FR-10：Gate 2 打开（含 hold-at-gate 挂起、Escape 取消后待重新授权）时，
// 一键运行不可用，须先在弹层完成授权；避免「续跑」绕过闸门。
const gateHolding = computed(() => store.gateOpen && !store.gateDone)
const runDisabled = computed(() => gateHolding.value)
const runLabel = computed(() => {
  if (store.deliberationPending) return '议事生成中'
  if (gateHolding.value) return '等待人工授权'
  if (store.autoRunning) return '暂停自动运行'
  if (store.auto && store.autoSteps > 0) return '续跑'
  return '一键运行'
})
const runIcon = computed(() => (store.autoRunning ? '#i-pause' : '#i-play'))
</script>

<style scoped>
.mode-bar {
  display: flex;
  align-items: center;
  gap: var(--s3);
  padding: 0 var(--s4);
  height: var(--rail-h);
  background: var(--surface);
  border-bottom: 1px solid var(--line);
  min-width: 0;
}
/* 几何约束：42 − 18(knob) − 2×3(padding) = 18，与 translateX(18px) 精确对齐，
   on/off 两态左右留白各 3px。3px 是轨道几何量，不是间距 token。 */
.mode-switch {
  display: inline-flex;
  align-items: center;
  width: 42px;
  height: 24px;
  padding: 0 3px;
  background: var(--line-strong);
  border: none;
  border-radius: 13px;
  cursor: pointer;
  font-family: var(--sans);
  color: var(--ink-soft);
  font-size: var(--fs-12);
  flex: 0 0 auto;
}
.mode-switch.on { background: var(--accent-strong); color: var(--surface); }
.knob {
  width: 18px; height: 18px; border-radius: var(--r-full);
  background: var(--surface); transition: transform var(--t-fast) var(--ease);
  flex: 0 0 auto;
}
.mode-switch.on .knob { transform: translateX(18px); }
.mode-text { display: flex; flex-direction: column; line-height: 1.3; min-width: 0; }
.mode-title { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink); }
.mode-desc { font-size: var(--fs-11); color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gate-opt {
  display: inline-flex; align-items: center; gap: var(--s1);
  font-size: var(--fs-11); color: var(--ink-soft); white-space: nowrap; cursor: pointer;
  flex: 0 0 auto;
}
.gate-opt input { accent-color: var(--accent-strong); }
.progress-note {
  margin-left: auto; flex: 0 0 auto;
  font-size: var(--fs-11); color: var(--muted); white-space: nowrap;
}
.mini { width: 13px; height: 13px; }
@media (max-width: 900px) {
  .mode-text { display: none; }
}
@media (max-width: 640px) {
  .mode-bar { flex-wrap: wrap; height: auto; padding: var(--s2) var(--s4); gap: var(--s2); }
  .gate-opt { order: 3; }
  .progress-note { margin-left: 0; }
}
</style>
