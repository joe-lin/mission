<template>
  <!-- C15 宿主 · EventStream（FR-09 时间倒序；design.md §3.1/§6 语义色与空态文案）
       info=--ink-soft / ok=--ok / warn=--bad / gate=--warn 加粗；11px 行、时间等宽。 -->
  <div class="event-stream">
    <div class="panel-title">事件流 <span v-if="store.events.length" class="count mono">{{ store.events.length }} 条</span></div>
    <p v-if="hasRealTime" class="hint">时间为服务端记录的真实时刻（含日期，按本机时区显示）。</p>
    <div v-if="store.events.length === 0" class="empty">
      暂无事件。提交议题后，主 Agent 的派发与回写会逐条记录在这里。
    </div>
    <ul v-else class="log">
      <li v-for="e in ordered" :key="e.seq" class="log-item" :class="`kind-${e.kind}`">
        <span class="tm mono">{{ e.at ? formatGeneratedAt(e.at, 'time') : e.tm }}</span>
        <span class="tx">
          {{ e.tx }}
          <span v-if="e.at" class="at mono">{{ formatGeneratedAt(e.at) }}</span>
        </span>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import { formatGeneratedAt } from '@/domain/format.js'

const store = useMissionStore()
// BR-08 只追加不删改；展示按时间倒序（FR-09），不改底层数组顺序
const ordered = computed(() => [...store.events].reverse())
const hasRealTime = computed(() => store.events.some((e) => e.at))
</script>

<style scoped>
.event-stream {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  padding: var(--s3);
}
.panel-title {
  display: flex; align-items: center; justify-content: space-between;
  font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink);
  margin-bottom: var(--s2);
  padding-bottom: var(--s2);
  border-bottom: 1px solid var(--line);
}
.count { font-size: var(--fs-11); font-weight: var(--fw-400); color: var(--muted); }
.hint { font-size: var(--fs-11); color: var(--muted); margin: 0 0 var(--s1); }
.empty { font-size: var(--fs-12); color: var(--muted); line-height: 1.7; padding: var(--s3) 0; }
.log { list-style: none; margin: 0; padding: 0; max-height: 360px; overflow-y: auto; }
.log-item {
  display: flex; gap: var(--s2);
  font-size: var(--fs-11); line-height: 1.7;
  padding: var(--s1) 0; border-bottom: 1px dashed var(--line);
}
.log-item:last-child { border-bottom: none; }
.log-item .tm { flex: 0 0 auto; color: var(--muted); }
.log-item .tx { color: var(--ink-soft); }
.log-item .at { display: block; font-size: var(--fs-11); color: var(--muted); }
.log-item.kind-ok .tx { color: var(--ok); }
.log-item.kind-warn .tx { color: var(--bad); }
.log-item.kind-gate .tx { color: var(--warn); font-weight: var(--fw-700); }
</style>
