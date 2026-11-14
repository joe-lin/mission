<template>
  <!-- C09 · TaskRow（design.md §3.1/§3.3/§6；FR-05/06/07/13）
       行容器不进 tab 序列；内部控件委托 C01。
       awaiting-reauth 由 status==='review' && !gateOpen && !gateDone 推导，
       显示「审批已取消 · 待重新授权」+ 盾牌 + 「重新提请授权」按钮，
       不出现 ✓ / 完成徽章 / 100% 进度（R12）。 -->
  <article class="task-row" :class="`task-row--${task.status}`" :aria-label="`任务 ${item.id} ${item.title}`">
    <div class="task-head">
      <span class="pid mono">{{ item.id }}</span>
      <h3 class="t-title">{{ item.title }}</h3>
      <StatusBadge
        :kind="awaitingReauth ? 'warn' : meta.kind"
        :label="awaitingReauth ? '审批已取消 · 待重新授权' : meta.label"
      >
        <svg v-if="meta.shield || awaitingReauth" class="mini"><use href="#i-shield" /></svg>
        {{ awaitingReauth ? '审批已取消 · 待重新授权' : meta.label }}
        <svg v-if="meta.check && !awaitingReauth" class="mini"><use href="#i-check" /></svg>
      </StatusBadge>
      <span class="pct mono">{{ task.progress }}%</span>
    </div>

    <ProgressBar
      :value="task.progress"
      :state="task.status === 'done' ? 'done' : task.status === 'blocked' ? 'blocked' : 'default'"
      :label="`${item.id} 进度`"
    />

    <div class="task-meta">
      <Tag :label="`派发 · ${agentName(item.agent)}`" :color="agentColor(item.agent)" />
      <Tag :label="levelName(item.level)" />
      <span class="note">{{ task.note }}</span>
    </div>

    <!-- FR-13：external 未授权时不得出现完成态；此状态区只展示中性/警示文案 -->
    <div v-if="awaitingReauth" class="reauth">
      <span class="reauth-txt">外部副作用未获授权，动作保持「待授权」，可重新提请。</span>
      <AppButton variant="ghost" size="sm" data-act="reopen-gate" @click="emit('reopen-gate', item.id)">
        重新提请授权
      </AppButton>
    </div>

    <!-- FR-07：blocked / escalated 显示三级处置；done 不显示 -->
    <div v-else-if="task.status === 'blocked' || task.status === 'escalated'" class="ops">
      <AppButton variant="ghost" size="sm" @click="emit('retry', item.id)">重试</AppButton>
      <AppButton variant="ghost" size="sm" @click="emit('reassign', item.id)">改派子 Agent</AppButton>
      <AppButton variant="ghost" size="sm" @click="emit('escalate', item.id)">转人工</AppButton>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import Tag from '@/components/common/Tag.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { agentName, agentColor, levelName } from '@/domain/registry.js'
import { STATUS_META } from '@/domain/engine.js'

const props = defineProps({
  item: { type: Object, required: true },
  task: { type: Object, required: true },
  gateOpen: { type: Boolean, default: false },
  gateDone: { type: Boolean, default: false }
})
const emit = defineEmits(['retry', 'reassign', 'escalate', 'reopen-gate'])

const meta = computed(() => STATUS_META[props.task.status] || STATUS_META.queued)
// design.md §3.3：不新增字段，由状态组合推导恢复态
const awaitingReauth = computed(() =>
  props.item.level === 'external' &&
  props.task.status === 'review' &&
  !props.gateOpen &&
  !props.gateDone
)
</script>

<style scoped>
.task-row {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  padding: var(--s3);
}
.task-row--done { border-color: var(--ok-line); }
.task-row--blocked { border-color: var(--bad-line); }
.task-row--review { border-color: var(--warn-line); }
.task-head { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; margin-bottom: var(--s2); }
.pid { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--accent-strong); }
.t-title { font-size: var(--fs-13); font-weight: var(--fw-700); color: var(--ink); flex: 1 1 auto; min-width: 120px; }
.mini { width: 12px; height: 12px; margin-right: 2px; }
.pct { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink-soft); flex: 0 0 auto; }
.task-meta { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; margin-top: var(--s2); }
.note { font-size: var(--fs-11); color: var(--muted); }
.ops, .reauth {
  display: flex;
  align-items: center;
  gap: var(--s2);
  flex-wrap: wrap;
  margin-top: var(--s3);
  padding-top: var(--s2);
  border-top: 1px dashed var(--line);
}
.reauth-txt { font-size: var(--fs-11); color: var(--warn); flex: 1 1 auto; min-width: 180px; }
@media (max-width: 640px) {
  /* R10：恢复控件整行显示，不折叠、不隐藏 */
  .reauth { flex-direction: column; align-items: stretch; }
  .reauth :deep(.app-btn) { width: 100%; }
}
</style>
