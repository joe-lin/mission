<template>
  <section class="discover-view" role="region" :aria-label="isTeams ? '专家团' : isSkills ? '技能库' : isTools ? '工具箱' : '智能体'">
    <header class="discover-head">
      <div class="view-tabs" role="tablist" aria-label="目录类型">
        <button type="button" class="view-tab" :class="{ active: !isTeams && !isSkills && !isTools }" :aria-selected="!isTeams && !isSkills && !isTools" @click="switchMode('agents')">智能体</button>
        <button type="button" class="view-tab" :class="{ active: isTeams }" :aria-selected="isTeams" @click="switchMode('teams')">专家团</button>
        <button type="button" class="view-tab" :class="{ active: isSkills }" :aria-selected="isSkills" @click="switchMode('skills')">技能库</button>
        <button type="button" class="view-tab" :class="{ active: isTools }" :aria-selected="isTools" @click="switchMode('tools')">工具箱</button>
      </div>
      <div class="discover-actions">
        <input v-model="query" class="discover-search" type="search" :placeholder="isTeams ? '搜索专家团...' : isSkills ? '搜索技能...' : isTools ? '搜索工具...' : '搜索智能体...'" />
        <AppButton v-if="!isSkills && !isTools" variant="accent" size="sm" @click="openCreate">＋ {{ isTeams ? '创建我的专家团' : '创建我的智能体' }}</AppButton>
      </div>
    </header>

    <p v-if="store.catalogError" class="discover-empty is-error" role="alert">{{ store.catalogError }}</p>
    <p v-else-if="store.catalogLoading && !total" class="discover-empty">正在加载目录…</p>

    <template v-else>
      <!-- 技能库：来自后端 capability manifest（kind=skill），内置常量即事实源 -->
      <template v-if="isSkills">
        <div v-if="!filteredSkills.length" class="discover-empty">没有匹配项，换个关键词试试。</div>
        <div v-else class="card-grid">
          <article v-for="s in filteredSkills" :key="s.name" class="agent-card skill-card">
            <span class="card-avatar" aria-hidden="true">🧩</span>
            <div class="card-main">
              <div class="card-title-row">
                <h4 class="card-name">{{ s.name }}</h4>
                <span class="card-badge">{{ s.enabled === false ? '已停用' : '已启用' }}</span>
                <span v-if="s.version" class="card-badge is-backend">v{{ s.version }}</span>
              </div>
              <p class="card-desc">{{ s.description || '暂无描述' }}</p>
              <div class="card-tags" v-if="s.permissions?.length">
                <span v-for="p in s.permissions" :key="p" class="tag">{{ p }}</span>
              </div>
            </div>
            <div class="card-foot">
              <span class="skill-binding" :title="s.executor_binding || 'prompt_only'">{{ shortBinding(s.executor_binding) }}</span>
              <span v-if="s.timeout_s && s.timeout_s > 1" class="skill-meta">超时 {{ s.timeout_s }}s</span>
            </div>
          </article>
        </div>
      </template>

      <!-- 工具箱：来自后端 capability manifest（kind=tool），内置常量即事实源 -->
      <template v-else-if="isTools">
        <div v-if="!filteredTools.length" class="discover-empty">没有匹配项，换个关键词试试。</div>
        <div v-else class="card-grid">
          <article v-for="t in filteredTools" :key="t.name" class="tool-card">
            <div class="tool-head">
              <span class="tool-avatar" aria-hidden="true">🛠️</span>
              <div class="tool-title">
                <h4 class="tool-name">{{ t.name }}</h4>
                <span class="tool-badge" :class="{ 'is-off': t.enabled === false }">{{ t.enabled === false ? '已停用' : '已启用' }}</span>
                <span v-if="t.version" class="tool-version">v{{ t.version }}</span>
              </div>
            </div>
            <p class="tool-desc">{{ t.description || '暂无描述' }}</p>
            <div class="tool-tags" v-if="t.permissions?.length">
              <span v-for="p in t.permissions" :key="p" class="tool-tag">{{ p }}</span>
            </div>
            <div class="tool-foot">
              <span class="tool-binding" :title="t.executor_binding || ''">{{ shortBinding(t.executor_binding) }}</span>
              <span v-if="t.timeout_s" class="tool-timing">超时 {{ t.timeout_s }}s · 重试 {{ t.retry || 0 }}</span>
            </div>
          </article>
        </div>
      </template>

      <template v-else>
        <div class="cat-bar" role="group" aria-label="分类筛选">
          <button type="button" class="cat-pill" :class="{ active: category === 'all' }" @click="category = 'all'">全部</button>
          <button
            v-for="c in categories" :key="c.key" type="button" class="cat-pill"
            :class="{ active: category === c.key }" @click="category = c.key"
          >{{ c.label }} <span class="cat-count">{{ c.count }}</span></button>
        </div>

        <div v-if="!filtered.length" class="discover-empty">没有匹配项，换个关键词或分类试试。</div>
        <div v-else class="card-grid">
          <article v-for="item in filtered" :key="item.id" class="agent-card">
            <span class="card-avatar" aria-hidden="true">{{ item.avatar || (isTeams ? '👥' : '🤖') }}</span>
            <div class="card-main">
              <div class="card-title-row">
                <h4 class="card-name">{{ item.name }}</h4>
                <span class="card-badge" :class="{ 'is-custom': !item.builtin }">{{ item.builtin ? '内置' : '自定义' }}</span>
                <span v-if="bindingLabel(item)" class="card-badge is-backend" :title="`运行后端：${bindingLabel(item)}`">{{ bindingLabel(item) }}</span>
              </div>
              <p class="card-desc">{{ item.description || '暂无描述' }}</p>
              <div v-if="isTeams" class="member-row">
                <span v-for="m in (item.members || []).slice(0, 6)" :key="m.agent_id" class="member-chip" :title="m.name">{{ m.avatar || '🤖' }}</span>
                <span v-if="(item.members || []).length > 6" class="member-more">+{{ item.members.length - 6 }}</span>
                <span class="member-count">{{ (item.members || []).length }} 成员</span>
              </div>
              <div class="card-tags" v-if="item.tags?.length">
                <span v-for="t in item.tags" :key="t" class="tag">{{ t }}</span>
              </div>
            </div>
            <div class="card-foot">
              <AppButton variant="primary" size="sm" @click="onPrimary(item)">
                {{ isTeams ? '创建' : '聊天' }}
              </AppButton>
              <button
                v-if="!isTeams && store.isAdmin" type="button" class="card-config"
                title="配置提示词、工具、技能" @click="openConfig(item)"
              >配置</button>
              <button
                v-if="isTeams && (!item.builtin || store.isAdmin)" type="button" class="card-config"
                title="编辑名称、描述、成员" @click="openEditTeam(item)"
              >编辑</button>
              <button v-if="!item.builtin" type="button" class="card-del" title="删除" @click="onDelete(item)">删除</button>
            </div>
          </article>
        </div>
      </template>
    </template>

    <!-- 自定义创建弹窗 -->
    <div v-if="createOpen" class="modal-mask" @click.self="createOpen = false">
      <div class="modal-box" role="dialog" aria-modal="true">
        <div class="modal-title">{{ editingTeamId ? '编辑专家团' : (mode === 'teams' ? '创建我的专家团' : '创建我的智能体') }}</div>
        <label class="field"><span>名称</span><input v-model="form.name" maxlength="40" placeholder="例如：增长分析团" /></label>
        <label class="field"><span>描述</span><input v-model="form.description" maxlength="200" placeholder="一句话说明用途" /></label>
        <template v-if="mode === 'teams'">
          <label class="field"><span>成员（可多选，来自智能体目录）</span></label>
          <div class="member-picker">
            <button
              v-for="a in store.agentCatalog.agents" :key="a.id" type="button"
              class="pick-item" :class="{ picked: form.member_ids.includes(a.id) }"
              @click="toggleMember(a.id)"
            >{{ a.avatar }} {{ a.name }}</button>
          </div>
          <div class="field-note">已选 {{ form.member_ids.length }} 位成员</div>
          <label class="field"><span>负责人 / Leader（可选，负责分解与汇总任务）</span>
            <select v-model="form.leader_agent_id" class="field-select">
              <option value="">不指定</option>
              <option v-for="id in form.member_ids" :key="id" :value="id">{{ agentName(id) }}</option>
            </select>
          </label>
        </template>
        <template v-else>
          <label class="field"><span>人设 / 系统提示词</span><textarea v-model="form.prompt" rows="5" maxlength="4000" placeholder="描述它的身份、职责与回答风格…"></textarea></label>
          <label class="field"><span>头像</span><input v-model="form.avatar" maxlength="4" placeholder="🤖" /></label>
          <label class="field"><span>工具（可多选）</span></label>
          <div class="option-grid">
            <label v-for="tool in toolOptions" :key="tool" class="option-item">
              <input v-model="form.tools" type="checkbox" :value="tool" /> {{ tool }}
            </label>
          </div>
          <label class="field"><span>技能（可多选）</span></label>
          <div class="option-grid">
            <label v-for="skill in skillOptions" :key="skill" class="option-item">
              <input v-model="form.skills" type="checkbox" :value="skill" /> {{ skill }}
            </label>
          </div>
        </template>
        <div v-if="formError" class="form-error" role="alert">{{ formError }}</div>
        <div class="modal-actions">
          <AppButton variant="ghost" size="sm" @click="createOpen = false">取消</AppButton>
          <AppButton variant="accent" size="sm" :loading="creating" @click="submitCreate">保存</AppButton>
        </div>
      </div>
    </div>

    <div v-if="configOpen" class="modal-mask" @click.self="configOpen = false">
      <div class="modal-box config-box" role="dialog" aria-modal="true" :aria-label="`配置 ${configAgent?.name || '智能体'}`">
        <div class="modal-title">配置智能体 · {{ configAgent?.name }}</div>
        <p class="field-note">已自动填入当前生效提示词（{{ configAgent?.configured ? '用户覆盖配置' : '角色默认配置' }}），可直接修改；内置角色的修改会保存为覆盖配置，群聊和工作流真实调用都会按这里的人设与能力执行。</p>
        <label class="field"><span>人设 / 系统提示词</span><textarea v-model="configForm.prompt" rows="8" maxlength="4000" placeholder="描述它的身份、职责与回答风格…" @input="configTouched = true" /></label>
        <label class="field"><span>工具（可多选）</span></label>
        <div class="option-grid">
          <label v-for="tool in toolOptions" :key="tool" class="option-item">
            <input v-model="configForm.tools" type="checkbox" :value="tool" @change="configTouched = true" /> {{ tool }}
          </label>
        </div>
        <label class="field"><span>技能（可多选）</span></label>
        <div class="option-grid">
          <label v-for="skill in skillOptions" :key="skill" class="option-item">
            <input v-model="configForm.skills" type="checkbox" :value="skill" @change="configTouched = true" /> {{ skill }}
          </label>
        </div>
        <div class="backend-section">
          <div class="backend-head">
            <span>运行后端</span>
            <button type="button" class="backend-refresh" @click="store.loadAgentAdapters()">刷新列表</button>
          </div>
          <p class="field-note">默认 SDK 走服务端既有模型；选择命令行后端后，该智能体的对话与工作流节点会启动对应 CLI 进程。CLI 内部操作不受 mission guard 约束，请按最小权限配置。</p>
          <label class="field"><span>后端类型</span>
            <select v-model="backendChoice" @change="onBackendChoice">
              <option value="sdk">SDK（PraisonAI / LangChain）</option>
              <option v-for="a in adapterOptions" :key="a.name" :value="a.name">{{ adapterLabel(a.name) }}</option>
            </select>
          </label>
          <template v-if="backendChoice !== 'sdk'">
            <label class="field"><span>命令模板（{prompt} / {session} / {program} / {cwd}）</span><input v-model="adapterDraft.command" maxlength="1000" placeholder="codebuddy -p {prompt}" /></label>
            <div class="field-grid">
              <label class="field"><span>程序名</span><input v-model="adapterDraft.program" maxlength="200" placeholder="codebuddy" /></label>
              <label class="field"><span>超时（秒）</span><input v-model.number="adapterDraft.timeout_s" type="number" min="1" max="3600" /></label>
              <label class="field"><span>工作目录</span><input v-model="adapterDraft.cwd" maxlength="500" placeholder="留空用服务端目录" /></label>
              <label class="field"><span>权限声明</span><select v-model="adapterDraft.access"><option value="read">read（只读规划）</option><option value="edit">edit（自动编辑）</option><option value="full">full（完整执行）</option></select></label>
            </div>
            <p class="field-note">权限映射：read=只读规划、不执行命令；edit=自动接受文件编辑；full=使用 -y 跳过权限提示（可运行命令，仅对可信智能体开启）。</p>
            <label class="field"><span>续接会话模板（resume，留空表示不启用）</span><input v-model="adapterDraft.resume" maxlength="1000" placeholder="codebuddy -p {prompt} --resume {session} --resume-create-missing" /></label>
            <p class="field-note">CodeBuddy 会话 id 支持字母、数字、连字符、下划线与冒号（如 mission:7）；--resume-create-missing 在会话不存在时按同一 id 新建，首次运行也不会失败。</p>
            <div class="backend-tools">
              <AppButton variant="ghost" size="sm" :loading="checking" @click="runCheck">检测可用性</AppButton>
              <AppButton variant="ghost" size="sm" :loading="previewing" @click="runPreview">保存并试运行（dry_run）</AppButton>
            </div>
            <p v-if="checkResult" class="field-note" :class="{ 'is-warn': checkResult !== '程序可用' }">{{ checkResult }}</p>
            <pre v-if="previewResult" class="preview-out">{{ previewResult }}</pre>
          </template>
        </div>
        <div v-if="configError" class="form-error" role="alert">{{ configError }}</div>
        <div class="modal-actions">
          <AppButton variant="ghost" size="sm" @click="configOpen = false">取消</AppButton>
          <AppButton variant="accent" size="sm" :loading="savingConfig" @click="submitConfig">保存配置</AppButton>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import { useMissionStore } from '@/stores/mission.js'

const props = defineProps({ mode: { type: String, default: 'agents' } }) // agents | teams
const store = useMissionStore()
const query = ref('')
const category = ref('all')
const createOpen = ref(false)
const creating = ref(false)
const formError = ref('')
const editingTeamId = ref('')
const editTeamBuiltin = ref(false)
const editTeamTags = ref([])
const form = reactive({ name: '', description: '', prompt: '', avatar: '🤖', member_ids: [], leader_agent_id: '', tools: [], skills: [] })
function agentName(id) {
  const a = (store.agentCatalog.agents || []).find((x) => x.id === id)
  return a ? `${a.avatar || ''} ${a.name}`.trim() : id
}
const toolOptions = computed(() => {
  const names = (store.capabilityManifests?.tools || [])
    .filter((m) => m?.enabled !== false)
    .map((m) => m.name)
  return names.length ? names : ['web_search', 'stock_data_search']
})
// 只列出真正可用的 skill（enabled !== false）。已停用的 skill 勾选后保存会被
// 服务端 validate_declared 拒绝、也不会注入 prompt，展示出来只会误导用户。
const skillOptions = computed(() => {
  const names = (store.capabilityManifests?.skills || [])
    .filter((m) => m?.enabled !== false)
    .map((m) => m.name)
  return names.length ? names : ['grill-me']
})
const configOpen = ref(false)
const configAgent = ref(null)
const configForm = reactive({ prompt: '', tools: [], skills: [] })
const configTouched = ref(false) // 用户在弹窗内是否已修改；防止异步加载的旧配置回填覆盖勾选
const savingConfig = ref(false)
const configError = ref('')

// 运行后端：绑定为空即 SDK，切换 CLI 后端后可编辑命令模板并本地自检。
const backendChoice = ref('sdk')
const originalBinding = ref('sdk')
const adapterDraft = reactive({
  name: '', kind: 'command', enabled: true, program: '', command: '',
  resume: '', timeout_s: 600, cwd: '', access: 'read', link: ''
})
const checking = ref(false)
const previewing = ref(false)
const checkResult = ref('')
const previewResult = ref('')
// command 是空白通用模板（无 program 时不可用），前端不展示，避免误选；
// 后端仍保留该 preset，已有绑定不受影响。
const HIDDEN_ADAPTERS = new Set(['command'])
const adapterOptions = computed(() => {
  const all = store.agentAdapters || []
  const visible = all.filter((a) => a.enabled !== false && !HIDDEN_ADAPTERS.has(a.name))
  // 已绑定隐藏项时仍列出，避免配置弹窗选中态丢失、保存时被误改成解绑。
  const bound = store.adapterBindings?.[configAgent.value?.id] || store.adapterBindings?.default
  if (bound && HIDDEN_ADAPTERS.has(bound) && !visible.some((a) => a.name === bound)) {
    const hidden = all.find((a) => a.name === bound)
    if (hidden) visible.push(hidden)
  }
  return visible
})

// 内置预设的展示名，只影响展示，option 的 value 仍是适配器原名，保证绑定关系不变。
const ADAPTER_LABELS = {
  codebuddy: 'CodeBuddy CLI',
  'codebuddy-json': 'CodeBuddy CLI · JSON',
}
function adapterLabel(name) {
  const key = String(name || '')
  return ADAPTER_LABELS[key] || key
}

function bindingLabel(item) {
  const bound = store.adapterBindings?.[item.id] || store.adapterBindings?.default
  return bound && bound !== 'sdk' ? adapterLabel(bound) : ''
}

function applyAdapterDraft(name) {
  const found = adapterOptions.value.find((a) => a.name === name)
  adapterDraft.name = name === 'sdk' ? '' : name
  adapterDraft.kind = found?.kind || 'command'
  adapterDraft.enabled = found?.enabled !== false
  adapterDraft.program = found?.program || (name === 'codebuddy' ? 'codebuddy' : '')
  adapterDraft.command = found?.command || (name === 'codebuddy' ? 'codebuddy -p {prompt}' : '{program} {prompt}')
  const resumeDefault = name.startsWith('codebuddy')
    ? 'codebuddy -p {prompt} --resume {session} --resume-create-missing'
      + (name === 'codebuddy-json' ? ' --output-format json --json-schema {schema}' : '')
    : ''
  adapterDraft.resume = found?.resume || resumeDefault
  adapterDraft.timeout_s = found?.timeout_s || 600
  adapterDraft.cwd = found?.cwd || ''
  adapterDraft.access = found?.access || 'read'
  adapterDraft.link = found?.link || ''
  checkResult.value = found?.check || ''
}

function onBackendChoice() {
  applyAdapterDraft(backendChoice.value)
  previewResult.value = ''
}

onMounted(() => { if (!store.authBlocked) store.loadAgentAdapters() })

const isTeams = computed(() => props.mode === 'teams')
const isSkills = computed(() => props.mode === 'skills')
const isTools = computed(() => props.mode === 'tools')
const catalog = computed(() => isTeams.value ? store.teamCatalog : store.agentCatalog)
const items = computed(() => isTeams.value ? (store.teamCatalog.teams || []) : (store.agentCatalog.agents || []))
// 「全部」由 cat-bar 里的固定按钮提供；categories 只渲染真实分类，避免重复。
const categories = computed(() => catalog.value.categories || [])
const total = computed(() => items.value.length)

// 技能库：后端 capability manifest（kind=skill）即事实源；前端已随目录一并加载
const skills = computed(() => (store.capabilityManifests?.skills || []).filter((m) => m.kind !== 'tool'))
const filteredSkills = computed(() => {
  const q = query.value.trim().toLowerCase()
  return skills.value.filter((s) =>
    !q || `${s.name} ${s.description || ''} ${(s.permissions || []).join(' ')}`.toLowerCase().includes(q)
  )
})

// 工具箱：后端 capability manifest（kind=tool）即事实源
const tools = computed(() => (store.capabilityManifests?.tools || []).filter((m) => m.kind !== 'skill'))
const filteredTools = computed(() => {
  const q = query.value.trim().toLowerCase()
  return tools.value.filter((t) =>
    !q || `${t.name} ${t.description || ''} ${(t.permissions || []).join(' ')}`.toLowerCase().includes(q)
  )
})

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  return items.value.filter((x) => {
    const okCat = category.value === 'all' || x.category === category.value
    const okQ = !q || `${x.name} ${x.description} ${(x.tags || []).join(' ')}`.toLowerCase().includes(q)
    return okCat && okQ
  })
})

function switchMode(target) {
  if (target !== props.mode) store.setTopView(target)
}

// 执行绑定是完整模块路径（如 tools.chat_tools.dispatch_chat_tool），卡片上只显示末段，完整值放 title。
function shortBinding(binding) {
  if (!binding) return 'tools.chat_tools'
  const parts = String(binding).split('.')
  return parts.length > 1 ? parts[parts.length - 1] : String(binding)
}

function openCreate() {
  editingTeamId.value = ''
  form.name = ''; form.description = ''; form.prompt = ''; form.avatar = '🤖'; form.member_ids = []; form.leader_agent_id = ''
  form.tools = ['web_search']; form.skills = []
  formError.value = ''
  createOpen.value = true
}
function openEditTeam(item) {
  editingTeamId.value = item.id
  editTeamBuiltin.value = !!item.builtin
  editTeamTags.value = [...(item.tags || [])]
  form.name = item.name || ''
  form.description = item.description || ''
  form.member_ids = (item.members || []).map((m) => m.agent_id).filter(Boolean)
  form.leader_agent_id = item.leader_agent_id && form.member_ids.includes(item.leader_agent_id) ? item.leader_agent_id : ''
  formError.value = ''
  createOpen.value = true
}
function toggleMember(id) {
  const i = form.member_ids.indexOf(id)
  if (i >= 0) {
    form.member_ids.splice(i, 1)
    if (form.leader_agent_id === id) form.leader_agent_id = ''
  } else form.member_ids.push(id)
}
async function submitCreate() {
  if (!form.name.trim()) { formError.value = '请填写名称'; return }
  if (!isTeams.value && !form.prompt.trim()) { formError.value = '请填写人设提示词'; return }
  if (isTeams.value && !form.member_ids.length) { formError.value = '请至少选择一位成员'; return }
  creating.value = true
  formError.value = ''
  const isTeamEdit = isTeams.value && !!editingTeamId.value
  const payload = isTeams.value
    ? {
      name: form.name.trim(), description: form.description.trim(),
      category: editTeamBuiltin.value ? (store.teamCatalog.teams.find((t) => t.id === editingTeamId.value)?.category || 'custom') : 'custom',
      member_ids: form.member_ids.slice(), leader_agent_id: form.leader_agent_id, tags: editTeamTags.value.slice(),
    }
    : {
      name: form.name.trim(), description: form.description.trim(), prompt: form.prompt.trim(),
      avatar: form.avatar || '🤖', tools: form.tools.slice(), skills: form.skills.slice()
    }
  let out
  if (isTeamEdit) out = await store.updateTeamConfig(editingTeamId.value, payload)
  else out = isTeams.value ? await store.addTeam(payload) : await store.addAgent(payload)
  creating.value = false
  if (out) {
    createOpen.value = false
    store.showToast(isTeamEdit ? '专家团已更新' : (isTeams.value ? '专家团已创建' : '智能体已创建'))
  } else formError.value = store.catalogError || (isTeamEdit ? '保存失败，请稍后重试' : '创建失败，请稍后重试')
}
async function openConfig(item) {
  if (!store.isAdmin) {
    store.showToast('智能体配置仅管理员可操作')
    return
  }
  configAgent.value = item
  configForm.prompt = item.prompt || ''
  configForm.tools = [...(item.tools || [])]
  configForm.skills = [...(item.skills || [])]
  configTouched.value = false
  configError.value = ''
  configOpen.value = true
  await store.loadAgentAdapters()
  const bound = store.adapterBindings?.[item.id] || store.adapterBindings?.default || ''
  originalBinding.value = bound || 'sdk'
  backendChoice.value = originalBinding.value
  applyAdapterDraft(backendChoice.value)
  previewResult.value = ''
  try {
    const fresh = await store.loadAgentConfig(item.id)
    if (fresh && !configTouched.value && configOpen.value && configAgent.value?.id === item.id) {
      configForm.prompt = fresh.prompt || ''
      configForm.tools = [...(fresh.tools || [])]
      configForm.skills = [...(fresh.skills || [])]
    }
  } catch {
    // 服务端不可用时仍允许基于目录信息编辑，提交时再报错。
  }
}
async function submitConfig() {
  if (!configAgent.value) return
  if (!configForm.prompt.trim()) { configError.value = '请填写人设提示词'; return }
  savingConfig.value = true
  configError.value = ''
  try {
    const out = await store.updateAgentConfig(configAgent.value.id, {
      prompt: configForm.prompt.trim(),
      tools: configForm.tools.slice(),
      skills: configForm.skills.slice()
    })
    if (!out) {
      configError.value = store.catalogError || '保存失败，请稍后重试'
      return
    }
    if (backendChoice.value !== 'sdk') {
      const savedAdapter = await store.saveAgentAdapter({ ...adapterDraft, name: backendChoice.value })
      if (!savedAdapter?.name) throw new Error(store.adapterError || '运行后端配置保存失败')
    }
    if (backendChoice.value !== originalBinding.value) {
      await store.bindAgentAdapter(configAgent.value.id, backendChoice.value)
      originalBinding.value = backendChoice.value
    }
    configAgent.value.tools = configForm.tools.slice()
    configAgent.value.skills = configForm.skills.slice()
    configAgent.value.prompt = configForm.prompt.trim()
    configAgent.value.configured = true
    configOpen.value = false
    store.showToast(`智能体「${configAgent.value.name}」配置已保存`)
  } catch (err) {
    configError.value = err?.message || '保存失败，请稍后重试'
  } finally {
    savingConfig.value = false
  }
}
async function runCheck() {
  if (backendChoice.value === 'sdk') return
  checking.value = true
  checkResult.value = ''
  try {
    const out = await store.checkAgentAdapter(backendChoice.value)
    checkResult.value = out?.ok ? '程序可用' : (out?.detail || '检测失败')
  } catch (err) {
    checkResult.value = err?.message || '检测失败'
  } finally {
    checking.value = false
  }
}
async function runPreview() {
  if (backendChoice.value === 'sdk') return
  if (!adapterDraft.command.trim()) { previewResult.value = '请先填写命令模板'; return }
  previewing.value = true
  previewResult.value = ''
  try {
    const saved = await store.saveAgentAdapter({ ...adapterDraft, name: backendChoice.value })
    if (!saved?.name) throw new Error(store.adapterError || '运行后端配置保存失败')
    const out = await store.previewAgentAdapter({
      name: backendChoice.value, prompt: '请只回复：连接正常', mode: 'dry_run'
    })
    previewResult.value = `${out?.command || ''}\n${out?.reply || ''}`.trim()
  } catch (err) {
    previewResult.value = err?.message || '试运行失败'
  } finally {
    previewing.value = false
  }
}
function onPrimary(item) {
  if (isTeams.value) {
    store.createGroupFromTeam(item)
  } else {
    store.startAgentChat(item)
  }
}
async function onDelete(item) {
  if (!window.confirm(`确定删除「${item.name}」？`)) return
  await (isTeams.value ? store.removeTeam(item.id) : store.removeAgent(item.id))
}
</script>

<style scoped>
.discover-view { box-sizing: border-box; width: 100%; max-width: 1180px; margin: 0 auto; padding: var(--s4); }
.discover-head { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--s3); flex-wrap: wrap; }
.view-tabs { display: flex; gap: var(--s2); border-bottom: 1px solid var(--line); flex: 1; }
.view-tab {
  padding: 8px 2px; border: none; border-bottom: 2px solid transparent;
  background: transparent; color: var(--muted); cursor: pointer;
  font-family: var(--sans); font-size: var(--fs-14); font-weight: 600;
  margin-bottom: -1px; transition: color .15s, border-color .15s;
}
.view-tab:hover { color: var(--ink); }
.view-tab.active { color: var(--chat-brand-strong, #6F9C82); border-bottom-color: var(--chat-brand, #8DB89E); }
.discover-actions { display: flex; gap: var(--s2); align-items: center; }
.discover-search {
  width: 240px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 999px;
  font-size: var(--fs-12); font-family: var(--sans); background: var(--surface); color: var(--ink);
}
.discover-search:focus { outline: none; border-color: var(--chat-brand); }
.discover-empty { margin: var(--s4) 0; text-align: center; color: var(--muted); font-size: var(--fs-12); }
.discover-empty.is-error { color: var(--bad); }
.cat-bar { display: flex; flex-wrap: wrap; gap: 8px; margin: var(--s4) 0 var(--s3); }
.cat-pill {
  border: 1px solid var(--line); background: var(--surface); color: var(--muted); cursor: pointer;
  padding: 6px 14px; border-radius: 999px; font-size: var(--fs-11); font-family: var(--sans);
  transition: border-color .15s, background .15s, color .15s;
}
.cat-pill:hover { border-color: var(--chat-brand, #8DB89E); color: var(--ink); }
.cat-pill.active { background: var(--chat-brand, #8DB89E); border-color: var(--chat-brand, #8DB89E); color: #fff; }
.cat-count { font-size: var(--fs-10); opacity: .8; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: var(--s3); }
.agent-card {
  display: flex; align-items: flex-start; gap: var(--s3); padding: 14px 16px;
  border: 1px solid var(--line); border-radius: var(--r-md, 10px); background: var(--surface);
  transition: box-shadow .15s, border-color .15s;
}
.agent-card:hover { border-color: var(--chat-brand, #8DB89E); box-shadow: var(--sh-sm); }
.card-avatar {
  width: 40px; height: 40px; flex: 0 0 40px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  font-size: 22px; background: var(--paper-2, #F3EFE9);
}
.card-main { flex: 1; min-width: 0; }
.card-title-row { display: flex; align-items: center; gap: 8px; }
.card-name { margin: 0; font-size: var(--fs-13); font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.card-badge { flex: 0 0 auto; font-size: var(--fs-10); color: var(--muted); border: 1px solid var(--line); border-radius: 999px; padding: 2px 7px; }
.card-badge.is-custom { color: var(--chat-brand-strong, #6F9C82); border-color: var(--chat-brand, #8DB89E); }
.card-desc {
  margin: 4px 0 0; font-size: var(--fs-11); line-height: 1.5; color: var(--muted);
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2;
  overflow: hidden;
}
.member-row { display: flex; align-items: center; gap: 3px; flex-wrap: wrap; margin: 6px 0 0; }
.member-chip { width: 22px; height: 22px; border-radius: 50%; background: var(--paper-2, #F3EFE9); display: inline-flex; align-items: center; justify-content: center; font-size: 13px; }
.member-more { font-size: var(--fs-10); color: var(--muted); }
.member-count { font-size: var(--fs-10); color: var(--muted); margin-left: auto; }
.card-tags, .card-tags .tag { display: flex; gap: 4px; flex-wrap: wrap; }
.card-tags { margin-top: 6px; }
.card-tags .tag { font-size: var(--fs-10); color: var(--muted); background: var(--paper-2, #F3EFE9); border-radius: 4px; padding: 1px 6px; }
.card-foot { flex: 0 0 auto; display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
.card-del { border: none; background: transparent; color: var(--bad); cursor: pointer; font-size: var(--fs-11); }
.card-config { border: none; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-11); }
.modal-mask { position: fixed; inset: 0; z-index: 80; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.35); }
.modal-box {
  width: min(520px, calc(100% - 40px)); max-height: 86vh; overflow: auto; box-sizing: border-box;
  padding: var(--s4); border-radius: var(--r-md, 10px); background: var(--surface);
  box-shadow: 0 16px 48px rgba(0,0,0,.2);
}
.modal-title { font-size: var(--fs-14); font-weight: 700; color: var(--ink); margin-bottom: var(--s3); }
.field { display: flex; flex-direction: column; gap: 5px; margin-bottom: var(--s3); }
.field > span { font-size: var(--fs-11); color: var(--muted); }
.field input, .field textarea, .field-select {
  padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px;
  font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: #fff; resize: vertical;
}
.field input:focus, .field textarea:focus { outline: none; border-color: var(--chat-brand); }
.field-note { font-size: var(--fs-10); color: var(--muted); margin: -8px 0 var(--s3); }
.config-box { width: min(560px, calc(100% - 40px)); }
.config-box .field > span { margin-top: 4px; }
.option-grid { display: flex; flex-wrap: wrap; gap: 8px; margin: -2px 0 var(--s3); }
.option-item { display: inline-flex; align-items: center; gap: 5px; padding: 5px 9px; border: 1px solid var(--line); border-radius: 999px; font-size: var(--fs-11); color: var(--ink); cursor: pointer; }
.option-item:has(input:checked) { border-color: var(--chat-brand, #8DB89E); color: var(--chat-brand-strong, #6F9C82); }
.option-item input { accent-color: var(--chat-brand, #8DB89E); }
.member-picker { display: flex; flex-wrap: wrap; gap: 6px; max-height: 180px; overflow: auto; }
.pick-item { border: 1px solid var(--line); background: var(--surface); border-radius: 999px; padding: 5px 10px; cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); color: var(--ink); }
.pick-item.picked { background: var(--chat-brand, #8DB89E); border-color: var(--chat-brand, #8DB89E); color: #fff; }
.card-badge.is-backend { color: #7A5CA8; border-color: #B9A5D6; }
.backend-section { margin: var(--s3) 0; padding-top: var(--s3); border-top: 1px solid var(--line); }
.backend-head { display: flex; align-items: center; justify-content: space-between; font-size: var(--fs-12); font-weight: 700; color: var(--ink); margin-bottom: 8px; }
.backend-refresh { border: none; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-11); font-family: var(--sans); }
.backend-section .field-note.is-warn { color: var(--bad); }
.backend-section select { padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: #fff; }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 var(--s3); }
.backend-tools { display: flex; gap: var(--s2); flex-wrap: wrap; margin-bottom: var(--s2); }
.preview-out { margin: 0; padding: 8px 10px; border-radius: 6px; background: var(--paper-2, #F3EFE9); color: var(--ink); font-size: var(--fs-11); white-space: pre-wrap; word-break: break-all; }
.form-error { font-size: var(--fs-11); color: var(--bad); margin-bottom: var(--s2); }
.modal-actions { display: flex; justify-content: flex-end; gap: var(--s2); }
/* 技能库卡片：技能名常较长（等宽字体），独占一行完整显示，徽章换行，避免被省略号截断 */
.skill-card .card-title-row { flex-wrap: wrap; row-gap: 6px; }
.skill-card .card-name {
  font-family: var(--mono, monospace);
  flex: 1 1 100%; white-space: normal; overflow: visible; text-overflow: clip;
  overflow-wrap: anywhere; word-break: break-word;
}
.skill-card .card-badge { color: var(--chat-brand-strong, #6F9C82); border-color: var(--chat-brand, #8DB89E); }
.skill-binding { font-family: var(--mono, monospace); font-size: var(--fs-10); color: var(--muted); }
.skill-meta { font-size: var(--fs-10); color: var(--muted); }
/* 工具箱卡片：纵向分区，避免长执行绑定与徽章/描述互相挤压 */
.tool-card {
  display: flex; flex-direction: column; gap: 10px; padding: 16px;
  border: 1px solid var(--line); border-radius: var(--r-md, 10px); background: var(--surface);
  transition: box-shadow .15s, border-color .15s;
}
.tool-card:hover { border-color: var(--chat-brand, #8DB89E); box-shadow: var(--sh-sm); }
.tool-head { display: flex; align-items: center; gap: 10px; }
.tool-avatar {
  width: 36px; height: 36px; flex: 0 0 36px; border-radius: 10px;
  display: flex; align-items: center; justify-content: center;
  font-size: 20px; background: var(--paper-2, #F3EFE9);
}
.tool-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; min-width: 0; }
.tool-name { margin: 0; font-size: var(--fs-13); font-weight: 700; color: var(--ink); font-family: var(--mono, monospace); }
.tool-badge { flex: 0 0 auto; font-size: var(--fs-10); color: #7A5CA8; border: 1px solid #B9A5D6; border-radius: 999px; padding: 2px 7px; }
.tool-badge.is-off { color: var(--muted); border-color: var(--line); }
.tool-version { font-size: var(--fs-10); color: var(--muted); }
.tool-desc { margin: 0; font-size: var(--fs-11); line-height: 1.55; color: var(--muted); }
.tool-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.tool-tag { font-size: var(--fs-10); color: var(--muted); background: var(--paper-2, #F3EFE9); border-radius: 4px; padding: 2px 6px; }
.tool-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
  margin-top: auto; padding-top: 10px; border-top: 1px solid var(--line);
}
.tool-binding { font-family: var(--mono, monospace); font-size: var(--fs-10); color: var(--muted); }
.tool-timing { font-size: var(--fs-10); color: var(--muted); }
</style>
