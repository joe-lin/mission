<template>
  <section class="wf-view">
    <header class="wf-head">
      <div>
        <h3>工作流</h3>
        <p class="wf-sub">通用 DAG 编排 · 零新增表（audit_log 投影） · 五步流程只是预置实例之一</p>
      </div>
    </header>

    <nav class="wf-tabs" role="tablist" aria-label="工作流子页面">
      <button type="button" role="tab" class="wf-tab" :class="{ active: page === 'manage' }" :aria-selected="page === 'manage'" @click="page = 'manage'">工作流管理</button>
      <button type="button" role="tab" class="wf-tab" :class="{ active: page === 'instances' }" :aria-selected="page === 'instances'" @click="page = 'instances'">工作流实例</button>
    </nav>

    <p v-if="store.workflowError" class="wf-error" role="alert">{{ store.workflowError }}</p>
    <p v-if="page === 'manage' && failureDetail" class="wf-error wf-run-error" role="alert">
      运行失败：{{ failureDetail.node ? `${failureDetail.node} · ` : '' }}{{ failureDetail.message }}
    </p>
    <p v-if="page === 'manage' && starting" class="wf-run-starting" role="status">
      正在启动并推进运行… live 真实调用可能需要几十秒，完成后会自动显示最新运行状态。
    </p>
    <p v-if="page === 'manage' && rerunning" class="wf-run-starting" role="status">
      已提交节点「{{ rerunTarget }}」{{ rerunScope }}重跑，正在后台推进… 状态会自动更新，无需手动刷新。
    </p>

    <div class="wf-body">
      <div v-show="page === 'manage'" class="wf-manage-wrap">
        <aside class="wf-workflow-list" :class="{ collapsed: !listOpen }" aria-label="工作流列表">
          <button
            type="button" class="wf-list-toggle" :aria-expanded="listOpen"
            :title="listOpen ? '收起工作流列表' : `展开工作流列表（${store.workflowList.length}）`"
            @click="listOpen = !listOpen"
          >
            <span class="wf-list-toggle-icon">{{ listOpen ? '▾' : '☰' }}</span>
            <span class="wf-list-toggle-label">工作流列表（{{ store.workflowList.length }}）</span>
          </button>
          <template v-if="listOpen">
            <div class="wf-list-head">
              <label class="wf-run-mode-inline" title="运行模式：live 真实调用 Agent / LLM，需先绑定已批准审批票据">
                <select v-model="runMode" aria-label="运行模式">
                  <option value="dry_run">dry_run</option>
                  <option value="live">live</option>
                </select>
              </label>
              <span class="wf-list-actions">
                <button type="button" class="wf-list-refresh is-create" title="新建工作流" @click="createNew">＋新建</button>
                <button type="button" class="wf-list-refresh" :disabled="store.workflowLoading" @click="refreshList">刷新</button>
                <button type="button" class="wf-list-refresh" title="导出当前选中工作流 JSON" @click="exportWorkflow">导出</button>
                <button type="button" class="wf-list-refresh" title="从 JSON 导入为新工作流" @click="fileInput?.click()">导入</button>
              </span>
            </div>
            <input ref="fileInput" type="file" accept="application/json,.json" class="wf-file-input" @change="importWorkflow" />
            <input v-model="wfSearch" class="wf-list-search" type="search" placeholder="搜索名称或 ID" aria-label="搜索工作流" />
            <div class="wf-list-items">
              <div
                v-for="wf in pagedWorkflows" :key="wf.workflow_id" class="wf-list-item"
                :class="{ active: wf.workflow_id === workflowId }"
                role="button" tabindex="0"
                @click="selectWorkflow(wf.workflow_id)" @keyup.enter="selectWorkflow(wf.workflow_id)"
              >
                <div class="wf-list-title">
                  <span class="wf-list-name">{{ wf.name || wf.workflow_id }}</span>
                  <span class="wf-list-ver">v{{ wf.version || 1 }}</span>
                </div>
                <div class="wf-list-id" :title="`工作流 ID（创建后不可修改，运行实例按此绑定）：${wf.workflow_id}`">{{ wf.workflow_id }}</div>
                <div class="wf-list-meta" :title="wf.updated_at || ''">{{ isBuiltin(wf) ? '预置工作流' : (wf.updated_at ? `更新 ${formatUpdatedAt(wf.updated_at)}` : '') }}</div>
                <div class="wf-list-tools">
                  <button
                    type="button"
                    :disabled="builtinLocked(wf)"
                    :title="builtinLocked(wf) ? '预置工作流仅管理员可改名' : '重命名工作流'"
                    @click.stop="renameWorkflow(wf)"
                  >改名</button>
                  <button type="button" title="复制工作流 ID" @click.stop="copyWorkflowId(wf.workflow_id)">复制ID</button>
                  <button type="button" title="复制为新工作流" @click.stop="cloneSelected(wf)">复制</button>
                  <button
                    type="button" class="is-del"
                    :disabled="builtinLocked(wf)"
                    :title="builtinLocked(wf) ? '预置工作流仅管理员可删除' : '删除工作流'"
                    @click.stop="askDeleteWorkflow(wf)"
                  >删除</button>
                  <button
                    type="button" class="is-run" :disabled="starting || store.workflowLoading"
                    title="按该工作流当前定义启动新运行" @click.stop="runWorkflow(wf)"
                  >▶ 运行</button>
                </div>
              </div>
              <div v-if="!pagedWorkflows.length" class="wf-empty">无匹配工作流</div>
            </div>
            <div class="wf-list-pager" v-if="listPageCount > 1">
              <button type="button" :disabled="safeListPage <= 1" @click="listPage = safeListPage - 1">上一页</button>
              <span>{{ safeListPage }} / {{ listPageCount }}</span>
              <button type="button" :disabled="safeListPage >= listPageCount" @click="listPage = safeListPage + 1">下一页</button>
            </div>
          </template>
        </aside>
        <div class="wf-canvas-wrap">
          <WorkflowCanvas
            :definition="definition" run-mode="dry_run" :run-state="store.workflowRun"
            :decision-busy="deciding" :readonly="canvasReadonly" :rerun-nodes="rerunNodes"
            @save="save" @decide="decideNode" @rerun-node="rerunNodeAt"
          />
        </div>
      </div>
      <div v-show="page === 'instances'" class="wf-instance-wrap">
        <div class="wf-instance-bar">
          <label>工作流
            <select v-model="workflowId" class="wf-select" @change="changeWorkflow">
              <option v-for="wf in store.workflowList" :key="wf.workflow_id" :value="wf.workflow_id">{{ wf.name || wf.workflow_id }}</option>
            </select>
          </label>
          <label>定义版本
            <select v-model="selectedVersion" @change="changeVersion">
              <option value="">全部版本</option>
              <option v-for="v in store.workflowVersions" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.name }}</option>
            </select>
          </label>
          <span>共 {{ runRecords.length }} 条运行记录</span>
          <div class="wf-instance-tools">
            <div class="refresh-mode" role="group" aria-label="刷新模式">
              <button type="button" :class="{ active: refreshMode === 'manual' }" @click="setRefreshMode('manual')">手动</button>
              <button type="button" :class="{ active: refreshMode === 'auto' }" @click="setRefreshMode('auto')">自动</button>
            </div>
            <label v-if="refreshMode === 'auto'" class="refresh-interval">
              间隔
              <select :value="refreshInterval" aria-label="自动刷新间隔" @change="setRefreshInterval($event.target.value)">
                <option v-for="s in intervalOptions" :key="s" :value="s">{{ s }} 秒</option>
              </select>
            </label>
            <button
              type="button" class="wf-instance-btn" :disabled="!runId || refreshing || starting"
              :title="runId ? '重新拉取当前运行的状态与历史' : '尚无运行可刷新'"
              @click="refreshRun()"
            >{{ refreshing ? '刷新中…' : '刷新' }}</button>
            <button
              v-if="runStatus === 'running' || runStatus === 'waiting'" type="button" class="wf-instance-btn is-danger"
              :disabled="operating" @click="stopRun(runId)"
            >停止</button>
          </div>
        </div>
        <div class="wf-run-records">
          <div
            v-for="r in runRecords" :key="r.run_id" class="wf-run-record"
            :class="{ active: r.run_id === runId, 'is-expanded': expandedRun === r.run_id }"
          >
            <div
              class="wf-record-head" role="button" tabindex="0"
              :aria-expanded="expandedRun === r.run_id"
              @click="toggleRunExpand(r.run_id)" @keyup.enter="toggleRunExpand(r.run_id)"
            >
              <span class="wf-record-caret" aria-hidden="true">{{ expandedRun === r.run_id ? '▾' : '▸' }}</span>
              <span class="wf-record-id">{{ r.run_id }}</span>
              <span class="wf-status" :class="`s-${r.status}`">{{ r.status }}</span>
              <span class="wf-record-time">{{ runStartedText(r) }}</span>
              <span class="wf-record-ver">{{ r.workflow_version ? `v${r.workflow_version}` : '未绑定版本' }}</span>
            </div>
            <div v-if="expandedRun === r.run_id" class="wf-record-detail" @click.stop>
              <div class="wf-record-detail-bar">
                <span>运行详情</span>
                <button type="button" class="wf-record-toggle" @click="toggleRunExpand(r.run_id)">收起</button>
              </div>
              <div class="wf-record-body">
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
                  <details v-if="paramEntries(r.inputs).length" class="wf-params-details">
                    <summary>运行入参（{{ paramEntries(r.inputs).length }} 项）</summary>
                    <dl class="wf-params-list">
                      <template v-for="[k, v] in paramEntries(r.inputs)" :key="k">
                        <dt>{{ k }}</dt>
                        <dd>{{ v }}</dd>
                      </template>
                    </dl>
                  </details>
                  <template v-for="n in (r.node_states || [])" :key="n.node_id">
                    <div class="wf-node-line">
                      <button
                        type="button" class="wf-node-row"
                        :title="hasInputs(n) || n.output || n.error ? '点击查看该节点入参 / 出参' : null"
                        @click="openRunOutput(r, n.node_id)"
                      >
                        <span class="wf-dot" :class="`s-${n.status}`" />
                        <span class="wf-node-label">{{ n.node_id }}</span>
                        <span v-if="hasInputs(n)" class="wf-output-mark">入参</span>
                        <span v-if="n.output" class="wf-output-mark">产出</span>
                        <span class="wf-node-state">{{ n.status }}</span>
                      </button>
                      <template v-if="n.status === 'waiting'">
                        <button
                          type="button" class="wf-node-decide is-approve" :disabled="deciding"
                          title="通过并继续" @click="decideNode({ nodeId: n.node_id, decision: 'approve' })"
                        >通过</button>
                        <button
                          type="button" class="wf-node-decide is-reject" :disabled="deciding"
                          title="驳回" @click="decideNode({ nodeId: n.node_id, decision: 'reject' })"
                        >驳回</button>
                      </template>
                    </div>
                    <div v-if="n.status === 'failed' && n.error" class="wf-node-error">{{ n.error }}</div>
                  </template>
                  <div v-if="!(r.node_states || []).length" class="wf-empty">无节点记录</div>
                  <p v-if="r.status === 'waiting'" class="wf-wait-hint">在待审批节点上点「通过 / 驳回」完成人工审批，系统会自动推进。</p>
                  <div class="wf-record-actions">
                    <button
                      type="button" class="wf-record-action" :disabled="refreshing || starting"
                      @click="refreshRun(false, r.run_id)"
                    >刷新</button>
                    <button
                      v-if="r.status === 'running' || r.status === 'waiting'" type="button" class="wf-record-action is-danger"
                      :disabled="operating" @click="stopRun(r.run_id)"
                    >停止</button>
                    <button
                      v-if="r.status === 'failed'" type="button" class="wf-record-action is-primary"
                      :disabled="operating" @click="rerunRun(r.run_id)"
                    >重跑</button>
                  </div>
              </div>
              </div>
            </div>
            <details v-if="expandedRun === r.run_id && r.run_id === runId" class="wf-record-events" open>
              <summary>事件流（SSE · 北京时间 · 最新在上）</summary>
              <div class="wf-events">
                <div v-for="(e, i) in sortedEvents" :key="i" class="wf-event">
                  <span class="wf-event-time" :title="e.at || ''">{{ eventTime(e.at) }}</span>
                  <span class="wf-event-body">
                    <span>{{ e.event }}<template v-if="e.node_id"> · {{ e.node_id }}</template></span>
                    <span v-if="eventDetail(e)" class="wf-event-detail">{{ eventDetail(e) }}</span>
                  </span>
                </div>
                <div v-if="!store.workflowEvents.length" class="wf-empty">暂无事件</div>
              </div>
            </details>
          </div>
          <div v-if="!runRecords.length" class="wf-empty">暂无运行记录</div>
        </div>
      </div>
    </div>

    <div v-if="runParamsOpen" class="wf-confirm-backdrop" @click.self="runParamsOpen = false">
      <div class="wf-confirm wf-run-params" role="dialog" aria-modal="true" aria-label="运行参数">
        <div class="wf-confirm-title">运行参数</div>
        <p class="wf-confirm-text">参数来自工作流内「绘本参数」节点的字段定义。</p>
        <template v-for="node in runParamNodes" :key="node.id">
          <p class="wf-run-param-node">{{ node.name || node.id }}</p>
          <label v-for="field in node.meta.form_fields" :key="field.key" class="wf-run-param-field">
            <span>{{ field.label || field.key }}<em v-if="field.required">*</em></span>
            <textarea
              v-if="field.type === 'textarea'" v-model="runParams[field.key]" rows="3"
              :placeholder="field.label || field.key"
            />
            <select v-else-if="field.type === 'select'" v-model="runParams[field.key]">
              <option v-for="opt in field.options || []" :key="opt" :value="opt">{{ opt }}</option>
            </select>
            <input
              v-else-if="field.type === 'number'" v-model.number="runParams[field.key]"
              type="number" :min="field.min" :max="field.max"
            />
            <input v-else v-model="runParams[field.key]" type="text" :placeholder="field.label || field.key" />
          </label>
        </template>
        <div class="wf-confirm-actions">
          <button type="button" class="wf-confirm-cancel" @click="runParamsOpen = false">取消</button>
          <button type="button" class="wf-confirm-next" @click="confirmRunParams">开始运行</button>
        </div>
      </div>
    </div>

    <div v-if="liveApproval" class="wf-confirm-backdrop" @click.self="cancelLiveApproval">
      <div class="wf-confirm wf-live-approval" role="dialog" aria-modal="true" aria-label="live 运行审批">
        <div class="wf-confirm-title">live 运行需要绑定审批票据</div>
        <p class="wf-confirm-text">
          live 模式真实调用 Agent / LLM，禁止 handler 自签 Authorization。请核对本次运行参数后批准，
          批准结果将作为本次运行的绑定票据（{{ liveApproval.approval_id }}）。
        </p>
        <div class="wf-live-approval-args">
          <div v-for="(val, key) in liveApproval.args" :key="key" class="wf-live-approval-row">
            <span>{{ key }}</span><code>{{ val }}</code>
          </div>
        </div>
        <label class="wf-live-approval-scope">
          授权范围
          <select v-model="liveApprovalScope" aria-label="审批授权范围">
            <option value="once">仅本次</option>
            <option value="session">本会话</option>
          </select>
        </label>
        <div class="wf-confirm-actions">
          <button type="button" class="wf-confirm-cancel" :disabled="liveApprovalBusy" @click="cancelLiveApproval">取消</button>
          <button type="button" class="wf-confirm-danger" :disabled="liveApprovalBusy" @click="rejectLiveApproval">拒绝</button>
          <button type="button" class="wf-confirm-next" :disabled="liveApprovalBusy" @click="approveAndStartLive">
            {{ liveApprovalBusy ? '提交中…' : '通过并启动' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="deleteTarget" class="wf-confirm-backdrop" @click.self="cancelDeleteWorkflow">
      <div class="wf-confirm" role="dialog" aria-modal="true" aria-label="删除工作流">
        <div class="wf-confirm-title">删除工作流</div>
        <p class="wf-confirm-text">
          即将删除「{{ deleteTarget.name || deleteTarget.workflow_id }}」（{{ deleteTarget.workflow_id }}）。当前定义将不可恢复，历史运行记录仍保留。
        </p>
        <div class="wf-confirm-actions">
          <button type="button" class="wf-confirm-cancel" @click="cancelDeleteWorkflow">取消</button>
          <button
            type="button" class="wf-confirm-danger" :disabled="deleting"
            @click="confirmDeleteWorkflow"
          >{{ deleting ? '删除中…' : '确认删除' }}</button>
        </div>
      </div>
    </div>

    <div v-if="activeOutput" class="wf-output-backdrop" @click="closeOutput" />
    <div v-if="activeOutput" class="wf-output-panel" role="dialog" aria-modal="true" :aria-label="`${activeOutput.node_id} 运行日志`">
      <div class="wf-output-head">
        <div>
          <strong>{{ activeOutput.node_id }} · 节点日志（入参 / 出参）</strong>
          <span class="wf-output-status">{{ activeOutput.status }}</span>
          <span v-if="activeOutput.artifact_id" class="wf-output-status">artifact: {{ activeOutput.artifact_id }}</span>
        </div>
        <button type="button" class="wf-output-close" title="关闭" @click="closeOutput">✕</button>
      </div>
      <div class="wf-output-body">
        <section v-if="paramEntries(activeOutput.inputs).length" class="wf-log-section">
          <h6 class="wf-log-title">入参（{{ paramEntries(activeOutput.inputs).length }} 项）</h6>
          <dl class="wf-params-list">
            <template v-for="[k, v] in paramEntries(activeOutput.inputs)" :key="k">
              <dt>{{ k }}</dt>
              <dd>{{ v }}</dd>
            </template>
          </dl>
        </section>
        <section v-if="activeOutput.error" class="wf-log-section">
          <h6 class="wf-log-title">错误</h6>
          <pre class="wf-log-error">{{ activeOutput.error }}</pre>
        </section>
        <section v-if="activeOutput.output" class="wf-log-section">
          <h6 class="wf-log-title">出参正文</h6>
          <p v-if="outputHeadline" class="wf-output-lead">{{ outputHeadline }}</p>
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
        </section>
        <div v-if="!paramEntries(activeOutput.inputs).length && !activeOutput.error && !activeOutput.output" class="wf-empty">
          该节点暂无入参或出参记录（旧运行记录可能未保存节点入参）
        </div>
      </div>
      <div class="wf-output-foot">
        <span>入参 {{ paramEntries(activeOutput.inputs).length }} 项 · 出参 {{ activeOutput.output.length }} 字</span>
        <span class="wf-output-actions">
          <button v-if="paramEntries(activeOutput.inputs).length" type="button" class="wf-output-copy" @click="copyInputs">复制入参</button>
          <button v-if="activeOutput.output" type="button" class="wf-output-copy" @click="copyOutput">复制全文</button>
        </span>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import WorkflowCanvas from './WorkflowCanvas.vue'
import { useMissionStore } from '@/stores/mission.js'
import { markdownView } from '@/domain/flowArtifact.js'

const store = useMissionStore()
const DEFAULT = 'default-five-step'
const BUILTIN_IDS = [DEFAULT, 'default', 'stock-investment', 'code-delivery', 'picture-book', 'wechat-article']
const isBuiltin = (wf) => Boolean(wf?.is_builtin) || BUILTIN_IDS.includes(
  typeof wf === 'string' ? wf : wf?.workflow_id
)
// 预置工作流改名/删除/编辑保存仅管理员可用（Logto admin 组织角色）。
const builtinLocked = (wf) => isBuiltin(wf) && !store.isAdmin
const canvasReadonly = computed(() => builtinLocked(workflowId.value))
const workflowId = ref(DEFAULT)
const page = ref('manage')  // manage | instances
const wfSearch = ref('')
const listOpen = ref(true)
const listPage = ref(1)
const LIST_PAGE_SIZE = 5
const runMode = ref('dry_run')
const runParamsOpen = ref(false)
const runParamNodes = ref([])
const runParams = ref({})
const fileInput = ref(null)
const selectedVersion = ref('')  // '' = 全部版本
const runId = ref('')
const definition = ref({ version: 1, name: '', nodes: [], edges: [] })
const expandedOutput = ref('')
const expandedRun = ref('')
const starting = ref(false)
const refreshing = ref(false)
const operating = ref(false)
const deciding = ref(false)
const rerunning = ref(false)
const rerunNodes = ref([])
const rerunTarget = ref('')
const rerunScope = ref('')
let rerunPollTimer = null
let rerunPollDeadline = 0
const deleteTarget = ref(null)
const deleting = ref(false)
const liveApproval = ref(null)
const liveApprovalScope = ref('once')
const liveApprovalBusy = ref(false)
let source = null
let activeStreamKey = ''
let loadSeq = 0  // 加载令牌：快速切换时旧响应不得覆盖新画布

// ===== 刷新模式：manual（默认，仅手动点刷新）/ auto（按间隔轮询）=====
const REFRESH_MODE_KEY = 'mission_workflow_instances_refresh_mode'
const REFRESH_INTERVAL_KEY = 'mission_workflow_instances_refresh_interval'
const intervalOptions = [5, 10, 15, 30, 60]

function readSetting(key, fallback) {
  try { return localStorage.getItem(key) ?? fallback } catch { return fallback }
}
function writeSetting(key, value) {
  try { localStorage.setItem(key, String(value)) } catch { /* localStorage 不可用时忽略 */ }
}

const savedMode = readSetting(REFRESH_MODE_KEY, 'manual')
const refreshMode = ref(savedMode === 'auto' ? 'auto' : 'manual')
const savedInterval = Number(readSetting(REFRESH_INTERVAL_KEY, '15'))
const refreshInterval = ref(intervalOptions.includes(savedInterval) ? savedInterval : 15)
let refreshTimer = null

function stopAutoRefresh() {
  if (refreshTimer !== null) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}
function startAutoRefresh() {
  stopAutoRefresh()
  if (refreshMode.value !== 'auto' || page.value !== 'instances') return
  refreshTimer = setInterval(() => {
    if (refreshing.value || starting.value || store.workflowLoading) return
    if (document.visibilityState === 'hidden') return
    refreshRun(true)
  }, refreshInterval.value * 1000)
}
function setRefreshMode(mode) {
  refreshMode.value = mode === 'auto' ? 'auto' : 'manual'
  writeSetting(REFRESH_MODE_KEY, refreshMode.value)
}
function setRefreshInterval(seconds) {
  const n = Number(seconds)
  if (!intervalOptions.includes(n)) return
  refreshInterval.value = n
  writeSetting(REFRESH_INTERVAL_KEY, n)
}

watch([refreshMode, refreshInterval, page], startAutoRefresh)

function updatedAtMs(wf) {
  const raw = String(wf?.updated_at || '')
  if (!raw) return 0
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw) ? `${raw.replace(' ', 'T')}Z` : raw
  const ms = new Date(iso).getTime()
  return Number.isNaN(ms) ? 0 : ms
}
const filteredWorkflows = computed(() => {
  const q = wfSearch.value.trim().toLowerCase()
  const list = [...(store.workflowList || [])]
    .sort((a, b) => updatedAtMs(b) - updatedAtMs(a))  // 按更新时间倒序
  if (!q) return list
  return list.filter((wf) => (
    String(wf.name || '').toLowerCase().includes(q)
    || String(wf.workflow_id || '').toLowerCase().includes(q)
  ))
})
const listPageCount = computed(() => Math.max(1, Math.ceil(filteredWorkflows.value.length / LIST_PAGE_SIZE)))
const safeListPage = computed(() => Math.min(Math.max(1, listPage.value), listPageCount.value))
const pagedWorkflows = computed(() => {
  const start = (safeListPage.value - 1) * LIST_PAGE_SIZE
  return filteredWorkflows.value.slice(start, start + LIST_PAGE_SIZE)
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
// 运行实例列表：运行中 / 待审批也直接可见，详情、审批与事件流全部内嵌于展开卡片。
// 防御性按当前工作流/版本过滤：切换时若旧请求残留或加载失败，也不会展示别的工作流的实例。
const runRecords = computed(() => sortedRuns.value.filter((r) => {
  if (r.workflow_id && r.workflow_id !== workflowId.value) return false
  const ver = selectedVersion.value
  if (ver !== null && ver !== '' && r.workflow_version && Number(r.workflow_version) !== Number(ver)) return false
  return true
}))
const sortedEvents = computed(() => (store.workflowEvents || [])
  .map((e, index) => ({ e, index, at: eventAtMs(e) }))
  .sort((a, b) => (b.at - a.at) || (b.index - a.index))
  .map((x) => x.e)
)
const latestRunId = computed(() => runRecords.value[0]?.run_id || '')
const activeOutput = computed(() => {
  const node = (store.workflowRun?.node_states || []).find(
    (n) => n.node_id === expandedOutput.value
      && (hasInputs(n) || n.output || n.error)
  )
  if (!node) return null
  const output = String(node.output || '')
  return {
    ...node,
    inputs: node.inputs && typeof node.inputs === 'object' ? node.inputs : {},
    output,
    error: String(node.error || ''),
    view: markdownView(output),
  }
})
const outputHeadline = computed(() => {
  const heading = activeOutput.value?.view.blocks?.find((b) => b.type === 'h')
  return heading ? heading.segments.map((s) => s.text).join('') : ''
})

function hasInputs(node) {
  return Boolean(node?.inputs && typeof node.inputs === 'object' && Object.keys(node.inputs).length)
}
function paramEntries(params) {
  if (!params || typeof params !== 'object' || Array.isArray(params)) return []
  return Object.entries(params).map(([key, value]) => [
    key,
    typeof value === 'string' ? value : JSON.stringify(value, null, 2),
  ])
}
function isActiveStatus(status) {
  return status === 'running' || status === 'waiting'
}

function eventAtMs(e) {
  const at = String(e?.at || '')
  if (!at) return 0
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(at) ? `${at.replace(' ', 'T')}Z` : at
  const ms = Date.parse(iso)
  return Number.isNaN(ms) ? 0 : ms
}
function runStartedAt(run) {
  const at = (run?.events || []).find((e) => e?.event === 'run_started')?.at
  return eventAtMs({ at })
}
function runStartedText(run) {
  const at = (run?.events || []).find((e) => e?.event === 'run_started')?.at
  return at ? formatUpdatedAt(at) : ''
}
function versionConfigOf(run) {
  // 优先用 run 自身保存的定义快照：它才是本次实际运行的配置，
  // 不受后续画布改动或 DB 同 id 脏快照漂移影响。
  const snap = run?.definition_snapshot
  if (snap && Array.isArray(snap.nodes) && snap.nodes.length) {
    return { ...snap, name: snap.name || '', version: snap.version || 1, fallback: false }
  }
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
  expandedRun.value = ''
  expandedOutput.value = ''
  store.workflowRun = null
  store.workflowEvents = []
  stopRerunPoll()
  closeStream()
}
async function refreshList() {
  await store.loadWorkflows()
}
async function selectWorkflow(id) {
  if (!id || id === workflowId.value) return
  workflowId.value = id
  selectedVersion.value = ''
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
  if (!wf?.workflow_id || builtinLocked(wf)) return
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
function askDeleteWorkflow(wf) {
  if (!wf?.workflow_id || builtinLocked(wf)) return
  deleteTarget.value = wf
}
function cancelDeleteWorkflow() {
  deleteTarget.value = null
  deleting.value = false
}
async function confirmDeleteWorkflow() {
  if (!deleteTarget.value || deleting.value) return
  await removeWorkflow(deleteTarget.value.workflow_id)
}
async function removeWorkflow(id) {
  if (!id || builtinLocked(id)) return
  deleting.value = true
  try {
    const ok = await store.deleteWorkflow(id)
    if (!ok) {
      store.showToast(`删除失败：${store.workflowError || '未知错误'}`)
      return
    }
    if (id === workflowId.value) {
      workflowId.value = DEFAULT
      selectedVersion.value = ''
      page.value = 'manage'
      resetRunSnapshot()
      await load()
    }
    cancelDeleteWorkflow()
    store.showToast(`工作流「${id}」已删除`)
  } finally {
    deleting.value = false
  }
}

async function load(version = null) {
  if (store.authBlocked) return
  const link = store.workflowDeepLink
  if (link?.workflow_id && link?.run_id) {
    workflowId.value = link.workflow_id
    selectedVersion.value = ''  // 深链不受当前版本筛选影响
    store.workflowDeepLink = null
    page.value = 'instances'
  }
  // workflowError 是所有工作流操作的共享错误位，成功路径不清空。
  // 每次加载前统一清一次，避免上一次操作（如打开已删除的 run / 不存在的版本）
  // 的「资源不存在」在本次 DAG 已正常加载后仍残留在顶部。
  store.workflowError = null
  const seq = ++loadSeq
  const wfId = workflowId.value
  // 定义接口先返回就先渲染画布：DAG 不再被版本/运行历史拖住。
  // 后者（尤其 /runs 会扫 append-only 审计表）在后台并行补齐，不阻塞画布出现。
  await store.loadWorkflow(wfId, version)
  if (seq !== loadSeq) return  // 已被更新的选择取代，避免旧响应覆盖新画布
  if (store.workflow?.definition) {
    definition.value = JSON.parse(JSON.stringify(store.workflow.definition))
  }
  await Promise.all([
    store.loadWorkflowVersions(wfId),
    store.loadWorkflowRuns(wfId, version),
  ])
  if (seq !== loadSeq) return
  if (link?.run_id) {
    await selectDeepLinkRun(link.workflow_id || wfId, link.run_id)
  } else if (runRecords.value.length) {
    // 只从过滤后的实例中自动展开，避免残留的旧工作流 run 被误选中
    selectRun(runRecords.value[0].run_id)
  } else {
    closeStream()
  }
}
async function changeWorkflow() {
  selectedVersion.value = ''
  resetRunSnapshot()
  await load()
}
async function changeVersion() {
  const version = selectedVersion.value === '' ? null : Number(selectedVersion.value) || null
  runId.value = ''
  store.workflowRun = null
  store.workflowEvents = []
  stopRerunPoll()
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
async function copyInputs() {
  if (!activeOutput.value) return
  try {
    await navigator.clipboard?.writeText(JSON.stringify(activeOutput.value.inputs, null, 2))
    store.showToast('节点入参已复制')
  } catch {
    store.showToast('复制失败，请手动选择文本')
  }
}
function patchRunRecord(id, detail = null) {
  const src = detail || store.workflowRun
  if (!src || src.run_id !== id) return
  const idx = (store.workflowRuns || []).findIndex((x) => x.run_id === id)
  if (idx >= 0) store.workflowRuns[idx] = { ...store.workflowRuns[idx], ...src }
}
function upsertRunRecord(detail) {
  if (!detail?.run_id) return
  const list = store.workflowRuns || []
  const idx = list.findIndex((r) => r.run_id === detail.run_id)
  if (idx >= 0) list[idx] = { ...list[idx], ...detail }
  else list.unshift(detail)
}
function selectRun(id, detail = null) {
  if (!id || !runRecords.value.some((r) => r.run_id === id)) return
  runId.value = id
  expandedRun.value = id
  expandedOutput.value = ''
  if (detail?.run_id === id) {
    store.workflowRun = detail
    store.workflowEvents = detail.events || []
  } else {
    // 后台自动选中（页面加载/SSE 补拉）：失败不写页面级错误位。
    store.loadWorkflowRun(workflowId.value, id, { silent: true })
  }
  subscribe()
}
// 聊天卡片深链：目标 run 必须在列表里被准确定位，不能被防御性过滤静默跳过。
// 列表未命中时按 run_id 直接读详情；有则补入列表并展开，无则明确报错，
// 绝不静默展示另一条运行实例。
async function selectDeepLinkRun(wfId, targetRunId) {
  if (!targetRunId) return
  if (runRecords.value.some((r) => r.run_id === targetRunId)) {
    selectRun(targetRunId)
    return
  }
  const detail = await store.loadWorkflowRun(wfId, targetRunId)
  if (detail?.run_id === targetRunId) {
    let targetWf = wfId
    if (detail.workflow_id && detail.workflow_id !== wfId) {
      targetWf = detail.workflow_id
      workflowId.value = targetWf
      selectedVersion.value = ''
      await Promise.all([
        store.loadWorkflowVersions(targetWf),
        store.loadWorkflowRuns(targetWf, ''),
      ])
    }
    upsertRunRecord(detail)
    selectRun(targetRunId, detail)
    return
  }
  expandedRun.value = ''
  expandedOutput.value = ''
  runId.value = ''
  store.workflowRun = null
  store.workflowEvents = []
  closeStream()
  if (!store.workflowError) {
    store.workflowError = `未找到工作流实例 ${targetRunId}（可能已删除或无权访问）`
  }
}
// 参考事件箱：整行点击切换展开/收起，详情内也提供「收起」按钮。
function toggleRunExpand(id) {
  if (!runRecords.value.some((r) => r.run_id === id)) return
  if (expandedRun.value === id) {
    expandedRun.value = ''
    expandedOutput.value = ''
    return
  }
  selectRun(id)
}
watch(runRecords, (list) => {
  if (expandedRun.value && !list.some((r) => r.run_id === expandedRun.value)) {
    expandedRun.value = ''
    expandedOutput.value = ''
  }
})
async function openRunOutput(r, nodeId) {
  if (runId.value !== r.run_id) {
    runId.value = r.run_id
    expandedRun.value = r.run_id
    expandedOutput.value = ''
    await store.loadWorkflowRun(workflowId.value, r.run_id)
    subscribe()
  }
  toggleOutput(nodeId)
}
async function refreshRun(silent = false, targetId = '') {
  const id = targetId || runId.value
  if (!id || refreshing.value) return
  refreshing.value = true
  try {
    // 不依赖 action 的返回值：HMR 下旧 action 实例可能没有 return，
    // 但它仍然会写入 workflowRun，直接校验刷新后的状态更可靠。
    store.workflowError = null
    if (id !== runId.value) {
      runId.value = id
      expandedOutput.value = ''
    }
    await store.loadWorkflowRun(workflowId.value, id)
    const refreshed = store.workflowRun?.run_id === id && !store.workflowError
    if (refreshed) patchRunRecord(id)
    await store.loadWorkflowRuns(workflowId.value, selectedVersion.value)
    // 刷新后重接 SSE：运行中是补上断开的流，终态则由 subscribe() 主动关闭。
    subscribe()
    if (!silent) {
      store.showToast(
        refreshed ? '工作流状态已刷新' : `刷新失败：${store.workflowError || '请稍后再试'}`,
        refreshed ? 'info' : 'error'
      )
    }
  } finally {
    refreshing.value = false
  }
}
async function save(def) {
  if (canvasReadonly.value) {
    store.showToast('预置工作流仅管理员可保存修改')
    return
  }
  const out = await store.saveWorkflow(workflowId.value, def.name || '工作流', def)
  if (out) {
    // 用服务端返回的最新快照覆盖本地：version 变化触发画布 watch，dirty 清零、按钮回到禁用态，
    // 让用户能从「按钮变灰」看出保存已完成。
    const bumped = out.version !== def.version
    definition.value = JSON.parse(JSON.stringify(out.definition || def))
    selectedVersion.value = ''
    store.loadWorkflowVersions(workflowId.value)
    store.showToast(
      bumped
        ? `工作流「${out.name || def.name}」已保存为新版本 v${out.version}（原版本已被实例运行）`
        : `工作流「${out.name || def.name}」已更新 v${out.version}（该版本尚无实例运行，后续改动仍归属 v${out.version}）`
    )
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
  selectedVersion.value = ''
  page.value = 'manage'
  definition.value = fresh
  resetRunSnapshot()
  store.showToast(`工作流「${name.trim()}」已创建：${id}`)
}
async function cloneSelected(wf) {
  const out = await store.cloneWorkflow(wf.workflow_id, `${wf.name || wf.workflow_id} 副本`)
  if (!out) {
    store.showToast(`复制失败：${store.workflowError || '未知错误'}`)
    return
  }
  workflowId.value = out.workflow_id
  page.value = 'manage'
  definition.value = JSON.parse(JSON.stringify(out.definition))
  resetRunSnapshot()
  store.showToast(`已复制为「${out.name}」`)
}
function exportWorkflow() {
  const wf = store.workflowList.find((w) => w.workflow_id === workflowId.value)
  const payload = {
    workflow_id: wf?.workflow_id || workflowId.value,
    name: wf?.name || definition.value.name,
    definition: wf?.definition || definition.value,
  }
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${payload.workflow_id}.json`
  a.click()
  URL.revokeObjectURL(url)
  store.showToast('工作流 JSON 已导出')
}
async function importWorkflow(event) {
  const file = event.target.files?.[0]
  if (!file) return
  try {
    const raw = JSON.parse(await file.text())
    const def = raw.definition || raw
    if (!Array.isArray(def.nodes) || !Array.isArray(def.edges)) throw new Error('JSON 缺少 nodes/edges')
    const id = `wf-${Date.now().toString(36)}`
    const name = raw.name || def.name || file.name.replace(/\.json$/i, '') || '导入工作流'
    def.name = name
    const out = await store.saveWorkflow(id, name, def)
    if (!out) throw new Error(store.workflowError || '导入失败')
    workflowId.value = id
    page.value = 'manage'
    definition.value = JSON.parse(JSON.stringify(out.definition || def))
    resetRunSnapshot()
    store.showToast(`已导入工作流「${name}」`)
  } catch (e) {
    store.showToast(`导入失败：${e.message}`, 'error')
  } finally {
    event.target.value = ''
  }
}
function collectParamNodes() {
  return (definition.value.nodes || []).filter(
    (n) => Array.isArray(n.meta?.form_fields) && n.meta.form_fields.length > 0,
  )
}
function openRunParams() {
  const nodes = collectParamNodes()
  if (!nodes.length) return false
  runParamNodes.value = JSON.parse(JSON.stringify(nodes))
  const values = {}
  for (const node of nodes) {
    for (const field of node.meta.form_fields) values[field.key] = field.default ?? ''
  }
  runParams.value = values
  runParamsOpen.value = true
  return true
}
async function confirmRunParams() {
  for (const node of runParamNodes.value) {
    for (const field of node.meta.form_fields || []) {
      const value = runParams.value[field.key]
      if (field.required && (value === '' || value === null || value === undefined)) {
        store.showToast(`请填写：${field.label || field.key}`, 'error')
        return
      }
      if (field.type === 'number') {
        const num = Number(value)
        if (!Number.isFinite(num) || (field.min !== undefined && num < field.min) ||
            (field.max !== undefined && num > field.max)) {
          store.showToast(`${field.label || field.key} 超出允许范围`, 'error')
          return
        }
      }
    }
  }
  const input = {}
  for (const [key, value] of Object.entries(runParams.value)) {
    input[key] = typeof value === 'string' ? value.trim() : value
  }
  runParamsOpen.value = false
  await doStart(input)
}
async function start() {
  if (starting.value || store.workflowLoading) return
  if (openRunParams()) return
  await doStart(null)
}
function stableJson(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value ?? '')
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`
  return `{${Object.keys(value).sort().map((k) => `${JSON.stringify(k)}:${stableJson(value[k])}`).join(',')}}`
}

async function requestLiveTicket(payload) {
  store.showToast('正在申请 live 审批票据…')
  return store.requestApprovalTicket({
    tool_name: 'workflow:live',
    risk_level: 'high',
    workflow_id: payload.workflow_id,
    args: {
      workflow_id: payload.workflow_id,
      workflow_version: payload.workflow_version ?? 0,
      mode: 'live',
      inputs_hash: stableJson(payload.input || {}),
      start_token: `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    },
  })
}

async function startWithApproval(payload, approvalRef) {
  starting.value = true
  store.showToast('正在启动运行…')
  try {
    const run = await store.startWorkflowRun({
      ...payload,
      ...(approvalRef ? { execution_approval_ref: approvalRef } : {}),
    })
    if (!run) {
      store.showToast(`启动失败：${store.workflowError || '未知错误'}`, 'error')
      return false
    }
    runId.value = run.run_id
    page.value = 'instances'
    subscribe()
    store.showToast(`新运行已启动：${run.run_id}（当前显示最新运行）`)
    return true
  } catch (e) {
    store.showToast(e.message || '启动失败', 'error')
    return false
  } finally {
    starting.value = false
  }
}

async function doStart(input) {
  const payload = {
    workflow_id: workflowId.value,
    workflow_version: selectedVersion.value === '' ? null : Number(selectedVersion.value) || null,
    mode: runMode.value,
    ...(input ? { input } : {}),
  }
  resetRunSnapshot()  // 启动新运行时不再展示上一次运行的状态与失败原因
  if (payload.mode === 'live') {
    starting.value = true
    let ticket
    try {
      ticket = await requestLiveTicket(payload)
    } finally {
      starting.value = false
    }
    if (!ticket) return
    if (ticket.status === 'approved' && ticket.approval_id) {
      await startWithApproval(payload, ticket.approval_id)
      return
    }
    liveApproval.value = { ...ticket, startPayload: payload }
    liveApprovalScope.value = 'once'
    liveApprovalBusy.value = false
    return
  }
  await startWithApproval(payload, '')
}

function cancelLiveApproval() {
  liveApproval.value = null
}

async function approveAndStartLive() {
  const ticket = liveApproval.value
  if (!ticket?.approval_id || liveApprovalBusy.value) return
  liveApprovalBusy.value = true
  try {
    const result = await store.decideApprovalTicket(
      ticket.approval_id, 'approve', '', liveApprovalScope.value
    )
    if (!result) return
    liveApproval.value = null
    await startWithApproval(ticket.startPayload, ticket.approval_id)
  } finally {
    liveApprovalBusy.value = false
  }
}

async function rejectLiveApproval() {
  const ticket = liveApproval.value
  if (!ticket?.approval_id || liveApprovalBusy.value) return
  liveApprovalBusy.value = true
  try {
    const result = await store.decideApprovalTicket(
      ticket.approval_id, 'reject', '用户拒绝 live 运行', 'once'
    )
    if (!result) return
    liveApproval.value = null
    store.showToast('已拒绝本次 live 运行审批', 'info')
  } finally {
    liveApprovalBusy.value = false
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
      patchRunRecord(id, out)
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
    const out = await store.continueWorkflowRun(workflowId.value, id)
    if (out) {
      patchRunRecord(id, out)
      store.showToast(`已重跑：${id}`)
      subscribe()
    } else {
      store.showToast(`重跑失败：${store.workflowError || '未知错误'}`)
    }
  } finally {
    operating.value = false
  }
}
function affectedRerunNodes(nodeId, onlyNode) {
  const nodes = definition.value?.nodes || []
  if (onlyNode) return [nodeId]
  const affected = new Set([nodeId])
  let changed = true
  while (changed) {
    changed = false
    for (const node of nodes) {
      if (affected.has(node.id)) continue
      if ((node.depends_on || []).some((dep) => affected.has(dep))) {
        affected.add(node.id)
        changed = true
      }
    }
  }
  return Array.from(affected)
}
function stopRerunPoll() {
  if (rerunPollTimer !== null) {
    clearInterval(rerunPollTimer)
    rerunPollTimer = null
  }
  rerunning.value = false
  rerunNodes.value = []
}
function startRerunPoll(affected, target, scope) {
  stopRerunPoll()
  rerunning.value = true
  rerunNodes.value = affected
  rerunTarget.value = target
  rerunScope.value = scope
  rerunPollDeadline = Date.now() + 90_000
  // 管理页默认手动刷新，SSE 若被代理缓冲或断开，轮询兜底保证仍能看到推进。
  rerunPollTimer = setInterval(async () => {
    if (document.visibilityState === 'hidden' || refreshing.value || starting.value) return
    await refreshRun(true)
    const status = store.workflowRun?.status
    const stillPending = (store.workflowRun?.node_states || []).some(
      (n) => affected.includes(n.node_id) && n.status === 'pending'
    )
    if (['succeeded', 'failed', 'cancelled', 'rejected', 'waiting'].includes(status)
      || !stillPending || Date.now() > rerunPollDeadline) {
      stopRerunPoll()
    }
  }, 3000)
}
async function executeNodeRerun(payload) {
  operating.value = true
  store.workflowError = null
  const affected = affectedRerunNodes(payload.nodeId, payload.onlyNode)
  try {
    const out = await store.rerunWorkflowNode(
      payload.workflowId, payload.runId, payload.nodeId, {
        only_node: payload.onlyNode,
        // 后台推进：HTTP 立即返回「节点已重置为 pending」的快照，
        // 画布上已跑过的绿线随即变回默认色，再由 SSE / 轮询逐步推进。
        background: true,
      }
    )
    if (!out) {
      store.showToast(`节点重跑失败：${store.workflowError || '未知错误'}`, 'error')
      return false
    }
    if (out.run_id && out.run_id !== payload.runId) return false
    if (out.run_id === payload.runId) {
      store.workflowRun = { ...(store.workflowRun || {}), ...out }
      store.workflowEvents = out.events || store.workflowEvents || []
    }
    patchRunRecord(payload.runId, out)
    const scope = payload.onlyNode ? '（下游保持不变）' : '及其所有下游节点'
    store.showToast(`已提交节点「${payload.nodeId}」${scope}重跑，后台正在推进…`)
    startRerunPoll(affected, payload.nodeId, scope)
    subscribe()
    return true
  } catch (e) {
    store.workflowError = e.message
    store.showToast(`节点重跑失败：${e.message || '未知错误'}`, 'error')
    return false
  } finally {
    operating.value = false
  }
}

async function rerunNodeAt({ nodeId, includeDownstream = true }) {
  if (!nodeId || !runId.value || operating.value) return
  const scope = includeDownstream ? '及其所有下游节点' : '（下游保持不变）'
  if (!window.confirm(`确认重跑节点「${nodeId}」${scope}？`)) return
  await executeNodeRerun({
    workflowId: workflowId.value,
    runId: runId.value,
    nodeId,
    onlyNode: !includeDownstream,
  })
}
async function decideNode({ nodeId, decision }) {
  if (!runId.value || !nodeId || deciding.value) return
  deciding.value = true
  try {
    const reason = decision === 'reject' ? (window.prompt('驳回原因（可选，支持带原因重跑）') || '') : ''
    if (reason) {
      await store.decideWorkflowGate(workflowId.value, runId.value, nodeId, decision, reason)
    } else {
      await store.decideWorkflowGate(workflowId.value, runId.value, nodeId, decision)
    }
    store.showToast(`${decision === 'approve' ? '已通过' : '已驳回'}节点「${nodeId}」`)
    await cont()
    patchRunRecord(runId.value)
    subscribe()
  } finally {
    deciding.value = false
  }
}
let syncTimer = null
// SSE 运行中把选中 run 的最新快照同步回实例列表，避免单栏详情与列表状态分叉。
async function scheduleRunSync(immediate = false) {
  const id = runId.value
  if (!id) return
  const doSync = async () => {
    const detail = await store.loadWorkflowRun(workflowId.value, id, { silent: true })
    if (detail?.run_id === id) patchRunRecord(id, detail)
  }
  if (immediate) {
    if (syncTimer !== null) { clearTimeout(syncTimer); syncTimer = null }
    await doSync()
    return
  }
  if (syncTimer !== null) return
  syncTimer = setTimeout(() => { syncTimer = null; doSync() }, 400)
}
function subscribe() {
  const key = `${workflowId.value}/${runId.value}`
  // 同一运行已有 SSE 时不再重连：刷新/自动轮询只需补拉详情，避免堆积长连接。
  if (source && activeStreamKey === key) return
  closeStream()
  if (!runId.value) return
  const status = store.workflowRun?.status
  if (['succeeded', 'failed', 'cancelled', 'rejected'].includes(status)) return
  const base = (import.meta.env.VITE_API_BASE || '/api/v1')
  activeStreamKey = key
  source = new EventSource(`${base}/workflows/${encodeURIComponent(workflowId.value)}/runs/${encodeURIComponent(runId.value)}/stream`)
  source.onmessage = (e) => {
    try {
      const evt = JSON.parse(e.data)
      if (!store.workflowEvents.some(x => JSON.stringify(x) === JSON.stringify(evt))) {
        store.workflowEvents.push(evt)
      }
      if (evt.event === 'run_end') {
        closeStream()
        scheduleRunSync(true).then(() => store.loadWorkflowRuns(workflowId.value, selectedVersion.value))
      } else {
        scheduleRunSync()
      }
    } catch { /* 忽略非法事件 */ }
  }
}
function closeStream() {
  if (syncTimer !== null) { clearTimeout(syncTimer); syncTimer = null }
  try { source?.close() } catch { /* noop */ }
  source = null
  activeStreamKey = ''
}

watch(() => store.workflowList, (list) => {
  if (!list?.length) return
  // 首屏 bootstrap 与 load() 并发时，列表可能晚于默认工作流返回；
  // 切到实际工作流后必须重新加载其定义与运行实例，否则实例页显示 0 条。
  if (!list.find(w => w.workflow_id === workflowId.value)) {
    workflowId.value = list[0].workflow_id
    load()
  }
})
watch(wfSearch, () => { listPage.value = 1 })
watch(listPageCount, (n) => { if (listPage.value > n) listPage.value = n })
onMounted(() => {
  load()
  startAutoRefresh()
})
onUnmounted(() => {
  stopRerunPoll()
  closeStream()
  stopAutoRefresh()
})
</script>

<style scoped>
.wf-view { box-sizing: border-box; width: 100%; max-width: 1440px; margin: 0 auto; padding: var(--s4); display: flex; flex-direction: column; gap: var(--s3); }
.wf-head { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--s3); flex-wrap: wrap; }
.wf-head h3 { margin: 0; font-size: var(--fs-16); color: var(--ink); }
.wf-sub { margin: 4px 0 0; font-size: var(--fs-11); color: var(--muted); }
.wf-select { padding: 6px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-error { color: var(--bad); font-size: var(--fs-11); margin: 0; }
.wf-run-error { padding: 6px 8px; border: 1px solid currentColor; border-radius: 6px; line-height: 1.5; word-break: break-word; }
.wf-run-starting { margin: 0; padding: 6px 8px; border: 1px solid #D97706; border-radius: 6px; font-size: var(--fs-11); line-height: 1.5; color: #D97706; }
.wf-tabs { display: flex; align-items: center; gap: 6px; margin: 8px 0; border-bottom: 1px solid var(--line); }
.wf-tab { padding: 7px 14px; border: 1px solid transparent; border-bottom: none; border-radius: 6px 6px 0 0; background: transparent; color: var(--muted); cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); }
.wf-tab.active { background: var(--surface); border-color: var(--line); color: var(--chat-brand-strong, #6F9C82); font-weight: 700; }
.wf-version-tag { margin-left: auto; font-size: var(--fs-10); color: var(--muted); }
.wf-body { display: flex; gap: var(--s3); align-items: stretch; }
.wf-manage-wrap { flex: 1; min-width: 0; display: flex; gap: 12px; align-items: stretch; }
.wf-workflow-list { width: 300px; flex: 0 0 300px; display: flex; flex-direction: column; gap: 8px; padding: 10px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 10px); max-height: 620px; overflow: auto; }
.wf-workflow-list.collapsed { width: 28px; flex: 0 0 28px; padding: 0; background: transparent; border: none; border-radius: 0; max-height: none; align-items: center; }
.wf-list-toggle { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 6px; background: var(--surface); color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); white-space: nowrap; }
.wf-list-toggle:hover { background: var(--paper-2, var(--surface)); }
.wf-workflow-list.collapsed .wf-list-toggle { display: flex; width: 24px; height: 28px; padding: 0; justify-content: center; border-radius: 5px; }
.wf-list-toggle-icon { font-size: 10px; }
.wf-workflow-list.collapsed .wf-list-toggle-icon { font-size: 13px; }
.wf-workflow-list.collapsed .wf-list-toggle-label { display: none; }
.wf-list-pager { display: flex; align-items: center; justify-content: center; gap: 8px; margin-top: 4px; font-size: var(--fs-10); color: var(--muted); }
.wf-list-pager button { padding: 2px 8px; border: 1px solid var(--line); border-radius: 4px; background: var(--surface); color: var(--ink); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); }
.wf-list-pager button:disabled { opacity: .5; cursor: not-allowed; }
.wf-list-head { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: var(--fs-11); font-weight: 700; color: var(--ink); }
.wf-list-refresh { padding: 2px 7px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 4px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); }
.wf-list-refresh:disabled { opacity: .5; cursor: not-allowed; }
.wf-list-actions { display: inline-flex; gap: 4px; }
.wf-list-refresh.is-create { background: var(--chat-brand, #8DB89E); color: #fff; border-color: var(--chat-brand, #8DB89E); font-weight: 700; }
.wf-file-input { display: none; }
.wf-run-mode-inline select { padding: 2px 6px; border: 1px solid var(--line); border-radius: 4px; font-size: var(--fs-10); font-family: var(--sans); color: var(--ink); background: var(--surface); cursor: pointer; }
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
.wf-list-tools button.is-del:not(:disabled) { border-color: var(--bad); color: var(--bad); }
.wf-list-tools button.is-del:disabled { opacity: .45; cursor: not-allowed; }
.wf-canvas-wrap, .wf-instance-wrap { flex: 1; min-width: 0; display: flex; }
.wf-instance-wrap { flex-direction: column; }
.wf-instance-bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 10px); font-size: var(--fs-11); color: var(--muted); }
.wf-instance-bar label { display: inline-flex; align-items: center; gap: 6px; }
.wf-instance-bar select { padding: 4px 8px; border: 1px solid var(--line); border-radius: 5px; background: #fff; color: var(--ink); font-size: var(--fs-11); font-family: var(--sans); }
.wf-instance-tools { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; flex-wrap: wrap; }
.wf-instance-btn { flex: 0 0 auto; padding: 3px 8px; border: 1px solid var(--chat-brand, #8DB89E); border-radius: 5px; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); white-space: nowrap; }
.wf-instance-btn:disabled { opacity: .5; cursor: not-allowed; }
.wf-instance-btn.is-danger { border-color: var(--bad, #d9534f); color: var(--bad, #d9534f); }
.wf-run-records { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.wf-run-record { border: 1px solid var(--line); border-radius: 8px; background: var(--surface); overflow: hidden; }
.wf-run-record.active, .wf-run-record.is-expanded { border-color: var(--accent-strong, var(--chat-brand, #8DB89E)); }
.wf-record-head { display: flex; align-items: center; gap: 10px; padding: 8px 10px; cursor: pointer; font-size: var(--fs-11); color: var(--muted); }
.wf-record-head:hover { background: var(--surface); }
.wf-record-caret { flex: 0 0 12px; color: var(--muted); }
.wf-record-id { font-family: ui-monospace, monospace; color: var(--ink); }
.wf-record-time, .wf-record-ver { font-size: var(--fs-10); }
.wf-record-ver { margin-left: auto; }
.wf-record-detail-bar { display: flex; align-items: center; gap: 8px; padding: 6px 10px; border-top: 1px dashed var(--line); font-size: var(--fs-10); color: var(--muted); }
.wf-record-toggle, .wf-record-rerun { flex: 0 0 auto; padding: 2px 9px; border: 1px solid var(--line); border-radius: 4px; background: transparent; color: var(--muted); cursor: pointer; font-size: var(--fs-10); font-family: var(--sans); white-space: nowrap; }
.wf-record-detail-bar .wf-record-toggle { margin-left: auto; }
.wf-record-body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; padding: 10px; border-top: 1px solid var(--line); }
.wf-record-actions { display: flex; align-items: center; gap: 6px; margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line); }
.wf-record-action { padding: 2px 9px; border: 1px solid var(--line); border-radius: 4px; background: transparent; color: var(--muted); cursor: pointer; font-size: 9px; font-family: var(--sans); white-space: nowrap; }
.wf-record-action.is-primary { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-record-action.is-danger { border-color: var(--bad); color: var(--bad); }
.wf-record-action:disabled { opacity: .5; cursor: not-allowed; }
.wf-record-events { border-top: 1px solid var(--line); padding: 6px 10px 8px; }
.wf-record-events summary { cursor: pointer; font-size: var(--fs-10); font-weight: 700; color: var(--chat-brand-strong, #6F9C82); }
.wf-record-events .wf-events { margin-top: 6px; }
.wf-record-subtitle { margin-bottom: 6px; font-size: var(--fs-11); font-weight: 700; color: var(--ink); }
.wf-record-line { font-size: var(--fs-10); color: var(--muted); line-height: 1.6; }
.wf-record-fallback { color: #D97706; }
.wf-record-nodes { margin: 6px 0; padding-left: 18px; font-size: var(--fs-10); color: var(--muted); line-height: 1.7; }
.wf-params-details { margin: 0 0 8px; border: 1px solid var(--line); border-radius: 6px; padding: 5px 8px; background: var(--paper, #fff); }
.wf-params-details summary { cursor: pointer; font-size: var(--fs-10); font-weight: 700; color: var(--chat-brand-strong, #6F9C82); }
.wf-params-list { margin: 6px 0 0; display: grid; grid-template-columns: minmax(80px, max-content) minmax(0, 1fr); gap: 4px 10px; font-size: var(--fs-10); line-height: 1.5; }
.wf-params-list dt { color: var(--muted); font-family: ui-monospace, monospace; word-break: break-all; }
.wf-params-list dd { margin: 0; color: var(--ink); white-space: pre-wrap; word-break: break-word; }
.wf-log-section { margin-bottom: 16px; }
.wf-log-section:last-child { margin-bottom: 0; }
.wf-log-title { margin: 0 0 8px; font-size: var(--fs-11); font-weight: 700; color: var(--chat-brand-strong, #6F9C82); border-bottom: 1px solid var(--line); padding-bottom: 4px; }
.wf-log-error { margin: 0; padding: 8px 10px; border: 1px solid var(--bad); border-radius: 6px; color: var(--bad); font-size: var(--fs-10); line-height: 1.5; white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, monospace; }
.wf-output-actions { display: inline-flex; gap: 6px; }
.refresh-mode { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.refresh-mode button { border: 0; background: transparent; color: var(--muted); padding: 3px 8px; font-size: var(--fs-10); cursor: pointer; }
.refresh-mode button.active { background: var(--accent-soft); color: var(--accent-strong); font-weight: var(--fw-600); }
.refresh-interval { display: inline-flex; align-items: center; gap: 3px; color: var(--muted); font-size: var(--fs-10); }
.refresh-interval select { border: 1px solid var(--line); border-radius: 6px; background: var(--paper, #fff); color: var(--ink); padding: 2px 4px; font-size: var(--fs-10); }
.wf-empty { font-size: var(--fs-10); color: var(--muted); padding: 6px 0; }
.wf-status, .wf-node-state { font-size: var(--fs-10); }
.s-succeeded { color: var(--chat-brand-strong, #6F9C82); }
.s-running { color: #D97706; }
.s-waiting { color: #6366F1; }
.s-failed, .s-rejected { color: var(--bad); }
.s-pending { color: var(--muted); }
.wf-node-line { display: flex; align-items: center; gap: 4px; }
.wf-node-row { flex: 1; min-width: 0; display: flex; align-items: center; gap: 6px; font-size: var(--fs-10); border: 1px solid transparent; background: transparent; border-radius: 4px; padding: 2px 4px; cursor: pointer; color: var(--muted); font-family: var(--sans); text-align: left; }
.wf-node-row:hover, .wf-node-row.is-open { border-color: var(--line); background: var(--surface); }
.wf-node-decide { flex: 0 0 auto; padding: 2px 6px; border: 1px solid var(--line); border-radius: 4px; background: var(--surface); color: var(--ink); cursor: pointer; font-size: 9px; font-family: var(--sans); white-space: nowrap; }
.wf-node-decide.is-approve { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-node-decide.is-reject { border-color: var(--bad); color: var(--bad); }
.wf-node-decide:disabled { opacity: .5; cursor: not-allowed; }
.wf-output-mark { font-size: 9px; color: var(--chat-brand-strong, #6F9C82); border: 1px solid currentColor; border-radius: 3px; padding: 0 3px; }
.wf-confirm-backdrop { position: fixed; inset: 0; z-index: 920; display: flex; align-items: center; justify-content: center; background: rgba(20, 30, 28, .32); }
.wf-confirm { width: min(420px, calc(100vw - 40px)); padding: 18px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--sh-md); }
.wf-confirm-title { font-size: var(--fs-13); font-weight: 700; color: var(--ink); }
.wf-confirm-text { margin: 10px 0 0; font-size: var(--fs-11); line-height: 1.6; color: var(--muted); word-break: break-word; }
.wf-confirm-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
.wf-confirm-actions button { padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); }
.wf-confirm-cancel { border: 1px solid var(--line); background: var(--surface); color: var(--ink); }
.wf-confirm-next { border: 1px solid var(--chat-brand, #8DB89E); background: var(--surface); color: var(--chat-brand-strong, #6F9C82); }
.wf-confirm-danger { border: none; background: var(--bad); color: #fff; }
.wf-confirm-danger:disabled { opacity: .5; cursor: not-allowed; }
.wf-run-params { width: min(520px, calc(100vw - 40px)); max-height: min(80vh, 720px); overflow: auto; }
.wf-run-param-node { margin: 14px 0 4px; font-size: var(--fs-11); font-weight: 700; color: var(--ink); }
.wf-run-param-field { display: flex; flex-direction: column; gap: 4px; margin-top: 8px; font-size: var(--fs-10); color: var(--muted); }
.wf-run-param-field em { color: var(--bad); font-style: normal; margin-left: 2px; }
.wf-run-param-field input, .wf-run-param-field select, .wf-run-param-field textarea { width: 100%; box-sizing: border-box; padding: 6px 8px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--fs-11); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-run-param-field textarea { resize: vertical; }
.wf-live-approval { width: min(540px, calc(100vw - 40px)); max-height: min(80vh, 720px); overflow: auto; }
.wf-live-approval-args { margin-top: 12px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg, transparent); }
.wf-live-approval-row { display: flex; gap: 10px; justify-content: space-between; padding: 3px 0; font-size: var(--fs-10); color: var(--muted); }
.wf-live-approval-row code { color: var(--ink); word-break: break-all; text-align: right; }
.wf-live-approval-scope { display: flex; align-items: center; gap: 8px; margin-top: 12px; font-size: var(--fs-10); color: var(--muted); }
.wf-live-approval-scope select { padding: 5px 8px; border: 1px solid var(--line); border-radius: 5px; font-size: var(--fs-11); font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-output-backdrop { position: fixed; inset: 0; z-index: 900; background: rgba(0, 0, 0, .18); }
.wf-output-panel { position: fixed; z-index: 901; right: 24px; top: 96px; width: min(680px, calc(100vw - 320px)); max-height: calc(100vh - 130px); display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--sh-md); }
.wf-output-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
.wf-output-head strong { font-size: var(--fs-12); color: var(--ink); }
.wf-output-status { margin-left: 8px; font-size: var(--fs-10); color: var(--muted); }
.wf-output-close { border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 14px; }
.wf-output-lead { margin: 0 0 6px; font-size: var(--fs-12); font-weight: 700; color: var(--ink); }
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
.wf-events { display: flex; flex-direction: column; gap: 3px; max-height: 160px; overflow: auto; }
.wf-event { display: flex; gap: 6px; font-size: var(--fs-10); color: var(--muted); }
.wf-event-time { color: var(--ink); opacity: .6; }
.wf-event-body { min-width: 0; flex: 1; }
.wf-event-detail { display: block; margin-top: 2px; color: var(--bad); line-height: 1.45; white-space: pre-wrap; word-break: break-word; }
@media (max-width: 1100px) { .wf-record-body { grid-template-columns: 1fr; } }
@media (max-width: 900px) { .wf-body { flex-direction: column; } .wf-manage-wrap { flex-direction: column; } .wf-workflow-list { width: 100%; flex: none; max-height: 220px; } .wf-workflow-list.collapsed { width: 28px; flex: 0 0 28px; max-height: none; } }
</style>
