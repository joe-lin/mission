<template>
  <!-- C12 · ProgressBar（design.md §3.1/§6：5px 高，--paper-2 槽，填充 --accent；
       done → --ok，blocked → --bad；非交互，role=progressbar + aria-valuenow 供读屏） -->
  <div
    class="progress"
    role="progressbar"
    :aria-valuenow="clamped"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-label="label || '任务进度'"
  >
    <div class="fill" :class="`fill--${state}`" :style="{ width: clamped + '%' }"></div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  state: { type: String, default: 'default' }, // default | done | blocked
  label: { type: String, default: '' }
})
const clamped = computed(() => Math.max(0, Math.min(100, Math.round(Number(props.value) || 0))))
</script>

<style scoped>
.progress {
  width: 100%;
  height: 5px;
  background: var(--paper-2);
  border-radius: var(--r-full);
  overflow: hidden;
}
.fill {
  height: 100%;
  background: var(--accent);
  border-radius: var(--r-full);
  transition: width var(--t-progress) var(--ease);
}
.fill--done { background: var(--ok); }
.fill--blocked { background: var(--bad); }
</style>
