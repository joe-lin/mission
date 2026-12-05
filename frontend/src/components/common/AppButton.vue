<template>
  <!-- C01 · AppButton（design.md §3.1：高 32px / sm 26px，圆角 --r-sm，三态变体） -->
  <button
    class="app-btn"
    :class="[
      `app-btn--${variant}`,
      size === 'sm' ? 'app-btn--sm' : '',
      { 'is-loading': loading, 'is-disabled': disabled }
    ]"
    :disabled="disabled || loading"
    @click="onClick"
  >
    <span v-if="loading" class="spinner"><svg class="icon"><use href="#i-refresh" /></svg></span>
    <span class="label"><slot>按钮</slot></span>
  </button>
</template>

<script setup>
const props = defineProps({
  variant: { type: String, default: 'primary' }, // primary | accent | ghost | danger
  size: { type: String, default: 'md' }, // md | sm
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false }
})
const emit = defineEmits(['click'])

function onClick(e) {
  if (props.disabled || props.loading) return
  emit('click', e)
}
</script>

<style scoped>
.app-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--s2);
  height: 32px;
  padding: 0 var(--s4);
  border-radius: var(--r-sm);
  font-size: var(--fs-13);
  font-weight: var(--fw-600);
  font-family: var(--sans);
  border: 1px solid transparent;
  cursor: pointer;
  /* C01：按钮作为 flex item 不允许被压缩，标签永不折行。
     缺这两条时窄容器会把「一键运行」折成两行并溢出 26px 高度被裁切。 */
  white-space: nowrap;
  flex-shrink: 0;
  user-select: none;
  transition: transform var(--t-fast) var(--ease), background var(--t-fast) var(--ease),
    box-shadow var(--t-fast) var(--ease);
}
.app-btn--sm {
  height: 26px;
  padding: 0 var(--s3);
  font-size: var(--fs-12);
}
.app-btn--primary {
  background: var(--ink);
  color: var(--paper);
}
.app-btn--primary:hover:not(.is-disabled):not(.is-loading) {
  background: var(--accent-strong);
  transform: translateY(-1px);
  box-shadow: var(--sh-sm);
}
.app-btn--accent {
  background: var(--accent-strong);
  color: var(--surface);
}
.app-btn--accent:hover:not(.is-disabled):not(.is-loading) {
  background: var(--accent-strong-hover);
  transform: translateY(-1px);
  box-shadow: var(--sh-sm);
}
.app-btn--ghost {
  background: var(--surface);
  color: var(--ink);
  border-color: var(--line-strong);
}
.app-btn--ghost:hover:not(.is-disabled):not(.is-loading) {
  background: var(--paper-2);
}
.app-btn--danger {
  background: var(--bad);
  color: #fff;
  border-color: var(--bad);
}
.app-btn--danger:hover:not(.is-disabled):not(.is-loading) {
  background: var(--bad);
  filter: brightness(0.92);
}
.app-btn:active:not(.is-disabled):not(.is-loading) {
  transform: translateY(0);
}
.app-btn.is-disabled {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
}
.app-btn.is-loading {
  cursor: progress;
}
.spinner {
  display: inline-flex;
}
.spinner .icon {
  width: 14px;
  height: 14px;
  animation: app-btn-spin var(--t-pulse) linear infinite;
}
@keyframes app-btn-spin {
  to {
    transform: rotate(360deg);
  }
}
.icon {
  width: 16px;
  height: 16px;
}
</style>
