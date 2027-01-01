"""钉钉 Stream 双向通道（Phase 2）。

设计边界：
- SDK（dingtalk-stream）惰性 import，缺失时 start() 返回 None，不阻断服务启动；
- SDK 回调可能在线程里触发，统一用 run_coroutine_threadsafe 投递到后端 event loop；
- 入站先过 allowlist（app_config 覆盖 env 初始值），空名单 = 拒绝全部；
- 路由：allow/deny + [mission:N] → Gate 决策；其余文本 → agent 对话；
- 回复走 sessionWebhook（会话一次性地址）或配置的 webhook，复用 dingtalk 通道适配器；
- sessionWebhook 持久化到 app_config（append-only），零新增表。

凭据与总开关只在 settings(env)，不落库；allowlist 变更留痕在 app_config。
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import settings
from models import AsyncSessionFactory

logger = logging.getLogger("mission.dingtalk_stream")

# 跨进程状态共享：worker 进程把连接状态心跳写入 service_heartbeat，
# API 主进程从同一张表读取；心跳不进 audit_log，避免污染 append-only 审计链。
STATUS_TARGET_ID = "dingtalk_stream_status"
STATUS_HEARTBEAT_S = 30          # worker 心跳间隔（秒）
STATUS_STALE_S = 90              # 超过该时长无心跳视为离线（3 个心跳周期）

# [mission:xxx] token：完成通知带上事件号，用户回追问/allow/deny 即可接续。
_MISSION_TOKEN = re.compile(r"\[mission:([A-Za-z0-9_.:-]+)\]")
# 去 token 后按整词匹配（兼容中英文，不依赖 \b 对中文的判定）。
def _decision_of(text: str) -> str:
    clean = _MISSION_TOKEN.sub("", str(text or "")).strip().lower()
    words = re.split(r"[\s，,。.!！]+", clean)
    if any(w in ("allow", "approve", "同意", "批准") for w in words):
        return "approved"
    if any(w in ("deny", "reject", "拒绝", "否决") for w in words):
        return "rejected"
    return ""


# 追问：[mission:N]+追问 <文本>（也兼容 "追问：" / "followup:"）。
_FOLLOWUP_PREFIX = re.compile(r"^\s*(?:\+|)?(?:追问|followup|follow-up)\s*[:：]?\s*", re.IGNORECASE)


def _followup_of(text: str) -> str:
    """从带 [mission:N] 的入站文本里提取追问正文；非追问返回空串。"""
    clean = _MISSION_TOKEN.sub("", str(text or "")).strip()
    return _FOLLOWUP_PREFIX.sub("", clean).strip() if _FOLLOWUP_PREFIX.match(clean) else ""


@dataclass
class InboundEvent:
    """钉钉入站消息的通道无关归一结构。"""
    text: str
    chat_id: str
    user_id: str
    user_name: str
    message_id: str
    session_webhook: str
    mentions_me: bool = False
    chat_title: str = ""   # 群名；单聊通常为空
    chat_type: str = ""    # 1=单聊 2=群聊（钉钉 conversationType）


class DingtalkStreamClient:
    """钉钉 Stream 客户端；生命周期照 event_worker.start/stop 范式。"""

    def __init__(self) -> None:
        self._client: Any = None
        self._handler: Any = None
        self._task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._closing = False
        self._state = "idle"
        self._last_error = ""
        self._inbound_count = 0
        self._last_inbound_at: float | None = None
        self._last_chat_id = ""

    async def publish_status(self) -> None:
        """把当前状态快照写入 service_heartbeat，供 API 主进程读取真实在线状态。

        write 失败仅降级为 debug 日志，绝不影响 Stream 主链路。
        """
        from app.repositories import heartbeat_repo
        from models import AsyncSessionFactory

        snap = dict(self.status)
        snap["published_at"] = time.time()
        try:
            async with AsyncSessionFactory() as s:
                await heartbeat_repo.upsert_heartbeat(
                    s, STATUS_TARGET_ID,
                    {"action": "status", **snap},
                    actor_ref="dingtalk-stream",
                )
                await s.commit()
        except Exception as exc:  # noqa: BLE001 - 状态发布失败不影响连接
            logger.debug("dingtalk status publish failed: %s", exc)

    async def _heartbeat_loop(self) -> None:
        """周期性发布心跳；worker 崩溃/退出后心跳停止，API 据新鲜度判定离线。"""
        while not self._closing:
            await self.publish_status()
            try:
                await asyncio.sleep(STATUS_HEARTBEAT_S)
            except asyncio.CancelledError:
                break

    @property
    def status(self) -> dict[str, Any]:
        return {
            "state": self._state,
            "task": (self._task.get_name() if self._task else None),
            "running": bool(self._task and not self._task.done()),
            "inbound_count": self._inbound_count,
            "last_inbound_at": self._last_inbound_at,
            "last_chat_id": self._last_chat_id,
            "client_id_prefix": (settings.dingtalk_client_id or "")[:8] or None,
            "last_error": self._last_error or None,
        }

    def start(self) -> asyncio.Task | None:
        """启动 Stream 任务；SDK 缺失/凭据不全/总开关关闭时安全返回 None。"""
        if not getattr(settings, "dingtalk_stream_enabled", False):
            return None
        if not settings.dingtalk_client_id or not settings.dingtalk_client_secret:
            logger.warning("dingtalk stream disabled: missing client_id/client_secret")
            return None
        try:
            import dingtalk_stream  # noqa: F401 - 存在性检查
        except ImportError:
            logger.warning("dingtalk-stream SDK not installed; stream disabled")
            return None
        self._loop = asyncio.get_running_loop()
        self._closing = False
        self._state = "connecting"
        self._task = asyncio.create_task(self._run(), name="mission-dingtalk-stream")
        self._heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(), name="mission-dingtalk-heartbeat"
        )
        return self._task

    async def stop(self, task: asyncio.Task | None = None, *, timeout_s: float = 1.0) -> None:
        """停止 Stream 任务并关闭 SDK 连接（超时兜底，防止 reload 卡死）。

        超时默认 1 秒：SDK 吞 CancelledError 后内部重连时无需久等，
        缩短 reload 的 shutdown 停顿，也减少无意义日志窗口。
        """
        self._closing = True
        self._state = "stopping"
        if self._heartbeat_task is not None:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None
        target = task or self._task
        try:
            if self._client is not None and hasattr(self._client, "close"):
                self._client.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("dingtalk stream close failed: %s", exc)
        if target is not None:
            target.cancel()
            try:
                # 部分 SDK 在 cancel 后仍内部重连、吞掉 CancelledError：
                # 必须有超时兜底，否则 reload / shutdown 会永久卡在 Waiting for shutdown。
                await asyncio.wait_for(target, timeout=timeout_s)
            except asyncio.CancelledError:
                pass
            except asyncio.TimeoutError:
                # 已知的 SDK 行为（cancel 后内部重连），非真实故障，降级为 info 避免刷屏。
                logger.info("dingtalk stream stop waited %ss; forcing shutdown", timeout_s)
        self._state = "stopped"
        await self.publish_status()

    async def _run(self) -> None:
        """跑 SDK 长连接：兼容 start() 为 coroutine 或同步阻塞两种形态。

        dingtalk-stream 不同版本的 start 可能是 async def（coroutine）或普通阻塞函数。
        对 coroutine 直接 await；对同步函数才放线程池，避免
        "coroutines cannot be used with run_in_executor()" 错误。
        """
        try:
            import dingtalk_stream

            def make_handler_class():
                outer = self

                class Handler(dingtalk_stream.ChatbotHandler):
                    async def process(self, callback: Any):
                        return outer._on_callback(callback, dingtalk_stream)

                return Handler

            credential = dingtalk_stream.Credential(
                settings.dingtalk_client_id, settings.dingtalk_client_secret
            )
            client = dingtalk_stream.DingTalkStreamClient(credential)
            client.register_callback_handler(
                dingtalk_stream.chatbot.ChatbotMessage.TOPIC, make_handler_class()()
            )
            self._client = client
            self._state = "connected"
            await self.publish_status()  # 立即发布 connected，无需等心跳周期
            import inspect
            if inspect.iscoroutinefunction(client.start):
                await client.start()  # async SDK：在 event loop 里直接跑
            else:
                # 同步阻塞 SDK：放线程池，不占 event loop。
                await asyncio.get_running_loop().run_in_executor(None, client.start)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            self._state = "error"
            self._last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("dingtalk stream exited: %s", self._last_error)
            await self.publish_status()

    def _on_callback(self, callback: Any, sdk: Any) -> Any:
        """SDK 线程回调：归一化消息、allowlist、投递到后端 loop；始终 ack。"""
        try:
            data = getattr(callback, "data", {}) or {}
            msg = sdk.ChatbotMessage.from_dict(data)
            raw = str(getattr(getattr(msg, "text", None), "content", "") or "").strip()
            event = InboundEvent(
                text=raw,
                chat_id=str(getattr(msg, "conversation_id", "") or ""),
                user_id=str(getattr(msg, "sender_staff_id", "") or getattr(msg, "sender_nick", "") or ""),
                user_name=str(getattr(msg, "sender_nick", "") or ""),
                message_id=str(getattr(msg, "message_id", "") or ""),
                session_webhook=str(getattr(msg, "session_webhook", "") or ""),
                mentions_me=bool(getattr(msg, "is_in_at_list", False)),
                chat_title=str(getattr(msg, "conversation_title", "") or ""),
                chat_type=str(getattr(msg, "conversation_type", "") or ""),
            )
            self._inbound_count += 1
            self._last_inbound_at = time.time()
            self._last_chat_id = event.chat_id
            loop = self._loop
            if loop is not None and not self._closing:
                asyncio.run_coroutine_threadsafe(self._handle(event), loop)
            else:
                logger.warning("dingtalk stream has no loop; inbound dropped")
        except Exception as exc:  # noqa: BLE001
            logger.warning("dingtalk callback parse failed: %s", exc)
        return getattr(sdk.AckMessage, "STATUS_OK", "OK"), "OK"

    async def _is_authorized(self, event: InboundEvent) -> bool:
        """allowlist 检查：user_id 或 chat_id 命中即可；空名单全部拒绝。"""
        from app.repositories import chat_repo
        async with AsyncSessionFactory() as session:
            cfg = await chat_repo.get_dingtalk_allowlist(session)
        allow_all = cfg.get("allow_all") or settings.dingtalk_allow_all_users
        if allow_all:
            return True
        users = set(cfg.get("user_ids") or ()) or set(settings.dingtalk_allowed_users or ())
        chats = set(cfg.get("chat_ids") or ())
        # 两者都空 = 未配置白名单 = 拒绝全部（fail closed）
        if not users and not chats:
            return False
        return event.user_id in users or event.chat_id in chats

    async def _handle(self, event: InboundEvent) -> None:
        """入站处理主流程：allowlist → 路由 → 回复。"""
        if not event.text:
            return
        if not await self._is_authorized(event):
            logger.warning("dingtalk inbound denied by allowlist: user=%s chat=%s", event.user_id, event.chat_id)
            return
        if event.session_webhook:
            from app.repositories import chat_repo
            async with AsyncSessionFactory() as s:
                await chat_repo.save_dingtalk_session_webhook(
                    s, event.chat_id, event.session_webhook,
                    meta={
                        "title": event.chat_title,
                        "chat_type": event.chat_type,
                        "last_sender": event.user_name,
                        "last_text": event.text[:80],
                    },
                    actor_ref="dingtalk-stream", request_id=event.message_id,
                )

        request_id = event.message_id or f"dt-{int(time.time() * 1000)}"
        # 借本次入站拿到的一次性 sessionWebhook，补发此前因 session 过期未送达的 ask 问句。
        await self._replay_pending_ask(event, request_id)
        # 入站处理在 worker 链路执行，没有 HTTP 中间件绑定的 Principal；
        # 不绑定则 manifest 门禁在 fail-closed 下拒绝全部工具调用
        #（表现为「web 检索工具未获得授权」）。scope 按 permissions.yaml
        # 的对话工具需求授予（tool:call / workflow:dry_run），不含敏感 scope。
        p_token = self._bind_worker_principal()
        try:
            reply = await self._route(event, request_id)
        finally:
            from app.core.principal import principal_scope
            principal_scope.reset(p_token)
        if reply:
            await self._reply(event, reply, request_id)

    @staticmethod
    def _bind_worker_principal():
        """为 dingtalk 入站链路绑定 sys worker Principal（范式同 event_worker）。"""
        from app.core.principal import Principal, principal_scope

        principal = Principal(
            kind="sys", id="dingtalk-worker", actor_ref="sys:dingtalk-worker",
            scopes=frozenset({"tool:call", "workflow:dry_run"}),
        )
        return principal_scope.bind(principal)

    async def _replay_pending_ask(self, event: InboundEvent, request_id: str) -> None:
        """最近一条 ask 若尚未成功通知，用当前会话地址补发一次（幂等）。"""
        if not event.session_webhook:
            return
        if re.search(r"\[ask-[A-Za-z0-9_-]+\]", event.text):
            return  # 用户已在回答 ask，无需补发问句
        from datetime import datetime, timezone

        from app.channels.base import ChannelMessage
        from app.channels.dingtalk import channel as dingtalk_channel
        from app.repositories import ask_repo, audit_repo
        from models.audit_log import AuditLog
        from sqlalchemy import select

        async with AsyncSessionFactory() as session:
            pending = await ask_repo.latest_pending(session)
            if not pending:
                return
            ask_id = str(pending.get("ask_id") or "")
            already = (await session.execute(
                select(AuditLog.id).where(
                    AuditLog.target_type == "event_ask",
                    AuditLog.action == "event_ask_notified",
                    AuditLog.target_id == ask_id,
                ).limit(1)
            )).scalars().first()
            if already:
                return
            text = (
                f"### 需要你确认\n{pending.get('ask') or ''}\n\n"
                f"事件：{pending.get('type') or ''} · {pending.get('subject') or ''}\n"
                f"请在钉钉直接回复具体内容（例如：补 utils.py 的 3 个公共函数）。\n"
                f"回复标识：`[{ask_id}]`"
            )
            result = await dingtalk_channel.send(
                ChannelMessage(text=text, title="Mission 需要澄清"),
                options={"webhook": event.session_webhook},
                session=session, actor_ref="dingtalk-stream", request_id=request_id,
            )
            if result.delivered:
                now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                await audit_repo.insert_audit(session, {
                    "event_id": pending.get("event_id"),
                    "action": "event_ask_notified",
                    "target_type": "event_ask", "target_id": ask_id,
                    "occurred_at": now, "before_json": "{}",
                    "after_json": json.dumps({"ask_id": ask_id, "notified_at": now}, ensure_ascii=False),
                    "actor_ref": "dingtalk-stream", "request_id": request_id,
                })
                await session.commit()

    async def _route(self, event: InboundEvent, request_id: str) -> str:
        """路由：ask 回答 > allow/deny Gate > inbox 回灌 > agent 对话。"""
        # 需澄清回答：带 [ask-xxx] token 时精确匹配；否则兜底匹配最近一条 pending ask。
        ask_match = re.search(r"\[(ask-[A-Za-z0-9_-]+)\]", event.text)
        if ask_match:
            return await self._answer_ask(ask_match.group(1), event.text, request_id)
        token = _MISSION_TOKEN.search(event.text)
        followup = _followup_of(event.text)
        if token and followup:
            return await self._followup(token.group(1), followup, event, request_id)
        if token and _decision_of(event.text):
            return await self._decide_gate(token.group(1), event.text, request_id)
        if str(getattr(settings, "dingtalk_stream_mode", "chat")) == "inbox":
            return await self._route_inbox(event, request_id)
        binding = await self._binding_for(event)
        if binding is not None:
            return await self._route_bound(event, binding, request_id)
        return await self._route_chat(event, request_id)

    async def _binding_for(self, event: InboundEvent) -> dict | None:
        """按钉钉 conversationId 反查前端 chat session 绑定；无主绑定不代持身份。"""
        from app.repositories import chat_repo

        async with AsyncSessionFactory() as s:
            binding = await chat_repo.get_dingtalk_chat_binding_by_conversation(
                s, event.chat_id
            )
        if binding is None or not binding.get("owner_ref") or not binding.get("session_id"):
            return None
        return binding

    async def _route_bound(
        self, event: InboundEvent, binding: dict, request_id: str,
    ) -> str:
        """已绑定会话的入站：relay 仅落聊天窗口；assist 额外触发 Agent 并由 _reply 回帖钉钉。"""
        from app.schemas.agent_catalog import AgentChatIn
        from app.services import agent_chat_service, chat_core

        sid = str(binding["session_id"])
        owner = str(binding["owner_ref"])
        mode = str(binding.get("mode") or "relay")
        async with AsyncSessionFactory() as session:
            if mode != "assist":
                # 监控信息只汇聚到绑定的聊天窗口，不自动调用 LLM、不回帖钉钉（避免刷屏）。
                await chat_core.record_user_turn(
                    session, group_id="ungrouped", event_id=None,
                    actor_ref=owner, request_id=request_id,
                    user_text=event.text, session_id=sid,
                    user_extra={
                        "source": "dingtalk",
                        "source_conversation_id": str(event.chat_id or ""),
                        "source_user_name": str(event.user_name or ""),
                    },
                )
                return ""
            body = AgentChatIn(
                message=event.text,
                group_id="ungrouped",
                session_id=sid,
                mode="live" if settings.agent_live_enabled else "dry_run",
                actor_ref=owner,
                request_id=request_id,
                source="dingtalk",
                source_conversation_id=str(event.chat_id or ""),
                source_user_name=str(event.user_name or ""),
            )
            out = await agent_chat_service.chat(
                session, body, actor_ref=owner, request_id=request_id
            )
        return out.reply or ""

    async def _answer_ask(self, ask_id: str, text: str, request_id: str) -> str:
        """用户回答需澄清问题 → 标记 answered → 重新 enqueue event_dispatch 续跑。"""
        from app.repositories import ask_repo
        from app.services import outbox_service

        # 从回答里剥掉 token，只把真正的回答交给 agent
        answer = re.sub(r"\[ask-[A-Za-z0-9_-]+\]", "", text).strip()
        if not answer:
            return "请补充具体内容（例如：补 utils.py 的 3 个公共函数）。"

        async with AsyncSessionFactory() as session:
            pending = await ask_repo.get_pending(session, ask_id)
            if pending is None:
                # 区分「这条已回答」与「token 根本不存在」：
                # 已回答必须直接拒绝，不能兜底到别的 pending（否则会串任务、污染数据）。
                if await ask_repo.is_answered(session, ask_id):
                    return "这条确认已处理过，不会重复执行。"
                # token 完全不存在时才兜底到最近一条 pending（防用户手误改 token）
                pending = await ask_repo.latest_pending(session)
                if pending is not None:
                    ask_id = str(pending.get("ask_id") or ask_id)
            if pending is None:
                return "未找到对应的待确认任务，可能已处理或已过期。"
            ok = await ask_repo.mark_answered(
                session, ask_id=ask_id, answer=answer,
                actor_ref="dingtalk-stream", request_id=request_id,
            )
            if not ok:
                return "这条确认已处理过，不会重复执行。"

            # 重建原事件上下文，带上用户回答，重新走 event_dispatch
            context = dict(pending.get("context") or {})
            context["user_clarification"] = answer
            event_id = str(pending.get("event_id") or ask_id)
            task_id = f"dispatch:{event_id}:answered"
            await outbox_service.enqueue(
                session, topic="event_dispatch", task_id=task_id,
                payload_data={
                    "event_id": event_id, "source": str(pending.get("source") or ""),
                    "type": str(pending.get("type") or ""),
                    "subject": str(pending.get("subject") or ""),
                    "link": str(pending.get("link") or ""),
                    "event_id": pending.get("event_id"),
                    "agent_id": str(pending.get("agent_id") or ""),
                    "mode": str(pending.get("mode") or "live"),
                    "group_id": str(pending.get("group_id") or ""),
                    "context": context,
                },
                idempotency_key=task_id,
                actor_ref="dingtalk-stream", request_id=request_id,
            )
        return "收到，已按你的补充要求继续处理。"

    async def _followup(
        self, event_no: str, question: str, event: InboundEvent, request_id: str,
    ) -> str:
        """完成通知后的追问：写入事件聊天并让 Agent 基于事件上下文回答。"""
        from app.repositories import event_repo
        from app.schemas.chat import ChatTurnIn
        from app.services import chat_service

        actor_ref = "dingtalk-stream"
        event_id = str(event_no or "")
        async with AsyncSessionFactory() as session:
            row = await event_repo.get_event(session, event_id)
            # [mission:N] 的 N 可能是裸数字，事件键常带前缀；按包含关系兜底定位。
            if row is None and event_id.isdigit():
                from sqlalchemy import select
                from models import Event
                candidates = (await session.execute(
                    select(Event).where(Event.event_id.contains(event_id))
                    .order_by(Event.id.desc()).limit(1)
                )).scalars().first()
                row = candidates
                if row is not None:
                    event_id = str(row.event_id)
            if row is None:
                return f"未找到议题 {event_no}，无法追问。"

            body = ChatTurnIn(
                text=question, event_id=event_id,
                session_id=f"dingtalk:{event.chat_id}",
                mode="live" if settings.agent_live_enabled else "dry_run",
                actor_ref=actor_ref, request_id=request_id,
            )
            out = await chat_service.chat(session, event_id, body)
            await session.commit()
        return out.reply or "已记录追问，但 Agent 未返回内容。"

    async def _decide_gate(self, event_id: str, text: str, request_id: str) -> str:
        """钉钉 allow/deny → Gate 决策（服务端签发 actor_ref）。"""
        from app.repositories import event_action_repo, event_repo

        decision = _decision_of(text) or "rejected"
        import hashlib
        actor_ref = "anon-" + hashlib.sha256(request_id.encode()).hexdigest()[:12]
        async with AsyncSessionFactory() as session:
            key = str(event_id)
            row = await event_repo.get_event(session, key)
            if row is None:
                from sqlalchemy import select
                from models import Event
                row = (await session.execute(
                    select(Event).where(Event.event_id.contains(key))
                    .order_by(Event.id.desc()).limit(1)
                )).scalars().first()
            if row is None:
                return f"未找到议题 {event_id}，无法决策。"
            key = str(row.event_id)
            if decision == "approved" and row.status == "waiting":
                await event_repo.set_status(session, key, "pending", blocked_reason="")
                from app.services import event_worker
                event_worker.notify()
            await event_action_repo.record(
                session, event_id=key, action="approval_decision",
                actor_type="human", actor_ref=actor_ref, status="succeeded",
                detail={
                    "action_type": "gate", "decision": decision,
                    "reason": f"钉钉指令：{text.strip()[:300]}",
                }, request_id=request_id,
            )
            await session.commit()
        return f"已处理议题 {event_id}：{'批准' if decision == 'approved' else '拒绝'}"

    async def _route_chat(self, event: InboundEvent, request_id: str) -> str:
        """普通文本 → agent 对话（群聊语义，group_id=钉钉会话键）。"""
        from app.schemas.agent_catalog import AgentChatIn
        from app.services import agent_chat_service

        body = AgentChatIn(
            message=event.text,
            group_id=f"dingtalk:{event.chat_id}",
            mode="live" if settings.agent_live_enabled else "dry_run",
            actor_ref="dingtalk-stream", request_id=request_id,
        )
        async with AsyncSessionFactory() as session:
            out = await agent_chat_service.chat(
                session, body, actor_ref="dingtalk-stream", request_id=request_id
            )
        return out.reply

    async def _route_inbox(self, event: InboundEvent, request_id: str) -> str:
        """文本作为答案回灌 waiting workflow run（绕过 scanner 的 answer='' 限制）。"""
        from app.services import outbox_service

        task_id = f"dingtalk:inbox:{request_id}"
        async with AsyncSessionFactory() as session:
            await outbox_service.enqueue(
                session, topic="event_inbox", task_id=task_id,
                payload_data={
                    "event_id": f"dingtalk:{request_id}",
                    "session_id": f"dingtalk:{event.chat_id}",
                    "answer": event.text,
                },
                idempotency_key=event.message_id or task_id,
                actor_ref="dingtalk-stream", request_id=request_id,
            )
        return "已收到，正在处理"

    async def _reply(self, event: InboundEvent, text: str, request_id: str) -> None:
        """通过 sessionWebhook 回帖；失败则回落配置的 webhook。"""
        from app.channels.dingtalk import channel as dingtalk_channel
        from app.channels.base import ChannelMessage

        webhook = event.session_webhook
        secret = ""
        if not webhook:
            from app.repositories import chat_repo
            async with AsyncSessionFactory() as s:
                saved = await chat_repo.get_dingtalk_session_webhooks(s)
            webhook = saved.get(event.chat_id, "")
        if not webhook:
            channels = settings.notification_channels or {}
            opts = channels.get("dingtalk") or {}
            webhook = str(opts.get("webhook") or "")
            secret = str(opts.get("secret") or "")
        if not webhook:
            logger.warning("dingtalk reply skipped: no webhook for chat=%s", event.chat_id)
            return
        result = await dingtalk_channel.send(
            ChannelMessage(text=text, session_id=event.chat_id),
            options={"webhook": webhook, "secret": secret},
            request_id=request_id,
        )
        if not result.delivered:
            logger.warning("dingtalk reply failed: %s", result.error)


client = DingtalkStreamClient()


def start() -> asyncio.Task | None:
    """供 main.py lifespan 调用的启动入口。"""
    return client.start()


async def stop(task: asyncio.Task | None = None) -> None:
    """供 main.py lifespan 调用的停止入口。"""
    await client.stop(task)
