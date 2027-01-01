<script setup>
import { computed, ref } from 'vue'
import { useMissionStore } from '../../stores/mission'
import MissionRepository from '../../services/repository'

const store = useMissionStore()
const collapsed = ref(false)
const userMenuOpen = ref(false)

const userLabel = computed(() =>
  store.authUser?.name || store.authUser?.username || store.authUser?.actor_ref || ''
)
const userPicture = computed(() => store.authUser?.picture || '')
const userInitial = computed(() => (userLabel.value || 'M').trim().charAt(0).toUpperCase())
const userEmail = computed(() => store.authUser?.email || store.authUser?.actor_ref || '')

function toggleUserMenu() { userMenuOpen.value = !userMenuOpen.value }
function closeUserMenu() { userMenuOpen.value = false }
function signIn() { closeUserMenu(); window.location.assign(MissionRepository.signInUrl()) }
function signOut() { closeUserMenu(); window.location.assign(MissionRepository.signOutUrl()) }
function switchAccount() { closeUserMenu(); window.location.assign(MissionRepository.switchAccountUrl()) }
function changePassword() { closeUserMenu(); if (store.accountPasswordUrl) window.location.assign(store.accountPasswordUrl) }
function forgotPassword() { closeUserMenu(); if (store.forgotPasswordUrl) window.location.assign(store.forgotPasswordUrl) }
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
    <div class="side-foot"><span v-if="!collapsed">Mission · event-driven</span></div>
    <div class="side-user-area">
      <button
        type="button" class="side-user-trigger" :title="userLabel || '账户'"
        :aria-expanded="userMenuOpen" @click="toggleUserMenu"
      >
        <span class="side-avatar">
          <img v-if="userPicture" :src="userPicture" :alt="userLabel" />
          <span v-else>{{ userInitial }}</span>
        </span>
        <span v-if="!collapsed" class="side-user-name">{{ userLabel || (store.authRequired ? '未登录' : '本地') }}</span>
        <span v-if="!collapsed" class="side-user-caret" aria-hidden="true">{{ userMenuOpen ? '⌄' : '⌃' }}</span>
      </button>

      <template v-if="userMenuOpen">
        <div class="user-popover-mask" @click="closeUserMenu"></div>
        <div class="user-popover" role="menu" @click.stop>
          <div class="pop-head">
            <span class="pop-avatar">
              <img v-if="userPicture" :src="userPicture" :alt="userLabel" />
              <span v-else>{{ userInitial }}</span>
            </span>
            <div class="pop-ident">
              <div class="pop-name">{{ userLabel || (store.authRequired ? '未登录' : '本地用户') }}</div>
              <div v-if="userEmail" class="pop-mail" :title="userEmail">{{ userEmail }}</div>
            </div>
            <span v-if="store.isAdmin" class="pop-badge">管理员</span>
          </div>
          <div class="pop-actions">
            <button v-if="store.authUser && store.accountPasswordUrl" type="button" class="pop-item" @click="changePassword">
              <span class="pop-ico" aria-hidden="true">🔑</span><span class="pop-text">修改密码</span><span class="pop-arrow" aria-hidden="true">›</span>
            </button>
            <button v-if="store.authUser" type="button" class="pop-item" @click="switchAccount">
              <span class="pop-ico" aria-hidden="true">🔄</span><span class="pop-text">切换账户</span><span class="pop-arrow" aria-hidden="true">›</span>
            </button>
            <button v-if="store.authUser" type="button" class="pop-item is-danger" @click="signOut">
              <span class="pop-ico" aria-hidden="true">↪</span><span class="pop-text">退出登录</span>
            </button>
            <template v-else>
              <button v-if="store.forgotPasswordUrl" type="button" class="pop-item" @click="forgotPassword">
                <span class="pop-ico" aria-hidden="true">✉</span><span class="pop-text">忘记密码</span>
              </button>
              <button type="button" class="pop-item is-primary" @click="signIn">
                <span class="pop-ico" aria-hidden="true">→</span><span class="pop-text">登录</span>
              </button>
            </template>
          </div>
        </div>
      </template>
    </div>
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

.side-foot { margin-top: auto; padding: 0 12px 8px; font-size: 11px; color: #94A3B8; }
.side-user-area { padding: 10px 8px 12px; border-top: 1px solid rgba(148,163,184,.2); position: relative; }
.side-user-trigger { display: flex; align-items: center; gap: 9px; width: 100%; padding: 6px; border: 0; border-radius: 8px; background: transparent; color: inherit; cursor: pointer; text-align: left; }
.side-user-trigger:hover { background: rgba(148,163,184,.15); }
.app-sidebar.collapsed .side-user-trigger { justify-content: center; }
.side-avatar, .pop-avatar { display: inline-flex; align-items: center; justify-content: center; flex: 0 0 auto; width: 28px; height: 28px; border-radius: 50%; background: #6366F1; color: #fff; font-weight: 700; font-size: 13px; overflow: hidden; }
.side-avatar img, .pop-avatar img { width: 100%; height: 100%; object-fit: cover; }
.side-user-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.side-user-caret { color: #94A3B8; font-size: 11px; }

.user-popover-mask { position: fixed; inset: 0; z-index: 40; }
.user-popover { position: fixed; left: 8px; bottom: 64px; width: 260px; z-index: 41; background: #F8FAFC; color: #0F172A; border: 1px solid rgba(148,163,184,.35); border-radius: 12px; box-shadow: 0 12px 32px rgba(0,0,0,.28); overflow: hidden; }
.pop-head { display: flex; align-items: center; gap: 10px; padding: 14px; border-bottom: 1px solid rgba(148,163,184,.25); }
.pop-avatar { width: 36px; height: 36px; font-size: 15px; }
.pop-ident { flex: 1; min-width: 0; }
.pop-name { font-weight: 600; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pop-mail { font-size: 11px; color: #64748B; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pop-badge { flex: 0 0 auto; padding: 2px 6px; border-radius: 999px; background: #EEF2FF; color: #4338CA; font-size: 10px; }
.pop-actions { display: flex; flex-direction: column; padding: 6px; }
.pop-item { display: flex; align-items: center; gap: 10px; width: 100%; padding: 10px; border: 0; border-radius: 8px; background: transparent; color: inherit; cursor: pointer; text-align: left; font-size: 13px; }
.pop-item:hover { background: rgba(15,23,42,.06); }
.pop-item.is-danger { color: #DC2626; }
.pop-item.is-primary { color: #4338CA; }
.pop-ico { width: 18px; text-align: center; }
.pop-text { flex: 1; }
.pop-arrow { color: #94A3B8; }
</style>
