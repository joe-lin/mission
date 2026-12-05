<script setup>
import { ref } from 'vue'
import { useMissionStore } from '../../stores/mission'

const store = useMissionStore()
const collapsed = ref(false)

const items = [
  { key: 'event-inbox', label: '事件箱', icon: '📥' },
  { key: 'chat', label: '聊天', icon: '💬' },
  { key: 'agents', label: '智能体', icon: '🤖' },
  { key: 'workflow', label: '工作流', icon: '', image: '/workflow-icon.png' },
]
</script>

<template>
  <aside class="app-sidebar" :class="{ collapsed }" aria-label="主导航">
    <div class="side-brand">
      <span class="side-logo">M</span>
      <span class="side-name">Mission</span>
      <button type="button" class="side-toggle" :title="collapsed ? '展开' : '收起'" @click="collapsed = !collapsed">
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
  </aside>
</template>

<style scoped>
.app-sidebar { width: 176px; flex: 0 0 176px; display: flex; flex-direction: column; min-height: 100vh; background: #1F2937; color: #CBD5E1; position: sticky; top: 0; height: 100vh; z-index: 10; }
.app-sidebar.collapsed { width: 48px; flex-basis: 48px; }
.app-sidebar.collapsed .side-name, .app-sidebar.collapsed .side-label { display: none; }
.side-brand { display: flex; align-items: center; gap: 10px; padding: 16px 12px; border-bottom: 1px solid rgba(148,163,184,.2); }
.side-logo { display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; border-radius: 8px; background: #6366F1; color: #fff; font-weight: 700; }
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
.side-foot { margin-top: auto; padding: 12px; font-size: 11px; color: #94A3B8; }
</style>
