<template>
  <!-- C11 · StatusBadge（design.md §3.1/§6：语义色底 + 语义色字，须同时有颜色与文字标签） -->
  <span class="badge" :class="`badge--${kind}`">
    <slot>{{ label }}</slot>
  </span>
</template>

<script setup>
defineProps({
  kind: { type: String, default: 'default' }, // ok | warn | bad | info | default
  label: { type: String, default: '' }
})
</script>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 var(--s2);
  border-radius: 4px;
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
  line-height: 1;
  white-space: nowrap;
}
.badge--ok {
  background: var(--ok-bg);
  color: var(--ok);
  border: 1px solid var(--ok-line);
}
.badge--warn {
  background: var(--warn-bg);
  color: var(--warn);
  border: 1px solid var(--warn-line);
}
.badge--bad {
  background: var(--bad-bg);
  color: var(--bad);
  border: 1px solid var(--bad-line);
}
.badge--info,
.badge--default {
  background: var(--paper-2);
  color: var(--muted);
  border: 1px solid var(--line);
}
</style>
