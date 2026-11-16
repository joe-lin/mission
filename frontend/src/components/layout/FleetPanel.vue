<template>
  <!-- L03 · FleetPanel（FR-09 右栏 sticky：主 Agent 状态 + 5 子 Agent 卡 + 在线数 + 事件流 C15）
       容器五态 N/A；空态一句文案，不插画不动画（design.md §3.2）。 -->
  <aside class="fleet-panel">
    <div class="panel-card">
      <div class="panel-title">执行舰队 <span class="online">在线 {{ fleet.online }} / {{ fleet.agents.length }}</span></div>

      <div class="master-card">
        <div class="master-head">
          <span class="master-orb"><svg><use href="#i-shield" /></svg></span>
          <div class="master-meta">
            <span class="master-name">主 Agent · Orchestrator</span>
            <span class="master-state">{{ fleet.master }}</span>
          </div>
        </div>
        <div class="master-stat mono">管理 {{ fleet.taskCount }} 项任务</div>
      </div>

      <ul class="agent-list">
        <li v-for="a in fleet.agents" :key="a.id" class="agent-card" :class="{ on: a.online }">
          <div class="agent-top">
            <span class="dot" :style="{ background: a.color }"></span>
            <span class="agent-name">{{ a.name }}子 Agent</span>
            <span v-if="a.online" class="live">在线</span>
          </div>
          <div class="agent-cap">{{ a.cap }}</div>
          <div class="agent-grid mono">
            <span>任务 {{ a.taskCount }}</span>
            <span>产出 {{ a.outs }}</span>
            <span>均进度 {{ a.avgPct }}%</span>
          </div>
          <div class="agent-current" :title="a.current">当前：{{ a.current }}</div>
        </li>
      </ul>
      <p v-if="fleet.taskCount === 0" class="empty">舰队暂无任务。确认计划并派发后，子 Agent 会在此显示任务与进度。</p>
    </div>

    <div class="panel-card mission-overview">
      <div class="panel-title">议题概览</div>
      <div class="mission-meta">
        <div class="row"><span class="k">当前阶段</span><span class="v">{{ store.stage }} / 5</span></div>
        <div class="row"><span class="k">已选角色</span><span class="v">{{ store.roleCount }} 位</span></div>
        <div class="row"><span class="k">保留计划</span><span class="v">{{ store.activePlan.length }} 项</span></div>
        <div class="row" v-if="store.missionId"><span class="k">后端落库</span><span class="v mono">#{{ store.missionId }} v{{ store.missionVersion }}</span></div>
      </div>
    </div>

    <EventStream />
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import EventStream from '@/components/layout/EventStream.vue'
import { useMissionStore } from '@/stores/mission.js'

const store = useMissionStore()
const fleet = computed(() => store.fleetStats)
</script>

<style scoped>
.fleet-panel {
  width: 320px;
  flex: 0 0 320px;
  align-self: flex-start;
  position: sticky;
  top: var(--sticky-top);
  padding: var(--s3);
}
.panel-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  padding: var(--s2);
  margin-bottom: var(--s3);
}
.panel-title {
  display: flex; align-items: center; justify-content: space-between;
  font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink);
  margin-bottom: var(--s2);
}
.online { font-size: var(--fs-11); font-weight: var(--fw-400); color: var(--muted); }
.master-card { background: var(--paper); border: 1px solid var(--line); border-radius: var(--r-sm); padding: var(--s2); }
.master-head { display: flex; align-items: center; gap: var(--s2); }
.master-orb {
  width: 28px; height: 28px; flex: 0 0 auto;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--accent-wash); color: var(--accent-strong); border-radius: var(--r-sm);
}
.master-orb svg { width: 16px; height: 16px; }
.master-meta { display: flex; flex-direction: column; line-height: 1.3; }
.master-name { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink); }
.master-state { font-size: var(--fs-11); color: var(--muted); }
.master-stat { font-size: var(--fs-11); color: var(--ink-soft); margin-top: var(--s1); }
.agent-list { list-style: none; margin: var(--s2) 0 0; padding: 0; display: flex; flex-direction: column; gap: var(--s1); }
.agent-card { border: 1px solid var(--line); border-radius: var(--r-sm); padding: var(--s1) var(--s2); }
.agent-card.on { border-color: var(--ok-line); background: var(--ok-bg); }
.agent-top { display: flex; align-items: center; gap: var(--s1); }
.dot { width: 8px; height: 8px; border-radius: var(--r-full); flex: 0 0 auto; }
.agent-name { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink); }
.live { margin-left: auto; font-size: var(--fs-10); color: var(--ok); }
.agent-cap { font-size: var(--fs-11); color: var(--muted); margin-top: 2px; }
.agent-grid { display: flex; gap: var(--s2); flex-wrap: wrap; font-size: var(--fs-10); color: var(--ink-soft); margin-top: var(--s1); }
.agent-current {
  font-size: var(--fs-10); color: var(--muted); margin-top: 2px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mission-meta .row { display: flex; justify-content: space-between; font-size: var(--fs-12); padding: var(--s1) 0; }
.mission-meta .k { color: var(--muted); }
.mission-meta .v { color: var(--ink); font-weight: var(--fw-600); }
.empty { font-size: var(--fs-12); color: var(--muted); line-height: 1.7; margin-top: var(--s2); }
</style>
