<script setup>
import { computed, onMounted } from 'vue'
import { useMissionStore } from './stores/mission'
import AppSidebar from './components/layout/AppSidebar.vue'
import SvgSymbols from './components/common/SvgSymbols.vue'
import ToastHost from './components/common/ToastHost.vue'
import EventInboxView from './components/eventinbox/EventInboxView.vue'
import ChatHub from './components/chat/ChatHub.vue'
import AgentDiscover from './components/agents/AgentDiscover.vue'
import ConnectorView from './components/connectors/ConnectorView.vue'
import WorkflowView from './components/workflow/WorkflowView.vue'
import AutomationView from './components/automation/AutomationView.vue'

const store = useMissionStore()
const views = {
  'event-inbox': EventInboxView,
  'chat': ChatHub,
  'agents': AgentDiscover,
  'teams': AgentDiscover,
  'skills': AgentDiscover,
  'tools': AgentDiscover,
  'connectors': ConnectorView,
  'workflow': WorkflowView,
  'automation': AutomationView,
}
const currentView = computed(() => views[store.topView] || EventInboxView)
const currentProps = computed(() => ['teams', 'skills', 'tools'].includes(store.topView) ? { mode: store.topView } : {})

onMounted(() => {
  store.loadAuthUser()
  store.fetchEvents()
  store.fetchRules()
  store.loadCatalogs()
  store.loadAgentAdapters()
  store.loadWorkflows()
})
</script>

<template>
  <div class="app">
    <SvgSymbols />
    <ToastHost />
    <div class="app-body">
      <AppSidebar />
      <main class="app-main">
        <component :is="currentView" v-bind="currentProps" />
      </main>
    </div>
  </div>
</template>

<style>
* { box-sizing: border-box; }
body { margin: 0; font-family: var(--font, system-ui, sans-serif); background: var(--bg, #F8FAFC); color: var(--ink, #0F172A); }
.app-body { display: flex; min-height: 100vh; }
.app-main { flex: 1 1 auto; min-width: 0; }
.mono { font-family: ui-monospace, monospace; }
.app-toast { position: fixed; right: 20px; bottom: 20px; padding: 10px 16px; border-radius: 8px; background: #1E293B; color: #fff; font-size: 13px; z-index: 9999; box-shadow: 0 8px 24px rgba(0,0,0,.2); }
.app-toast.toast-error { background: #B91C1C; }
.app-toast.toast-success { background: #15803D; }
</style>
