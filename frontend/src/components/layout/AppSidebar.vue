<script setup>
import { computed, ref } from 'vue'
import { useMissionStore } from '../../stores/mission'
import MissionRepository from '../../services/repository'

const store = useMissionStore()
const collapsed = ref(false)
const userLabel = computed(() =>
  store.authUser?.name || store.authUser?.username || store.authUser?.actor_ref || ''
)
function signIn() { window.location.assign(MissionRepository.signInUrl()) }
function signOut() { window.location.assign(MissionRepository.signOutUrl()) }
function changePassword() { if (store.accountPasswordUrl) window.location.assign(store.accountPasswordUrl) }
function forgotPassword() { if (store.forgotPasswordUrl) window.location.assign(store.forgotPasswordUrl) }
function onBrandClick() { if (collapsed.value) collapsed.value = false }

const items = [
  { key: 'chat', label: '聊天', icon: '💬' },
  { key: 'agents', label: '智能体', icon: '🤖' },
  { key: 'automation', label: '自动化', icon: '⏰' },
  { key: 'connectors', label: '连接器', icon: '🔌' },
  { key: 'workflow', label: '工作流', icon: '', image: '/workflow-icon.png' },
  { key: 'event-inbox', label: '事件箱', icon: '📥' },
]
</script>

<template>
  <aside class="app-sidebar" :class="{ collapsed }" aria-label="主导航">
    <div class="side-brand" @click="onBrandClick">
      <span class="side-logo" :title="collapsed ? '展开侧边栏' : ''">M</span>
      <span class="side-name">Mission</span>
      <button type="button" class="side-toggle" :title="collapsed ? '展开' : '收起'" @click.stop="collapsed = !collapsed">
        {{ collapsed ? '›' : '‹' }}
      </button>
    </div>
    <nav class="side-nav">
      <button
        v-for="item in items" :key="item.key" type="button" class="side-item"
        :class="{ active: store.topView === item.key }" :title="item.label"
        @click="store.setTopView(item.key)"
      >
        <span class="side-icon">
          <img v-if="item.image" :src="item.image" :alt="item.label" />
          <template v-else>{{ item.icon }}</template>
        </span>
        <span class="side-label">{{ item.label }}</span>
        <span class="side-tip" aria-hidden="true">{{ item.label }}</span>
      </button>
    </nav>
    <div class="side-auth">
      <template v-if="store.authUser">
        <span v-if="!collapsed" class="side-user" :title="userLabel">{{ userLabel }}</span>
        <button v-if="!collapsed && store.accountPasswordUrl" type="button" class="side-auth-btn" title="修改密码（需输入旧密码）" @click="changePassword">改密</button>
        <button v-if="!collapsed" type="button" class="side-auth-btn" title="退出登录" @click="signOut">退出</button>
      </template>
      <template v-else-if="!collapsed">
        <button v-if="store.forgotPasswordUrl" type="button" class="side-auth-btn" title="忘记密码：邮箱验证码重置" @click="forgotPassword">忘记密码</button>
        <button type="button" class="side-auth-btn" title="登录" @click="signIn">登录</button>
      </template>
    </div>
    <div class="side-foot"><span v-if="!collapsed">Mission · event-driven</span></div>
  </aside>
</template>

<style scoped>
.app-sidebar { width: 176px; flex: 0 0 176px; display: flex; flex-direction: column; min-height: 100vh; background: #1F2937; color: #CBD5E1; position: sticky; top: 0; height: 100vh; z-index: 10; }
.app-sidebar.collapsed { width: 48px; flex-basis: 48px; }
.app-sidebar.collapsed .side-name, .app-sidebar.collapsed .side-label { display: none; }
.side-brand { display: flex; align-items: center; gap: 10px; padding: 16px 12px; border-bottom: 1px solid rgba(148,163,184,.2); }
.app-sidebar.collapsed .side-brand { justify-content: center; padding: 16px 0; }
.side-logo { display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; border-radius: 8px; background: #6366F1; color: #fff; font-weight: 700; }
.app-sidebar.collapsed .side-logo { cursor: pointer; }
.side-name { font-weight: 600; }
.side-nav { display: flex; flex-direction: column; padding: 12px 8px; gap: 4px; }
.side-item { display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 10px; border: 0; border-radius: 8px; background: transparent; color: inherit; cursor: pointer; text-align: left; }
.side-item:hover { background: rgba(148,163,184,.15); }
.side-item.active { background: rgba(99,102,241,.25); color: #fff; }
.side-icon { width: 20px; height: 20px; display: inline-flex; align-items: center; justify-content: center; text-align: center; }
.side-icon img { width: 17px; height: 17px; object-fit: contain; filter: invert(1); opacity: .85; }
.side-item.active .side-icon img { opacity: 1; }
.side-tip { display: none; position: absolute; left: 52px; background: #0F172A; color: #fff; padding: 4px 8px; border-radius: 4px; font-size: 12px; white-space: nowrap; }
.app-sidebar.collapsed .side-item:hover .side-tip { display: block; }
.side-toggle { margin-left: auto; width: 18px; height: 18px; border: 1px solid rgba(148,163,184,.45); border-radius: 50%; background: transparent; color: #94A3B8; cursor: pointer; font-size: 11px; }
.app-sidebar.collapsed .side-toggle { display: none; }
.side-auth { margin-top: auto; padding: 12px; display: flex; align-items: center; gap: 8px; border-top: 1px solid rgba(148,163,184,.2); }
.app-sidebar.collapsed .side-auth { padding: 8px 0; border-top: 0; }
.side-user { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.side-auth-btn { flex: 0 0 auto; padding: 4px 10px; border: 1px solid rgba(148,163,184,.45); border-radius: 6px; background: transparent; color: inherit; cursor: pointer; font-size: 12px; }
.side-auth-btn:hover { background: rgba(148,163,184,.15); color: #fff; }
.side-foot { padding: 0 12px 12px; font-size: 11px; color: #94A3B8; }
</style>
