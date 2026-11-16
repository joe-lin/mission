<template>
  <!-- L09 · Stage04Execution（FR-05/06/07/13；容器五态 N/A，交互委托 L05/C09/C01）
       OrchestratorHeader + TaskRow 列表；reopen-gate 为已登记动作透传（FR-13）。 -->
  <section class="stage" aria-labelledby="s4-title">
    <header class="stage-head">
      <h1 id="s4-title" class="stage-title serif">编排执行</h1>
      <p class="stage-sub">主 Agent 按能力注册表派发任务，按 EXEC_STEPS 逐项回写状态与进度。</p>
    </header>

    <OrchestratorHeader
      :exec-step="store.execStep"
      :exec-total="store.execSteps.length"
      :overall-pct="store.overallPct"
      :task-count="store.activePlan.length"
      :done-count="store.doneCount"
      :all-settled="store.allSettled"
      :gate-open="store.gateOpen"
      :gate-done="store.gateDone"
      :verified="store.verified"
      :master-status="store.fleetStats.master"
      :advance-loading="store.advanceInFlight"
      :deliberation-pending="store.deliberationPending"
      @advance="store.dispatch('advance')"
      @to-deliver="store.dispatch('to-deliver')"
    />

    <div class="task-list">
      <TaskRow
        v-for="p in store.activePlan"
        :key="p.id"
        :item="p"
        :task="runtimeOf(p.id)"
        :gate-open="store.gateOpen"
        :gate-done="store.gateDone"
        @retry="on('retry', $event)"
        @reassign="on('reassign', $event)"
        @escalate="on('escalate', $event)"
        @reopen-gate="store.dispatch('reopen-gate')"
      />
      <div v-if="store.activePlan.length === 0" class="empty">没有保留的计划项，请返回「计划确认」勾选。</div>
    </div>
  </section>
</template>

<script setup>
import OrchestratorHeader from '@/components/exec/OrchestratorHeader.vue'
import TaskRow from '@/components/exec/TaskRow.vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const on = (action, id) => store.dispatch(action, { id })

// 边界兜底：从 Stage04 回退到 Stage03 增项后未 confirm 又跳回时，
// 新增项还没有 task runtime；给一个 queued 占位避免 TaskRow 读 null.status 崩溃。
const runtimeOf = (id) => store.taskOf(id) || {
  status: 'queued', progress: 0, note: '尚未派发（请回计划确认后重新派发）', out: 0
}
</script>

<style scoped>
.stage { max-width: 760px; }
.stage-head { margin-bottom: var(--s4); }
.stage-title { font-size: var(--fs-25); font-weight: var(--fw-800); color: var(--ink); }
.stage-sub { margin-top: var(--s2); font-size: var(--fs-13); color: var(--muted); }
.task-list { display: flex; flex-direction: column; gap: var(--s2); margin-top: var(--s4); }
.empty {
  padding: var(--s6); text-align: center; font-size: var(--fs-12); color: var(--muted);
  background: var(--surface); border: 1px dashed var(--line-strong); border-radius: var(--r-md);
}
</style>
