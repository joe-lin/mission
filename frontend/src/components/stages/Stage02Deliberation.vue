<template>
  <!-- L07 · Stage02Deliberation（FR-03；容器五态 N/A，交互委托 C01）
       D4：发言与共识来自 store getter（动态议事优先，离线 / 失败回落 fixtures 逐字基线）；
       「编译为执行计划」→ dispatch('compile') 解锁 Stage 03。 -->
  <section class="stage" aria-labelledby="s2-title">
    <header class="stage-head">
      <h1 id="s2-title" class="stage-title serif">专家议事</h1>
      <p class="stage-sub">多角色圆桌讨论，收敛为可执行的共识。</p>
    </header>

    <div class="discuss-card">
      <div class="card-title">
        圆桌发言
        <span class="count">{{ discussion.length }} 条 · {{ consensus.meta.roles }} 位角色参与</span>
      </div>
      <!-- D4 loading 标识：醒目状态块（spinner + 进度），生成期间用户无需刷新页面 -->
      <div v-if="store.deliberationStatus === 'loading'" class="loading-box" role="status" aria-live="polite">
        <span class="spinner" aria-hidden="true"></span>
        <span class="loading-tx">
          正在逐角色调用真实接口生成议事（{{ progressText }}），通常需要数分钟；完成后本页自动更新，无需刷新。
        </span>
      </div>
      <p v-else-if="store.deliberationSource === 'dynamic'" class="hint">
        本轮发言与共识由服务端逐角色调用真实接口生成；发言时间为各次真实调用的完成时刻（含日期，已按本机时区显示），离线基线保持不变。
      </p>
      <p v-if="store.deliberationError" class="hint">
        动态议事回落离线基线：{{ store.deliberationError }}
      </p>
      <ul class="speech-list">
        <li v-for="(d, i) in discussion" :key="i" class="speech">
          <div class="speech-side">
            <span class="tm mono">{{ d.at ? formatGeneratedAt(d.at, 'time') : d.tm }}</span>
            <span class="avatar" :style="{ background: roleColor(d.role) }">{{ roleName(d.role).charAt(0) }}</span>
          </div>
          <div class="speech-body">
            <div class="speech-top">
              <span class="who">{{ roleName(d.role) }}</span>
              <span v-if="d.at" class="at mono">{{ formatGeneratedAt(d.at) }}</span>
              <StatusBadge :kind="stanceKind(d.stance)" :label="stanceLabel(d.stance)" />
            </div>
            <p class="tx">{{ d.tx }}</p>
          </div>
        </li>
      </ul>
    </div>

    <div class="consensus-card">
      <div class="card-title">
        <svg class="mini"><use href="#i-flag" /></svg>收敛共识
      </div>
      <blockquote class="consensus-tx serif">{{ consensus.tx }}</blockquote>
      <div class="consensus-meta">
        <span><svg class="mini"><use href="#i-users" /></svg>参与 {{ consensus.meta.roles }} 位角色</span>
        <span><svg class="mini"><use href="#i-check" /></svg>共识度 {{ consensus.meta.degree }}</span>
        <span><svg class="mini"><use href="#i-refresh" /></svg>{{ consensus.meta.rounds }} 轮收敛</span>
      </div>
    </div>

    <div class="action-row">
      <AppButton
        variant="accent"
        :disabled="store.verified || store.deliberationPending"
        @click="store.dispatch('compile')"
      >
        编译为执行计划
      </AppButton>
      <span class="hint">将共识编译为带依赖与验收标准的计划契约（项数由议题与共识决定）。</span>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import { useMissionStore } from '@/stores/mission.js'
import { roleName, roleColor } from '@/domain/registry.js'
import { stanceLabel, STANCE_META } from '@/domain/engine.js'
import { formatGeneratedAt } from '@/domain/format.js'

const store = useMissionStore()
// D4 响应性：getter 必须经 computed 透传。此前 `const discussion = store.discussion`
// 把取值固化在挂载瞬间，loading 完成切 dynamic 后页面不更新，只能手动刷新。
const discussion = computed(() => store.discussion)
const consensus = computed(() => store.consensus)
const stanceKind = (id) => (STANCE_META[id] || { kind: 'info' }).kind
const progressText = computed(() => {
  const p = store.deliberationProgress
  return p && p.total ? `已完成 ${p.done}/${p.total} 次调用` : '请稍候'
})
</script>

<style scoped>
.stage { max-width: 760px; }
.stage-head { margin-bottom: var(--s4); }
.stage-title { font-size: var(--fs-25); font-weight: var(--fw-800); color: var(--ink); }
.stage-sub { margin-top: var(--s2); font-size: var(--fs-13); color: var(--muted); }
.discuss-card, .consensus-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-sm);
  padding: var(--s4);
  margin-bottom: var(--s4);
}
.card-title {
  display: flex; align-items: center; gap: var(--s2);
  font-size: var(--fs-13); font-weight: var(--fw-700); color: var(--ink);
  margin-bottom: var(--s3);
}
.count { margin-left: auto; font-size: var(--fs-11); font-weight: var(--fw-400); color: var(--muted); }
.mini { width: 14px; height: 14px; }
.speech-list { list-style: none; margin: 0; padding: 0; }
.speech {
  display: flex; gap: var(--s3);
  padding: var(--s3) 0;
  border-bottom: 1px dashed var(--line);
}
.speech:first-child { padding-top: 0; }
.speech:last-child { border-bottom: none; padding-bottom: 0; }
.speech-side { flex: 0 0 auto; display: flex; flex-direction: column; align-items: center; gap: var(--s1); }
.tm { font-size: var(--fs-11); color: var(--muted); }
.at { font-size: var(--fs-11); font-weight: var(--fw-400); color: var(--muted); white-space: nowrap; }
.avatar {
  width: 30px; height: 30px; border-radius: var(--r-full);
  display: inline-flex; align-items: center; justify-content: center;
  color: var(--surface); font-size: var(--fs-12); font-weight: var(--fw-700);
}
.speech-body { flex: 1 1 auto; min-width: 0; }
.speech-top { display: flex; align-items: center; gap: var(--s2); margin-bottom: var(--s1); }
.who { font-size: var(--fs-12); font-weight: var(--fw-700); color: var(--ink); }
.tx { font-size: var(--fs-13); color: var(--ink-soft); line-height: 1.75; }
.consensus-card { border-left: 3px solid var(--accent-strong); }
.consensus-tx {
  font-size: var(--fs-14); line-height: 1.9; color: var(--ink);
  margin: 0; padding: var(--s2) 0 var(--s3);
}
.consensus-meta {
  display: flex; flex-wrap: wrap; gap: var(--s4);
  font-size: var(--fs-11); color: var(--muted);
  border-top: 1px solid var(--line); padding-top: var(--s3);
}
.consensus-meta span { display: inline-flex; align-items: center; gap: var(--s1); }
.action-row { display: flex; align-items: center; gap: var(--s3); flex-wrap: wrap; }
.hint { font-size: var(--fs-11); color: var(--muted); }
.loading-box {
  display: flex; align-items: center; gap: var(--s3);
  background: var(--surface); border: 1px solid var(--line);
  border-left: 3px solid var(--accent-strong);
  border-radius: var(--r-md);
  padding: var(--s3); margin-bottom: var(--s3);
}
.spinner {
  flex: 0 0 auto;
  width: 16px; height: 16px;
  border: 2px solid var(--line);
  border-top-color: var(--accent-strong);
  border-radius: var(--r-full);
  animation: delib-spin 0.8s linear infinite;
}
@keyframes delib-spin { to { transform: rotate(360deg); } }
.loading-tx { font-size: var(--fs-13); color: var(--ink-soft); line-height: 1.7; }
@media (max-width: 640px) {
  .consensus-meta { gap: var(--s2); flex-direction: column; }
}
</style>
