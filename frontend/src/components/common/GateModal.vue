<template>
  <!-- C13 · GateModal（design.md §3.1/§7；FR-06 / FR-12 / FR-13）
       遮罩 --scrim；5 行影响信息移动端不折叠（R10）；焦点困在弹层内、
       Escape 关闭触发「审批取消·待重新授权」恢复态；R6：授权按钮不默认高亮、
       不自动聚焦（焦点移入弹层容器，而非「授权执行」）。 -->
  <Teleport to="body">
    <div v-if="open" class="scrim" @click.self="onCancel">
      <div
        ref="dialogEl"
        class="gate-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="gate-title"
        tabindex="-1"
        @keydown="onKeydown"
      >
        <header class="gate-head">
          <div class="head-icon"><svg><use href="#i-shield" /></svg></div>
          <div>
            <div class="gate-kicker mono">GATE 2 · 副作用审批</div>
            <h2 id="gate-title" class="gate-title serif">发布落地页需人工授权</h2>
          </div>
          <button class="close-x" aria-label="取消审批" @click="onCancel">
            <svg><use href="#i-close" /></svg>
          </button>
        </header>

        <p class="gate-desc">以下动作会产生<strong>对外副作用</strong>，须由你显式授权后才能执行。可拒绝并转人工。</p>

        <dl class="impact-list">
          <div class="impact-row">
            <dt>任务</dt>
            <dd>{{ impact?.task || '—' }}</dd>
          </div>
          <div class="impact-row">
            <dt>权限级别</dt>
            <dd>
              <StatusBadge kind="bad" :label="impact?.level || '外部副作用'" />
              <span class="impact-hint">{{ impact?.levelHint }}</span>
            </dd>
          </div>
          <div class="impact-row">
            <dt>影响范围</dt>
            <dd>{{ impact?.scope || '—' }}</dd>
          </div>
          <div class="impact-row">
            <dt>验收标准</dt>
            <dd>{{ impact?.dod || '—' }}</dd>
          </div>
          <div class="impact-row">
            <dt>依赖状态</dt>
            <dd class="mono">{{ impact?.depsText || '—' }}</dd>
          </div>
          <div class="impact-row">
            <dt>审计编号</dt>
            <dd class="mono">{{ audit?.id || '—' }}</dd>
          </div>
        </dl>

        <!-- F04 · Tier B：决策轨迹（append-only；B10 ADR §3 第 1 条「历史行不改」）。
             仅接线后有 history 才渲染；audit=null 或旧单对象保持原「—」空态。 -->
        <section v-if="audit?.history?.length" class="gate-audit" aria-label="授权决策轨迹">
          <h3 class="audit-title serif">决策轨迹 · {{ audit.history.length }} 条（只追加）</h3>
          <ol class="audit-list">
            <li v-for="h in audit.history" :key="h.id" class="audit-item">
              <span class="mono audit-id">#{{ h.id }}</span>
              <span class="audit-decision" :data-decision="h.decision">
                {{ DECISION_LABEL[h.decision] || h.decision }}
              </span>
              <span class="mono audit-time">{{ h.decidedAt }}</span>
              <span v-if="h.actor" class="audit-actor">{{ h.actor }}</span>
              <span v-if="h.reason" class="audit-reason">{{ h.reason }}</span>
            </li>
          </ol>
        </section>

        <p v-if="gateDone" class="gate-revoked-note">
          该副作用已授权；撤销后将退回「待授权」状态，可重新提请。
        </p>
        <footer class="gate-foot">
          <template v-if="gateDone">
            <AppButton variant="ghost" @click="onRevoke">撤销授权</AppButton>
            <AppButton variant="ghost" @click="onCancel">关闭</AppButton>
          </template>
          <template v-else>
            <AppButton variant="ghost" @click="onReject">拒绝并转人工</AppButton>
            <AppButton variant="primary" @click="onApprove">授权执行</AppButton>
          </template>
        </footer>
        <p class="gate-footnote">按 Esc 取消审批（动作保持「待授权」，可重新提请）。</p>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { ref, watch, nextTick, onBeforeUnmount } from 'vue'
import AppButton from '@/components/common/AppButton.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  impact: { type: Object, default: null },
  task: { type: Object, default: null },
  // F04：审计记录（B09 读端点已接；null 显示「—」空态，history 存在时渲染决策轨迹）
  audit: { type: Object, default: null },
  gateDone: { type: Boolean, default: false }, // F04：已授权后弹层可展示撤销入口
  focusSeq: { type: Number, default: 0 } // store.gateFocusSeq 变化时把焦点移入弹层
})
const emit = defineEmits(['approve', 'reject', 'cancel', 'revoke'])

// Gate 2 五态决策的展示文案（与后端 decision 取值一致，不参与状态判断）。
const DECISION_LABEL = {
  approved: '已授权',
  rejected: '已拒绝并转人工',
  cancelled: '已取消（待重新授权）',
  reopened: '已重新提请',
  revoked: '已撤销'
}

const dialogEl = ref(null)
let lastActive = null

function focusIn() {
  // 焦点移入弹层容器（R6：不自动聚焦「授权执行」，避免诱导）
  nextTick(() => dialogEl.value?.focus())
}

function onKeydown(e) {
  // Escape 只在这一处处理：焦点已困在弹层内，事件必然可达。
  // 不再挂 document 全局监听，避免冒泡导致 cancel 触发两次、写出两条重复日志。
  if (e.key === 'Escape') {
    e.preventDefault()
    emit('cancel')
    return
  }
  if (e.key !== 'Tab' || !dialogEl.value) return
  // 焦点困在弹层内（FR-12 / R7）
  const focusables = dialogEl.value.querySelectorAll(
    'button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
  )
  if (!focusables.length) return
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault(); last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault(); first.focus()
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      lastActive = document.activeElement
      document.body.style.overflow = 'hidden'
      focusIn()
    } else {
      document.body.style.overflow = ''
      if (lastActive && typeof lastActive.focus === 'function') lastActive.focus()
      lastActive = null
    }
  }
)

// 焦点令牌变化（含 reopen-gate 再次打开）时重新聚焦；打开期间不重复抢焦点
watch(() => props.focusSeq, () => { if (props.open) focusIn() })

onBeforeUnmount(() => {
  document.body.style.overflow = ''
})

const onApprove = () => emit('approve')
const onReject = () => emit('reject')
const onCancel = () => emit('cancel')
const onRevoke = () => emit('revoke')
</script>

<style scoped>
.scrim {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: var(--scrim);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--s4);
}
.gate-modal {
  width: min(460px, 100%);
  max-height: 90vh;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--sh-lg);
  padding: var(--s5);
}
.gate-modal:focus { outline: none; }
.gate-head {
  display: flex;
  align-items: flex-start;
  gap: var(--s3);
}
.head-icon {
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bad-bg);
  color: var(--bad);
  border-radius: var(--r-sm);
}
.head-icon svg { width: 20px; height: 20px; }
.gate-kicker {
  font-size: var(--fs-10);
  color: var(--bad);
  letter-spacing: 0.06em;
}
.gate-title {
  font-size: var(--fs-19);
  font-weight: var(--fw-800);
  color: var(--ink);
  margin-top: 2px;
}
.close-x {
  margin-left: auto;
  flex: 0 0 auto;
  width: 26px;
  height: 26px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: none;
  border-radius: var(--r-sm);
  color: var(--muted);
  cursor: pointer;
}
.close-x:hover { background: var(--paper-2); color: var(--ink); }
.close-x svg { width: 16px; height: 16px; }
.gate-desc {
  font-size: var(--fs-12);
  color: var(--ink-soft);
  line-height: 1.7;
  margin: var(--s3) 0 var(--s4);
}
.gate-desc strong { color: var(--bad); font-weight: var(--fw-700); }
.impact-list {
  margin: 0;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}
.impact-row {
  display: grid;
  grid-template-columns: 84px 1fr;
  gap: var(--s3);
  padding: var(--s2) var(--s3);
  border-bottom: 1px solid var(--line);
  font-size: var(--fs-12);
  align-items: center;
}
.impact-row:last-child { border-bottom: none; }
.impact-row dt { color: var(--muted); }
.impact-row dd { margin: 0; color: var(--ink); line-height: 1.6; }
.impact-hint { display: block; font-size: var(--fs-11); color: var(--muted); margin-top: 2px; }
.gate-foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--s2);
  margin-top: var(--s4);
}
.gate-footnote {
  font-size: var(--fs-11);
  color: var(--muted);
  margin-top: var(--s3);
  text-align: right;
}
.gate-revoked-note {
  font-size: var(--fs-11);
  color: var(--ok);
  background: var(--ok-bg);
  border: 1px solid var(--ok-line);
  border-radius: var(--r-sm);
  padding: var(--s2) var(--s3);
  margin: 0 0 var(--s3);
  line-height: 1.6;
}
/* F04 · Tier B：决策轨迹（只追加，按 decided_at 顺序） */
.gate-audit {
  margin-top: var(--s4);
  padding-top: var(--s3);
  border-top: 1px solid var(--line);
}
.audit-title {
  font-size: var(--fs-11);
  font-weight: var(--fw-700);
  color: var(--ink-soft);
  margin: 0 0 var(--s2);
}
.audit-list { list-style: none; margin: 0; padding: 0; }
.audit-item {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s2);
  padding: var(--s2) 0;
  border-bottom: 1px solid var(--line);
  font-size: var(--fs-11);
  line-height: 1.6;
}
.audit-item:last-child { border-bottom: none; }
.audit-id, .audit-time, .audit-actor, .audit-reason { color: var(--muted); }
.audit-decision { color: var(--ink); font-weight: var(--fw-700); }
.audit-decision[data-decision='rejected'],
.audit-decision[data-decision='revoked'] { color: var(--bad); }
@media (max-width: 640px) {
  .gate-foot { flex-direction: column-reverse; }
  .gate-foot :deep(.app-btn) { width: 100%; }
  .impact-row { grid-template-columns: 1fr; gap: 2px; } /* 整行显示，不折叠（R10） */
}
</style>
