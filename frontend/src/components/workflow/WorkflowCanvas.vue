<template>
  <div ref="stage" class="wf-canvas" :class="{ panning }"
       @wheel.prevent="onWheel" @pointerdown="onStageDown" @pointermove="onStageMove"
       @pointerup="onStageUp" @pointercancel="onStageUp">
    <div class="wf-toolbar">
      <button type="button" title="放大" @click="zoomAt(1.15)">＋</button>
      <button type="button" title="缩小" @click="zoomAt(1 / 1.15)">－</button>
      <button type="button" title="适配画布" @click="fit">适配</button>
      <button type="button" title="按依赖层级自动布局" @click="autoLayout">布局</button>
      <span class="wf-zoom">{{ Math.round(scale * 100) }}%</span>
      <span class="wf-sep" />
      <button type="button" title="撤销" :disabled="!undoStack.length" @click="undo">↶</button>
      <button type="button" title="重做" :disabled="!redoStack.length" @click="redo">↷</button>
      <span class="wf-sep" />
      <button type="button" title="添加节点" :disabled="readonly" @click="addNode">＋节点</button>
      <button
        type="button" title="保存"
        :disabled="readonly || !dirty"
        @click="$emit('save', definition)"
      >保存</button>
    </div>

    <div v-if="runState" class="wf-run-strip" role="status">
      <span class="wf-strip-state">运行 {{ runState.status }}</span>
      <span v-if="runState.mode" class="wf-strip-mode" :class="`mode-${runState.mode}`">本次模式 {{ runState.mode }}</span>
      <span class="wf-strip-progress">进度 {{ doneCount }}/{{ totalCount }}</span>
      <span class="wf-progress"><i :style="{ width: progressPercent + '%' }" /></span>
      <span v-if="currentNodes.length" class="wf-strip-current">
        当前：{{ currentNodes.map((n) => `${n.node_id}（${statusLabelById(nodeStatus(n.node_id))}）`).join('、') }}
      </span>
      <span v-else class="wf-strip-current">{{ runState.status === 'succeeded' ? '全部节点已完成' : runState.status === 'failed' ? '运行已失败' : '等待开始' }}</span>
    </div>

    <div class="wf-viewport" :style="viewportStyle">
      <svg class="wf-edges" width="4000" height="3000" style="overflow: visible" aria-hidden="true">
        <defs>
          <marker id="wf-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
            <path d="M0,0 L0,6 L7,3 z" fill="var(--wf-edge)" />
          </marker>
        </defs>
        <path v-for="edge in definition.edges" :key="edge.id"
              class="wf-edge" :class="{ 'is-active': edgeActive(edge), 'is-flowing': edgeFlowing(edge), 'is-selected': selectedEdge === edge.id }"
              :d="edgePath(edge)" marker-end="url(#wf-arrow)" />
        <path v-for="edge in definition.edges" :key="`hit-${edge.id}`"
              class="wf-edge-hit" :data-edge-id="edge.id" :d="edgePath(edge)"
              @pointerdown.stop="selectEdge(edge.id)" @click.stop="selectEdge(edge.id)" />
        <path v-if="linking" class="wf-edge is-linking" :d="linkPreview" />
      </svg>

      <div v-for="node in definition.nodes" :key="node.id"
           class="wf-node" :data-node-id="node.id"
           :class="[`kind-${node.kind}`, `status-${nodeStatus(node.id)}`, { selected: selected === node.id }]"
           :style="{ transform: `translate(${node.position.x}px, ${node.position.y}px)` }"
           @pointerdown.stop="onNodeDown($event, node)">
        <div class="wf-node-head">
          <span class="wf-node-icon">{{ iconFor(node.kind) }}</span>
          <span class="wf-node-name">{{ node.name || node.id }}</span>
          <span class="wf-node-status-dot" :class="`s-${nodeStatus(node.id)}`" :title="statusLabel(node.id)">{{ statusIcon(node.id) }}</span>
        </div>
        <div class="wf-node-meta">{{ node.ref || node.id }}</div>
        <div v-if="node.kind === 'human_gate' && nodeStatus(node.id) === 'waiting'" class="wf-gate-actions">
          <button type="button" class="wf-gate-approve" title="通过并继续" :disabled="decisionBusy"
                  @pointerdown.stop @pointerup.stop @click.stop="$emit('decide', { nodeId: node.id, decision: 'approve' })">通过</button>
          <button type="button" class="wf-gate-reject" title="驳回" :disabled="decisionBusy"
                  @pointerdown.stop @pointerup.stop @click.stop="$emit('decide', { nodeId: node.id, decision: 'reject' })">驳回</button>
        </div>
        <div class="wf-node-ports">
          <span class="wf-port in" title="输入端口（可从其他节点的输出端口拖入）"
                @pointerdown.stop @pointerup.stop="onPortUp($event, node.id)" />
          <span class="wf-port out" title="输出端口（拖到另一节点的输入端口连线）"
                @pointerdown.stop="onPortOutDown($event, node.id)" />
        </div>
      </div>
    </div>

    <div class="wf-minimap" aria-hidden="true">
      <div class="wf-mini-stage">
        <span v-for="n in definition.nodes" :key="n.id" class="wf-mini-node"
              :style="{ left: `${n.position.x / 8}px`, top: `${n.position.y / 8}px` }" />
      </div>
    </div>

    <aside
      v-if="propsOpen && selectedNode" ref="propsPanel" class="wf-props"
      :class="{ 'is-expanded': propsExpanded }" :style="propsExpanded ? undefined : propsStyle"
      @wheel.stop
    >
      <div
        class="wf-props-title" :title="propsExpanded ? '' : '拖动标题可移动面板'"
        @pointerdown.stop="onPropsDown" @pointermove.stop="onPropsMove"
        @pointerup.stop="onPropsUp" @pointercancel.stop="onPropsUp"
      >
        <span>节点配置</span>
        <span class="wf-props-title-actions">
          <button
            type="button" class="wf-props-expand" :title="propsExpanded ? '恢复面板大小' : '铺满画布'"
            @pointerdown.stop @click="propsExpanded = !propsExpanded"
          >{{ propsExpanded ? '↩' : '⤢' }}</button>
          <button type="button" class="wf-props-close" title="关闭" @pointerdown.stop @click="selected = ''; propsExpanded = false">✕</button>
        </span>
      </div>
      <fieldset class="wf-props-fields" :disabled="readonly">
      <label>名称<input v-model="selectedNode.name" @change="commit" /></label>
      <label>类型<select v-model="selectedNode.kind" @change="commit">
        <option value="agent">agent</option>
        <option value="script">script</option>
        <option value="human_gate">human_gate</option>
        <option value="echo">echo</option>
      </select></label>
      <template v-if="selectedNode.kind === 'agent'">
        <label>Agent / 引用
          <select class="wf-agent-ref-select" :value="agentRefValue" @change="setAgentRef($event.target.value)">
            <option v-for="opt in agentOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
        </label>
        <label class="wf-check">
          <input :checked="selectedUseLlm" type="checkbox" :disabled="liveMode" @change="toggleUseLlm" />
          真实调用（下次运行：{{ liveMode ? 'live 自动启用' : '需 guard 票据' }}）
        </label>
        <p v-if="selectedUseLlm" class="wf-real-hint">{{ useLlmHint }}</p>
        <p v-if="selectedUseLlm" class="wf-scope-hint">票据：{{ scopeLabel }}（自动识别，可在高级中覆盖）</p>
      </template>
      <label v-else>引用<input v-model="selectedNode.ref" @change="commit" /></label>
      <details v-if="formFields.length" class="wf-props-form-fields">
        <summary>运行参数（节点内定义）</summary>
        <p class="wf-form-hint">运行时会自动生成参数弹窗；这里修改字段名和默认值。</p>
        <div v-for="(field, index) in formFields" :key="field.key" class="wf-form-field-row">
          <input :value="field.key" class="wf-form-key" readonly title="参数 key" />
          <input :value="field.label || ''" placeholder="显示名" @change="setFormField(index, 'label', $event.target.value)" />
          <select
            v-if="fieldOptions(field).length"
            :value="String(field.default ?? '')"
            @change="setFormField(index, 'default', $event.target.value)"
          >
            <option v-for="opt in fieldOptions(field)" :key="opt" :value="opt">{{ opt }}</option>
          </select>
          <input
            v-else
            :value="field.default ?? ''"
            :type="field.type === 'number' ? 'number' : 'text'"
            placeholder="默认值"
            @change="setFormField(index, 'default', field.type === 'number' ? Number($event.target.value) : $event.target.value)"
          />
        </div>
      </details>
      <details class="wf-props-advanced">
        <summary>高级设置</summary>
        <label>重试<input v-model.number="selectedNode.retry" type="number" min="0" max="5" @change="commit" /></label>
        <label class="wf-check"><input v-model="selectedNode.carry_over" type="checkbox" @change="commit" />携带上游上下文</label>
        <label>失败策略<select v-model="selectedNode.meta.on_failure" @change="commit">
          <option value="abort">abort</option><option value="skip">skip</option>
        </select></label>
        <label>默认产出<input v-model="selectedNode.meta.output" placeholder="echo 节点的确定性输出" @change="commit" /></label>
        <template v-if="selectedNode.kind === 'script'">
          <label>脚本语言
            <select :value="selectedNode.meta.script_language || 'python'" @change="setNodeMeta('script_language', $event.target.value)">
              <option value="python">python</option>
              <option value="shell">shell</option>
            </select>
          </label>
          <label class="wf-input-label">脚本内容
            <textarea
              v-model="selectedNode.meta.script" rows="6" spellcheck="false"
              placeholder="print('hello')；上游输出从 stdin 的 JSON 读取，也支持 {{node_id}} 占位符"
              @change="commit"
            />
          </label>
          <label>脚本文件<input v-model="selectedNode.meta.script_path" placeholder="相对 backend 根目录，如 scripts/demo.py" @change="commit" /></label>
          <label>超时（秒）<input v-model.number="selectedNode.meta.timeout_s" type="number" min="1" max="300" @change="commit" /></label>
          <label>工作目录<input v-model="selectedNode.meta.cwd" placeholder="留空为 backend 根目录" @change="commit" /></label>
          <label>环境变量白名单<input :value="(selectedNode.meta.env_allowlist || []).join(',')" placeholder="如 TOKEN,API_BASE" @change="setEnvAllowlist($event.target.value)" /></label>
          <label class="wf-input-label">模板输出（兼容）
            <textarea
              v-model="selectedNode.meta.template" rows="3" spellcheck="false"
              placeholder="未配置脚本内容/文件时，仍按旧逻辑做模板替换"
              @change="commit"
            />
          </label>
          <p class="wf-script-hint">dry_run 只预览不执行；live 且服务端总闸开启后才真正运行。脚本文件/工作目录均限制在 backend 根目录内。</p>
        </template>
        <template v-if="selectedNode.kind === 'agent' && selectedUseLlm">
          <label>授权 scope<select v-model="selectedNode.meta.auth_scope" @change="commit">
            <option value="deliberation">deliberation（议事票）</option>
            <option value="execution">execution（执行票）</option>
          </select></label>
          <label>任务 prompt<input v-model="selectedNode.meta.prompt" placeholder="覆盖默认输入" @change="commit" /></label>
        </template>
      </details>
      <button
        type="button" class="wf-node-rerun" :disabled="readonly || !runState?.run_id || rerunNodes.length > 0"
        title="重跑该节点及其全部下游节点"
        @click="$emit('rerunNode', { nodeId: selectedNode.id, includeDownstream: true })"
      >↻ 重跑节点及下游</button>
      <button
        type="button" class="wf-node-rerun is-only" :disabled="readonly || !runState?.run_id || rerunNodes.length > 0"
        title="只重跑该节点，下游节点保持原状态与产出"
        @click="$emit('rerunNode', { nodeId: selectedNode.id, includeDownstream: false })"
      >↻ 重跑节点</button>
      <button
        type="button" class="wf-node-duplicate" :disabled="readonly"
        title="复制节点（不含连线）" @click="duplicateNode"
      >⧉ 复制节点</button>
      <button type="button" class="wf-del" :disabled="readonly" @click="removeNode">删除节点</button>
      </fieldset>
      <div
        v-if="!propsExpanded" class="wf-props-resizer" title="拖动调整面板宽度"
        @pointerdown.stop="onPropsResizeDown" @pointermove.stop="onPropsResizeMove"
        @pointerup.stop="onPropsResizeUp" @pointercancel.stop="onPropsResizeUp"
      />
    </aside>

    <aside v-if="selectedEdgeDetail" ref="edgePanel" class="wf-props wf-edge-props" :class="{ 'is-expanded': propsExpanded }" @wheel.stop>
      <div class="wf-props-title">
        <span>连线配置</span>
        <span class="wf-props-title-actions">
          <button
            type="button" class="wf-props-expand" :title="propsExpanded ? '恢复面板大小' : '铺满画布'"
            @pointerdown.stop @click="propsExpanded = !propsExpanded"
          >{{ propsExpanded ? '↩' : '⤢' }}</button>
          <button type="button" class="wf-props-close" title="关闭" @pointerdown.stop @click="selectedEdge = ''; propsExpanded = false">✕</button>
        </span>
      </div>
      <div class="wf-edge-detail">连线：{{ selectedEdgeDetail.id }}</div>
      <div class="wf-edge-detail">起点：{{ selectedEdgeDetail.source }}</div>
      <div class="wf-edge-detail">终点：{{ selectedEdgeDetail.target }}</div>
      <fieldset class="wf-props-fields" :disabled="readonly">
        <label>连线名称<input v-model="selectedEdgeDetail.label" placeholder="可选，如：通过 / 驳回" @change="commit" /></label>
        <label>触发条件<select v-model="selectedEdgeDetail.when" @change="commit">
          <option value="success">success</option>
          <option value="failure">failure</option>
          <option value="always">always</option>
        </select></label>
        <button type="button" class="wf-del" :disabled="readonly" @click="removeEdge">删除连线</button>
      </fieldset>
    </aside>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMissionStore } from '@/stores/mission.js'

const props = defineProps({
  definition: { type: Object, required: true },
  runState: { type: Object, default: null },
  runMode: { type: String, default: 'dry_run' },
  decisionBusy: { type: Boolean, default: false },
  // 已提交后台重跑但服务端仍为 pending 的节点：先展示运行中动画，避免点击后无反馈。
  rerunNodes: { type: Array, default: () => [] },
  // 预置工作流对普通用户只读：禁止编辑与保存，运行/审批不受影响。
  readonly: { type: Boolean, default: false }
})
const emit = defineEmits(['save', 'change', 'decide', 'rerunNode'])
const store = useMissionStore()

const runNodes = computed(() => props.runState?.node_states || [])
const totalCount = computed(() => props.definition.nodes.length)
const doneCount = computed(() => runNodes.value.filter(
  (n) => ['succeeded', 'skipped', 'rejected'].includes(n.status)
).length)
const progressPercent = computed(() => totalCount.value ? Math.round(doneCount.value / totalCount.value * 100) : 0)
const currentNodes = computed(() => runNodes.value.filter(
  (n) => ['running', 'waiting'].includes(n.status)
    || (props.rerunNodes.includes(n.node_id) && n.status === 'pending')
))

const stage = ref(null)
const scale = ref(1)
const tx = ref(40)
const ty = ref(90)  // 初始偏移预留工具栏+运行条高度，避免首排节点被覆盖
const panning = ref(false)
const selected = ref('')
const propsOpen = ref(false)
const selectedEdge = ref('')
const dirty = ref(false)
const undoStack = ref([])
const redoStack = ref([])
let lastSnapshot = JSON.stringify(props.definition)
const linking = ref(null)
const linkPreview = ref('')
const drag = ref(null)
const propsPanel = ref(null)
const propsPos = ref(null)
const propsDrag = ref(null)
const propsResize = ref(null)
const propsWidth = ref(190)
const propsExpanded = ref(false)
const propsStyle = computed(() => ({
  ...(propsPos.value
    ? { left: `${propsPos.value.x}px`, top: `${propsPos.value.y}px`, right: 'auto' }
    : {}),
  width: `${propsWidth.value}px`,
}))
let panStart = null
let lastNodeTap = { id: '', at: 0 }

onMounted(async () => {
  if (!store.authBlocked && !(store.agentCatalog?.agents || []).length) store.loadCatalogs()
  window.addEventListener('keydown', onKeydown)
  await nextTick()
  fit()
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))

const viewportStyle = computed(() => ({
  transform: `translate(${tx.value}px, ${ty.value}px) scale(${scale.value})`
}))
const selectedNode = computed(() => props.definition.nodes.find(n => n.id === selected.value) || null)
const selectedEdgeDetail = computed(() => props.definition.edges.find(e => e.id === selectedEdge.value) || null)
const formFields = computed(() => selectedNode.value?.meta?.form_fields || [])
const liveMode = computed(() => props.runMode === 'live')
const selectedUseLlm = computed(() => liveMode.value || !!selectedNode.value?.meta?.use_llm)
const useLlmHint = computed(() => liveMode.value
  ? '本次运行为 live，所有 agent 节点都会真实调用。'
  : '勾选后 dry_run 也会真实调用该节点；不勾选则只产出确定性摘要。')
const scopeLabel = computed(() => selectedNode.value?.meta?.auth_scope || 'deliberation')
const agentRefValue = computed(() => selectedNode.value?.ref || '')
const agentOptions = computed(() => {
  const catalog = store.agentCatalog?.agents
  const agents = Array.isArray(catalog) ? catalog : (Array.isArray(catalog?.agents) ? catalog.agents : [])
  const out = agents.map(a => ({
    value: a.id || a.name || '',
    label: a.name || a.id || '未命名 Agent',
  })).filter(o => o.value)
  const current = agentRefValue.value
  if (current && !out.some(o => o.value === current)) {
    out.unshift({ value: current, label: `${current}（自定义）` })
  }
  return out
})

function setAgentRef(value) {
  if (!selectedNode.value) return
  selectedNode.value.ref = value
  selectedNode.value.meta = selectedNode.value.meta || {}
  selectedNode.value.meta.agent_id = value
  commit()
}
function setNodeMeta(key, value) {
  if (!selectedNode.value) return
  selectedNode.value.meta = selectedNode.value.meta || {}
  selectedNode.value.meta[key] = value
  commit()
}
function setEnvAllowlist(value) {
  const names = String(value || '').split(',').map(s => s.trim()).filter(Boolean)
  setNodeMeta('env_allowlist', names)
}
function fieldOptions(field) {
  const options = Array.isArray(field?.options) ? field.options.map(v => String(v)) : []
  if (options.length) return options
  if (field?.type === 'boolean' || ['true', 'false'].includes(String(field?.default))) {
    return ['true', 'false']
  }
  return []
}
function setFormField(index, key, value) {
  if (!selectedNode.value?.meta?.form_fields?.[index]) return
  selectedNode.value.meta.form_fields[index][key] = value
  commit()
}
function toggleUseLlm() {
  if (!selectedNode.value || liveMode.value) return
  selectedNode.value.meta = selectedNode.value.meta || {}
  selectedNode.value.meta.use_llm = !selectedNode.value.meta.use_llm
  commit()
}
function removeEdge() {
  if (props.readonly || !selectedEdgeDetail.value) return
  const edge = selectedEdgeDetail.value
  props.definition.edges = props.definition.edges.filter(e => e.id !== edge.id)
  for (const n of props.definition.nodes) {
    n.depends_on = (n.depends_on || []).filter(d => d !== edge.source)
  }
  selectedEdge.value = ''
  commit()
}

function selectNode(id) {
  selected.value = id
  selectedEdge.value = ''
  propsOpen.value = false
  propsExpanded.value = false
}
function openNodeProps(id) {
  selected.value = id
  selectedEdge.value = ''
  propsOpen.value = true
  propsExpanded.value = false
}
function selectEdge(id) {
  selectedEdge.value = id
  selected.value = ''
  propsOpen.value = false
  propsExpanded.value = false
}
function commit() {
  if (props.readonly) return
  const current = JSON.stringify(props.definition)
  if (current !== lastSnapshot) {
    undoStack.value.push(lastSnapshot)
    if (undoStack.value.length > 50) undoStack.value.shift()
    lastSnapshot = current
    redoStack.value = []
  }
  dirty.value = true
  emit('change', props.definition)
}
function undo() {
  if (!undoStack.value.length) return
  redoStack.value.push(JSON.stringify(props.definition))
  const prev = undoStack.value.pop()
  Object.assign(props.definition, JSON.parse(prev))
  lastSnapshot = prev
  dirty.value = true
}
function redo() {
  if (!redoStack.value.length) return
  undoStack.value.push(JSON.stringify(props.definition))
  const next = redoStack.value.pop()
  Object.assign(props.definition, JSON.parse(next))
  lastSnapshot = next
  dirty.value = true
}
function iconFor(kind) {
  return { agent: '◇', script: '⚙', human_gate: '⏸', echo: '◉' }[kind] || '◇'
}
function nodeStatus(nodeId) {
  const s = props.runState?.node_states?.find(n => n.node_id === nodeId)
  const status = s?.status || 'pending'
  // 后台重跑刚提交时目标节点仍是 pending，先按运行中渲染；真实状态一到即恢复服务端值。
  if (status === 'pending' && props.rerunNodes.includes(nodeId)) return 'running'
  return status
}
function statusIcon(nodeId) {
  return { succeeded: '✓', running: '◌', waiting: '⏸', failed: '✗', skipped: '–', rejected: '✗' }[nodeStatus(nodeId)] || '○'
}
function statusLabelById(status) {
  return {
    succeeded: '已完成', running: '运行中', waiting: '待审批',
    failed: '失败', skipped: '已跳过', rejected: '已驳回', pending: '未运行'
  }[status] || status || '未运行'
}
function statusLabel(nodeId) {
  return statusLabelById(nodeStatus(nodeId))
}
function edgeActive(edge) {
  return nodeStatus(edge.source) === 'succeeded'
}
function edgeFlowing(edge) {
  return nodeStatus(edge.source) === 'succeeded' && ['running', 'waiting'].includes(nodeStatus(edge.target))
}
function edgePath(edge) {
  const s = props.definition.nodes.find(n => n.id === edge.source)
  const t = props.definition.nodes.find(n => n.id === edge.target)
  if (!s || !t) return ''
  const x1 = s.position.x + 128, y1 = s.position.y + 24
  const x2 = t.position.x, y2 = t.position.y + 24
  const c = Math.max(30, Math.abs(x2 - x1) / 2)
  return `M ${x1} ${y1} C ${x1 + c} ${y1}, ${x2 - c} ${y2}, ${x2} ${y2}`
}

function zoomAt(factor) {
  scale.value = Math.min(2, Math.max(0.3, scale.value * factor))
}
function onWheel(e) {
  zoomAt(e.deltaY < 0 ? 1.1 : 1 / 1.1)
}
function fit() {
  const nodes = props.definition.nodes
  if (!nodes.length || !stage.value) return
  const minX = Math.min(...nodes.map(n => n.position.x))
  const minY = Math.min(...nodes.map(n => n.position.y))
  const maxX = Math.max(...nodes.map(n => n.position.x)) + 128
  const maxY = Math.max(...nodes.map(n => n.position.y)) + 60
  // 预留浮层空间：顶部工具栏约 44px + 运行条约 38px = 90px，
  // 右下缩略图约 110px，右侧配置面板约 160px；否则首排节点会被浮层盖住。
  const inset = { left: 20, top: 90, right: 160, bottom: 110 }
  const w = Math.max(120, stage.value.clientWidth - inset.left - inset.right)
  const h = Math.max(120, stage.value.clientHeight - inset.top - inset.bottom)
  scale.value = Math.min(2, Math.max(0.3, Math.min(w / Math.max(1, maxX - minX), h / Math.max(1, maxY - minY))))
  tx.value = inset.left - minX * scale.value
  ty.value = inset.top - minY * scale.value
}
function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}
function onPropsDown(e) {
  if (propsExpanded.value || e.target?.closest?.('button')) return
  if (!propsPanel.value || !stage.value) return
  const rect = stage.value.getBoundingClientRect()
  const startX = propsPos.value?.x ?? (rect.width - propsPanel.value.offsetWidth - 12)
  const startY = propsPos.value?.y ?? 12
  propsPos.value = { x: startX, y: startY }
  propsDrag.value = {
    pointerId: e.pointerId,
    dx: e.clientX - rect.left - startX,
    dy: e.clientY - rect.top - startY,
  }
  e.currentTarget?.setPointerCapture?.(e.pointerId)
}
function onPropsMove(e) {
  if (!propsDrag.value || propsDrag.value.pointerId !== e.pointerId) return
  if (!propsPanel.value || !stage.value) return
  const rect = stage.value.getBoundingClientRect()
  const maxX = Math.max(4, rect.width - propsPanel.value.offsetWidth - 4)
  const maxY = Math.max(4, rect.height - propsPanel.value.offsetHeight - 4)
  propsPos.value = {
    x: clamp(e.clientX - rect.left - propsDrag.value.dx, 4, maxX),
    y: clamp(e.clientY - rect.top - propsDrag.value.dy, 4, maxY),
  }
}
function onPropsUp(e) {
  if (!propsDrag.value) return
  propsDrag.value = null
  e.currentTarget?.releasePointerCapture?.(e.pointerId)
}
function onPropsResizeDown(e) {
  if (propsExpanded.value || !stage.value) return
  const rect = stage.value.getBoundingClientRect()
  // 手柄在左侧：面板右缘保持不动，向左拉宽时左缘左移。
  const maxWidth = propsPos.value
    ? Math.max(180, propsPos.value.x + propsWidth.value - 4)
    : Math.max(180, rect.width - 24)
  propsResize.value = {
    pointerId: e.pointerId, startX: e.clientX, startWidth: propsWidth.value,
    startXPos: propsPos.value?.x ?? 0, maxWidth,
  }
  e.currentTarget?.setPointerCapture?.(e.pointerId)
}
function onPropsResizeMove(e) {
  const r = propsResize.value
  if (!r || r.pointerId !== e.pointerId) return
  const next = Math.round(clamp(r.startWidth + (r.startX - e.clientX), 180, r.maxWidth))
  const delta = next - propsWidth.value
  propsWidth.value = next
  if (propsPos.value) {
    propsPos.value = { ...propsPos.value, x: Math.max(4, r.startXPos - delta) }
  }
}
function onPropsResizeUp(e) {
  if (!propsResize.value) return
  propsResize.value = null
  e.currentTarget?.releasePointerCapture?.(e.pointerId)
}
function onStageDown(e) {
  if (e.target !== e.currentTarget && !e.target.classList.contains('wf-viewport') && !e.target.classList.contains('wf-edges')) return
  panning.value = true
  panStart = { x: e.clientX - tx.value, y: e.clientY - ty.value }
  stage.value?.setPointerCapture?.(e.pointerId)
}
function onStageMove(e) {
  const pos = toCanvas(e)
  if (linking.value) {
    linkPreview.value = linkPathFrom(linking.value, pos.x, pos.y)
  }
  if (drag.value) {
    const node = props.definition.nodes.find(n => n.id === drag.value.id)
    if (node) {
      node.position.x = Math.round((pos.x - drag.value.dx) / 10) * 10
      node.position.y = Math.round((pos.y - drag.value.dy) / 10) * 10
    }
  }
  if (panning.value && panStart) {
    tx.value = e.clientX - panStart.x
    ty.value = e.clientY - panStart.y
  }
}
function onStageUp(e) {
  // 配置面板 / 工具栏 / 缩略图里的交互（勾选框、输入框、按钮）也会冒泡 pointerup 到
  // stage，但落点不在节点上，不能当成「点空白」关闭面板。
  if (e?.target?.closest?.('.wf-props, .wf-toolbar, .wf-minimap, .wf-gate-actions')) return
  // 捕获在 stage 上，pointerup 不会落到节点/端口，click 也不生成；
  // 统一用落点元素反查目标节点，用于建边与选中。
  const el = e?.type !== 'pointercancel'
    ? document.elementFromPoint?.(e.clientX, e.clientY) : null
  const targetId = el?.closest?.('.wf-node')?.dataset?.nodeId || ''
  if (linking.value?.source) {
    if (targetId && targetId !== linking.value.source) addEdge(linking.value.source, targetId)
  } else if (targetId) {
    const now = Date.now()
    if (lastNodeTap.id === targetId && now - lastNodeTap.at < 350) {
      openNodeProps(targetId)
      lastNodeTap = { id: '', at: 0 }
    } else {
      selectNode(targetId)
      lastNodeTap = { id: targetId, at: now }
    }
  } else if (!drag.value) {
    selectNode('')  // 点画布空白处关闭节点/连线配置
    selectedEdge.value = ''
    lastNodeTap = { id: '', at: 0 }
  }
  if (drag.value?.moved || linking.value) commit()
  drag.value = null
  linking.value = null
  linkPreview.value = ''
  panning.value = false
  panStart = null
}
function toCanvas(e) {
  const rect = stage.value.getBoundingClientRect()
  return { x: (e.clientX - rect.left - tx.value) / scale.value, y: (e.clientY - rect.top - ty.value) / scale.value }
}
function onNodeDown(e, node) {
  if (props.readonly) return
  const pos = toCanvas(e)
  drag.value = { id: node.id, dx: pos.x - node.position.x, dy: pos.y - node.position.y, moved: false }
  stage.value?.setPointerCapture?.(e.pointerId)
}
function onPortDown(e, nodeId) {
  if (props.readonly) return
  linking.value = { target: nodeId }
  stage.value?.setPointerCapture?.(e.pointerId)
}
function onPortOutDown(e, nodeId) {
  if (props.readonly) return
  linking.value = { source: nodeId }
  stage.value?.setPointerCapture?.(e.pointerId)
}
function addEdge(source, targetId) {
  if (!source || source === targetId) return
  const edgeId = `${source}->${targetId}`
  if (props.definition.edges.some(edge => edge.id === edgeId)) return
  props.definition.edges.push({ id: edgeId, source, target: targetId, when: 'success' })
  const target = props.definition.nodes.find(n => n.id === targetId)
  if (target && !target.depends_on.includes(source)) target.depends_on.push(source)
}
function onPortUp(e, targetId) {
  if (!linking.value?.source) return
  addEdge(linking.value.source, targetId)
  linking.value = null
  linkPreview.value = ''
  commit()
}
function linkPathFrom(anchor, x, y) {
  const node = props.definition.nodes.find(n => n.id === (anchor.source || anchor.target))
  if (!node) return ''
  const ax = anchor.source ? node.position.x + 128 : node.position.x
  const ay = node.position.y + 24
  const bx = anchor.source ? x : x + 128
  return `M ${ax} ${ay} C ${ax + 40} ${ay}, ${bx - 40} ${y + 24}, ${bx} ${y + 24}`
}
function addNode() {
  const id = `n-${Date.now().toString(36)}`
  props.definition.nodes.push({
    id, name: id, kind: 'agent', ref: '', position: { x: 80, y: 80 },
    depends_on: [], retry: 0, meta: {}
  })
  selected.value = id
  commit()
}
function removeNode() {
  if (props.readonly || !selectedNode.value) return
  const id = selectedNode.value.id
  props.definition.nodes = props.definition.nodes.filter(n => n.id !== id)
  props.definition.edges = props.definition.edges.filter(e => e.source !== id && e.target !== id)
  props.definition.nodes.forEach(n => { n.depends_on = n.depends_on.filter(d => d !== id) })
  selected.value = ''
  commit()
}
function duplicateNode() {
  if (props.readonly || !selectedNode.value) return
  const copy = JSON.parse(JSON.stringify(selectedNode.value))
  const id = `n-${Date.now().toString(36)}`
  copy.id = id
  copy.name = `${copy.name || copy.id} 副本`
  copy.position = { x: copy.position.x + 40, y: copy.position.y + 40 }
  props.definition.nodes.push(copy)
  selected.value = id
  commit()
}
function autoLayout() {
  const nodes = props.definition.nodes
  const level = Object.fromEntries(nodes.map(n => [n.id, 0]))
  for (let i = 0; i < nodes.length; i += 1) {
    for (const e of props.definition.edges) {
      if (level[e.target] !== undefined && level[e.source] !== undefined) {
        level[e.target] = Math.max(level[e.target], level[e.source] + 1)
      }
    }
  }
  for (const n of nodes) {
    for (const dep of n.depends_on || []) {
      if (level[dep] !== undefined) level[n.id] = Math.max(level[n.id], level[dep] + 1)
    }
  }
  const columns = {}
  nodes.forEach((n) => {
    const col = level[n.id] || 0
    ;(columns[col] || (columns[col] = [])).push(n)
  })
  Object.entries(columns).forEach(([col, list]) => {
    list.forEach((n, row) => {
      n.position = { x: 40 + Number(col) * 240, y: 40 + row * 110 }
    })
  })
  commit()
  nextTick(fit)
}
function onKeydown(e) {
  const mod = e.ctrlKey || e.metaKey
  const key = e.key.toLowerCase()
  if (mod && key === 's') {
    e.preventDefault()
    if (dirty.value && !props.readonly) emit('save', props.definition)
    return
  }
  const active = document.activeElement
  const typing = active && (
    ['input', 'textarea', 'select'].includes(active.tagName.toLowerCase()) || active.isContentEditable
  )
  if (typing) return
  if (mod && key === 'z') {
    e.preventDefault()
    e.shiftKey ? redo() : undo()
  } else if (mod && key === 'y') {
    e.preventDefault()
    redo()
  } else if (mod && key === 'd') {
    e.preventDefault()
    duplicateNode()
  } else if (e.key === 'Delete' || e.key === 'Backspace') {
    if (selected.value || selectedEdge.value) e.preventDefault()
    if (selected.value) removeNode()
    else if (selectedEdge.value) removeEdge()
  } else if (e.key === '+' || e.key === '=') {
    e.preventDefault()
    zoomAt(1.15)
  } else if (e.key === '-') {
    e.preventDefault()
    zoomAt(1 / 1.15)
  }
}
// 只在父级整体替换定义（保存成功后 / 异步加载完成）时清空脏标记；
// 本地编辑是原地修改，不能被 deep watch 误判为“已保存”。
// 画布初次挂载时 definition 可能还是空对象，异步加载完成后需要重新适配。
watch(() => props.definition, async () => {
  dirty.value = false
  undoStack.value = []
  redoStack.value = []
  propsOpen.value = false
  lastNodeTap = { id: '', at: 0 }
  lastSnapshot = JSON.stringify(props.definition)
  await nextTick()
  fit()
})
</script>

<style scoped>
.wf-canvas {
  --wf-edge: #94A3B8;
  position: relative; overflow: hidden; flex: 1; min-height: 520px;
  background: #FAFAF8; border: 1px solid var(--line); border-radius: var(--r-md, 10px);
  touch-action: none;
}
.wf-canvas.panning { cursor: grabbing; }
.wf-toolbar {
  position: absolute; top: 10px; left: 10px; z-index: 10;
  display: flex; align-items: center; gap: 4px; padding: 5px 8px;
  background: rgba(255,255,255,.94); border: 1px solid var(--line); border-radius: 8px;
  box-shadow: var(--sh-sm);
}
.wf-toolbar button {
  border: 1px solid var(--line); background: var(--surface); color: var(--ink);
  border-radius: 5px; padding: 3px 8px; font-size: 11px; cursor: pointer; font-family: var(--sans);
}
.wf-toolbar button:disabled { opacity: .4; cursor: not-allowed; }
.wf-zoom { font-size: 10px; color: var(--muted); min-width: 34px; text-align: center; }
.wf-sep { width: 1px; height: 16px; background: var(--line); margin: 0 3px; }
.wf-run-strip {
  /* 工具栏实际高度约 34px（含 padding/边框），留 20px 安全间距避免重叠 */
  position: absolute; top: 54px; left: 10px; right: 10px; z-index: 9;
  display: flex; align-items: center; gap: 8px; min-height: 28px; padding: 4px 10px;
  border: 1px solid var(--line); border-radius: 8px; background: rgba(255,255,255,.94);
  font-size: 10px; color: var(--muted); box-shadow: var(--sh-sm);
}
.wf-strip-state { font-weight: 700; color: var(--ink); }
.wf-strip-mode { padding: 1px 6px; border: 1px solid var(--line); border-radius: 3px; white-space: nowrap; }
.wf-strip-mode.mode-live { border-color: #6366F1; color: #6366F1; }
.wf-strip-mode.mode-dry_run { color: var(--muted); }
.wf-strip-progress { white-space: nowrap; }
.wf-progress { width: 72px; height: 4px; border-radius: 999px; background: var(--line); overflow: hidden; }
.wf-progress i { display: block; height: 100%; background: var(--chat-brand, #8DB89E); transition: width .25s ease; }
.wf-strip-current { flex: 1; color: var(--chat-brand-strong, #6F9C82); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.wf-viewport { position: absolute; top: 0; left: 0; transform-origin: 0 0; }
.wf-edges { position: absolute; top: 0; left: 0; pointer-events: none; overflow: visible; }
.wf-edge { fill: none; stroke: var(--wf-edge); stroke-width: 1.5; }
.wf-edge.is-active { stroke: var(--chat-brand, #8DB89E); stroke-width: 2.2; }
.wf-edge.is-selected { stroke: #6366F1; stroke-width: 3; }
.wf-edge-hit { fill: none; stroke: transparent; stroke-width: 14; pointer-events: stroke; cursor: pointer; }
.wf-edge.is-flowing { stroke-dasharray: 6 4; animation: wf-flow 1s linear infinite; }
@keyframes wf-flow { to { stroke-dashoffset: -20; } }
.wf-edge.is-linking { stroke-dasharray: 5 4; }
.wf-node {
  position: absolute; width: 128px; min-height: 58px; padding: 8px 10px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
  box-shadow: var(--sh-sm); cursor: grab; user-select: none;
}
.wf-node.selected { box-shadow: 0 0 0 2px rgba(141,184,158,.25); }
.wf-node.status-running { border-color: #D97706; border-left-width: 4px; background: #FFF8EC; animation: wf-running 1.4s ease-in-out infinite; }
@keyframes wf-running { 0%,100% { box-shadow: 0 0 0 0 rgba(217,119,6,.18); } 50% { box-shadow: 0 0 0 5px rgba(217,119,6,.12); } }
.wf-node.status-succeeded { border-color: var(--chat-brand, #8DB89E); border-left-width: 4px; background: #F1FAF5; }
.wf-node.status-failed, .wf-node.status-rejected { border-color: var(--bad); border-left-width: 4px; background: #FEF2F2; }
.wf-node.status-waiting { border-color: #6366F1; border-left-width: 4px; background: #F5F5FF; }
.wf-node.status-pending { border-left-width: 4px; }
.wf-node-head { display: flex; align-items: center; gap: 5px; }
.wf-node-icon { font-size: 12px; }
.wf-node-name { flex: 1; font-size: 10px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.wf-node-status-dot { flex: 0 0 auto; width: 13px; height: 13px; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; font-size: 9px; line-height: 1; color: #fff; background: var(--wf-edge); }
.wf-node-status-dot.s-running { background: #D97706; }
.wf-node-status-dot.s-waiting { background: #6366F1; }
.wf-node-status-dot.s-succeeded { background: var(--chat-brand, #8DB89E); }
.wf-node-status-dot.s-failed, .wf-node-status-dot.s-rejected { background: var(--bad); }
.wf-node-meta { margin-top: 4px; font-size: 9px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.wf-gate-actions { display: flex; gap: 4px; margin-top: 6px; }
.wf-gate-actions button { flex: 1; padding: 3px 0; border: 1px solid var(--line); border-radius: 4px; background: var(--surface); color: var(--ink); cursor: pointer; font-size: 10px; font-family: var(--sans); }
.wf-gate-approve { border-color: var(--chat-brand, #8DB89E) !important; color: var(--chat-brand-strong, #6F9C82) !important; }
.wf-gate-reject { border-color: var(--bad) !important; color: var(--bad) !important; }
.wf-gate-actions button:disabled { opacity: .5; cursor: not-allowed; }
.wf-node-ports { position: absolute; inset: 0; pointer-events: none; }
.wf-port {
  position: absolute; top: 50%; width: 9px; height: 9px; margin-top: -4px;
  border-radius: 50%; background: var(--surface); border: 1px solid var(--chat-brand, #8DB89E);
  pointer-events: auto; cursor: crosshair;
}
.wf-port.in { left: -5px; }
.wf-port.out { right: -5px; }
.wf-minimap {
  position: absolute; right: 12px; bottom: 12px; width: 140px; height: 90px;
  background: rgba(255,255,255,.92); border: 1px solid var(--line); border-radius: 6px; overflow: hidden;
}
.wf-mini-stage { position: relative; width: 100%; height: 100%; }
.wf-mini-node { position: absolute; width: 16px; height: 7px; border-radius: 2px; background: var(--chat-brand, #8DB89E); opacity: .6; }
.wf-mini-node.s-running { background: #D97706; opacity: 1; }
.wf-mini-node.s-waiting { background: #6366F1; opacity: 1; }
.wf-mini-node.s-failed, .wf-mini-node.s-rejected { background: var(--bad); opacity: 1; }
.wf-mini-node.s-pending { background: var(--wf-edge); opacity: .45; }
.wf-props {
  position: absolute; right: 12px; top: 12px; width: 190px; padding: 12px;
  max-height: calc(100% - 24px); overflow-y: auto; overflow-x: hidden;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--sh-md);
  display: flex; flex-direction: column; gap: 8px; z-index: 10;
}
.wf-props > * { flex-shrink: 0; }
.wf-props-fields {
  border: 0; margin: 0; padding: 0; min-width: 0;
  display: flex; flex-direction: column; gap: 8px;
}
.wf-props-fields:disabled { opacity: 0.7; }
.wf-props-fields:disabled button { cursor: not-allowed; }
.wf-props-resizer {
  position: absolute; top: 0; left: 0; bottom: 0; width: 9px;
  cursor: ew-resize; touch-action: none; z-index: 2;
}
.wf-props-resizer::after {
  content: ''; position: absolute; top: 42%; left: 2px; width: 3px; height: 22px;
  border-radius: 3px; background: var(--line);
}
.wf-props-resizer:hover::after { background: var(--chat-brand-strong, #6F9C82); }
.wf-props-title { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; font-weight: 700; color: var(--ink); cursor: move; touch-action: none; user-select: none; }
.wf-props-title-actions { display: inline-flex; align-items: center; gap: 6px; }
.wf-props-close, .wf-props-expand { border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 13px; padding: 0 2px; }
.wf-props-close:hover, .wf-props-expand:hover { color: var(--ink); }
.wf-props.is-expanded {
  left: 8px !important; right: 8px !important; top: 8px !important; bottom: 8px !important;
  width: auto !important; height: auto !important; max-height: none; padding: 16px;
  overflow: auto; z-index: 30;
}
.wf-props.is-expanded .wf-props-title { cursor: default; }
.wf-props.is-expanded .wf-input-label textarea { min-height: 180px; font-size: 11px; }
.wf-props label { display: flex; flex-direction: column; gap: 3px; font-size: 10px; color: var(--muted); }
.wf-edge-detail { font-size: 10px; color: var(--ink); word-break: break-all; }
.wf-props input, .wf-props select {
  padding: 5px 7px; border: 1px solid var(--line); border-radius: 5px;
  font-size: 11px; font-family: var(--sans); color: var(--ink); background: var(--surface);
}
.wf-check { flex-direction: row !important; align-items: center; gap: 6px !important; }
.wf-check input:disabled { cursor: not-allowed; }
.wf-real-hint { margin: -2px 0 2px; font-size: 9px; line-height: 1.4; color: #D97706; }
.wf-scope-hint { margin: -2px 0 2px; font-size: 9px; line-height: 1.4; color: #6366F1; }
.wf-props-form-fields { display: flex; flex-direction: column; gap: 6px; }
.wf-props-form-fields summary { font-size: 10px; color: var(--muted); cursor: pointer; }
.wf-form-hint { margin: 0; font-size: 9px; line-height: 1.4; color: var(--muted); }
.wf-form-field-row { display: grid; grid-template-columns: 80px 1fr 1fr; gap: 4px; align-items: center; }
.wf-form-field-row input, .wf-form-field-row select { width: 100%; box-sizing: border-box; padding: 4px 5px; border: 1px solid var(--line); border-radius: 4px; font-size: 9px; font-family: var(--sans); color: var(--ink); background: var(--surface); }
.wf-form-field-row .wf-form-key { color: var(--muted); background: var(--paper-2); }
.wf-props-advanced { display: flex; flex-direction: column; gap: 8px; }
.wf-props-advanced summary { font-size: 10px; color: var(--muted); cursor: pointer; }
.wf-input-label { gap: 4px !important; }
.wf-input-label textarea { width: 100%; box-sizing: border-box; resize: vertical; min-height: 64px; line-height: 1.5; padding: 5px 6px; border: 1px solid var(--line); border-radius: 5px; font-size: 10px; font-family: var(--mono, monospace); color: var(--ink); background: var(--surface); }
.wf-script-hint { margin: 2px 0 4px; font-size: 9px; line-height: 1.5; color: var(--muted); }
.wf-node-rerun { border: 1px solid #6366F1; background: transparent; color: #6366F1; border-radius: 5px; padding: 5px; cursor: pointer; font-size: 11px; }
.wf-node-rerun.is-only { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.wf-node-rerun:disabled { opacity: .45; cursor: not-allowed; }
.wf-node-duplicate { border: 1px solid var(--chat-brand, #8DB89E); background: transparent; color: var(--chat-brand-strong, #6F9C82); border-radius: 5px; padding: 5px; cursor: pointer; font-size: 11px; }
.wf-del { border: 1px solid var(--bad); background: transparent; color: var(--bad); border-radius: 5px; padding: 5px; cursor: pointer; font-size: 11px; }
</style>
