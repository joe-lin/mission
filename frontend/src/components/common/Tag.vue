<template>
  <!-- C10 · Tag（design.md §3.1：高 20px 圆角 4px；可选身份色圆点，非交互不进 tab 序列） -->
  <span class="tag">
    <span v-if="color" class="dot" :style="{ background: color }"></span>
    <slot>{{ label }}</slot>
  </span>
</template>

<script setup>
defineProps({
  label: { type: String, default: '' },
  color: { type: String, default: '' } // 可选：身份色（role/agent 色）
})
</script>

<style scoped>
.tag {
  display: inline-flex;
  align-items: center;
  gap: var(--s1);
  height: 20px;
  padding: 0 var(--s2);
  border-radius: 4px;
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
  line-height: 1;
  background: var(--paper-2);
  color: var(--muted);
  border: 1px solid var(--line);
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: var(--r-full);
  flex: 0 0 auto;
}
</style>
