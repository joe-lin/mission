<template>
  <!-- L08 · Stage03Plan（FR-04 / Gate 1；容器五态 N/A，交互委托 C08/C01）
       PlanRow 列表 + 4 项统计行（随勾选实时重算）+ 增项/确认。 -->
  <section class="stage" aria-labelledby="s3-title">
    <header class="stage-head">
      <h1 id="s3-title" class="stage-title serif">计划确认</h1>
      <p class="stage-sub">把共识编译为可派发的计划契约，派发前可勾选、改派、增删（闸门 1）。</p>
    </header>

    <div class="stats-bar">
      <div class="stat"><span class="v mono">{{ stats.tasks }}</span><span class="k">项任务</span></div>
      <div class="stat"><span class="v mono">{{ stats.types }}</span><span class="k">类任务类型</span></div>
      <div class="stat"><span class="v mono">{{ stats.deps }}</span><span class="k">项带依赖</span></div>
      <div class="stat"><span class="v mono">{{ stats.gates }}</span><span class="k">项需人工授权</span></div>
    </div>

    <div class="plan-toolbar">
      <span class="plan-source">
        计划来源：<strong>{{ sourceLabel }}</strong>
      </span>
      <AppButton
        variant="ghost"
        :disabled="store.planGenerating || store.verified || store.missionId == null"
        @click="store.generatePlan('dry_run')"
      >
        <svg class="mini"><use href="#i-refresh" /></svg>按议题重新草拟
      </AppButton>
    </div>
    <p v-if="store.planError" class="plan-warn" role="alert">{{ store.planError }}</p>

    <div class="plan-list">
      <PlanRow
        v-for="p in store.plan"
        :key="p.id"
        :item="p"
        @toggle-plan="onToggle"
        @cycle-agent="onCycle"
        @remove-plan="onRemove"
      />
      <div v-if="store.plan.length === 0" class="empty">计划列表为空。请增加计划项后再确认派发。</div>
    </div>

    <div class="action-row">
      <AppButton variant="ghost" :disabled="store.verified" @click="store.dispatch('add-plan')">
        <svg class="mini"><use href="#i-plus" /></svg>增加计划项
      </AppButton>
      <AppButton
        variant="accent"
        :disabled="stats.tasks === 0 || store.verified || store.deliberationPending"
        @click="store.dispatch('confirm')"
      >
        确认计划并派发给主 Agent
      </AppButton>
    </div>
    <p class="foot-note">
      <svg class="mini"><use href="#i-shield" /></svg>
      权限级别为「外部副作用」的任务会在 Gate 2 拦截，执行前须人工授权。
    </p>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import PlanRow from '@/components/plan/PlanRow.vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
// getter 必须经 computed 保持响应性（勾选后四个数字实时重算，FR-04）
const stats = computed(() => store.planStats)
// 计划来源标签：让「固定 5 项种子」与「按议题动态生成」在界面上可区分。
const sourceLabel = computed(() => ({
  seed: '演示基线（固定 5 项）',
  rule: '按议题草拟',
  llm: '真实生成',
  server: '服务端已落库'
}[store.planSource] || '演示基线'))
const onToggle = (id) => store.dispatch('toggle-plan', { id })
const onCycle = (id) => store.dispatch('cycle-agent', { id })
const onRemove = (id) => store.dispatch('remove-plan', { id })
</script>

<style scoped>
.stage { max-width: 760px; }
.stage-head { margin-bottom: var(--s4); }
.stage-title { font-size: var(--fs-25); font-weight: var(--fw-800); color: var(--ink); }
.stage-sub { margin-top: var(--s2); font-size: var(--fs-13); color: var(--muted); }
.stats-bar {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--s2);
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--r-md); box-shadow: var(--sh-sm);
  padding: var(--s3); margin-bottom: var(--s4);
}
.stat { display: flex; flex-direction: column; gap: 2px; align-items: center; }
.v { font-size: var(--fs-21); font-weight: var(--fw-800); color: var(--accent-strong); }
.k { font-size: var(--fs-11); color: var(--muted); }
.plan-list { display: flex; flex-direction: column; gap: var(--s2); margin-bottom: var(--s4); }
.plan-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s2); flex-wrap: wrap; margin-bottom: var(--s2);
}
.plan-source { font-size: var(--fs-11); color: var(--muted); }
.plan-source strong { color: var(--ink); font-weight: var(--fw-700); }
.plan-warn {
  margin: 0 0 var(--s2); padding: var(--s2) var(--s3);
  font-size: var(--fs-11); color: var(--danger);
  background: var(--surface); border: 1px solid var(--line-strong);
  border-radius: var(--r-md);
}
.empty {
  padding: var(--s6); text-align: center; font-size: var(--fs-12); color: var(--muted);
  background: var(--surface); border: 1px dashed var(--line-strong); border-radius: var(--r-md);
}
.action-row { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; }
.mini { width: 14px; height: 14px; }
.foot-note {
  display: flex; align-items: center; gap: var(--s1);
  font-size: var(--fs-11); color: var(--muted); margin-top: var(--s3);
}
@media (max-width: 640px) {
  .stats-bar { grid-template-columns: repeat(2, 1fr); }
  .action-row :deep(.app-btn) { flex: 1 1 100%; }
}
</style>
