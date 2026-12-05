<template>
  <section class="wf-view">
    <header class="wf-head">
      <div>
        <h3>工作流</h3>
        <p class="wf-sub">通用 DAG 编排 · 零新增表（audit_log 投影） · 五步流程只是预置实例之一</p>
      </div>
      <div class="wf-actions">
        <select v-show="page === 'instances'" v-model="workflowId" class="wf-select" @change="changeWorkflow">
          <option v-for="wf in store.workflowList" :key="wf.workflow_id" :value="wf.workflow_id">{{ wf.name || wf.workflow_id }}</option>
        </select>
        <AppButton variant="ghost" size="sm" @click="createNew">＋ 新建</AppButton>
        <AppButton variant="ghost" size="sm" :disabled="isDefault || store.workflowLoading" @click="removeWorkflow(workflowId)">删除</AppButton>
        <AppButton variant="accent" size="sm" title="按当前定义启动新运行（已保存的配置变更只对新的运行生效）"
                   :loading="starting || store.workflowLoading" @click="start">▶ 运行</AppButton>
        <AppButton v-if="runId && runStatus === 'waiting'" variant="primary" size="sm" @click="decide('approve')">通过</AppButton>
        <AppButton v-if="runId && runStatus === 'waiting'" variant="ghost" size="sm" @click="decide('reject')">驳回</AppButton>
      </div>
    </header>

    <nav class="wf-tabs" role="tablist" aria-label="工作流子页面">
      <button type="button" role="tab" class="wf-tab" :class="{ active: page === 'manage' }" :aria-selected="page === 'manage'" @click="page = 'manage'">工作流管理</button>
      <button type="button" role="tab" class="wf-tab" :class="{ active: page === 'instances' }" :aria-selected="page === 'instances'" @click="page = 'instances'">工作流实例</button>
    </nav>

    <p v-if="page === 'manage' && store.workflowError" class="wf-error" role="alert">{{ store.workflowError }}</p>
    <p v-if="page === 'manage' && failureDetail" class="wf-error wf-run-error" role="alert">
      运行失败：{{ failureDetail.node ? `${failureDetail.node} · ` : '' }}{{ failureDetail.message }}
    </p>
    <p v-if="page === 'manage' && starting" class="wf-run-starting" role="status">
      正在启动并推进运行… live 真实调用可能需要几十秒，完成后会自动显示最新运行状态。
    </p>

    <details v-show="page === 'manage'" class="wf-run-settings">
      <summary>运行设置（live 需 guard 票据，可一键签发）</summary>
      <div class="wf-settings-grid">
        <label>运行模式<select v-model="runMode">
          <option value="dry_run">dry_run（不联网）</option>
          <option value="live">live（真实出域）</option>
        </select></label>
        <label>议题 ID（live 必填）<input v-model.number="missionId" type="number" min="1" placeholder="如 26" /></label>
        <label class="wf-input-label">本轮输入 / 研究主题<textarea v-model="runInput" rows="2" placeholder="如：分析中国大陆 3C 比价产品的市场机会" /></label>
        <label class="wf-input-label">补充材料 / 约束<textarea v-model="materialsInput" rows="2" placeholder="可粘贴背景资料、口径、限制条件" /></label>
        <label class="wf-settings-action">
          <span>真实调用票据</span>
          <button type="button" class="wf-grant-btn wf-grant-all" :disabled="runMode !== 'live' || !missionId || !!grantLoading" @click="configureLiveGrants">
            {{ grantLoading ? '签发中…' : '一键签发两票' }}
          </button>
          <small>{{ runMode === 'live' ? '自动填入议事票 + 执行票' : 'dry_run 不需要票据' }}</small>
        </label>
      </div>
      <details class="wf-ticket-advanced">
        <summary>高级：手动填写 / 查看票据</summary>
        <div class="wf-settings-grid">
          <label>议事票 approval_ref
            <span class="wf-field-row">
              <input v-model="approvalRef" type="text" placeholder="点右侧签发，或粘贴 delib-..." />
              <button type="button" class="wf-grant-btn" :disabled="!missionId || grantLoading === 'deliberation'" @click="issueGrant('deliberation')">
                {{ grantLoading === 'deliberation' ? '签发中' : '签发议事票' }}
              </button>
            </span>
          </label>
          <label>执行票 execution_approval_ref
            <span class="wf-field-row">
              <input v-model="executionRef" type="text" placeholder="点右侧签发，或粘贴 exec-..." />
              <button type="button" class="wf-grant-btn" :disabled="!missionId || grantLoading === 'execution'" @click="issueGrant('execution')">
                {{ grantLoading === 'execution' ? '签发中' : '签发执行票' }}
              </button>
            </span>
          </label>
        </div>
      </details>
      <p class="wf-hint">live 模式下所有 agent 节点自动启用真实调用（无需逐节点勾选），但仍需签发 guard 票据；缺票会被拒绝，不会出域。dry_run 不会真实触网。票据一次性且议事票 10 分钟有效，过期需重新签发。</p>
    </details>

    <div class="wf-body">
      <div v-show="page === 'manage'" class="wf-manage-wrap">
        <aside class="wf-workflow-list" aria-label="工作流列表">
          <div class="wf-list-head">
            <span>工作流列表（{{ store.workflowList.length }}）</span>
            <button type="button" class="wf-list-refresh" :disabled="store.workflowLoading" @click="refreshList">刷新</button>
          </div>
          <AppButton variant="ghost" size="sm" class="wf-list-create" @click="createNew">＋ 新建</AppButton>
          <input v-model="wfSearch" class="wf-list-search" type="search" placeholder="搜索名称或 ID" aria-label="搜索工作流" />
          <div class="wf-list-items">
            <div
              v-for="wf in filteredWorkflows" :key="wf.workflow_id" class="wf-list-item"
              :class="{ active: wf.workflow_id === workflowId }"
              role="button" tabindex="0"
              @click="selectWorkflow(wf.workflow_id)" @keyup.enter="selectWorkflow(wf.workflow_id)"
            >
              <div class="wf-list-title">
                <span class="wf-list-name">{{ wf.name || wf.workflow_id }}</span>
                <span class="wf-list-ver">v{{ wf.version || 1 }}</span>
              </div>
              <div class="wf-list-id" :title="`工作流 ID（创建后不可修改，运行实例按此绑定）：${wf.workflow_id}`">{{ wf.workflow_id }}</div>
              <div class="wf-list-meta" :title="wf.updated_at || ''">{{ wf.updated_at ? `更新 ${formatUpdatedAt(wf.updated_at)}` : '预置工作流' }}</div>
              <div class="wf-list-tools">
                <button type="button" title="重命名工作流" @click.stop="renameWorkflow(wf)">改名</button>
                <button type="button" title="复制工作流 ID" @click.stop="copyWorkflowId(wf.workflow_id)">复制ID</button>
                <button v-if="!isBuiltin(wf.workflow_id)" type="button" title="删除工作流" @click.stop="removeWorkflow(wf.workflow_id)">删除</button>
                <button
                  type="button" class="is-run" :disabled="starting || store.workflowLoading"
                  title="按该工作流当前定义启动新运行" @click.stop="runWorkflow(wf)"
                >▶ 运行</button>
              </div>
            </div>
            <div v-if="!filteredWorkflows.length" class="wf-empty">无匹配工作流</div>
          </div>
        </aside>
        <div class="wf-canvas-wrap">
          <WorkflowCanvas
            :definition="definition" :run-mode="runMode" :run-state="store.workflowRun"
            @save="save" @decide="decideNode" @rerun-node="rerunNodeAt"
          />
        </div>
      </div>
      <div v-show="page === 'instances'" class="wf-instance-wrap">
        <div class="wf-instance-bar">
          <label>定义版本
            <select v-model="selectedVersion" @change="changeVersion">
              <option value="">全部版本</option>
              <option v-for="v in store.workflowVersions" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.name }}</option>
            </select>
          </label>
          <span>共 {{ finishedRuns.length }} 条已完成记录</span>
        </div>
        <div class="wf-run-records">
          <div
            v-for="r in finishedRuns" :key="r.run_id" class="wf-run-record"
            :class="{ active: r.run_id === runId }"
          >
            <div
              class="wf-record-head" role="button" tabindex="0"
              @click="selectRun(r.run_id)" @keyup.enter="selectRun(r.run_id)"
            >
              <span class="wf-record-id">{{ r.run_id }}</span>
              <span class="wf-status" :class="`s-${r.status}`">{{ r.status }}</span>
              <span class="wf-record-time">{{ runStartedText(r) }}</span>
              <span class="wf-record-ver">{{ r.workflow_version ? `v${r.workflow_version}` : '未绑定版本' }}</span>
              <button
                type="button" class="wf-record-toggle"
                @click.stop="expandedRun = expandedRun === r.run_id ? '' : r.run_id"
              >{{ expandedRun === r.run_id ? '收起' : '展开' }}</button>
              <button
                v-if="r.status === 'failed'" type="button" class="wf-record-rerun"
                :disabled="operating" @click.stop="rerunRun(r.run_id)"
              >重跑</button>
            </div>
            <div v-if="expandedRun === r.run_id" class="wf-record-body">
              <div class="wf-record-config">
                <div class="wf-record-subtitle">当时的版本配置</div>
                <template v-if="versionConfigOf(r)">
                  <div class="wf-record-line">名称：{{ versionConfigOf(r).name || '未命名' }}</div>
                  <div class="wf-record-line">
                    版本：v{{ versionConfigOf(r).version }}
                    <span v-if="versionConfigOf(r).fallback" class="wf-record-fallback">（旧记录未绑定版本，显示当前定义）</span>
                  </div>
                  <div class="wf-record-line">节点 {{ (versionConfigOf(r).nodes || []).length }} 个 · 边 {{ (versionConfigOf(r).edges || []).length }} 条</div>
                  <ul class="wf-record-nodes">
                    <li v-for="n in versionConfigOf(r).nodes || []" :key="n.id">
                      {{ n.id }} · {{ n.name || n.kind }}（{{ n.kind }}）
                      <template v-if="(n.depends_on || []).length"> ← {{ n.depends_on.join(', ') }}</template>
                    </li>
                  </ul>
                  <div v-if="(versionConfigOf(r).edges || []).length" class="wf-record-line">
                    边：{{ versionConfigOf(r).edges.map((e) => `${e.source}→${e.target}`).join('，') }}
                  </div>
                </template>
                <div v-else class="wf-empty">该版本的配置快照不可用</div>
              </div>
              <div class="wf-record-output">
                <div class="wf-record-subtitle">本次运行节点与产出</div>
                <template v-for="n in (r.node_states || [])" :key="n.node_id">
                  <button
                    v-if="n.output" type="button" class="wf-node-row" title="点击查看该节点产出"
                    @click="openRunOutput(r, n.node_id)"
                  >
                    <span class="wf-dot" :class="`s-${n.status}`" />
                    <span class="wf-node-label">{{ n.node_id }}</span>
                    <span class="wf-output-mark">产出</span>
                    <span class="wf-node-state">{{ n.status }}</span>
                  </button>
                  <div v-else class="wf-node-row-static">
                    <span class="wf-dot" :class="`s-${n.status}`" />
                    <span class="wf-node-label">{{ n.node_id }}</span>
                    <span class="wf-node-state">{{ n.status }}</span>
                  </div>
                  <div v-if="n.status === 'failed' && n.error" class="wf-node-error">{{ n.error }}</div>
                </template>
                <div v-if="!(r.node_states || []).length" class="wf-empty">无节点记录</div>
              </div>
            </div>
          </div>
          <div v-if="!finishedRuns.length" class="wf-empty">暂无已完成的运行记录</div>
        </div>
      </div>
      <aside v-show="page === 'instances'" class="wf-side">
        <div class="wf-side-heading">
          <span class="wf-side-title">运行状态</span>
          <button
            type="button" class="wf-refresh" :disabled="!runId || refreshing || starting"
            :title="runId ? '重新拉取当前运行的状态与历史' : '尚无运行可刷新'"
            @click="refreshRun"
          >{{ refreshing ? '刷新中…' : '刷新' }}</button>
        </div>
        <div v-if="!store.workflowRun" class="wf-empty">尚未运行</div>
        <template v-else>
          <div class="wf-run-id">{{ store.workflowRun.run_id }} <span class="wf-status" :class="`s-${runStatus}`">{{ runStatus }}</span></div>
          <div class="wf-nodes">
            <template v-for="n in store.workflowRun.node_states" :key="n.node_id">
              <button
                type="button" class="wf-node-row" :class="{ 'is-open': expandedOutput === n.node_id }"
                :title="n.error || (n.output ? '点击查看 LLM 产出' : null)"
                @click="toggleOutput(n.node_id)"
              >
                <span class="wf-dot" :class="`s-${n.status}`" />
                <span class="wf-node-label">{{ n.node_id }}</span>
                <span v-if="n.output" class="wf-output-mark">产出</span>
                <span class="wf-node-state">{{ n.status }}</span>
              </button>
              <div v-if="n.status === 'failed' && n.error" class="wf-node-error">{{ n.error }}</div>
            </template>
          </div>
          <p v-if="runStatus === 'waiting'" class="wf-wait-hint">需先在顶部点「通过 / 驳回」完成人工审批，再点「通过」自动推进。</p>
          <template v-else-if="runStatus === 'failed'">
            <button type="button" class="wf-continue wf-continue-primary" :disabled="operating || !!grantLoading" @click="reissueAndRerun">重新签发并重跑</button>
            <button type="button" class="wf-continue" :disabled="operating" @click="rerunRun(runId)">仅重跑（沿用当前票据）→</button>
            <p class="wf-rerun-hint">票据过期或被占用时，用「重新签发并重跑」：即时签发新票并直接重跑，避免等待期间再次过期。</p>
          </template>
        </template>

        <div class="wf-side-title wf-events-title">事件流（SSE · 北京时间）</div>
        <div class="wf-events">
          <div v-for="(e, i) in store.workflowEvents" :key="i" class="wf-event">
            <span class="wf-event-time" :title="e.at || ''">{{ eventTime(e.at) }}</span>
            <span class="wf-event-body">
              <span>{{ e.event }}<template v-if="e.node_id"> · {{ e.node_id }}</template></span>
              <span v-if="eventDetail(e)" class="wf-event-detail">{{ eventDetail(e) }}</span>
            </span>
          </div>
          <div v-if="!store.workflowEvents.length" class="wf-empty">暂无事件</div>
        </div>

        <div class="wf-side-title">历史运行</div>
        <div class="wf-runs">
          <button v-for="r in store.workflowRuns" :key="r.run_id" type="button" class="wf-run-item"
                  :class="{ active: r.run_id === runId }" @click="selectRun(r.run_id)">
            {{ r.run_id }} <span :class="`s-${r.status}`">{{ r.status }}</span>
          </button>
          <div v-if="!store.workflowRuns.length" class="wf-empty">暂无记录</div>
        </div>
      </aside>
    </div>

    <div v-if="activeOutput" class="wf-output-backdrop" @click="closeOutput" />
    <div v-if="activeOutput" class="wf-output-panel" role="dialog" aria-modal="true" :aria-label="`${activeOutput.node_id} 产出正文`">
      <div class="wf-output-head">
        <div>
          <strong>{{ activeOutput.node_id }} · 产出正文</strong>
          <span class="wf-output-status">{{ activeOutput.status }}</span>
          <span v-if="activeOutput.artifact_id" class="wf-output-status">artifact: {{ activeOutput.artifact_id }}</span>
        </div>
        <button type="button" class="wf-output-close" title="关闭" @click="closeOutput">✕</button>
      </div>
      <p v-if="outputHeadline" class="wf-output-lead">{{ outputHeadline }}</p>
      <div class="wf-output-body">
        <template v-for="(b, i) in activeOutput.view.blocks" :key="'b' + i">
          <h6 v-if="b.type === 'h'" class="wf-output-h">
            <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
          </h6>
          <p v-else-if="b.type === 'p'" class="wf-output-p">
            <span v-for="(seg, j) in b.segments" :key="j" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
          </p>
          <hr v-else-if="b.type === 'hr'" class="wf-output-hr" />
          <ul v-else-if="b.type === 'ul'" class="wf-output-list">
            <li v-for="(segItem, j) in b.itemSegments" :key="j">
              <span v-for="(seg, k) in segItem" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
            </li>
          </ul>
          <ol v-else-if="b.type === 'ol'" class="wf-output-list">
            <li v-for="(segItem, j) in b.itemSegments" :key="j">
              <span v-for="(seg, k) in segItem" :key="k" :class="{ 'is-bold': seg.bold }">{{ seg.text }}</span>
            </li>
          </ol>
        </template>
        <table v-for="(t, i) in activeOutput.view.tables" :key="'t' + i" class="wf-output-table">
          <thead><tr><th v-for="(h, j) in t.header" :key="j">{{ h }}</th></tr></thead>
          <tbody>
            <tr v-for="(row, j) in t.rows" :key="j">
              <td v-for="(cell, k) in row" :key="k">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="wf-output-foot">
        <span>全文 {{ activeOutput.output.length }} 字</span>
        <button type="button" class="wf-output-copy" @click="copyOutput">复制全文</button>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import WorkflowCanvas from './WorkflowCanvas.vue'
import { useMissionStore } from '@/stores/mission.js'
import { markdownView } from '@/domain/flowArtifact.js'

const store = useMissionStore()
const DEFAULT = 'default-five-step'
const BUILTIN_IDS = [DEFAULT, 'stock-investment']
const isBuiltin = (id) => BUILTIN_IDS.includes(id)
const workflowId = ref(DEFAULT)
const page = ref('manage')  // manage | instances
const wfSearch = ref('')
const selectedVersion = ref(null)  // null = 最新版本
const runId = ref('')
const definition = ref({ version: 1, name: '', nodes: [], edges: [] })
const runMode = ref('dry_run')
const missionId = ref(null)
const runInput = ref(store.topic || '')
const materialsInput = ref('')
const approvalRef = ref('')
const executionRef = ref('')
const grantLoading = ref('')
const expandedOutput = ref('')
const expandedRun = ref('')
const starting = ref(false)
const refreshing = ref(false)
const operating = ref(false)
let source = null

const filteredWorkflows = computed(() => {
  const q = wfSearch.value.trim().toLowerCase()
  const list = store.workflowList || []
  if (!q) return list
  return list.filter((wf) => (
    String(wf.name || '').toLowerCase().includes(q)
    || String(wf.workflow_id || '').toLowerCase().includes(q)
  ))
})
const runStatus = computed(() => store.workflowRun?.status || '')
const isActiveRun = computed(() => isActiveStatus(runStatus.value))
const failureDetail = computed(() => {
  // 只有当前运行确实失败时才显示；成功运行里残留的历史 node_failed 事件不应再报警
  if (starting.value || runStatus.value !== 'failed') return null
  const failed = (store.workflowRun?.node_states || []).find((n) => n.status === 'failed' && n.error)
  if (failed) return { node: failed.node_id, message: String(failed.error) }
  const evt = [...(store.workflowEvents || [])].reverse().find(
    (e) => e?.event === 'node_failed' && eventDetail(e)
  )
  return evt ? { node: evt.node_id || '', message: eventDetail(evt) } : null
})
const sortedRuns = computed(() => {
  const runs = store.workflowRuns || []
  return runs
    .map((run, index) => ({ run, index, at: runStartedAt(run) }))
    .sort((a, b) => (b.at - a.at) || (b.index - a.index))
    .map((x) => x.run)
})
const finishedRuns = computed(() => (
  sortedRuns.value.filter((r) => ['succeeded', 'failed', 'cancelled', 'rejected'].includes(r.status))
))
const latestRunId = computed(() => finishedRuns.value[0]?.run_id || '')
const activeOutput = computed(() => {
  const node = (store.workflowRun?.node_states || []).find(
    (n) => n.node_id === expandedOutput.value && n.output
  )
  if (!node) return null
  return { ...node, output: String(node.output), view: markdownView(node.output) }
})
const outputHeadline = computed(() => {
  const heading = activeOutput.value?.view.blocks?.find((b) => b.type === 'h')
  return heading ? heading.segments.map((s) => s.text).join('') : ''
})

function isActiveStatus(status) {
  return status === 'running' || status === 'waiting'
}

function runStartedAt(run) {
  const at = (run?.events || []).find((e) => e?.event === 'run_started')?.at
  if (!at) return 0
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(String(at))
    ? `${String(at).replace(' ', 'T')}Z` : String(at)
  const ms = Date.parse(iso)
  return Number.isNaN(ms) ? 0 : ms
}
function runStartedText(run) {
  const at = (run?.events || []).find((e) => e?.event === 'run_started')?.at
  return at ? formatUpdatedAt(at) : ''
}
function versionConfigOf(run) {
  const version = run?.workflow_version
  const item = version == null
    ? null
    : (store.workflowVersions || []).find((v) => v.version === version)
  const source = item?.definition || (version == null ? store.workflow?.definition : null)
  if (!source) return null
  return {
    ...source,
    name: item?.name || source.name || '',
    version: item?.version || source.version || 1,
    fallback: version == null
  }
}

function eventDetail(e) {
  const detail = e?.reason || e?.error || e?.message
  return detail ? String(detail) : ''
}
function eventTime(at) {
  const raw = String(at || '')
  if (!raw) return ''
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw) ? `${raw.replace(' ', 'T')}Z` : raw
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return raw.slice(11, 19)
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', hour12: false,
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  }).format(d)
}
function formatUpdatedAt(at) {
  const raw = String(at || '')
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw) ? `${raw.replace(' ', 'T')}Z` : raw
  const d = new Date(iso)
  if (!raw || Number.isNaN(d.getTime())) return raw
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Shanghai', hour12: false,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  }).formatToParts(d)
  const part = (type) => parts.find((p) => p.type === type)?.value || ''
  return `${part('year')}-${part('month')}-${part('day')} ${part('hour')}:${part('minute')}:${part('second')}`
}

function resetRunSnapshot() {
  runId.value = ''
  store.workflowRun = null
  store.workflowEvents = []
  closeStream()
}
async function refreshList() {
  await store.loadWorkflows()
}
async function selectWorkflow(id) {
  if (!id || id === workflowId.value) return
  workflowId.value = id
  selectedVersion.value = null
  wfSearch.value = ''
  resetRunSnapshot()
  await load()
}
async function runWorkflow(wf) {
  if (!wf?.workflow_id || starting.value || store.workflowLoading) return
  if (wf.workflow_id !== workflowId.value) await selectWorkflow(wf.workflow_id)
  await start()
}
async function renameWorkflow(wf) {
  if (!wf?.workflow_id) return
  const currentName = wf.name || wf.workflow_id
  const name = window.prompt('重命名工作流', currentName)
  if (!name || !name.trim() || name.trim() === currentName) return
  const out = await store.renameWorkflow(wf.workflow_id, name.trim())
  if (!out) {
    store.showToast(`重命名失败：${store.workflowError || '未知错误'}`)
    return
  }
  if (wf.workflow_id === workflowId.value) await load()
  store.showToast(`工作流已重命名为「${out.name}」（v${out.version}）`)
}
async function copyWorkflowId(id) {
  try {
    await navigator.clipboard?.writeText(id)
    store.showToast('工作流 ID 已复制')
  } catch {
    store.showToast('复制失败，请手动选择 ID')
  }
}
async function removeWorkflow(id) {
  if (!id || isBuiltin(id)) return
  if (!window.confirm(`确定删除「${id}」？历史运行记录仍保留。`)) return
  const ok = await store.deleteWorkflow(id)
  if (!ok) {
    store.showToast(`删除失败：${store.workflowError || '未知错误'}`)
    return
  }
  if (id === workflowId.value) {
    workflowId.value = DEFAULT
    selectedVersion.value = null
    page.value = 'manage'
    resetRunSnapshot()
    await load()
  }
  store.showToast(`工作流「${id}」已删除`)
}

async function load(version = null) {
  await store.loadWorkflow(workflowId.value, version)
  if (store.workflow?.definition) {
    definition.value = JSON.parse(JSON.stringify(store.workflow.definition))
  }
  if (sortedRuns.value.length) selectRun(sortedRuns.value[0].run_id)
  else closeStream()
}
async function changeWorkflow() {
  selectedVersion.value = null
  resetRunSnapshot()
  await load()
}
async function changeVersion() {
  const version = selectedVersion.value === '' ? null : Number(selectedVersion.value) || null
  runId.value = ''
  store.workflowRun = null
  store.workflowEvents = []
  closeStream()
  await load(version)
}
function toggleOutput(nodeId) {
  expandedOutput.value = expandedOutput.value === nodeId ? '' : nodeId
}
function closeOutput() {
  expandedOutput.value = ''
}
async function copyOutput() {
  if (!activeOutput.value) return
  try {
    await navigator.clipboard?.writeText(activeOutput.value.output)
    store.showToast('产出全文已复制')
  } catch {
    store.showToast('复制失败，请手动选择文本')
  }
}
function selectRun(id) {
  runId.value = id
  expandedOutput.value = ''
  store.loadWorkflowRun(workflowId.value, id)
  subscribe()
}
async function openRunOutput(r, nodeId) {
  if (runId.value !== r.run_id) {
    runId.value = r.run_id
    expandedOutput.value = ''
    await store.loadWorkflowRun(workflowId.value, r.run_id)
    subscribe()
  }
  toggleOutput(nodeId)
}
async function refreshRun() {
  if (!runId.value || refreshing.value) return
  refreshing.value = true
  try {
    const state = await store.loadWorkflowRun(workflowId.value, runId.value)
    await store.loadWorkflowRuns(workflowId.value, selectedVersion.value)
    // 刷新后重接 SSE：运行中是补上断开的流，终态则由 subscribe() 主动关闭。
    subscribe()
    store.showToast(state ? '工作流状态已刷新' : '刷新失败，请稍后再试')
  } finally {
    refreshing.value = false
  }
}
async function save(def) {
  const out = await store.saveWorkflow(workflowId.value, def.name || '工作流', def)
  if (out) {
    // 用服务端返回的最新快照覆盖本地：version 变化触发画布 watch，dirty 清零、按钮回到禁用态，
    // 让用户能从「按钮变灰」看出保存已完成。
    definition.value = JSON.parse(JSON.stringify(out.definition || def))
    selectedVersion.value = null
    store.loadWorkflowVersions(workflowId.value)
    store.showToast(`工作流「${out.name || def.name}」已保存（v${out.version}）· 改动需点「运行」开新运行才生效`)
  } else if (store.workflowError) {
    store.showToast(`保存失败：${store.workflowError}`)
  }
}
async function createNew() {
  const name = window.prompt('新工作流名称', '我的工作流')
  if (!name || !name.trim()) return
  const id = `wf-${Date.now().toString(36)}`
  const fresh = {
    version: 1, name: name.trim(),
    nodes: [{ id: 'start', name: '开始', kind: 'echo', ref: '', position: { x: 40, y: 40 }, depends_on: [], retry: 0, meta: { output: '开始' } }],
    edges: []
  }
  await store.saveWorkflow(id, name.trim(), fresh)
  await store.loadWorkflows()
  workflowId.value = id
  selectedVersion.value = null
  page.value = 'manage'
  definition.value = fresh
  resetRunSnapshot()
  store.showToast(`工作流「${name.trim()}」已创建：${id}`)
}
async function issueGrant(kind, silent = false) {
  if (grantLoading.value) return null
  if (!missionId.value) {
    store.showToast('请先填写议题 ID')
    return null
  }
  grantLoading.value = kind
  try {
    const out = await store.issueWorkflowGrant(kind, missionId.value, store.roles)
    if (!out) {
      if (store.workflowError) store.showToast(`签发失败：${store.workflowError}`)
      return null
    }
    if (kind === 'execution') executionRef.value = out.approval_ref
    else approvalRef.value = out.approval_ref
    if (!silent) {
      const label = kind === 'execution' ? '执行票' : '议事票'
      store.showToast(`${label}已签发${out.expires_in_s ? `（${out.expires_in_s}s 内有效）` : ''}`)
    }
    return out
  } finally {
    grantLoading.value = ''
  }
}
async function configureLiveGrants() {
  if (runMode.value !== 'live') {
    store.showToast('请先选择 live 模式')
    return false
  }
  const deliberation = await issueGrant('deliberation', true)
  if (!deliberation) return false
  const execution = await issueGrant('execution', true)
  if (!execution) return false
  store.showToast('真实调用票据已配置：议事票 + 执行票均已签发')
  return true
}
async function start() {
  if (starting.value || store.workflowLoading) return
  starting.value = true
  resetRunSnapshot()  // 启动新运行时不再展示上一次运行的状态与失败原因
  store.showToast('正在启动运行…')
  try {
    const run = await store.startWorkflowRun(workflowId.value, runMode.value, {
      workflow_version: selectedVersion.value === '' ? null : Number(selectedVersion.value) || null,
      mission_id: missionId.value || null,
      input: {
        input: runInput.value.trim(),
        materials: materialsInput.value.trim()
      },
      approval_ref: approvalRef.value.trim(),
      execution_approval_ref: executionRef.value.trim()
    })
    if (!run) {
      store.showToast(`启动失败：${store.workflowError || '未知错误'}`)
      return
    }
    runId.value = run.run_id
    page.value = 'instances'
    subscribe()
    store.showToast(`新运行已启动：${run.run_id}（当前显示最新运行）`)
  } finally {
    starting.value = false
  }
}
async function cont() {
  if (runId.value) await store.continueWorkflowRun(workflowId.value, runId.value)
}
async function focusRun(id) {
  if (id === runId.value) return
  runId.value = id
  expandedOutput.value = ''
  await store.loadWorkflowRun(workflowId.value, id)
}
async function stop() {
  await stopRun(runId.value)
}
async function stopRun(id) {
  if (!id || operating.value) return
  operating.value = true
  try {
    await focusRun(id)
    const out = await store.cancelWorkflowRun(workflowId.value, id)
    if (out) {
      store.showToast(`已停止运行：${id}`)
      subscribe()
    } else {
      store.showToast(`停止失败：${store.workflowError || '未知错误'}`)
    }
  } finally {
    operating.value = false
  }
}
async function rerunRun(id) {
  if (!id || operating.value) return
  operating.value = true
  try {
    await focusRun(id)
    const payload = {}
    if (approvalRef.value.trim()) payload.approval_ref = approvalRef.value.trim()
    if (executionRef.value.trim()) payload.execution_approval_ref = executionRef.value.trim()
    const out = await store.continueWorkflowRun(workflowId.value, id, '', payload)
    if (out) {
      store.showToast(`已重跑：${id}`)
      subscribe()
    } else {
      store.showToast(`重跑失败：${store.workflowError || '未知错误'}`)
    }
  } finally {
    operating.value = false
  }
}
async function rerunNodeAt(nodeId) {
  if (!nodeId || !runId.value || operating.value) return
  if (!window.confirm(`确认重跑节点「${nodeId}」及其所有下游节点？`)) return
  operating.value = true
  try {
    const payload = { background: true }  // 后台重跑：HTTP 只重置落库，LLM 推进交给 Worker
    if (approvalRef.value.trim()) payload.approval_ref = approvalRef.value.trim()
    if (executionRef.value.trim()) payload.execution_approval_ref = executionRef.value.trim()
    const out = await store.rerunWorkflowNode(workflowId.value, runId.value, nodeId, payload)
    if (!out) {
      store.showToast(`节点重跑失败：${store.workflowError || '未知错误'}`)
      return
    }
    store.showToast(`节点「${nodeId}」及下游已重跑，状态：${out.status}`)
    subscribe()
  } finally {
    operating.value = false
  }
}
async function reissueAndRerun() {
  if (operating.value || grantLoading.value || !runId.value) return
  if (!missionId.value && store.missionId) missionId.value = store.missionId
  runMode.value = 'live'
  const ok = await configureLiveGrants()
  if (!ok) {
    store.showToast('重新签发票据失败，未执行重跑')
    return
  }
  await rerunRun(runId.value)
}
async function decide(d) {
  if (!runId.value) return
  const waiting = store.workflowRun.node_states.find(n => n.status === 'waiting')
  if (!waiting) return
  await decideNode({ nodeId: waiting.node_id, decision: d })
}
async function decideNode({ nodeId, decision }) {
  if (!runId.value || !nodeId) return
  await store.decideWorkflowGate(workflowId.value, runId.value, nodeId, decision)
  await cont()
}
function subscribe() {
  closeStream()
  if (!runId.value) return
  const status = store.workflowRun?.status
  if (['succeeded', 'failed', 'cancelled', 'rejected'].includes(status)) return
  const base = (import.meta.env.VITE_API_BASE || '/api/v1')
  source = new EventSource(`${base}/workflows/${encodeURIComponent(workflowId.value)}/runs/${encodeURIComponent(runId.value)}/stream`)
  source.onmessage = (e) => {
    try {
      const evt = JSON.parse(e.data)
      if (!store.workflowEvents.some(x => JSON.stringify(x) === JSON.stringify(evt))) {
        store.workflowEvents.push(evt)
      }
      if (evt.event === 'run_end') {
        closeStream()
        store.loadWorkflowRun(workflowId.value, runId.value)
      }
    } catch { /* 忽略非法事件 */ }
  }
}
function closeStream() {
  try { source?.close() } catch { /* noop */ }
  source = null
}

watch(() => store.workflowList, (list) => {
  if (list?.length && !list.find(w => w.workflow_id === workflowId.value)) workflowId.value = list[0].workflow_id
})

onMounted(load)
onUnmounted(closeStream)
</script>

<style scoped>
.wf-view { box-sizing: border-box; width: 100%; max-width: 1440px; margin: 0 auto; padding: var(--s4); display: flex; flex-direction: column; gap: var(--s3); }
.wf-head { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--s3); flex-wrap: wrap; }
.wf-head h3 { margin: 0; font-size: var(--fs-16); color: var(--ink); }
.wf-sub { margin: 4px 0 0; font-size: var(--fs-11); color: var(--muted); }
.wf-actions { display: flex; gap: var(--s2); align-items: center; }
.wf-select { padding: 6px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-error { color: var(--bad); font-size: var(--fs-11); margin: 0; }
.wf-run-error { padding: 6px 8px; border: 1px solid currentColor; border-radius: 6px; line-height: 1.5; word-break: break-word; }
.wf-run-starting { margin: 0; padding: 6px 8px; border: 1px solid #D97706; border-radius: 6px; font-size: var(--fs-11); line-height: 1.5; color: #D97706; }
.wf-run-settings { border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px; background: var(--surface); }
.wf-run-settings summary { font-size: var(--fs-11); color: var(--muted); cursor: pointer; }
.wf-settings-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin-top: 10px; }
.wf-settings-grid label { display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-10); color: var(--muted); }
.wf-settings-grid input, .wf-settings-grid select, .wf-settings-grid textarea { padding: 5px 8px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--fs-11); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-settings-grid textarea { resize: vertical; line-height: 1.5; }
.wf-field-row { display: flex; gap: 6px; align-items: center; }
.wf-field-row input { min-width: 0; flex: 1; }
.wf-grant-btn { flex: 0 0 auto; padding: 5px 8px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 5px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); white-space: nowrap; }
.wf-grant-btn:disabled { opacity: .5; cursor: not-allowed; }
.wf-settings-action { justify-content: center; }
.wf-settings-action small { font-size: var(--fs-10); color: var(--muted); }
.wf-grant-all { align-self: flex-start; }
.wf-ticket-advanced { margin-top: 8px; }
.wf-ticket-advanced summary { font-size: var(--fs-10); }
.wf-hint { margin: 8px 0 0; font-size: var(--fs-10); color: var(--muted); }
.wf-tabs { display: flex; align-items: center; gap: 6px; margin: 8px 0; border-bottom: 1px solid var(--line); }
.wf-tab { padding: 7px 14px; border: 1px solid transparent; border-bottom: none; border-radius: 6px 6px 0 0; background: transparent; color: var(--muted); cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); }
.wf-tab.active { background: var(--surface); border-color: var(--line); color: var(--chat-brand-strong, #6F9C82); font-weight: 700; }
.wf-version-tag { margin-left: auto; font-size: var(--fs-10); color: var(--muted); }
.wf-body { display: flex; gap: var(--s3); align-items: stretch; }
.wf-manage-wrap { flex: 1; min-width: 0; display: flex; gap: 12px; align-items: stretch; }
.wf-workflow-list { width: 220px; flex: 0 0 220px; display: flex; flex-direction: column; gap: 8px; padding: 10px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 10px); max-height: 620px; overflow: auto; }
.wf-list-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: var(--fs-11); font-weight: 700; color: var(--ink); }
.wf-list-refresh { padding: 2px 7px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 4px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); }
.wf-list-refresh:disabled { opacity: .5; cursor: not-allowed; }
.wf-list-create { width: 100%; }
.wf-list-search { width: 100%; box-sizing: border-box; padding: 5px 8px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--fs-11); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-list-items { display: flex; flex-direction: column; gap: 5px; }
.wf-list-item { border: 1px solid var(--line); border-radius: 6px; padding: 7px 8px; cursor: pointer; color: var(--muted); }
.wf-list-item:hover { border-color: var(--chat-brand, #8DB89E); }
.wf-list-item.active { border-color: var(--chat-brand-strong, #6F9C82); background: var(--surface); color: var(--ink); }
.wf-list-title { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.wf-list-name { font-size: var(--fs-11); font-weight: 700; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wf-list-ver { flex: 0 0 auto; font-size: 9px; color: var(--chat-brand-strong, #6F9C82); border: 1px solid currentColor; border-radius: 3px; padding: 0 3px; }
.wf-list-id { margin-top: 3px; font-size: 9px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wf-list-meta { margin-top: 2px; font-size: 9px; color: var(--muted); }
.wf-list-tools { display: flex; gap: 5px; margin-top: 6px; }
.wf-list-tools button { padding: 1px 5px; border: 1px solid var(--line); border-radius: 4px; background: transparent; color: var(--muted); cursor: pointer; font-size: 9px; font-family: var(--sans); }
.wf-list-tools button:hover { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-list-tools button.is-run { border-color: var(--chat-brand, #8DB89E); background: var(--chat-brand-strong, #6F9C82); color: #fff; }
.wf-list-tools button.is-run:disabled { opacity: .5; cursor: not-allowed; }
.wf-canvas-wrap, .wf-instance-wrap { flex: 1; min-width: 0; display: flex; }
.wf-instance-wrap { flex-direction: column; }
.wf-instance-bar { display: flex; align-items: center; gap: 12px; padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 10px); font-size: var(--fs-11); color: var(--muted); }
.wf-instance-bar label { display: inline-flex; align-items: center; gap: 6px; }
.wf-instance-bar select { padding: 4px 8px; border: 1px solid var(--line); border-radius: 5px; background: #fff; color: var(--ink); font-size: var(--fs-11); font-family: var(--sans); }
.wf-run-records { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.wf-run-record { border: 1px solid var(--line); border-radius: 8px; background: var(--surface); overflow: hidden; }
.wf-run-record.active { border-color: var(--chat-brand, #8DB89E); }
.wf-record-head { display: flex; align-items: center; gap: 10px; padding: 8px 10px; cursor: pointer; font-size: var(--fs-11); color: var(--muted); }
.wf-record-head:hover { background: var(--surface); }
.wf-record-id { font-family: ui-monospace, monospace; color: var(--ink); }
.wf-record-time, .wf-record-ver { font-size: var(--fs-10); }
.wf-record-head > button:first-of-type { margin-left: auto; }
.wf-record-toggle, .wf-record-rerun { padding: 2px 7px; border: 1px solid var(--line); border-radius: 4px; background: transparent; color: var(--muted); cursor: pointer; font-size: 9px; font-family: var(--sans); white-space: nowrap; }
.wf-record-rerun { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-record-rerun:disabled { opacity: .5; cursor: not-allowed; }
.wf-record-body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; padding: 10px; border-top: 1px solid var(--line); }
.wf-record-subtitle { margin-bottom: 6px; font-size: var(--fs-11); font-weight: 700; color: var(--ink); }
.wf-record-line { font-size: var(--fs-10); color: var(--muted); line-height: 1.6; }
.wf-record-fallback { color: #D97706; }
.wf-record-nodes { margin: 6px 0; padding-left: 18px; font-size: var(--fs-10); color: var(--muted); line-height: 1.7; }
.wf-node-row-static { width: 100%; display: flex; align-items: center; gap: 6px; padding: 2px 4px; font-size: var(--fs-10); color: var(--muted); }
.wf-side { width: 240px; flex: 0 0 240px; padding: 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 10px); overflow: auto; max-height: 620px; }
.wf-side-title { font-size: var(--fs-11); font-weight: 700; color: var(--ink); margin: 4px 0 8px; }
.wf-side-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.wf-side-heading .wf-side-title { margin-bottom: 8px; }
.wf-refresh { flex: 0 0 auto; padding: 3px 8px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 5px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); white-space: nowrap; }
.wf-refresh:disabled { opacity: .5; cursor: not-allowed; }
.wf-events-title { margin-top: 16px; }
.wf-empty { font-size: var(--fs-10); color: var(--muted); padding: 6px 0; }
.wf-run-id { font-size: var(--fs-10); color: var(--muted); display: flex; align-items: center; gap: 6px; }
.wf-status, .wf-node-state { font-size: var(--fs-10); }
.s-succeeded { color: var(--chat-brand-strong, #6F9C82); }
.s-running { color: #D97706; }
.s-waiting { color: #6366F1; }
.s-failed, .s-rejected { color: var(--bad); }
.s-pending { color: var(--muted); }
.wf-nodes { display: flex; flex-direction: column; gap: 4px; margin-top: 8px; }
.wf-node-row { width: 100%; display: flex; align-items: center; gap: 6px; font-size: var(--fs-10); border: 1px solid transparent; background: transparent; border-radius: 4px; padding: 2px 4px; cursor: pointer; color: var(--muted); font-family: var(--sans); text-align: left; }
.wf-node-row:hover, .wf-node-row.is-open { border-color: var(--line); background: var(--surface); }
.wf-output-mark { font-size: 9px; color: var(--chat-brand-strong, #6F9C82); border: 1px solid currentColor; border-radius: 3px; padding: 0 3px; }
.wf-output-backdrop { position: fixed; inset: 0; z-index: 900; background: rgba(0, 0, 0, .18); }
.wf-output-panel { position: fixed; z-index: 901; right: 24px; top: 96px; width: min(680px, calc(100vw - 320px)); max-height: calc(100vh - 130px); display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--sh-md); }
.wf-output-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
.wf-output-head strong { font-size: var(--fs-12); color: var(--ink); }
.wf-output-status { margin-left: 8px; font-size: var(--fs-10); color: var(--muted); }
.wf-output-close { border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 14px; }
.wf-output-lead { margin: 0; padding: 10px 16px; font-size: var(--fs-12); font-weight: 700; color: var(--ink); background: var(--surface); border-bottom: 1px solid var(--line); }
.wf-output-body { overflow: auto; padding: 12px 16px; font-size: var(--fs-11); line-height: 1.65; color: var(--ink); }
.wf-output-h { margin: 14px 0 6px; font-size: var(--fs-11); color: var(--ink); }
.wf-output-p { margin: 6px 0; }
.wf-output-hr { border: none; border-top: 1px solid var(--line); margin: 12px 0; }
.wf-output-list { margin: 6px 0; padding-left: 20px; }
.wf-output-list li { margin: 3px 0; }
.wf-output-table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: var(--fs-10); }
.wf-output-table th, .wf-output-table td { border: 1px solid var(--line); padding: 5px 7px; text-align: left; vertical-align: top; }
.wf-output-table th { background: var(--surface); color: var(--muted); }
.wf-output-foot { display: flex; align-items: center; justify-content: space-between; padding: 10px 16px; border-top: 1px solid var(--line); font-size: var(--fs-10); color: var(--muted); }
.wf-output-copy { padding: 5px 10px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 5px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); }
.is-bold { font-weight: 700; }
.wf-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--line); }
.wf-dot.s-succeeded { background: var(--chat-brand, #8DB89E); }
.wf-dot.s-running { background: #D97706; }
.wf-dot.s-waiting { background: #6366F1; }
.wf-dot.s-failed, .wf-dot.s-rejected { background: var(--bad); }
.wf-node-label { flex: 1; color: var(--ink); }
.wf-node-state { color: var(--muted); }
.wf-node-error { margin: -2px 0 4px 13px; color: var(--bad); font-size: var(--fs-10); line-height: 1.45; word-break: break-word; }
.wf-wait-hint { margin: 10px 0 0; font-size: var(--fs-10); line-height: 1.5; color: #6366F1; }
.wf-continue { width: 100%; margin-top: 10px; padding: 6px; border: 1px solid var(--chat-brand, #8DB89E); background: transparent; color: var(--chat-brand-strong, #6F9C82); border-radius: 5px; cursor: pointer; font-size: var(--fs-11); }
.wf-continue:disabled { opacity: .5; cursor: not-allowed; }
.wf-continue-primary { margin-top: 6px; background: var(--chat-brand-strong, #6F9C82); color: #fff; font-weight: 700; }
.wf-continue-primary:hover { background: var(--chat-brand, #8DB89E); }
.wf-rerun-hint { margin: 6px 0 0; font-size: var(--fs-10); line-height: 1.5; color: #D97706; }
.wf-events { display: flex; flex-direction: column; gap: 3px; max-height: 160px; overflow: auto; }
.wf-event { display: flex; gap: 6px; font-size: var(--fs-10); color: var(--muted); }
.wf-event-time { color: var(--ink); opacity: .6; }
.wf-event-body { min-width: 0; flex: 1; }
.wf-event-detail { display: block; margin-top: 2px; color: var(--bad); line-height: 1.45; white-space: pre-wrap; word-break: break-word; }
.wf-runs { display: flex; flex-direction: column; gap: 3px; }
.wf-run-item { display: flex; align-items: center; justify-content: space-between; gap: 6px; border: 1px solid transparent; background: transparent; border-radius: 4px; padding: 4px 6px; cursor: pointer; font-size: var(--fs-10); color: var(--muted); font-family: var(--sans); }
.wf-run-item.active { border-color: var(--chat-brand, #8DB89E); color: var(--ink); }
.wf-run-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wf-run-action { flex: 0 0 auto; padding: 1px 6px; border: 1px solid var(--line); border-radius: 4px; background: var(--surface); color: var(--ink); cursor: pointer; font-size: 9px; font-family: var(--sans); }
.wf-run-action:hover { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-run-action:disabled { opacity: .5; cursor: not-allowed; }
.wf-run-item.is-latest { color: var(--ink); }
.wf-run-latest { font-size: 9px; color: var(--chat-brand-strong, #6F9C82); border: 1px solid currentColor; border-radius: 3px; padding: 0 3px; }
@media (max-width: 1100px) { .wf-record-body { grid-template-columns: 1fr; } }
@media (max-width: 900px) { .wf-body { flex-direction: column; } .wf-manage-wrap { flex-direction: column; } .wf-workflow-list { width: 100%; flex: none; max-height: 220px; } .wf-side { width: 100%; flex: none; } }
</style>
