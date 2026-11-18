<template>
  <!-- L10 · Stage05Delivery（FR-08 / Gate 3；容器五态 N/A，交互委托 C01）
       达成度 = round(done 数 / 保留任务数 × 100)；对照表含原始共识 / 约束边界 /
       执行路径 / 未完成项（BR-12 forbid 必须回显）；产出物清单按 done 与否 ✓ / !。
       FR-13：external 未授权项不得显示 ✓ 或完成表述。 -->
  <section class="stage" aria-labelledby="s5-title">
    <header class="stage-head">
      <h1 id="s5-title" class="stage-title serif">结果交付</h1>
      <p class="stage-sub">汇总执行结果，与原始共识逐项对照，验收后议题关闭。</p>
    </header>

    <div v-if="store.verified" class="verified-bar">
      <svg><use href="#i-check" /></svg>
      <span>已验收 · 本议题已关闭，执行结果已同步给用户</span>
    </div>

    <!-- 真反馈：5 步编排的服务端验收结论（写库事实源，刷新可复原） -->
    <div v-if="store.flowFinalReport" class="card flow-verdict" :class="verdictClass">
      <div class="card-title">编排验收结论 <span class="mono flow-verdict-from">服务端事实源</span></div>
      <div class="verdict-line">
        <StatusBadge
          :kind="store.flowFinalReport.status === 'PASS' ? 'ok' : 'warn'"
          :label="store.flowFinalReport.status"
        />
        <span class="verdict-summary">{{ store.flowFinalReport.summary }}</span>
      </div>
      <ul v-if="verdictIssues.length" class="verdict-issues">
        <li v-for="(issue, i) in verdictIssues" :key="i">{{ issue }}</li>
      </ul>
      <div v-if="verdictIssues.length" class="verdict-actions">
        <AppButton variant="ghost" size="sm" @click="rerunFlow">按问题重跑编排</AppButton>
        <span class="verdict-hint">重跑会按计划书真实派发子任务并重新验收，产物只追加审计。</span>
      </div>
    </div>

    <div class="achievement-card">
      <div class="ach-left">
        <div class="ach-label">目标达成度</div>
        <div class="ach-num mono">{{ flowDelivery.present ? flowDelivery.achievement : store.achievement }}<span>%</span></div>
        <div class="ach-sub mono">
          {{ flowDelivery.present ? flowDelivery.doneCount : store.doneCount }} /
          {{ flowDelivery.present ? flowDelivery.total : store.activePlan.length }} 项完成
        </div>
      </div>
      <div class="ach-right">
        <ProgressBar
          :value="flowDelivery.present ? flowDelivery.achievement : store.achievement"
          :state="(flowDelivery.present ? flowDelivery.achievement : store.achievement) === 100 ? 'done' : 'default'"
          label="目标达成度"
        />
        <p v-if="flowDelivery.present" class="ach-hint">按编排 Step 4 真实派发的子任务计算，与上方验收结论同源。</p>
        <p v-else class="ach-hint">按「已完成」任务数 / 保留任务数计算；转人工项计入收敛但不计入分子（BR-05）。</p>
      </div>
    </div>

    <div class="card">
      <div class="card-title">与原始共识对照</div>
      <dl class="compare">
        <div class="cmp-row">
          <dt>原始共识</dt>
          <dd class="serif">
            {{ consensus.tx }}
            <span v-if="store.deliberationSource === 'dynamic'" class="mono">（服务端逐角色动态生成）</span>
          </dd>
        </div>
        <div class="cmp-row">
          <dt>约束边界</dt>
          <dd>
            <span class="kv">预算 {{ store.budget }}</span>
            <span class="kv">周期 {{ store.deadline }}</span>
            <span class="kv forbid"><svg class="mini"><use href="#i-shield" /></svg>{{ store.forbid }}</span>
          </dd>
        </div>
        <div class="cmp-row">
          <dt>执行路径</dt>
          <dd class="mono path">Stage 01 提交议题 → 02 专家议事 → 03 计划确认 → 04 编排执行 → 05 结果交付</dd>
        </div>
        <div v-if="flowDelivery.present ? flowDelivery.unfinished.length : store.unfinished.length" class="cmp-row">
          <dt>未完成项</dt>
          <dd>
            <ul class="unfinished">
              <template v-if="flowDelivery.present">
                <li v-for="t in flowDelivery.unfinished" :key="t.code">
                  <StatusBadge :kind="t.status === 'failed' ? 'bad' : 'warn'" :label="t.label" />
                  <span class="mono">{{ t.code }}</span> {{ t.title }}
                </li>
              </template>
              <template v-else>
                <li v-for="p in store.unfinished" :key="p.id">
                  <StatusBadge kind="warn" label="未完成" />
                  <span class="mono">{{ p.id }}</span> {{ p.title }}
                </li>
              </template>
            </ul>
          </dd>
        </div>
      </dl>
    </div>

    <div class="card">
      <div class="card-title">产出物清单</div>
      <ul class="deliver-list">
        <template v-if="flowDelivery.present">
          <li v-for="t in flowDelivery.deliverables" :key="t.code">
            <span class="mark" :class="{ ok: t.status === 'done' }">
              <svg v-if="t.status === 'done'"><use href="#i-check" /></svg>
              <svg v-else><use href="#i-alert" /></svg>
            </span>
            <span class="d-name"><span class="mono">{{ t.code }}</span> {{ t.title }}</span>
            <span class="d-state">{{ t.status === 'done' ? t.headline : t.label }}</span>
          </li>
        </template>
        <template v-else>
          <li v-for="p in store.activePlan" :key="p.id">
            <span class="mark" :class="{ ok: store.taskOf(p.id)?.status === 'done' }">
              <svg v-if="store.taskOf(p.id)?.status === 'done'"><use href="#i-check" /></svg>
              <svg v-else><use href="#i-alert" /></svg>
            </span>
            <span class="d-name"><span class="mono">{{ p.id }}</span> {{ p.title }}</span>
            <span class="d-state">{{ store.taskOf(p.id)?.status === 'done' ? p.dod : statusLabel(store.taskOf(p.id)?.status) }}</span>
          </li>
        </template>
      </ul>
    </div>

    <!-- #6 交付记录：requirement_id 别名 + 服务端采集的 token 用量（只读审计摘要） -->
    <div class="card delivery-record">
      <div class="card-title">
        交付记录
        <AppButton variant="ghost" size="sm" :loading="store.deliveryLoading" @click="store.loadDeliveryRecord()">刷新</AppButton>
      </div>
      <p v-if="store.deliveryError" class="record-empty is-error" role="alert">{{ store.deliveryError }}</p>
      <p v-else-if="!deliveryRecord" class="record-empty">暂无可导出的交付记录（议题未落库或无编排审计）</p>
      <template v-else>
        <dl class="record-grid">
          <div class="record-row">
            <dt>需求编号</dt>
            <dd class="mono">REQ-{{ deliveryRecord.requirement_id }}</dd>
          </div>
          <div class="record-row">
            <dt>验收结论</dt>
            <dd><StatusBadge :kind="deliveryRecord.verdict_status === 'PASS' ? 'ok' : 'default'" :label="deliveryRecord.verdict_status || '未验收'" /></dd>
          </div>
          <div class="record-row">
            <dt>Prompt tokens</dt>
            <dd class="mono">{{ deliveryRecord.token_usage.collected ? deliveryRecord.token_usage.prompt_tokens : '—' }}</dd>
          </div>
          <div class="record-row">
            <dt>Completion tokens</dt>
            <dd class="mono">{{ deliveryRecord.token_usage.collected ? deliveryRecord.token_usage.completion_tokens : '—' }}</dd>
          </div>
          <div class="record-row">
            <dt>合计 tokens</dt>
            <dd class="mono">{{ deliveryRecord.token_usage.collected ? deliveryRecord.token_usage.total_tokens : '—' }}</dd>
          </div>
          <div class="record-row">
            <dt>采集调用数</dt>
            <dd class="mono">{{ deliveryRecord.token_usage.collected ? deliveryRecord.token_usage.calls : '—' }}</dd>
          </div>
        </dl>
        <p class="record-note">
          {{ deliveryRecord.token_usage.collected
            ? deliveryRecord.cost_note
            : '成本未采集：底层响应未返回 token 用量，不按 0 消耗展示。' }}
        </p>
      </template>
    </div>

    <div class="action-row">
      <AppButton
        variant="accent"
        :disabled="store.verified || store.deliberationPending"
        @click="store.dispatch('verify')"
      >
        验收并关闭议题
      </AppButton>
      <AppButton
        variant="ghost"
        :disabled="store.verified || store.deliberationPending"
        @click="store.dispatch('back-exec')"
      >
        退回执行补救
      </AppButton>
    </div>
  </section>
</template>

<script setup>
import { computed, watch } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useMissionStore } from '@/stores/mission.js'
import { STATUS_META } from '@/domain/engine.js'

const store = useMissionStore()
// D4 响应性：同 Stage02——getter 须经 computed 透传，否则固化挂载瞬间的 fixture 基线。
const consensus = computed(() => store.consensus)
// 编排口径：走完 5 步后从 Step 4 子任务派生，与验收报告同源；
// present=false 时回退本地引擎态（Stage 01–04 本地推进模式）。
const flowDelivery = computed(() => store.flowDelivery)
// #6：交付记录属服务端审计摘要，进入本阶段（或切换议题）时按当前议题拉取。
const deliveryRecord = computed(() => store.deliveryRecord)
watch(
  () => store.missionId,
  (id) => { if (id != null) store.loadDeliveryRecord(id) },
  { immediate: true }
)
const statusLabel = (st) => (STATUS_META[st] || { label: '未派发' }).label

const verdictClass = computed(() =>
  store.flowFinalReport?.status === 'PASS' ? 'is-pass' : 'is-reject')
const verdictIssues = computed(() =>
  Array.isArray(store.flowFinalReport?.issues) ? store.flowFinalReport.issues : [])
const rerunFlow = () => {
  if (!store.flowPanelOpen) store.toggleFlowPanel()
  store.runMissionFlow(store.flowMode || 'dry_run')
}
</script>

<style scoped>
.stage { max-width: 760px; }
.stage-head { margin-bottom: var(--s3); }
.stage-title { font-size: var(--fs-25); font-weight: var(--fw-800); color: var(--ink); }
.stage-sub { margin-top: var(--s1); font-size: var(--fs-13); color: var(--muted); }
.verified-bar {
  display: flex; align-items: center; gap: var(--s2);
  background: var(--ok-bg); color: var(--ok);
  border: 1px solid var(--ok-line); border-radius: var(--r-md);
  padding: var(--s2); font-size: var(--fs-13); font-weight: var(--fw-700);
  margin-bottom: var(--s3);
}
.verified-bar svg { width: 18px; height: 18px; }
.achievement-card {
  display: flex; align-items: center; gap: var(--s4);
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--r-md); box-shadow: var(--sh-sm);
  padding: var(--s3); margin-bottom: var(--s3);
}
.ach-left { flex: 0 0 auto; }
.ach-label { font-size: var(--fs-12); color: var(--muted); }
.ach-num { font-size: var(--fs-44); font-weight: var(--fw-900); color: var(--accent-strong); line-height: 1.1; }
.ach-num span { font-size: var(--fs-21); }
.ach-sub { font-size: var(--fs-11); color: var(--muted); }
.ach-right { flex: 1 1 auto; min-width: 0; }
.ach-hint { font-size: var(--fs-11); color: var(--muted); line-height: 1.6; margin-top: var(--s2); }
.card {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--r-md); box-shadow: var(--sh-sm);
  padding: var(--s3); margin-bottom: var(--s3);
}
.card-title { font-size: var(--fs-13); font-weight: var(--fw-700); color: var(--ink); margin-bottom: var(--s2); }
.flow-verdict.is-pass { border-left: 3px solid var(--ok); }
.flow-verdict.is-reject { border-left: 3px solid var(--warn); }
.flow-verdict-from { float: right; font-size: var(--fs-11); color: var(--muted); font-weight: 400; }
.verdict-line { display: flex; align-items: flex-start; gap: var(--s2); font-size: var(--fs-12); }
.verdict-summary { color: var(--ink-soft); line-height: 1.6; }
.verdict-issues { margin: var(--s1) 0 0; padding-left: 18px; color: var(--muted); font-size: var(--fs-11); line-height: 1.6; }
.verdict-actions { display: flex; align-items: center; gap: var(--s2); margin-top: var(--s2); flex-wrap: wrap; }
.verdict-hint { font-size: var(--fs-11); color: var(--muted); }
.compare { margin: 0; }
.cmp-row {
  display: grid; grid-template-columns: 84px 1fr; gap: var(--s2);
  padding: var(--s1) 0; border-bottom: 1px dashed var(--line);
  font-size: var(--fs-12);
}
.cmp-row:last-child { border-bottom: none; }
.cmp-row dt { color: var(--muted); }
.cmp-row dd { margin: 0; color: var(--ink-soft); line-height: 1.6; }
.kv { display: inline-block; background: var(--paper-2); border-radius: 3px; padding: 0 var(--s2); margin: 0 var(--s1) var(--s1) 0; }
.kv.forbid { display: inline-flex; align-items: center; gap: var(--s1); color: var(--bad); background: var(--bad-bg); }
.mini { width: 12px; height: 12px; }
.path { font-size: var(--fs-11); }
.unfinished { list-style: none; margin: 0; padding: 0; }
.unfinished li { display: flex; align-items: center; gap: var(--s2); padding: var(--s1) 0; }
.deliver-list { list-style: none; margin: 0; padding: 0; }
.deliver-list li { display: flex; align-items: center; gap: var(--s2); padding: var(--s1) 0; border-bottom: 1px dashed var(--line); font-size: var(--fs-12); }
.deliver-list li:last-child { border-bottom: none; }
.mark {
  flex: 0 0 auto; width: 20px; height: 20px; border-radius: var(--r-full);
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--bad-bg); color: var(--bad);
}
.mark.ok { background: var(--ok-bg); color: var(--ok); }
.mark svg { width: 12px; height: 12px; }
.d-name { flex: 1 1 auto; min-width: 0; color: var(--ink); }
.d-state { flex: 0 0 auto; max-width: 45%; text-align: right; color: var(--muted); font-size: var(--fs-11); }
.action-row { display: flex; gap: var(--s2); flex-wrap: wrap; }
/* #6 交付记录 / 成本采集摘要 */
.delivery-record .card-title { display: flex; align-items: center; justify-content: space-between; gap: var(--s2); }
.record-empty { margin: 0; padding: var(--s3) 0; font-size: var(--fs-12); color: var(--muted); text-align: center; }
.record-empty.is-error { color: var(--bad); }
.record-grid { margin: 0; }
.record-row {
  display: grid; grid-template-columns: 140px 1fr; gap: var(--s2);
  padding: var(--s1) 0; border-bottom: 1px dashed var(--line);
  font-size: var(--fs-12);
}
.record-row:last-child { border-bottom: none; }
.record-row dt { color: var(--muted); }
.record-row dd { margin: 0; color: var(--ink-soft); }
.record-note { margin: var(--s3) 0 0; font-size: var(--fs-11); color: var(--muted); }
@media (max-width: 640px) {
  .record-row { grid-template-columns: 1fr; gap: 2px; }
  .achievement-card { flex-direction: column; align-items: stretch; }
  .cmp-row { grid-template-columns: 1fr; gap: 2px; }
  .action-row :deep(.app-btn) { flex: 1 1 100%; }
  .deliver-list li { flex-wrap: wrap; }
  .d-state { max-width: 100%; text-align: left; }
}
</style>
