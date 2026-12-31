<template>
  <section class="connectors-view" aria-label="连接器">
    <aside class="cx-side">
      <div class="cx-side-head">
        <span class="cx-side-title">🔌 连接器</span>
        <span class="cx-side-count">{{ total }}</span>
      </div>
      <button type="button" class="cx-side-item" :class="{ active: !selected }" @click="selected = null">
        <span>🔌</span><span>连接器</span><span class="cx-side-count">{{ total }}</span>
      </button>
    </aside>

    <main class="cx-main">
      <template v-if="selected">
        <button type="button" class="cx-back" @click="selected = null">‹ 连接器</button>
        <div class="cx-detail">
          <div class="cx-detail-head">
            <span class="cx-detail-avatar">{{ selected.icon || '🔌' }}</span>
            <div>
              <h2>{{ selected.title || selected.name }}</h2>
              <p>{{ selected.blurb || selected.description || '自定义 MCP 服务器' }}</p>
            </div>
            <StatusBadge :kind="statusKind(selected.status)" :label="statusLabel(selected.status)" />
          </div>
          <template v-if="selected.kind === 'builtin'">
            <div class="cx-section">
              <h3>连接信息</h3>
              <dl class="cx-meta">
                <div><dt>类别</dt><dd>{{ selected.category }}</dd></div>
                <div><dt>双向通信</dt><dd>{{ selected.two_way ? '支持' : '单向' }}</dd></div>
                <div><dt>配置方式</dt><dd>{{ selected.managed_by || 'env' }}</dd></div>
                <div v-if="selected.detail"><dt>运行状态</dt><dd>{{ selected.detail }}</dd></div>
              </dl>
            </div>
            <div class="cx-section">
              <h3>配置指引</h3>
              <p class="cx-hint">{{ selected.setup_hint || '无需额外配置' }}</p>
              <p class="cx-note">出于安全考虑，内置连接器的凭据只从服务端环境变量读取，不通过本页面写入，也不会存进数据库。</p>
            </div>
          </template>
          <template v-else>
            <div class="cx-section">
              <h3>MCP 配置</h3>
              <pre class="cx-code">{{ JSON.stringify(selected.config || {}, null, 2) }}</pre>
              <p class="cx-note">含 token/secret 的值以 ${ENV_VAR} 形式引用环境变量，明文不会入库或回显。</p>
            </div>
            <div class="cx-section">
              <div class="cx-test-actions">
                <AppButton variant="accent" size="sm" :disabled="mcpTesting" @click="onTestMcp(selected)">
                  {{ mcpTesting ? '测试中…' : '测试连接' }}
                </AppButton>
                <AppButton variant="danger" size="sm" @click="onDeleteMcp(selected)">删除此 MCP 服务器</AppButton>
              </div>
              <div v-if="mcpTest" class="cx-test-result" :class="{ 'is-ok': mcpTest.ok }">
                <template v-if="mcpTest.ok">连接成功，发现 {{ mcpTest.tools.length }} 个工具：{{ mcpTest.tools.map(t => t.name).join('、') || '无' }}</template>
                <template v-else>连接失败：{{ mcpTest.error }}</template>
              </div>
              <p class="cx-note">连接测试会真实启动 MCP server 并列出工具；工具需在该智能体的能力里声明 <code>mcp:{{ selected.name }}</code> 才会挂载。</p>
            </div>
          </template>
        </div>
      </template>

      <template v-else>
        <header class="cx-head">
          <div>
            <h1>连接器</h1>
            <p>同事可以使用的应用和工具，已连接的排在前面。</p>
          </div>
          <div class="cx-actions">
            <AppButton variant="accent" size="sm" @click="openAdd">＋ 添加自定义 MCP 服务器</AppButton>
            <input v-model="query" class="cx-search" type="search" placeholder="搜索" />
          </div>
        </header>

        <section class="cx-group my-channels" aria-label="我的通知渠道">
          <h3 class="cx-group-title">我的通知渠道 · {{ myChannels.length }}</h3>
          <p class="cx-channel-hint">删除文件、支付、人工决策等会按你设置的渠道发「要我定什么」小卡；密钥请用 <code>${ENV_VAR}</code> 引用环境变量。未配置时默认站内小卡。</p>
          <div class="cx-channel-list">
            <div v-for="c in myChannels" :key="c.channel_id" class="cx-channel-row">
              <span class="cx-channel-name">{{ c.target || c.channel_id }}</span>
              <span class="cx-channel-type">{{ c.type }}</span>
              <span class="cx-channel-status">{{ c.enabled ? '启用' : '停用' }}</span>
              <AppButton variant="ghost" size="sm" @click="toggleChannel(c)">{{ c.enabled ? '停用' : '启用' }}</AppButton>
              <AppButton variant="primary" size="sm" @click="removeChannel(c.channel_id)">删除</AppButton>
            </div>
            <p v-if="!myChannels.length" class="cx-empty-inline">尚未自定义通知渠道，默认使用站内小卡</p>
          </div>
          <div class="cx-channel-form">
            <input v-model="channelForm.channel_id" class="cx-channel-input" placeholder="渠道标识，如 my-dingtalk" aria-label="渠道标识" />
            <select v-model="channelForm.type" class="cx-channel-input" aria-label="渠道类型">
              <option value="local_event">站内小卡</option>
              <option value="webhook">Webhook</option>
              <option value="dingtalk">钉钉群机器人</option>
            </select>
            <input v-model="channelForm.target" class="cx-channel-input" placeholder="备注名称" aria-label="备注名称" />
            <input v-if="channelForm.type !== 'local_event'" v-model="channelForm.url" class="cx-channel-input" placeholder="Webhook URL" aria-label="Webhook URL" />
            <input v-if="channelForm.type !== 'local_event'" v-model="channelForm.token" class="cx-channel-input" placeholder="令牌 ${ENV_VAR}" aria-label="令牌环境变量" />
            <AppButton variant="accent" size="sm" :disabled="savingChannel" @click="saveChannel">{{ savingChannel ? '保存中…' : '保存渠道' }}</AppButton>
          </div>
          <p v-if="channelError" class="cx-channel-error" role="alert">{{ channelError }}</p>
        </section>

        <p v-if="store.connectorsError" class="cx-error" role="alert">{{ store.connectorsError }}</p>
        <p v-else-if="store.connectorsLoading && !total" class="cx-empty">正在加载连接器…</p>

        <template v-else>
          <div class="cx-group">
            <h3 class="cx-group-title">已连接 · {{ connected.length }}</h3>
            <div class="cx-list">
              <button v-for="c in connected" :key="key(c)" type="button" class="cx-row" @click="selected = c">
                <span class="cx-row-avatar">{{ c.icon || '🧩' }}</span>
                <span class="cx-row-main">
                  <span class="cx-row-title">{{ c.title || c.name }}</span>
                  <span class="cx-row-sub">{{ subtitle(c) }}</span>
                </span>
                <StatusBadge :kind="statusKind(c.status)" :label="statusLabel(c.status)" />
                <span class="cx-row-arrow">›</span>
              </button>
              <p v-if="!connected.length" class="cx-empty-inline">暂无已连接的连接器</p>
            </div>
          </div>

          <div class="cx-group">
            <h3 class="cx-group-title">自定义 · MCP · {{ store.connectors.custom_mcp?.length || 0 }}</h3>
            <div class="cx-list">
              <button v-for="c in store.connectors.custom_mcp || []" :key="key(c)" type="button" class="cx-row" @click="selected = { ...c, kind: 'mcp' }">
                <span class="cx-row-avatar">🧩</span>
                <span class="cx-row-main">
                  <span class="cx-row-title">{{ c.name }}</span>
                  <span class="cx-row-sub">{{ c.transport }} · 自定义 MCP</span>
                </span>
                <StatusBadge :kind="statusKind(c.status)" :label="statusLabel(c.status)" />
                <span class="cx-row-arrow">›</span>
              </button>
              <p v-if="!store.connectors.custom_mcp?.length" class="cx-empty-inline">暂无自定义 MCP 服务器</p>
            </div>
          </div>

          <div class="cx-group">
            <h3 class="cx-group-title">可用 · {{ available.length }}</h3>
            <div class="cx-list">
              <button v-for="c in available" :key="key(c)" type="button" class="cx-row" @click="selected = c">
                <span class="cx-row-avatar">{{ c.icon || '🔌' }}</span>
                <span class="cx-row-main">
                  <span class="cx-row-title">{{ c.title || c.name }}</span>
                  <span class="cx-row-sub">{{ c.blurb || c.description }}</span>
                </span>
                <StatusBadge :kind="statusKind(c.status)" :label="statusLabel(c.status)" />
                <span class="cx-row-arrow">›</span>
              </button>
            </div>
          </div>
        </template>
      </template>

      <!-- 添加自定义 MCP 弹窗 -->
      <div v-if="addOpen" class="cx-mask" @click.self="addOpen = false">
        <div class="cx-modal" role="dialog" aria-modal="true">
          <div class="cx-modal-title">添加自定义 MCP 服务器</div>
          <label class="cx-field"><span>名称</span><input v-model="mcpForm.name" maxlength="40" placeholder="例如：filesystem" /></label>
          <label class="cx-field"><span>传输方式</span>
            <select v-model="mcpForm.transport" @change="onTransportChange"><option value="stdio">stdio</option><option value="http">http</option></select>
          </label>
          <label class="cx-field"><span>描述</span><input v-model="mcpForm.description" maxlength="200" placeholder="一句话说明用途" /></label>
          <label class="cx-field"><span>配置（JSON）</span>
            <textarea v-model="mcpForm.configText" rows="8" @input="onConfigInput"></textarea>
          </label>
          <p class="cx-note">stdio 填 command/args/env/cwd；http 填 url/headers。密钥请用 ${ENV_VAR} 引用环境变量。</p>
          <p v-if="mcpError" class="cx-error" role="alert">{{ mcpError }}</p>
          <div class="cx-modal-actions">
            <AppButton size="sm" @click="addOpen = false">取消</AppButton>
            <AppButton variant="accent" size="sm" @click="onSaveMcp">保存</AppButton>
          </div>
        </div>
      </div>
    </main>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useMissionStore } from '@/stores/mission.js'
import { MissionRepository } from '@/services/repository.js'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'

const store = useMissionStore()
const query = ref('')
const selected = ref(null)
const addOpen = ref(false)
const mcpError = ref('')
const mcpTest = ref(null)
const mcpTesting = ref(false)
const mcpForm = reactive({ name: '', transport: 'stdio', description: '', configText: '{}' })
const configTouched = ref(false)

// 用户自建通知渠道（C 端：每个登录用户自主配置）
const myChannels = ref([])
const channelError = ref('')
const savingChannel = ref(false)
const channelForm = reactive({
  channel_id: '', type: 'local_event', target: '', url: '', token: '',
})
async function loadMyChannels() {
  if (store.authBlocked) return
  try { myChannels.value = await MissionRepository.listNotificationChannels() }
  catch (e) { channelError.value = e.message }
}
async function saveChannel() {
  if (!channelForm.channel_id.trim()) { channelError.value = '请填写渠道标识'; return }
  channelError.value = ''
  savingChannel.value = true
  try {
    const options = {}
    if (channelForm.type === 'webhook' || channelForm.type === 'dingtalk') {
      if (channelForm.url.trim()) {
        options[channelForm.type === 'dingtalk' ? 'webhook' : 'url'] = channelForm.url.trim()
      }
      if (channelForm.token.trim()) options.token = channelForm.token.trim()
    }
    await MissionRepository.saveNotificationChannel(channelForm.channel_id.trim(), {
      type: channelForm.type, enabled: true, target: channelForm.target.trim(), options,
    })
    await loadMyChannels()
    channelForm.channel_id = ''
    channelForm.target = ''
    channelForm.url = ''
    channelForm.token = ''
  } catch (e) { channelError.value = e.message }
  finally { savingChannel.value = false }
}
async function toggleChannel(c) {
  channelError.value = ''
  try {
    await MissionRepository.saveNotificationChannel(c.channel_id, {
      type: c.type, enabled: !c.enabled, target: c.target, options: c.options || {},
      events: c.events || [],
    })
    await loadMyChannels()
  } catch (e) { channelError.value = e.message }
}
async function removeChannel(channelId) {
  channelError.value = ''
  try {
    await MissionRepository.deleteNotificationChannel(channelId)
    await loadMyChannels()
  } catch (e) { channelError.value = e.message }
}

// 两种传输模式的默认填写示例；用户未手动改配置时，切换传输方式会自动切换示例。
const CONFIG_EXAMPLES = {
  stdio: JSON.stringify({
    command: '/usr/bin/python3',
    args: ['-m', 'my_mcp_server', '--readonly'],
    env: { API_TOKEN: '${MY_MCP_TOKEN}' },
    cwd: '/tmp',
  }, null, 2),
  http: JSON.stringify({
    url: 'https://mcp.example.com/mcp',
    headers: { Authorization: 'Bearer ${MCP_AUTH_TOKEN}' },
  }, null, 2),
}
function exampleFor(transport) { return CONFIG_EXAMPLES[transport] || CONFIG_EXAMPLES.stdio }
function onTransportChange() {
  if (!configTouched.value) mcpForm.configText = exampleFor(mcpForm.transport)
}
function onConfigInput() { configTouched.value = true }

const connected = computed(() => {
  const q = query.value.trim().toLowerCase()
  return (store.connectors.builtins || []).filter((c) => c.configured && (!q || match(c, q)))
})
const available = computed(() => {
  const q = query.value.trim().toLowerCase()
  return (store.connectors.builtins || []).filter((c) => !c.configured && (!q || match(c, q)))
})
const total = computed(() => store.connectors.total || 0)

function match(c, q) {
  return `${c.title} ${c.name} ${c.blurb || ''}`.toLowerCase().includes(q)
}
function key(c) { return `${c.kind || 'builtin'}:${c.name}` }
function subtitle(c) {
  if (c.kind === 'mcp' || c.name?.startsWith('mcp:')) return `${c.transport || 'stdio'} · 自定义 MCP`
  if (c.title === 'DingTalk') return 'DingTalk enterprise bot (stream)'
  if (c.title === 'GitHub') return c.detail || 'GitHub 事件源'
  return c.blurb || '内置'
}
function statusKind(s) {
  return s === 'online' ? 'ok' : s === 'ready' ? 'info' : 'default'
}
function statusLabel(s) {
  return s === 'online' ? '在线' : s === 'ready' ? '就绪' : '离线'
}

function openAdd() {
  mcpForm.name = ''; mcpForm.transport = 'stdio'; mcpForm.description = ''
  configTouched.value = false
  mcpForm.configText = exampleFor(mcpForm.transport)
  mcpError.value = ''
  mcpTest.value = null
  addOpen.value = true
}
async function onSaveMcp() {
  if (!mcpForm.name.trim()) { mcpError.value = '请填写名称'; return }
  let config
  try { config = JSON.parse(mcpForm.configText || '{}') }
  catch (e) { mcpError.value = '配置不是合法 JSON'; return }
  const ok = await store.saveMcpServer(mcpForm.name.trim(), {
    transport: mcpForm.transport, description: mcpForm.description.trim(), config,
  })
  if (ok) { addOpen.value = false; selected.value = null }
  else mcpError.value = store.connectorsError || '保存失败'
}
async function onDeleteMcp(c) {
  if (!window.confirm(`确定删除 MCP 服务器「${c.name}」？`)) return
  const ok = await store.deleteMcpServer(c.name)
  if (ok) selected.value = null
}
async function onTestMcp(c) {
  mcpTesting.value = true
  mcpTest.value = null
  try {
    mcpTest.value = await store.testMcpServer(c.name)
  } finally {
    mcpTesting.value = false
  }
}

onMounted(() => {
  if (!store.authBlocked && !store.connectors.builtins.length) store.loadConnectors()
  loadMyChannels()
})
</script>

<style scoped>
.connectors-view { display: flex; min-height: calc(100vh - 58px); background: var(--bg, #F8FAFC); font-family: var(--sans); }
.cx-side { width: 176px; flex: 0 0 176px; padding: 16px 10px; border-right: 1px solid var(--line); background: var(--paper-2, #F3EFE9); }
.cx-side-head { display: flex; align-items: center; gap: 6px; padding: 6px 8px 12px; font-weight: 700; color: var(--ink); }
.cx-side-item { width: 100%; display: flex; align-items: center; gap: 8px; padding: 8px 10px; border: none; border-radius: 6px; background: transparent; color: var(--chat-brand-strong, #6F9C82); font-weight: 600; cursor: pointer; font-family: var(--sans); text-align: left; }
.cx-side-item.active { background: var(--chat-brand, #8DB89E); color: #fff; }
.cx-side-count { margin-left: auto; font-size: var(--fs-10); opacity: .8; }
.cx-main { flex: 1; min-width: 0; padding: 28px 32px; overflow: auto; }
.cx-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 24px; }
.cx-head h1 { margin: 0 0 4px; font-size: 22px; color: var(--ink); }
.cx-head p { margin: 0; color: var(--muted); font-size: var(--fs-12); }
.cx-actions { display: flex; align-items: center; gap: 10px; }
.cx-search { padding: 8px 12px; border: 1px solid var(--line); border-radius: 6px; min-width: 180px; font-family: var(--sans); }
.cx-group { margin-bottom: 24px; }
.cx-group-title { font-size: var(--fs-12); color: var(--muted); margin: 0 0 8px; }
.cx-list { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: var(--surface); }
.cx-row { width: 100%; display: flex; align-items: center; gap: 12px; padding: 12px 16px; border: none; border-bottom: 1px solid var(--line); background: transparent; cursor: pointer; font-family: var(--sans); text-align: left; }
.cx-row:last-child { border-bottom: none; }
.cx-row:hover { background: var(--paper-2, #F3EFE9); }
.cx-row-avatar { width: 34px; height: 34px; flex: 0 0 34px; border-radius: 8px; background: var(--paper-2, #F3EFE9); display: inline-flex; align-items: center; justify-content: center; font-size: 18px; }
.cx-row-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.cx-row-title { font-weight: 700; color: var(--ink); font-size: var(--fs-13); }
.cx-row-sub { color: var(--muted); font-size: var(--fs-11); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cx-row-arrow { color: var(--muted); font-size: 18px; }
.cx-empty, .cx-empty-inline { color: var(--muted); font-size: var(--fs-12); padding: 16px; margin: 0; }
.cx-empty-inline { padding: 12px 16px; }
.cx-error { color: var(--bad); font-size: var(--fs-12); }
.cx-back { border: none; background: transparent; color: var(--chat-brand-strong, #6F9C82); cursor: pointer; font-size: var(--fs-12); margin-bottom: 16px; font-family: var(--sans); }
.cx-detail { max-width: 720px; }
.cx-detail-head { display: flex; align-items: center; gap: 14px; margin-bottom: 24px; }
.cx-detail-avatar { width: 48px; height: 48px; border-radius: 10px; background: var(--paper-2, #F3EFE9); display: inline-flex; align-items: center; justify-content: center; font-size: 24px; }
.cx-detail-head h2 { margin: 0 0 4px; font-size: 20px; color: var(--ink); }
.cx-detail-head p { margin: 0; color: var(--muted); font-size: var(--fs-12); }
.cx-detail-head .badge { margin-left: auto; }
.cx-section { margin-bottom: 20px; }
.cx-section h3 { font-size: var(--fs-12); color: var(--muted); margin: 0 0 10px; }
.cx-meta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin: 0; }
.cx-meta dt { font-size: var(--fs-10); color: var(--muted); }
.cx-meta dd { margin: 2px 0 0; font-size: var(--fs-12); color: var(--ink); word-break: break-all; }
.cx-hint, .cx-note { font-size: var(--fs-11); color: var(--ink); background: var(--paper-2, #F3EFE9); padding: 10px 12px; border-radius: 6px; margin: 0 0 8px; }
.cx-note { color: var(--muted); }
.cx-code { background: var(--paper-2, #F3EFE9); padding: 12px; border-radius: 6px; font-size: var(--fs-11); overflow: auto; }
.cx-test-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
.cx-test-result { font-size: var(--fs-11); color: #B42318; background: #FEF3F2; padding: 10px 12px; border-radius: 6px; margin-bottom: 10px; word-break: break-all; }
.cx-test-result.is-ok { color: #067647; background: #ECFDF3; }
.cx-note code { font-family: var(--mono, monospace); background: var(--surface); padding: 1px 4px; border-radius: 3px; }
.cx-mask { position: fixed; inset: 0; z-index: 80; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.35); }
.cx-modal { width: min(560px, calc(100% - 40px)); max-height: 86vh; overflow: auto; padding: 24px; border-radius: 10px; background: var(--surface); box-shadow: 0 16px 48px rgba(0,0,0,.2); }
.cx-modal-title { font-weight: 700; font-size: var(--fs-14); margin-bottom: 16px; color: var(--ink); }
.cx-field { display: flex; flex-direction: column; gap: 5px; margin-bottom: 14px; }
.cx-field > span { font-size: var(--fs-11); color: var(--muted); }
.cx-field input, .cx-field select, .cx-field textarea { padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); font-family: var(--sans); color: var(--ink); background: #fff; resize: vertical; }
.cx-modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
.my-channels { padding: 14px 16px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); margin-bottom: 18px; }
.cx-channel-hint { font-size: var(--fs-11); color: var(--muted); margin: 0 0 10px; line-height: 1.5; }
.cx-channel-hint code { font-family: var(--mono, monospace); background: var(--bg); padding: 1px 4px; border-radius: 3px; }
.cx-channel-list { display: flex; flex-direction: column; gap: 6px; margin-bottom: 10px; }
.cx-channel-row { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); }
.cx-channel-name { flex: 1; font-size: var(--fs-12); color: var(--ink); }
.cx-channel-type, .cx-channel-status { font-size: var(--fs-11); color: var(--muted); }
.cx-channel-form { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.cx-channel-input { min-width: 150px; flex: 1; padding: 7px 10px; border: 1px solid var(--line); border-radius: 6px; font-size: var(--fs-12); color: var(--ink); background: #fff; }
.cx-channel-error { font-size: var(--fs-11); color: #B42318; margin: 8px 0 0; }
</style>
