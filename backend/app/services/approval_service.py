"""工具调用人工审批（零新增表：全部投影到 audit_log）。

设计边界：
- 与 workflow human_gate 不同，这里拦的是「高风险工具调用」；
- 审批请求 / 决策 / 消费 / 撤销记录都是 append-only 审计行，决策会回推聊天卡片；
- 同步入口 check_tool_approval_sync() 供 PraisonAI 工具 guard 在线程池里调用，
  内部用独立 DB session，避免复用请求级 AsyncSession 造成跨线程竞争；
- bound context 按 backend/policy/approval_args_canonical.yaml 规范化（§7.0 Blocker 8）：
  白名单语义参数参与 hash，易变字段剔除，高风险确认页展示白名单明文避免盲批。

语义对齐 PraisonAI Approval：
- scope=once：一次批准只放行一次调用（消费后失效）；
- scope=session：绑定 BFF sid 生命周期（不单独设 TTL）；
- scope=always：30 天 TTL + admin 可撤销 + 禁止自批（含 admin）；
- 未决时 fail-closed：拒绝本次调用并提示用户审批后重试。
"""
from __future__ import annotations

import asyncio
import logging
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import approval_args, policy
from app.core.principal import principal_scope
from app.repositories import audit_repo
from app.repositories.chat_repo import payload
from models.audit_log import AuditLog

REQUEST_ACTION = "tool_approval_request"
DECISION_ACTION = "tool_approval_decision"
USE_ACTION = "tool_approval_use"
REVOKE_ACTION = "tool_approval_revoke"

_FMT = "%Y-%m-%d %H:%M:%S"
logger = logging.getLogger("mission.approval_service")


@dataclass(frozen=True)
class ApprovalTicket:
    """统一审批票据契约（§7.1 P1 ③）：规范化 bound_hash + TTL + 审批状态。"""

    approval_id: str
    context_id: str
    bound_hash: str
    canonical_version: int
    status: str
    tool_name: str
    risk_level: str
    covered_fields: list[str]
    ignored_fields: list[str]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_str() -> str:
    return _now().strftime(_FMT)


def context_id_for(
    tool_name: str, args: dict | None, actor_ref: str, *,
    action: str = "tool:call", risk_level: str = "low",
) -> str:
    return approval_args.context_id_for(
        action, str(tool_name or ""), args, owner_ref=str(actor_ref or ""), risk_level=risk_level
    ).bound_hash


def _compact_args(args: dict | None) -> dict:
    out: dict = {}
    for key, value in dict(args or {}).items():
        text = str(value)
        out[str(key)] = text if len(text) <= 300 else text[:300] + "…"
    return out


def _expired(expires_at: str) -> bool:
    if not expires_at:
        return False
    try:
        return datetime.strptime(str(expires_at), _FMT).replace(tzinfo=timezone.utc) <= _now()
    except ValueError:
        return True  # 非法时间按已过期处理（fail-closed）


def _always_ttl_s() -> int:
    try:
        return int((policy.load_permissions().get("approval") or {}).get("always_ttl_s") or 2592000)
    except policy.PolicySchemaError:
        return 2592000


async def _approval_allowed(
    session: AsyncSession, context_id: str, scope_key: str,
) -> dict | None:
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.target_type == "tool_approval",
            AuditLog.target_id == context_id,
            AuditLog.action.in_((DECISION_ACTION, USE_ACTION, REVOKE_ACTION)),
        ).order_by(AuditLog.id)
    )).scalars().all()
    remaining_once = 0
    session_ok = False
    always_decisions: list[tuple[int, str]] = []
    last_revoke_id = 0
    for row in rows:
        data = payload(row)
        if row.action == USE_ACTION:
            remaining_once -= 1
            continue
        if row.action == REVOKE_ACTION:
            last_revoke_id = max(last_revoke_id, int(row.id))
            continue
        if not data.get("approved"):
            continue
        scope = str(data.get("scope") or "once")
        if scope == "always":
            always_decisions.append((int(row.id), str(data.get("expires_at") or "")))
        elif scope == "session":
            bound = str(data.get("bff_sid") or data.get("scope_key") or "")
            if bound == scope_key:
                session_ok = True
        elif scope == "once":
            remaining_once += 1
    # 同秒撤销也要生效：按审计行序号而非秒级时间戳判定先后（fail-closed）
    always_ok = any(
        row_id > last_revoke_id and not _expired(expires_at)
        for row_id, expires_at in always_decisions
    )
    if always_ok or session_ok or remaining_once > 0:
        return {
            "approved": True,
            "scope": "always" if always_ok else ("session" if session_ok else "once"),
            "context_id": context_id,
        }
    return None


async def _append(session: AsyncSession, action: str, target_id: str, data: dict,
                  *, actor_ref: str, request_id: str, event_id: str = "") -> None:
    await audit_repo.insert_audit(session, {
        "event_id": event_id or None,
        "action": action,
        "target_type": "tool_approval",
        "target_id": target_id,
        "occurred_at": _now_str(),
        "before_json": "{}",
        "after_json": json.dumps(data, ensure_ascii=False, default=str),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


async def _recover_group_id(session: AsyncSession, *, scope_key: str, request_id: str) -> str:
    """从审批请求同链路的 group_chat_turn 回推 group_id（修复回推卡片 group_id 丢失）。"""
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == "group_chat_turn",
            AuditLog.target_type == "group_chat",
        ).order_by(AuditLog.id.desc()).limit(200)
    )).scalars().all()
    for row in rows:
        data = payload(row)
        if request_id and str(data.get("request_id") or "") == request_id:
            if data.get("group_id"):
                return str(data["group_id"])
        elif scope_key and str(data.get("session_id") or "") == scope_key:
            if data.get("group_id"):
                return str(data["group_id"])
    return str(scope_key or "")


async def _post_chat_card(session: AsyncSession, *, group_id: str, chat_session_id: str,
                          card: dict, text: str, actor_ref: str, request_id: str) -> None:
    gid = str(group_id or chat_session_id or "ungrouped")
    await audit_repo.insert_audit(session, {
        "event_id": None,
        "action": "group_chat_turn",
        "target_type": "group_chat",
        "target_id": gid,
        "occurred_at": _now_str(),
        "before_json": "{}",
        "after_json": json.dumps({
            "at": _now_str(), "group_id": gid, "agent_id": "", "agent_name": "Mission",
            "session_id": str(chat_session_id or ""), "role": "assistant",
            "text": text, "approval_card": card,
        }, ensure_ascii=False),
        "actor_ref": actor_ref,
        "request_id": request_id,
    })


def _check_approver(*, scope: str, owner_ref: str, actor_ref: str) -> None:
    """审批人校验：禁自批 always（含 admin）；认证态校验 Principal.scopes。"""
    import settings

    if scope == "always" and actor_ref and actor_ref == owner_ref:
        raise PermissionError("不允许自批 scope=always 授权（含 admin）")
    principal = principal_scope.current()
    if principal is not None:
        # C 端语义：member/operator/admin 只决定 Mission 管理按钮与全局配置权限；
        # 登录用户可自主确认自己发起的 once/session 风险操作，always 仍禁自批。
        if (
            scope in ("once", "session") and actor_ref and actor_ref == owner_ref
            and principal.owner_ref == actor_ref
        ):
            return
        required = "approval:grant_always" if scope == "always" else "approval:decide"
        if required not in principal.scopes:
            raise PermissionError(f"审批人缺少 {required} scope")
        return
    if settings.AUTH_ENABLED and settings.mission_policy_startup_check:
        raise PermissionError("缺少已验证的 Principal，无法校验审批人资格（fail-closed）")


def _decision_category_for_tool(tool_name: str, args: dict | None) -> str:
    """把高风险工具映射到 C 端决策清单类别；不在清单内的保持旧审批流。

    优先按工具名与策略 scope 判定，避免正文参数里的「删除/支付」把外发类工具误分类。
    """
    name = str(tool_name or "").lower()
    if re.search(r"pay|payment|支付|付款|checkout", name):
        return "payment"
    if re.search(r"delete|remove|unlink|删除|移除", name):
        return "data:delete"
    try:
        spec = policy.resource_spec(str(tool_name or "")) or {}
    except Exception:  # noqa: BLE001 - 策略不可用时保持旧审批流
        spec = {}
    for scope in (spec.get("scopes") or []):
        if scope in ("data:delete", "outbound:send", "payment", "config:global"):
            return str(scope)
    text = " ".join(str(v) for v in (args or {}).values()).lower()
    if re.search(r"pay|payment|支付|付款|订单|charge|checkout", text):
        return "payment"
    if re.search(r"delete|remove|unlink|删除|移除|清理", text):
        return "data:delete"
    return ""


async def check_or_request(
    session: AsyncSession, *, tool_name: str, args: dict | None,
    risk_level: str = "high", actor_ref: str = "", request_id: str = "",
    group_id: str = "", chat_session_id: str = "", action: str = "tool:call",
) -> dict:
    """检查是否已有批准；没有则写审批请求卡并返回 approved=False。"""
    canonical = approval_args.canonicalize_args(
        action, str(tool_name or ""), args, owner_ref=str(actor_ref or ""),
        risk_level=risk_level,
    )
    context_id = canonical.bound_hash
    scope_key = str(chat_session_id or group_id or actor_ref or "")
    allowed = await _approval_allowed(session, context_id, scope_key)
    if allowed is not None:
        if allowed["scope"] == "once":
            await _append(session, USE_ACTION, context_id, {
                "tool_name": tool_name, "context_id": context_id,
                "at": _now_str(), "request_id": request_id,
            }, actor_ref=actor_ref, request_id=request_id)
        await session.commit()
        return allowed

    approval_id = uuid.uuid4().hex[:16]
    card = {
        "approval_id": approval_id,
        "tool_name": tool_name,
        "risk_level": risk_level,
        # 高风险展示白名单语义关键参数明文（仅脱敏凭证值），低风险给摘要
        "arguments": canonical.display_args if canonical.is_high_risk else _compact_args(args),
        "covered_fields": canonical.covered_fields,
        "ignored_fields": canonical.ignored_fields,
        "bound_hash": canonical.bound_hash,
        "canonical_version": canonical.canonical_version,
        "status": "waiting",
    }
    await _append(session, REQUEST_ACTION, context_id, {
        **card, "context_id": context_id, "actor_ref": actor_ref,
        "scope_key": scope_key, "at": _now_str(),
    }, actor_ref=actor_ref, request_id=request_id)
    await _post_chat_card(
        session, group_id=group_id, chat_session_id=chat_session_id, card=card,
        text=f"工具「{tool_name}」需要人工审批（风险：{risk_level}）",
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()

    # C 端一句话决策通知流：高风险动作同步经用户绑定渠道发确认小卡；
    # 确认后由 decision_service 写 once 票据，后续重试即可放行。
    category = _decision_category_for_tool(tool_name, args)
    try:
        ask_categories = set((policy.load_permissions().get("decision_flow") or {}).get("ask_categories") or [])
        if category and category in ask_categories and actor_ref:
            from app.services import decision_service

            out = await decision_service.request_decision(
                session, owner_ref=str(actor_ref), category=category,
                question=f"允许执行高风险操作「{tool_name}」？",
                context=json.dumps(card["arguments"], ensure_ascii=False, default=str)[:1000],
                suggestion="确认后仅放行本次调用",
                options=[{"id": "A", "label": "同意（仅本次）", "recommended": True},
                         {"id": "B", "label": "拒绝"}],
                bound_hash=context_id, source="tool_approval",
                actor_ref=actor_ref, request_id=request_id,
                group_id=group_id, chat_session_id=chat_session_id,
                extra={"kind": "tool_approval", "approval_id": approval_id,
                       "context_id": context_id, "scope_key": scope_key,
                       "tool_name": tool_name},
            )
            if out.get("status") == "decided" and (out.get("decision") or {}).get("approved"):
                # 「定过了?」命中的长期决定：直接签发 once 票据，不必再等小卡点击
                await decision_service.approve_tool_ticket(
                    session, context_id=context_id, approval_id=approval_id,
                    scope_key=scope_key, tool_name=tool_name,
                    decision_id=str((out.get("decision") or {}).get("decision_id") or ""),
                    option_label=str((out.get("decision") or {}).get("option_label") or ""),
                    actor_ref=actor_ref, request_id=request_id,
                )
                return {"approved": True, "approval_id": approval_id,
                        "context_id": context_id, "scope": "once"}
    except Exception:  # noqa: BLE001 - 决策通知失败不破坏原有审批请求与 fail-closed 语义
        logger.warning("tool decision notification failed: %s", tool_name, exc_info=True)
    return {"approved": False, "approval_id": approval_id, "context_id": context_id}


async def request_ticket(
    session: AsyncSession, *, tool_name: str, args: dict | None = None,
    risk_level: str = "high", actor_ref: str = "", request_id: str = "",
    group_id: str = "", chat_session_id: str = "",
) -> ApprovalTicket:
    """签发统一 ApprovalTicket（已是 approved 时直接返回已批准票据）。"""
    canonical = approval_args.canonicalize_args(
        "tool:call", str(tool_name or ""), args,
        owner_ref=str(actor_ref or ""), risk_level=str(risk_level or "high"),
    )
    result = await check_or_request(
        session, tool_name=tool_name, args=args, risk_level=risk_level,
        actor_ref=actor_ref, request_id=request_id,
        group_id=group_id, chat_session_id=chat_session_id,
    )
    return ApprovalTicket(
        approval_id=str(result.get("approval_id") or ""),
        context_id=canonical.bound_hash,
        bound_hash=canonical.bound_hash,
        canonical_version=canonical.canonical_version,
        status="approved" if result.get("approved") else "waiting",
        tool_name=str(tool_name or ""),
        risk_level=str(risk_level or "high"),
        covered_fields=canonical.covered_fields,
        ignored_fields=canonical.ignored_fields,
    )


async def verify_bound_ticket(
    session: AsyncSession, *, approval_ref: str, actor_ref: str = "",
    request_id: str = "", scopes: set[str] | None = None,
) -> object | None:
    """校验审批票据是否仍有效且绑定本次执行；有效返回 Authorization，否则 None。"""
    from agent.runtime.contracts import SideEffect

    need = scopes or {SideEffect.AGENT_CALL.value, SideEffect.LLM.value}
    return await bound_authorization(session, ctx={
        "execution_approval_ref": str(approval_ref or ""),
        "approval_ref": str(approval_ref or ""),
        "actor_ref": str(actor_ref or ""),
        "request_id": str(request_id or ""),
    }, scopes=need)


def revoke_logto_token(token_value: str) -> bool:
    """admin 撤销 always 时双写 Logto 令牌撤销；M2M 未配置则跳过（DB 撤销仍权威）。"""
    import settings

    try:
        perms = policy.load_permissions()
        if not (perms.get("approval") or {}).get("revoke_logto_token", True):
            return False
        endpoint = str(getattr(settings, "LOGTO_ENDPOINT", "") or "").strip().rstrip("/")
        m2m_id = str(getattr(settings, "LOGTO_M2M_APP_ID", "") or "").strip()
        m2m_secret = str(getattr(settings, "LOGTO_M2M_APP_SECRET", "") or "").strip()
        if not (endpoint and m2m_id and m2m_secret and token_value):
            return False
        import base64
        import urllib.parse
        import urllib.request
        basic = base64.b64encode(f"{m2m_id}:{m2m_secret}".encode()).decode()
        token_req = urllib.request.Request(
            f"{endpoint}/oidc/token",
            data=urllib.parse.urlencode({
                "grant_type": "client_credentials", "resource": "https://api.logto.io",
            }).encode(),
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        with urllib.request.urlopen(token_req, timeout=5) as resp:
            access_token = json.loads(resp.read().decode())["access_token"]
        revoke_req = urllib.request.Request(
            f"{endpoint}/api/tokens/{urllib.parse.quote(token_value, safe='')}/revoke",
            data=b"",
            headers={"Authorization": f"Bearer {access_token}"},
            method="POST",
        )
        with urllib.request.urlopen(revoke_req, timeout=5):
            return True
    except Exception as exc:  # noqa: BLE001 - DB 撤销已生效，Logto 双写失败仅告警
        logger.warning("revoke_logto_token failed: %s: %s", type(exc).__name__, exc)
        return False


async def resolve(
    session: AsyncSession, *, approval_id: str, decision: str, reason: str = "",
    scope: str = "once", actor_ref: str = "", request_id: str = "",
) -> dict:
    """记录人工决策，并把结果回推聊天（修复 rows.target_id NameError）。"""
    decision = str(decision or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValueError("decision 必须是 approve 或 reject")
    scope = str(scope or "once").strip().lower()
    if scope not in ("once", "session", "always"):
        raise ValueError("scope 必须是 once / session / always")
    candidates = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == REQUEST_ACTION,
            AuditLog.target_type == "tool_approval",
        ).order_by(AuditLog.id.desc()).limit(200)
    )).scalars().all()
    row = next((r for r in candidates if payload(r).get("approval_id") == approval_id), None)
    if row is None:
        raise LookupError(f"未知审批请求: {approval_id}")
    req = payload(row)
    context_id = str(req.get("context_id") or row.target_id)
    approved = decision == "approve"
    if approved:
        _check_approver(
            scope=scope, owner_ref=str(req.get("actor_ref") or ""), actor_ref=str(actor_ref or "")
        )
    expires_at = ""
    if approved and scope == "always":
        expires_at = (_now() + timedelta(seconds=_always_ttl_s())).strftime(_FMT)
    result = {
        "approval_id": approval_id, "context_id": context_id,
        "tool_name": str(req.get("tool_name") or ""),
        "decision": decision, "approved": approved,
        "reason": str(reason or "")[:1000], "scope": scope,
        "scope_key": str(req.get("scope_key") or ""),
        "bff_sid": str(req.get("scope_key") or "") if scope == "session" else "",
        "expires_at": expires_at,
        "decided_by": str(actor_ref or ""), "at": _now_str(),
    }
    await _append(session, DECISION_ACTION, context_id, result,
                  actor_ref=actor_ref, request_id=request_id)
    group_id = await _recover_group_id(
        session, scope_key=str(result["scope_key"]), request_id=request_id
    )
    await _post_chat_card(
        session, group_id=group_id, chat_session_id=str(req.get("scope_key") or ""),
        card={**result, "status": "approved" if approved else "rejected"},
        text=f"已记录工具审批：{result['tool_name']} → {decision}"
             + (f"\n原因：{result['reason']}" if result["reason"] else ""),
        actor_ref=actor_ref, request_id=request_id,
    )
    await session.commit()
    return result


async def revoke_always(
    session: AsyncSession, *, context_id: str, actor_ref: str,
    request_id: str = "", reason: str = "",
) -> dict:
    """撤销 always 授权（应用侧；P1 同步双写 Logto 令牌撤销）。"""
    principal = principal_scope.current()
    if principal is not None and "approval:revoke" not in principal.scopes:
        raise PermissionError("撤销 always 需要 approval:revoke scope")
    result = {
        "context_id": str(context_id or ""), "action": "revoke_always",
        "reason": str(reason or "")[:1000], "at": _now_str(),
    }
    await _append(session, REVOKE_ACTION, str(context_id or ""), result,
                  actor_ref=actor_ref, request_id=request_id)
    # 双写 Logto 令牌撤销（P1 ③）：DB 撤销已落库，Logto 侧失败仅告警不阻断
    revoke_logto_token(str(context_id or ""))
    await session.commit()
    return result


async def bound_authorization(
    session: AsyncSession, *, ctx: dict, scopes: set[str] | frozenset[str],
) -> object | None:
    """从已验证审批票据派生 live Authorization（禁止 handler 自签 scopes）。

    只在 `settings.agent_require_bound_approval` 为真时生效；找不到与本次
    execution_approval_ref / approval_ref / request_id 绑定的有效审批决策即返回 None，
    调用方必须 fail-closed 拒绝 live 执行。
    """
    import settings
    from agent.runtime.contracts import Authorization

    if not settings.agent_require_bound_approval:
        return None
    bound = ctx.get("authorization")
    if isinstance(bound, Authorization):
        return bound

    approval_ref = str(ctx.get("execution_approval_ref") or ctx.get("approval_ref") or "")
    request_id = str(ctx.get("request_id") or "")
    run_id = str(ctx.get("run_id") or "")
    rows = (await session.execute(
        select(AuditLog).where(
            AuditLog.action == DECISION_ACTION,
            AuditLog.target_type == "tool_approval",
        ).order_by(AuditLog.id.desc()).limit(200)
    )).scalars().all()
    for row in rows:
        data = payload(row)
        if not data.get("approved"):
            continue
        context_id = str(data.get("context_id") or row.target_id)
        candidates = {
            str(data.get("approval_id") or ""),
            context_id,
            str(data.get("bound_hash") or ""),
        }
        if approval_ref:
            if approval_ref not in candidates:
                continue
        elif not (request_id and str(data.get("request_id") or "") == request_id):
            continue
        if _expired(str(data.get("expires_at") or "")):
            continue
        scope = str(data.get("scope") or "once")
        if scope == "session":
            bound_sid = str(data.get("bff_sid") or data.get("scope_key") or "")
            expected_sid = str(ctx.get("session_id") or ctx.get("chat_session_id") or "")
            if not bound_sid or bound_sid != expected_sid:
                continue
        revoked = (await session.execute(
            select(AuditLog.id).where(
                AuditLog.action == REVOKE_ACTION,
                AuditLog.target_type == "tool_approval",
                AuditLog.target_id == context_id,
                AuditLog.id > row.id,
            ).limit(1)
        )).first()
        if revoked is not None:
            continue
        return Authorization(
            actor_ref=str(ctx.get("actor_ref") or ""),
            approval_ref=str(data.get("approval_id") or context_id),
            scopes=frozenset(scopes),
            claim_key=f"{run_id}:{str(ctx.get('node_id') or '')}",
        )
    return None


def has_approval_sync(**kwargs) -> bool:
    """只读检查是否已有有效批准（不写审批卡、不消费 once）；供 guard 与 enforcer 共用。"""
    from models import AsyncSessionFactory

    async def _run() -> bool:
        canonical = approval_args.canonicalize_args(
            "tool:call", str(kwargs.get("tool_name") or ""), kwargs.get("args"),
            owner_ref=str(kwargs.get("actor_ref") or ""),
            risk_level=str(kwargs.get("risk_level") or "high"),
        )
        scope_key = str(
            kwargs.get("chat_session_id") or kwargs.get("group_id") or kwargs.get("actor_ref") or ""
        )
        async with AsyncSessionFactory() as session:
            return await _approval_allowed(session, canonical.bound_hash, scope_key) is not None

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_run())
    with ThreadPoolExecutor(max_workers=1) as pool:
        return bool(pool.submit(lambda: asyncio.run(_run())).result(timeout=30))


def check_tool_approval_sync(**kwargs) -> dict:
    """同步桥接：供线程池中的工具 guard 调用；独立 session + 独立事件循环。"""
    from models import AsyncSessionFactory

    async def _run() -> dict:
        async with AsyncSessionFactory() as session:
            return await check_or_request(session, **kwargs)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_run())
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(_run())).result(timeout=30)
