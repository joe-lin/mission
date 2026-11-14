<template>
  <!-- C14 宿主 · ToastHost（design.md §3.1：底部居中，--ink 底 --paper 字；
       role=status + aria-live=polite，不抢焦点、pointer-events none） -->
  <Teleport to="body">
    <div class="toast-host" role="status" aria-live="polite" aria-atomic="true">
      <div v-if="toast" :key="toast.seq" class="toast on">
        <svg class="ico"><use href="#i-alert" /></svg>
        <span>{{ toast.text }}</span>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, watch, onBeforeUnmount } from 'vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
let timer = null
let currentSeq = 0

// 宿主组件从 store getter 取值（arch.md §7.2）
const toast = computed(() => store.toast)

watch(
  toast,
  (val) => {
    if (!val) return
    if (val.seq === currentSeq) return
    currentSeq = val.seq
    clearTimeout(timer)
    timer = setTimeout(() => store.clearToast(), 2600)
  }
)

onBeforeUnmount(() => clearTimeout(timer))
</script>

<style scoped>
.toast-host {
  position: fixed;
  left: 50%;
  bottom: var(--s6);
  transform: translateX(-50%);
  z-index: 1100;
  pointer-events: none;
}
.toast {
  display: inline-flex;
  align-items: center;
  gap: var(--s2);
  max-width: min(420px, 90vw);
  padding: var(--s2) var(--s4);
  background: var(--ink);
  color: var(--paper);
  border-radius: var(--r-sm);
  box-shadow: var(--sh-md);
  font-size: var(--fs-12);
  line-height: 1.6;
  opacity: 0;
  transform: translateY(6px);
  transition: opacity var(--t-toast) var(--ease), transform var(--t-toast) var(--ease);
}
.toast.on { opacity: 1; transform: translateY(0); }
.ico { width: 15px; height: 15px; flex: 0 0 auto; }
</style>
