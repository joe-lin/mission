<template>
  <!-- L01 · App 应用根容器（design.md 3.0.1） -->
  <div class="app">
    <SvgSymbols />
    <TopBar />

    <!-- F03 · 刷新复原横幅（loading / error+重试 / empty 三态；ready 不显示） -->
    <div v-if="store.recoveryStatus==='loading'" class="recovery-bar is-loading" role="status">
      <span class="recovery-spin" aria-hidden="true"></span>
      <span>正在从服务端恢复议题…</span>
    </div>
    <div v-else-if="store.recoveryStatus==='error'" class="recovery-bar is-error" role="alert">
      <svg class="mini"><use href="#i-alert" /></svg>
      <span>{{ store.error || '恢复议题失败' }}</span>
      <button class="recovery-retry" type="button" @click="store.retryResume()">重试</button>
    </div>
    <div v-else-if="store.recoveryStatus==='empty'" class="recovery-bar is-empty">
      未找到该议题（可能已删除），已回到初始状态。
    </div>

    <!-- 顶栏独立 Tab · 历史提案：只读服务端审计，展开可查看每轮当时的验收结论 -->
    <section v-if="store.topView === 'history'" class="history-view" role="region" aria-label="历史提案">
      <header class="history-head">
        <div>
          <h3>历史提案</h3>
          <p class="history-sub">服务端审计事实源 · 展开查看每轮验收结论 · 共 {{ store.historyTotal }} 条</p>
        </div>
        <AppButton variant="ghost" size="sm" :loading="store.historyLoading" @click="store.loadMissionHistory()">刷新</AppButton>
      </header>
      <p v-if="store.historyError" class="history-empty is-error" role="alert">{{ store.historyError }}</p>
      <p v-else-if="store.historyLoading && !historyItems.length" class="history-empty">正在加载历史提案…</p>
      <p v-else-if="!historyItems.length" class="history-empty">暂无已落库的提案</p>
      <ul v-else class="history-list">
        <li v-for="m in historyItems" :key="m.id" class="history-item">
          <div class="history-row">
            <span class="history-id">#{{ m.id }}</span>
            <div class="history-main">
              <p class="history-topic" :title="m.topic">{{ m.topic }}</p>
              <p class="history-meta">{{ m.createdAt }} · 阶段 {{ m.stage }}/{{ m.maxStage }} · 已完成 {{ m.stepsDone }} 步</p>
            </div>
            <StatusBadge :kind="m.statusKind" :label="m.statusLabel" />
            <div class="history-actions">
              <AppButton variant="ghost" size="sm" @click="store.toggleHistoryRounds(m.id)">
                {{ store.expandedHistoryId === m.id ? '收起结论' : '查看结论' }}
              </AppButton>
              <AppButton variant="accent" size="sm" @click="store.openHistoryMission(m.id)">打开议题</AppButton>
              <button class="history-delete" type="button" @click="store.deleteHistoryMission(m.id, m.deleteMode)">删除</button>
            </div>
          </div>
          <p v-if="m.summary" class="history-summary" :title="m.summary">{{ m.summary }}</p>
          <div v-if="store.expandedHistoryId === m.id" class="history-rounds">
            <p v-if="historyRounds[m.id] && historyRounds[m.id].error" class="history-empty is-error">
              {{ historyRounds[m.id].error }}
            </p>
            <p v-else-if="!historyRounds[m.id]" class="history-empty">正在读取该议题的历史轮次…</p>
            <template v-else-if="historyRounds[m.id].rounds.length">
              <article v-for="r in historyRounds[m.id].rounds" :key="r.flowId" class="history-round">
                <header class="history-round-head">
                  <span class="history-round-no">
                    第 {{ r.roundNo }} 轮<span v-if="r.isLatest" class="history-round-latest">· 最近</span>
                  </span>
                  <StatusBadge :kind="r.verdictKind" :label="r.verdictLabel" />
                  <span class="history-round-mode">{{ r.mode }}</span>
                  <span class="history-round-time">{{ r.startedAt }}</span>
                </header>
                <p class="history-round-summary" :title="r.summary">{{ r.summary }}</p>
                <p v-if="r.status === 'failed'" class="history-round-reason">{{ r.reason }}</p>
                <template v-if="r.issues.length">
                  <p class="history-round-issues-title">遗留问题 {{ r.issues.length }} 项</p>
                  <ul class="history-round-issues">
                    <li v-for="(issue, i) in r.issues" :key="i">{{ issue }}</li>
                  </ul>
                </template>
                <template v-if="r.rollbacks.length">
                  <p class="history-round-rollbacks-title">退回记录 {{ r.rollbacks.length }} 次</p>
                  <ul class="history-round-rollbacks">
                    <li v-for="(rb, i) in r.rollbacks" :key="i">
                      <span class="mono">{{ rb.at }}</span>
                      <span class="history-round-rollback-act">{{ rb.label }}到 {{ rb.stepLabel }}</span>
                      <span class="history-round-rollback-reason">{{ rb.reason }}</span>
                    </li>
                  </ul>
                </template>
                <details class="history-round-meta">
                  <summary>技术标识</summary>
                  <span class="mono">{{ r.flowId }}</span>
                </details>
              </article>
            </template>
            <p v-else class="history-empty">该议题尚无编排轮次</p>
          </div>
        </li>
      </ul>
    </section>

    <!-- #7 顶栏独立 Tab · 待我处理：跨议题 Gate 审批收件箱（只读聚合） -->
    <section v-if="store.topView === 'review'" class="review-view" role="region" aria-label="待我处理">
      <header class="review-head">
        <div>
          <h3>待我处理</h3>
          <p class="review-sub">跨议题人工审批 · 事实源 mission.gate_open · 共 {{ store.pendingGatesTotal }} 项</p>
        </div>
        <AppButton variant="ghost" size="sm" :loading="store.pendingGatesLoading" @click="store.fetchPendingGates()">刷新</AppButton>
      </header>
      <p v-if="store.pendingGatesError" class="review-empty is-error" role="alert">{{ store.pendingGatesError }}</p>
      <p v-else-if="store.pendingGatesLoading && !store.pendingGates.length" class="review-empty">正在加载待处理事项…</p>
      <p v-else-if="!store.pendingGates.length" class="review-empty">暂无待处理的人工审批</p>
      <ul v-else class="review-list">
        <li v-for="g in store.pendingGates" :key="g.mission_id" class="review-item">
          <div class="review-row">
            <span class="review-id">#{{ g.mission_id }}</span>
            <div class="review-main">
              <p class="review-topic" :title="g.topic">{{ g.topic }}</p>
              <p class="review-meta">{{ g.gate_label }} · 开门 {{ g.opened_at }} · 阶段 {{ g.stage }}/5 · 执行步 {{ g.exec_step }}</p>
            </div>
            <StatusBadge kind="warn" :label="g.gate_label" />
            <div class="review-actions">
              <AppButton variant="accent" size="sm" @click="store.openPendingGate(g)">去审批</AppButton>
            </div>
          </div>
          <p class="review-budget">预算 {{ g.budget }} · 截止 {{ g.deadline }}</p>
        </li>
      </ul>
    </section>

    <div v-if="!['history', 'review'].includes(store.topView)" class="rail-row">
      <StageRail />
      <ModeBar />
    </div>
    <!-- Mission Control · 5 步 Agent 编排面板（内联于 L01，守住 21 个 .vue 基线） -->
    <section v-if="!['history', 'review'].includes(store.topView) && store.flowPanelOpen" class="flow-panel" role="region" aria-label="5 步 Agent 编排">
      <header class="flow-head">
        <div>
          <h3>5 步 Agent 编排</h3>
          <p class="flow-sub">逐步调用（经服务端唯一闸门）· 产物写 append-only 审计 · 不新增表</p>
        </div>
        <button class="flow-close" type="button" aria-label="关闭编排面板" @click="store.toggleFlowPanel()">×</button>
      </header>

      <div class="flow-controls">
        <label class="flow-mode">
          <input v-model="flowMode" type="radio" value="dry_run" :disabled="flowBusy" />本地演练（不联网）
        </label>
        <label class="flow-mode">
          <input v-model="flowMode" type="radio" value="live" :disabled="flowBusy" />真实接口（需票据 + 总闸）
        </label>
        <AppButton
          variant="accent" size="sm"
          :loading="flowBusy"
          :disabled="store.missionId == null"
          @click="store.runMissionFlow(flowMode)"
        >{{ flowBusy ? '编排进行中' : '运行 5 步' }}</AppButton>
        <AppButton
          v-if="store.flowCanResume"
          variant="ghost" size="sm"
          :disabled="flowBusy"
          :title="`从 ${store.flowId} 的断点继续，已完成步骤与子任务不重复执行`"
          @click="store.resumeMissionFlow(flowMode)"
        >断点续跑</AppButton>
      </div>
      <p v-if="store.missionId == null" class="flow-warn">议题尚未落库，请先在「提交议题」创建议题。</p>
      <p v-if="store.missionId != null && !flowBusy && !store.flowSteps.length && store.flowStatus !== 'failed'" class="flow-empty">
        该议题尚无 5 步编排产物，点击「运行 5 步」生成。
      </p>
      <p v-if="store.flowError" class="flow-warn" role="alert">{{ store.flowError }}</p>
      <p v-if="store.flowCanResume" class="flow-warn">
        上次编排未完成（flow_id={{ store.flowId }}），续跑只补跑缺失步骤，已成功的子任务不重复执行。
      </p>
      <p v-if="flowMode === 'live'" class="flow-warn">真实接口会发起出域 LLM 调用；票据由服务端一次性签发。</p>

      <ol class="flow-steps">
        <li v-for="n in 5" :key="n" class="flow-step" :class="flowStepClass(n)">
          <div class="flow-step-head">
            <span class="flow-idx">{{ n }}</span>
            <span class="flow-name">{{ flowNames[n] }}</span>
            <button
              v-if="flowStepOf(n) && !flowBusy"
              class="flow-step-restart"
              type="button"
              :title="flowRestartHint(n)"
              @click="onRestartStep(n)"
            >重跑</button>
            <button
              v-if="flowStepOf(n) && !flowBusy && n > 1"
              class="flow-step-rollback"
              type="button"
              :title="`退回到第 ${n} 步重做（需填写原因）`"
              @click="onRollbackStep(n)"
            >退回</button>
            <span v-if="stepReuse(n).kind === 'reused'" class="flow-step-reused" title="该步在退回后被沿用，尚未复核">
              沿用待复核
            </span>
            <span class="flow-state">{{ flowStepState(n) }}</span>
          </div>
          <!-- 产物语义化渲染：不再 JSON 直陈（view model 由 domain/flowArtifact.js 产出） -->
          <div v-if="flowStepOf(n)" class="flow-view">
            <!-- ① 约束解析 -->
            <template v-if="flowViews[n].kind === 'constraints'">
              <p v-if="flowViews[n].topic" class="flow-view-topic">{{ flowViews[n].topic }}</p>
              <div v-if="flowViews[n].goals.length" class="flow-view-block">
                <span class="flow-view-label">目标</span>
                <div class="flow-view-tags">
                  <Tag v-for="(g, i) in flowViews[n].goals" :key="i" :label="g" />
                </div>
              </div>
              <div v-if="flowViews[n].constraints.length" class="flow-view-block">
                <span class="flow-view-label">约束</span>
                <div class="flow-view-tags">
                  <Tag v-for="(c, i) in flowViews[n].constraints" :key="i" :label="c" />
                </div>
              </div>
            </template>

            <!-- ② 专家议事 -->
            <template v-else-if="flowViews[n].kind === 'deliberation'">
              <section class="flow-view-section">
                <h4 class="flow-view-title">
                  竞品调研
                  <span class="flow-view-count">{{ flowViews[n].research.competitors.length }} 个竞品</span>
                </h4>
                <ul v-if="flowViews[n].research.competitors.length" class="flow-view-list">
                  <li v-for="(c, i) in flowViews[n].research.competitors" :key="i">{{ c }}</li>
                </ul>
                <p v-if="flowViews[n].research.marketGap" class="flow-view-note">
                  <strong>市场空白：</strong>{{ flowViews[n].research.marketGap }}
                </p>
                <ul v-if="flowViews[n].research.recommendations.length" class="flow-view-list">
                  <li v-for="(r, i) in flowViews[n].research.recommendations" :key="'r' + i">{{ r }}</li>
                </ul>
              </section>

              <section class="flow-view-section">
                <h4 class="flow-view-title">
                  合规审核
                  <StatusBadge
                    :kind="flowViews[n].compliance.passed ? 'ok' : 'warn'"
                    :label="flowViews[n].compliance.passed ? '通过' : '未通过'"
                  />
                </h4>
                <ul v-if="flowViews[n].compliance.risks.length" class="flow-view-list is-risk">
                  <li v-for="(r, i) in flowViews[n].compliance.risks" :key="i">{{ r }}</li>
                </ul>
                <ul v-if="flowViews[n].compliance.fixes.length" class="flow-view-list">
                  <li v-for="(f, i) in flowViews[n].compliance.fixes" :key="'f' + i">整改：{{ f }}</li>
                </ul>
              </section>

              <details v-if="flowViews[n].tech.hasContent" class="flow-view-section">
                <summary class="flow-view-title">技术评估</summary>
                <template v-for="(b, i) in flowViews[n].tech.blocks" :key="'b' + i">
                  <p v-if="b.type === 'p'" class="flow-view-note">
                    <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                  </p>
                  <h5 v-else-if="b.type === 'h'" class="flow-view-subtitle">
                    <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                  </h5>
                  <hr v-else-if="b.type === 'hr'" class="flow-view-md-hr" />
                  <ul v-else-if="b.type === 'ul'" class="flow-view-list">
                    <li v-for="(item, j) in b.itemSegments" :key="j">
                      <span v-for="(seg, k) in item" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                    </li>
                  </ul>
                  <ol v-else-if="b.type === 'ol'" class="flow-view-list">
                    <li v-for="(item, j) in b.itemSegments" :key="j">
                      <span v-for="(seg, k) in item" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                    </li>
                  </ol>
                </template>
                <table v-for="(t, i) in flowViews[n].tech.tables" :key="'t' + i" class="flow-view-table">
                  <thead>
                    <tr><th v-for="(h, j) in t.header" :key="j">{{ h }}</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="(row, j) in t.rows" :key="j">
                      <td v-for="(cell, k) in row" :key="k">{{ cell }}</td>
                    </tr>
                  </tbody>
                </table>
              </details>
            </template>

            <!-- ③ 计划确认 -->
            <template v-else-if="flowViews[n].kind === 'plan'">
              <p class="flow-view-note">
                执行契约 · <strong>{{ flowViews[n].tasks.length }}</strong> 项任务
              </p>
              <table v-if="flowViews[n].tasks.length" class="flow-view-table">
                <thead>
                  <tr><th>代号</th><th>任务</th><th>依赖</th></tr>
                </thead>
                <tbody>
                  <tr v-for="t in flowViews[n].tasks" :key="t.code">
                    <td class="flow-view-code">{{ t.code }}</td>
                    <td>{{ t.title }}</td>
                    <td class="flow-view-deps">{{ t.deps.length ? t.deps.join('、') : '—' }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="flowViews[n].deadline" class="flow-view-note">
                <strong>截止期：</strong>{{ flowViews[n].deadline }}
              </p>
              <p v-if="flowViews[n].owner" class="flow-view-note">
                <strong>负责人：</strong>{{ flowViews[n].owner }}
              </p>
            </template>

            <!-- ④ 编排执行 -->
            <template v-else-if="flowViews[n].kind === 'dispatch'">
              <div class="flow-view-stats">
                <StatusBadge kind="ok" :label="`完成 ${flowViews[n].summary.done}`" />
                <StatusBadge kind="bad" :label="`失败 ${flowViews[n].summary.failed}`" />
                <StatusBadge kind="warn" :label="`阻塞 ${flowViews[n].summary.blocked}`" />
                <span class="flow-view-count">共 {{ flowViews[n].summary.total }} 项</span>
              </div>
              <ul v-if="flowViews[n].tasks.length" class="flow-view-list is-plain">
                <li v-for="t in flowViews[n].tasks" :key="t.code" class="flow-view-task">
                  <details class="flow-view-task-box">
                    <summary class="flow-view-task-head">
                      <span class="flow-view-code">{{ t.code }}</span>
                      <span class="flow-view-task-title">{{ t.title }}</span>
                      <StatusBadge :kind="t.statusKind" :label="t.statusLabel" />
                      <span v-if="t.reused" class="flow-view-reused">复用</span>
                      <button
                        v-if="t.canRetry && !flowBusy"
                        class="flow-view-task-retry"
                        type="button"
                        title="只重派发该子任务，其余已成功子任务复用"
                        @click.stop.prevent="onRetryTask(t.code)"
                      >重跑</button>
                      <span v-if="t.headline" class="flow-view-answer-head">{{ t.headline }}</span>
                      <span v-else-if="t.answer" class="flow-view-answer-head">{{ t.answer }}</span>
                    </summary>
                    <p v-if="t.hint" class="flow-view-hint">{{ t.hint }}</p>
                    <p v-if="(t.agent || t.elapsedMs) && !t.reused" class="flow-view-trace">
                      <span v-if="t.agent">调用 {{ t.agent }}</span>
                      <span v-if="t.model"> · {{ t.model }}</span>
                      <span v-if="t.elapsedMs"> · 耗时 {{ (t.elapsedMs / 1000).toFixed(1) }}s</span>
                      <span v-if="t.at"> · {{ t.at }}</span>
                      <span v-if="t.runId" class="mono"> · {{ t.runId }}</span>
                    </p>
                    <div v-if="t.bodyBlocks.length || t.tables.length" class="flow-view-md">
                      <template v-for="(b, i) in t.bodyBlocks" :key="'b' + i">
                        <h6 v-if="b.type === 'h'" class="flow-view-md-h">
                          <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                        </h6>
                        <hr v-else-if="b.type === 'hr'" class="flow-view-md-hr" />
                        <p v-else-if="b.type === 'p'" class="flow-view-md-p">
                          <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                        </p>
                        <ul v-else-if="b.type === 'ul'" class="flow-view-md-list">
                          <li v-for="(item, j) in b.itemSegments" :key="j">
                            <span v-for="(seg, k) in item" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                          </li>
                        </ul>
                        <ol v-else-if="b.type === 'ol'" class="flow-view-md-list">
                          <li v-for="(item, j) in b.itemSegments" :key="j">
                            <span v-for="(seg, k) in item" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
                          </li>
                        </ol>
                      </template>
                      <table v-for="(tb, i) in t.tables" :key="'t' + i" class="flow-view-table">
                        <thead>
                          <tr><th v-for="(h, j) in tb.header" :key="j">{{ h }}</th></tr>
                        </thead>
                        <tbody>
                          <tr v-for="(row, j) in tb.rows" :key="j">
                            <td v-for="(cell, k) in row" :key="k">{{ cell }}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </details>
                </li>
              </ul>
              <p v-if="flowViews[n].report" class="flow-view-note">{{ flowViews[n].report }}</p>
            </template>

            <!-- ⑤ 汇总验收 -->
            <template v-else-if="flowViews[n].kind === 'verdict'">
              <div class="flow-view-stats">
                <StatusBadge :kind="flowViews[n].statusKind" :label="flowViews[n].statusLabel" />
                <span v-if="flowViews[n].issues.length" class="flow-view-count">
                  问题 {{ flowViews[n].issues.length }} 项
                </span>
              </div>
              <p v-if="flowViews[n].summary" class="flow-view-note">{{ flowViews[n].summary }}</p>
              <ul v-if="flowViews[n].issues.length" class="flow-view-list is-risk">
                <li v-for="(issue, i) in flowViews[n].issues" :key="i">{{ issue }}</li>
              </ul>
            </template>

            <!-- 兜底：未知结构按纯文本展示（不丢产物） -->
            <pre v-else class="flow-artifact">{{ flowViews[n].text }}</pre>
          </div>
        </li>
      </ol>

      <div v-if="store.flowFinalReport" class="flow-report">
        <span class="flow-report-tag">最终交付报告</span>
        <strong :class="{ 'is-pass': store.flowFinalReport.status === 'PASS', 'is-reject': store.flowFinalReport.status === 'REJECTED' }">
          {{ store.flowFinalReport.status }}
        </strong>
        <span>{{ store.flowFinalReport.summary }}</span>
        <span v-if="store.flowFinalReport.issues && store.flowFinalReport.issues.length">
          问题 {{ store.flowFinalReport.issues.length }} 项
        </span>
      </div>
      <div v-if="acceptance.present" class="flow-acceptance">
        <span class="flow-acceptance-tag">
          确定性机检
          <StatusBadge :kind="acceptance.ok ? 'ok' : 'bad'" :label="acceptance.ok ? '全部通过' : '未通过'" />
        </span>
        <ul class="flow-acceptance-list">
          <li v-for="c in acceptance.checks" :key="c.id" :class="c.ok ? 'is-ok' : 'is-bad'">
            <span class="mono">{{ c.ok ? '✓' : '✕' }}</span> {{ c.label }}
          </li>
        </ul>
      </div>
      <p v-if="store.flowId" class="flow-meta">flow_id={{ store.flowId }} · 刷新后从服务端审计复原</p>
    </section>
    <main v-if="!['history', 'review'].includes(store.topView)" class="workbench">
      <section class="stage-main">
        <Stage01Intake v-if="store.stage === 1" />
        <Stage02Deliberation v-else-if="store.stage === 2" />
        <Stage03Plan v-else-if="store.stage === 3" />
        <Stage04Execution v-else-if="store.stage === 4" />
        <Stage05Delivery v-else-if="store.stage === 5" />
      </section>
      <FleetPanel />
    </main>

    <!-- C13 / C14 全局层：闸门弹层与 Toast -->
    <GateModal
      :open="store.gateModalOpen"
      :impact="store.gateImpact"
      :audit="store.gateAudit"
      :gate-done="store.gateDone"
      :focus-seq="store.gateFocusSeq"
      @approve="store.dispatch('approve')"
      @reject="store.dispatch('reject')"
      @cancel="store.dispatch('gate-cancel')"
      @revoke="store.revokeGate()"
    />
    <ToastHost />
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import { useAutoRunner } from '@/composables/useAutoRunner.js'
import SvgSymbols from '@/components/common/SvgSymbols.vue'
import TopBar from '@/components/layout/TopBar.vue'
import StageRail from '@/components/layout/StageRail.vue'
import ModeBar from '@/components/layout/ModeBar.vue'
import FleetPanel from '@/components/layout/FleetPanel.vue'
import GateModal from '@/components/common/GateModal.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import Tag from '@/components/common/Tag.vue'
import { flowArtifactView, stepReuseView, acceptanceView } from '@/domain/flowArtifact.js'
import { flowRoundsView, missionHistoryView } from '@/domain/missionHistory.js'
import Stage01Intake from '@/components/stages/Stage01Intake.vue'
import Stage02Deliberation from '@/components/stages/Stage02Deliberation.vue'
import Stage03Plan from '@/components/stages/Stage03Plan.vue'
import Stage04Execution from '@/components/stages/Stage04Execution.vue'
import Stage05Delivery from '@/components/stages/Stage05Delivery.vue'

const store = useMissionStore()
// 模式单选直接绑定 store.flowMode（单一事实源）：radio 显示、运行传参、
// store 内部状态三者一致。原先这里的本地 ref('dry_run') 会让刷新后回到演练，
// 且与 store.flowMode 脱节（用户反馈 2026-11-18）。
const flowMode = computed({
  get: () => store.flowMode,
  set: (v) => { store.flowMode = v }
})
const flowBusy = computed(() => store.flowStatus === 'loading')
const flowNames = {
  1: '提交议题 · 约束解析',
  2: '专家议事 · 调研/合规 + 技术评估',
  3: '计划确认 · 编译执行契约',
  4: '编排执行 · 主 Agent 派发追踪',
  5: '结果交付 · 汇总验收'
}
const flowStepOf = (n) => (store.flowSteps || []).find((s) => s.step_no === n) || null
function flowStepClass(n) {
  if (flowStepOf(n)) return 'is-done'
  if (flowBusy.value && n === (store.flowSteps || []).length + 1) return 'is-running'
  return 'is-pending'
}
function flowStepState(n) {
  if (flowStepOf(n)) return '已完成'
  if (flowBusy.value && n === (store.flowSteps || []).length + 1) return '进行中'
  return '待执行'
}
// 各步产物的语义化展示模型（domain 纯函数产出；一次计算，模板按 step_no 取用）
const flowViews = computed(() => {
  const map = {}
  for (const s of store.flowSteps || []) {
    map[s.step_no] = flowArtifactView(s.step_no, s.artifact)
  }
  return map
})
// 历史提案：状态文案 / 语义色 / 时间缩略全部由 domain 纯函数产出，模板只渲染。
const historyItems = computed(() => missionHistoryView({
  items: store.historyItems, total: store.historyTotal
}).items)
const historyRounds = computed(() => {
  const map = {}
  for (const [id, payload] of Object.entries(store.historyRounds || {})) {
    map[id] = flowRoundsView(payload)
  }
  return map
})
// 单阶段重跑：第 N 步是后续步骤的输入，只重跑它而不重跑后续会产生前后不一致的
// 产物，故级联到第 5 步；第 1..N-1 步产物复用，不重复调用。
function flowRestartHint(n) {
  return n >= 5
    ? '重跑第 5 步：仅重新验收，前 4 步产物复用'
    : `重跑第 ${n} 步：复用前 ${n - 1} 步，第 ${n}–5 步将重新执行（后续产物作废）`
}
function onRestartStep(n) {
  const tail = n >= 5 ? '第 5 步将重新验收' : `第 ${n}–5 步将重新执行，后续产物作废`
  if (!window.confirm(`确定重跑第 ${n} 步？\n前 ${n - 1} 步产物复用，${tail}。`)) return
  store.restartFlowStep(n, flowMode.value)
}

// 步骤级沿用判定（最后一次退回的 from_step 为界，domain 纯函数）。
function stepReuse(n) {
  const step = (store.flowSteps || []).find((s) => Number(s.step_no) === n)
  return stepReuseView(step, store.flowRollbacks)
}

// Step 5 确定性机检证据视图（第一梯队 #1，domain 纯函数）。
const acceptance = computed(() => acceptanceView(store.flowAcceptance))

// 退回复跑：业务语义入口，原因写入 append-only 审计、不进 LLM prompt。
function onRollbackStep(n) {
  const input = window.prompt(
    `退回到第 ${n} 步重做\n\n请填写退回原因（写入审计，不可删除）：`, ''
  )
  if (input == null) return
  const reason = String(input).trim()
  if (!reason) { store.showToast('请填写退回原因'); return }
  const rounds = 6 - n
  const tail = n >= 5 ? '第 5 步重新验收' : `第 ${n}–5 步重新执行，后续产物作废`
  const ticket = flowMode.value === 'live' ? '\n· live 模式将重新签发执行票据' : ''
  if (!window.confirm(
    `确定退回到第 ${n} 步？\n· 前 ${n - 1} 步产物沿用待复核\n· ${tail}` +
    `\n· 预计重新调用 LLM ${rounds} 次，耗时约 ${rounds * 2}–${rounds * 4} 分钟${ticket}`
  )) return
  store.rollbackFlowStep(n, reason, flowMode.value)
}
// 任务级失败重跑：只重派发该子任务，其余已成功子任务复用，Step 5 验收级联重跑。
function onRetryTask(code) {
  if (!window.confirm(`确定重跑子任务 ${code}？\n其余已成功子任务复用，本次需重新签发执行票据。`)) return
  store.retryFlowTask(code, flowMode.value)
}
useAutoRunner() // 注入 runner 钩子 + onUnmounted 清理（BR-10）
onMounted(() => {
  store.loadTemplates()
  // F03：刷新后从 URL ?m=<id> 重组服务端状态（不落 localStorage 快照）
  const m = new URLSearchParams(window.location.search).get('m')
  if (m) store.resumeMission(m)
})
</script>

<style scoped>
.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.rail-row {
  display: flex;
  align-items: stretch;
}
.rail-row > :first-child {
  flex: 1 1 auto;
}
.workbench {
  display: flex;
  gap: var(--s3);
  padding: var(--s3);
  align-items: flex-start;
}
.stage-main {
  flex: 1 1 auto;
  min-width: 0;
}

/* —— F03 · 刷新复原横幅（三态；样式仅引用 design.md 附录 A/B token，禁止写死色值）—— */
.recovery-bar {
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: var(--s2) var(--s4);
  font-size: var(--fs-12);
  line-height: 1.6;
  border-bottom: 1px solid var(--line);
}
.is-loading { background: var(--paper-2); color: var(--muted); }
.is-error { background: var(--bad-bg); color: var(--bad); }
.is-empty { background: var(--paper-2); color: var(--muted); }
.recovery-spin {
  width: 14px; height: 14px; flex: 0 0 auto;
  border: 2px solid var(--line-strong);
  border-top-color: var(--accent-strong);
  border-radius: var(--r-full);
  animation: recovery-spin .8s linear infinite;
}
@keyframes recovery-spin { to { transform: rotate(360deg); } }
.mini { width: 14px; height: 14px; flex: 0 0 auto; }
.recovery-retry {
  margin-left: auto;
  height: 30px;
  padding: 0 var(--s3);
  background: var(--surface);
  border: 1px solid var(--bad-line);
  border-radius: var(--r-sm);
  color: var(--bad);
  font-size: var(--fs-12);
  font-family: var(--sans);
  cursor: pointer;
}
.recovery-retry:hover { background: var(--bad); color: var(--surface); }
@media (prefers-reduced-motion: reduce) {
  .recovery-spin { animation: none; }
}

/* —— 5 步 Agent 编排面板（内联于 L01，不新增 .vue 文件）—— */
.flow-panel {
  background: var(--surface);
  border-bottom: 1px solid var(--line);
  padding: var(--s3) var(--s4);
}
.flow-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--s3); }
.flow-head h3 { margin: 0; font-size: var(--fs-15, 15px); font-weight: 600; }
.flow-sub { margin: 2px 0 0; font-size: var(--fs-11); color: var(--muted); }
.flow-close { border: 0; background: transparent; cursor: pointer; font-size: 20px; color: var(--muted); }
.flow-controls { display: flex; align-items: center; gap: var(--s3); flex-wrap: wrap; margin: var(--s3) 0; }
.flow-mode { display: inline-flex; align-items: center; gap: 4px; font-size: var(--fs-12); }
.flow-warn { font-size: var(--fs-11); color: var(--bad); margin: 0 0 var(--s2); }
.flow-empty { font-size: var(--fs-11); color: var(--muted); margin: 0 0 var(--s2); }
.flow-steps { list-style: none; padding: 0; margin: var(--s3) 0 0; }
.flow-step { border-left: 2px solid var(--line); padding: var(--s2) var(--s3); margin-bottom: 4px; }
.flow-step.is-done { border-left-color: var(--ok); }
.flow-step.is-running { border-left-color: var(--accent-strong); }
.flow-step-head { display: flex; align-items: center; gap: var(--s2); }
.flow-idx {
  width: 18px; height: 18px; border-radius: var(--r-full);
  background: var(--line); color: var(--ink-soft);
  display: inline-flex; align-items: center; justify-content: center; font-size: var(--fs-11);
}
.flow-step.is-done .flow-idx { background: var(--ok); color: var(--surface); }
.flow-name { font-size: var(--fs-13); }
.flow-state { font-size: var(--fs-11); color: var(--muted); margin-left: auto; }
.flow-step-restart {
  font-size: var(--fs-11); color: var(--muted); background: transparent;
  border: 1px solid var(--line); border-radius: var(--r-sm);
  padding: 1px 6px; cursor: pointer; line-height: 1.5;
}
.flow-step-restart:hover { color: var(--ink); border-color: var(--muted); }
.flow-step-rollback {
  font-size: var(--fs-11); color: var(--accent-strong); background: transparent;
  border: 1px solid var(--line); border-radius: var(--r-sm);
  padding: 1px 6px; cursor: pointer; line-height: 1.5;
}
.flow-step-rollback:hover { border-color: var(--accent-strong); }
.flow-step-reused {
  font-size: var(--fs-11); color: var(--muted);
  border: 1px dashed var(--line); border-radius: var(--r-sm);
  padding: 1px 6px;
}
.flow-artifact {
  margin: 6px 0 0; padding: 6px 8px; background: var(--paper-2);
  border-radius: var(--r-sm); font-size: var(--fs-11); color: var(--ink-soft);
  max-height: 130px; overflow: auto; white-space: pre-wrap; word-break: break-all;
}
/* —— 产物语义化展示（替代 JSON 直陈）—— */
.flow-view { margin: 8px 0 2px; font-size: var(--fs-12); color: var(--ink-soft); }
.flow-view-topic { margin: 0 0 var(--s2); font-weight: var(--fw-700); color: var(--ink); }
.flow-view-block { display: flex; gap: var(--s2); align-items: flex-start; margin-bottom: var(--s2); }
.flow-view-label {
  flex: 0 0 auto; color: var(--muted); font-size: var(--fs-11);
  padding-top: 2px; min-width: 30px;
}
.flow-view-tags { display: flex; flex-wrap: wrap; gap: var(--s1); }
.flow-view-section { margin-bottom: var(--s3); }
.flow-view-title {
  display: flex; align-items: center; gap: var(--s2);
  margin: 0 0 var(--s2); font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink);
}
.flow-view-subtitle {
  margin: var(--s2) 0 var(--s1); font-size: var(--fs-12);
  font-weight: var(--fw-700); color: var(--ink);
}
.flow-view-count { font-size: var(--fs-11); font-weight: var(--fw-400); color: var(--muted); }
.flow-view-note { margin: var(--s1) 0; line-height: 1.7; }
.flow-view-list { margin: var(--s1) 0; padding-left: 18px; line-height: 1.8; }
.flow-view-list.is-risk li { color: var(--warn); }
.flow-view-list.is-plain { padding-left: 0; list-style: none; }
.flow-view-stats {
  display: flex; align-items: center; gap: var(--s2);
  flex-wrap: wrap; margin-bottom: var(--s2);
}
.flow-view-table {
  width: 100%; border-collapse: collapse; margin: var(--s2) 0;
  font-size: var(--fs-11); border: 1px solid var(--line); border-radius: var(--r-sm);
}
.flow-view-table th, .flow-view-table td {
  text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line);
  vertical-align: top; line-height: 1.6;
}
.flow-view-table th { background: var(--paper-2); color: var(--ink); font-weight: var(--fw-700); }
.flow-view-table tr:last-child td { border-bottom: none; }
.flow-view-code {
  flex: 0 0 auto; font-family: var(--mono); color: var(--muted); white-space: nowrap;
}
.flow-view-deps { color: var(--muted); white-space: nowrap; }
.flow-view-task { display: block; }
.flow-view-task-box {
  border: 1px solid var(--line); border-radius: var(--r-sm);
  background: var(--surface); padding: 4px 8px;
}
.flow-view-task-box[open] { border-color: var(--muted); }
.flow-view-task-head {
  display: flex; gap: var(--s2); align-items: baseline; flex-wrap: wrap;
  cursor: pointer; list-style: none;
}
.flow-view-task-head::-webkit-details-marker { display: none; }
.flow-view-task-head::before {
  content: '▸'; color: var(--muted); font-size: var(--fs-11);
  flex: 0 0 auto; transition: transform .12s ease;
}
.flow-view-task-box[open] > .flow-view-task-head::before { transform: rotate(90deg); }
.flow-view-task-title { color: var(--ink-soft); }
.flow-view-answer-head {
  color: var(--muted); font-size: var(--fs-11); flex: 1 1 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.flow-view-reused {
  font-size: var(--fs-11); color: var(--muted);
  border: 1px solid var(--line); border-radius: var(--r-sm); padding: 0 4px;
}
.flow-view-md {
  margin: var(--s2) 0 var(--s1); padding-left: var(--s2);
  border-left: 2px solid var(--line);
}
.flow-view-task-retry {
  font-size: var(--fs-11); color: var(--accent-strong);
  background: transparent; border: 1px solid var(--line);
  border-radius: var(--r-sm); padding: 0 6px; cursor: pointer; line-height: 1.5;
}
.flow-view-task-retry:hover { border-color: var(--accent-strong); }
.flow-view-hint {
  margin: var(--s1) 0 0; padding-left: var(--s2);
  border-left: 2px solid var(--bad-line);
  color: var(--bad); font-size: var(--fs-11); line-height: 1.7;
}
.flow-view-md-h {
  margin: var(--s2) 0 var(--s1); font-size: var(--fs-12);
  font-weight: var(--fw-700); color: var(--ink);
}
.flow-view-md-hr { border: none; border-top: 1px solid var(--line); margin: var(--s2) 0; }
.flow-view-md-p { margin: var(--s1) 0; line-height: 1.75; }
.flow-view-md-list { margin: var(--s1) 0; padding-left: 18px; line-height: 1.8; }
.flow-view-md .is-bold { font-weight: var(--fw-700); color: var(--ink); }
.flow-report {
  display: flex; align-items: center; gap: var(--s3); flex-wrap: wrap;
  margin-top: var(--s3); padding: var(--s2) var(--s3);
  border: 1px solid var(--line); border-radius: var(--r-sm); font-size: var(--fs-12);
}
.flow-report-tag { color: var(--muted); }
.flow-report .is-pass { color: var(--ok); }
.flow-report .is-reject { color: var(--bad); }
.flow-view-trace {
  margin: var(--s2) 0 0; padding-left: var(--s2);
  font-size: var(--fs-11); color: var(--muted); line-height: 1.7;
}
.flow-acceptance {
  margin-top: var(--s3); padding: var(--s2) var(--s3);
  border: 1px solid var(--line); border-radius: var(--r-sm);
}
.flow-acceptance-tag {
  display: inline-flex; align-items: center; gap: var(--s2);
  color: var(--muted); font-size: var(--fs-12);
}
.flow-acceptance-list {
  margin: var(--s2) 0 0; padding-left: var(--s3);
  font-size: var(--fs-11); line-height: 1.8;
}
.flow-acceptance-list .is-ok { color: var(--ok); }
.flow-acceptance-list .is-bad { color: var(--bad); }
.flow-acceptance-list .mono { margin-right: var(--s1); }
.flow-meta { margin: var(--s2) 0 0; font-size: var(--fs-11); color: var(--muted); }

/* 顶栏独立 Tab · 历史提案（只读审计，不承载引擎态） */
.history-view {
  box-sizing: border-box; width: 100%; max-width: 1180px;
  margin: 0 auto; padding: var(--s4); overflow: hidden;
}
.history-head {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s3); margin-bottom: var(--s3);
}
.history-head h3 { margin: 0; font-size: var(--fs-19); font-weight: var(--fw-800); color: var(--ink); }
.history-sub { margin: var(--s1) 0 0; font-size: var(--fs-11); color: var(--muted); }
.history-empty {
  padding: var(--s4); text-align: center;
  border: 1px solid var(--line); border-radius: var(--r-sm);
  font-size: var(--fs-12); color: var(--muted);
}
.history-empty.is-error { color: var(--bad); border-color: var(--bad-line); }
.history-list { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--s2); }
.history-item {
  min-width: 0; overflow: hidden;
  padding: var(--s3); background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--r-sm);
}
.history-row { display: flex; align-items: center; gap: var(--s3); min-width: 0; }
.history-actions {
  display: flex; align-items: center; gap: var(--s2);
  flex: 0 0 auto;
}
.history-delete {
  height: 26px; padding: 0 var(--s2);
  font-family: var(--sans); font-size: var(--fs-12);
  color: var(--bad); background: transparent;
  border: 1px solid var(--bad-line); border-radius: var(--r-sm);
  cursor: pointer;
}
.history-delete:hover { border-color: var(--bad); }
.history-id { font-family: var(--mono); font-size: var(--fs-12); color: var(--muted); flex: 0 0 auto; }
.history-main { flex: 1 1 auto; min-width: 0; }
.history-topic {
  margin: 0; font-size: var(--fs-13); font-weight: var(--fw-600); color: var(--ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.history-meta { margin: var(--s1) 0 0; font-size: var(--fs-11); color: var(--muted); }
.history-summary {
  margin: var(--s2) 0 0; font-size: var(--fs-11); color: var(--muted);
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
  line-height: 1.6; overflow: hidden;
}
.history-rounds {
  margin-top: var(--s3); padding-top: var(--s3);
  border-top: 1px solid var(--line); display: grid; gap: var(--s2);
}
.history-round {
  padding: var(--s2) var(--s3); background: var(--paper-2);
  border: 1px solid var(--line); border-radius: var(--r-sm);
}
.history-round-head { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; }
.history-round-no { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink); }
.history-round-latest { margin-left: var(--s1); font-size: var(--fs-11); color: var(--muted); }
.history-round-mode, .history-round-time { font-size: var(--fs-11); color: var(--muted); }
.history-round-time::before { content: '·'; margin-right: var(--s1); }
.history-round-summary {
  margin: var(--s2) 0 0; font-size: var(--fs-12); color: var(--ink); line-height: 1.7;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden;
}
.history-round-reason { margin: var(--s1) 0 0; font-size: var(--fs-11); color: var(--bad); }
.history-round-issues-title {
  margin: var(--s2) 0 0; font-size: var(--fs-11);
  font-weight: var(--fw-600); color: var(--muted);
}
.history-round-issues {
  margin: var(--s1) 0 0; padding-left: 18px;
  font-size: var(--fs-11); color: var(--muted); line-height: 1.7;
}
.history-round-rollbacks-title {
  margin: var(--s2) 0 0; font-size: var(--fs-11);
  font-weight: var(--fw-600); color: var(--muted);
}
.history-round-rollbacks {
  margin: var(--s1) 0 0; padding-left: 18px;
  font-size: var(--fs-11); color: var(--muted); line-height: 1.7;
}
.history-round-rollbacks .mono { margin-right: var(--s1); }
.history-round-rollback-act { color: var(--accent-strong); margin-right: var(--s1); }
.history-round-rollback-reason { color: var(--ink-soft); }
.history-round-meta { margin-top: var(--s2); font-size: var(--fs-11); color: var(--muted); }
.history-round-meta summary { cursor: pointer; }
.history-round-meta .mono { display: inline-block; margin-left: var(--s2); word-break: break-all; }

/* #7 顶栏独立 Tab · 待我处理（跨议题 Gate 审批收件箱） */
.review-view {
  box-sizing: border-box; width: 100%; max-width: 1180px;
  margin: 0 auto; padding: var(--s4); overflow: hidden;
}
.review-head {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s3); margin-bottom: var(--s3);
}
.review-head h3 { margin: 0; font-size: var(--fs-19); font-weight: var(--fw-800); color: var(--ink); }
.review-sub { margin: var(--s1) 0 0; font-size: var(--fs-11); color: var(--muted); }
.review-empty {
  padding: var(--s4); text-align: center;
  border: 1px solid var(--line); border-radius: var(--r-sm);
  font-size: var(--fs-12); color: var(--muted);
}
.review-empty.is-error { color: var(--bad); border-color: var(--bad-line); }
.review-list { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--s2); }
.review-item {
  min-width: 0; overflow: hidden;
  padding: var(--s3); background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--r-sm);
}
.review-row { display: flex; align-items: center; gap: var(--s3); min-width: 0; }
.review-actions { display: flex; align-items: center; gap: var(--s2); flex: 0 0 auto; }
.review-id { font-family: var(--mono); font-size: var(--fs-12); color: var(--muted); flex: 0 0 auto; }
.review-main { flex: 1 1 auto; min-width: 0; }
.review-topic {
  margin: 0; font-size: var(--fs-13); font-weight: var(--fw-600); color: var(--ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.review-meta { margin: var(--s1) 0 0; font-size: var(--fs-11); color: var(--muted); }
.review-budget { margin: var(--s2) 0 0; font-size: var(--fs-11); color: var(--muted); }
</style>
