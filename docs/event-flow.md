# Mission 事件处理链路

> 事件驱动主链路：入口写 `event` 表 → `event_worker` 内核认领并执行 → outbox 分派通知 → 前端事件箱展示。
> 本文基于当前代码，含定时器事件归属创建者、时间格式统一、事件箱自动刷新等改动。

## 主链路

```mermaid
flowchart TD
    subgraph 入口["① 事件入口（写 event 表）"]
        GH["GitHub Webhook<br/>sources.py:132-140"]
        W["通用 Webhook<br/>builtin_webhook.py:41"]
        T["定时器到期<br/>timer_service.py:199-224<br/>dispatch_due_timers()"]
        O["outbox event_inbox<br/>event_worker.py:489-503"]
        N["站内通知<br/>local_event.py:22<br/>status=done 直终态"]
    end

    GH --> DB[("event 表<br/>status=pending<br/>actor_ref=创建者")]
    W --> DB
    T --> DB
    O --> DB
    N --> DONE[("status=done")]

    DB --> LOOP

    subgraph 内核["② event_worker 内核（event_worker.py）"]
        LOOP["loop() 每 2s / notify 唤醒<br/>:610-635"]
        CLAIM["run_once() :95-152<br/>claim_pending_events<br/>pending → processing<br/>租约 600s，过期重置"]
        GATE["_gate() 门禁<br/>拦截"]
        MERGE["_merge_same_event()<br/>同事件合并"]
        PREP["_prepare() 规则分流<br/>选 Agent / mode / group"]
        AGENT["_invoke_agent() :302-313<br/>chat_agent.run(use_tools=False)"]
        APPROVAL["_handle_approval_request()<br/>human_gate → waiting"]
        FINISH["_finish() :371-434<br/>写 agent_run + event.status=done"]
        LOOP --> CLAIM --> GATE --> MERGE --> PREP --> AGENT
        AGENT --> APPROVAL
        AGENT --> FINISH
    end

    GATE -.拦截.-> DROP["status=dropped/blocked"]
    APPROVAL -.人工批准.-> AGENT

    FINISH --> NOTIFY["outbox: notify_delivery<br/>:402-427<br/>text 含 [mission:event_id]"]
    NOTIFY --> DISPATCH["_drain_outbox_once() :539-556<br/>dispatch() :437-536"]
    DISPATCH --> CHANNEL["钉钉 / 站内 / webhook<br/>channel_registry"]

    subgraph FRONT["③ 前端展示（EventInboxView.vue）"]
        POLL{"刷新模式<br/>auto / manual"}
        FETCH["fetchEvents()<br/>GET /api/v1/event-inbox"]
        SCOPE["actor_scope_middleware<br/>main.py:155-170<br/>按 actor_ref 隔离"]
        VIEW["事件箱列表 + 处理过程<br/>formatEmbeddedTimestamps 统一时间"]
    end
    POLL -->|auto 每 N 秒 / manual 点刷新| FETCH
    FETCH --> SCOPE --> DB
    SCOPE --> VIEW
```

## 定时器分支（与事件主线并行）

```mermaid
flowchart LR
    A["前端创建 timer<br/>AutomationView.vue<br/>due_at = toUtcStamp()"] --> B["audit_log<br/>action=timer_set<br/>actor_ref=创建者"]
    C["scheduler_loop 每 10s<br/>event_worker.py:594-607"] --> D["dispatch_due_timers()<br/>扫 next_due_at ≤ now"]
    B --> D
    D --> E["写 event: timer.fired<br/>actor_ref=创建者<br/>（方案 B）"]
    D --> F["outbox: timer_fired"]
    E --> G["事件箱可见<br/>（创建者本人）"]
    F --> H["dispatch timer_fired :458-487<br/>周期→推进 next_due_at<br/>一次性→终态"]
    H --> I["notify() 唤醒内核"]
    I --> G
```

## 关键代码锚点

| 节点 | 位置 | 说明 |
|---|---|---|
| 事件入口 | `app/api/v1/sources.py:132-140` | Webhook / GitHub 写 `event` 表 |
| 定时器派发 | `app/services/timer_service.py:199-224` | 到期写 `timer.fired` + outbox，归属创建者 |
| 内核循环 | `app/services/event_worker.py:610-635` | 2 秒轮询 + notify 唤醒 |
| 认领 | `app/repositories/event_repo.py:113-153` | `pending → processing`，600s 租约 |
| Agent 执行 | `app/services/event_worker.py:302-313` | `chat_agent.run(use_tools=False)` |
| 完成 | `app/services/event_worker.py:371-434` | `event.status=done` + 通知 |
| outbox 分派 | `app/services/event_worker.py:437-536` | 6 类 topic 统一分派 |
| 用户隔离 | `app/main.py:155-170` + `app/repositories/event_repo.py:23-30` | 按 `actor_ref` 过滤 |
| 前端刷新 | `EventInboxView.vue` | auto（5/10/15/30/60s）/ manual |

## 状态机

```
pending → processing → done
              ↓
          waiting（human_gate 等审批）→ 批准后回 processing
              ↓
          failed / dropped（门禁拦截 / 执行失败）
```

## outbox topic 清单

`event_worker.py:437-536` 的 `dispatch()` 处理以下 topic：

| topic | 处理 |
|---|---|
| `workflow_advance` | 推进聊天启动的工作流（`workflow_chat_service.advance()`） |
| `timer_fired` | 周期 timer 推进 `next_due_at`；一次性 timer 保持终态 |
| `event_inbox` | 幂等写一条 `event` 记录 |
| `event_dispatch` | 仅 `notify()` 唤醒内核 |
| `memory_dreaming` | 确定性记忆整理 |
| `notify_delivery` | 通道投递（钉钉 / 站内 / webhook） |

## 相关约定

- **用户隔离**：事件写入时的 `actor_ref` 决定可见性；timer 事件归属创建 timer 的用户（方案 B），系统级老数据回落空串保持全局可见。
- **时间格式**：全链路统一为项目标准 UTC 时间戳 `YYYY-MM-DD HH:MM:SS`（后端 `_now()` 格式）。历史 ISO 串（带 `T/.000Z`）由前端 `formatEmbeddedTimestamps()` 在展示层兜底转换。
- **幂等**：`event_id` 全局唯一（`timer:fire:{timer_id}:{due_at}` 形式），重复派发返回已存在行，不做二次处理。
