"""通道插件：钉钉群机器人（webhook + 加签）。

钉钉通道的纯函数部分：
- _sign: HMAC-SHA256 加签（timestamp + secret）；
- _build_payload: text / markdown 两种消息类型；
- _split_webhook: 把 URL query（含 access_token）拆成显式 params，避免拼字符串丢参数；
- _is_msgtype_error / send: text 被机器人拒绝时自动降级 markdown。

网络调用只在适配器内发生，内核 event_worker 不 import 本模块、不联网；
未配置 webhook 时安全返回失败结果，不抛错、不阻断 outbox 队列。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
import urllib.parse
import urllib.request
from typing import Any

from app.channels.base import ChannelAdapter, ChannelMessage, DeliveryResult

logger = logging.getLogger("mission.channels.dingtalk")

DEFAULT_TIMEOUT_S = 5.0


def sign(secret: str, timestamp: str) -> str:
    """钉钉加签：base64(hmac_sha256(secret, timestamp + '\n' + secret))。"""
    msg = f"{timestamp}\n{secret}".encode("utf-8")
    mac = hmac.new(secret.encode("utf-8"), msg, digestmod=hashlib.sha256).digest()
    return base64.b64encode(mac).decode("utf-8")


def build_payload(text: str, msgtype: str = "markdown") -> dict[str, Any]:
    """构造钉钉消息体；markdown 的 title 取首行前 64 字符。"""
    if msgtype == "markdown":
        return {
            "msgtype": "markdown",
            "markdown": {"title": (text or "").split("\n", 1)[0][:64], "text": text},
        }
    return {"msgtype": "text", "text": {"content": text}}


def split_webhook(webhook: str, *, secret: str = "") -> tuple[str, dict[str, str]]:
    """拆分 webhook URL：裸路径 + 显式 params（含 access_token 与可选加签）。

    钉钉 access_token 在 URL query 里；urllib 拼字符串易丢参数，故显式拆开再重建。
    """
    parsed = urllib.parse.urlparse(str(webhook or ""))
    params: dict[str, str] = {}
    for key, values in urllib.parse.parse_qs(parsed.query).items():
        if values:
            params[key] = values[-1]
    url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    if secret:
        timestamp = str(int(time.time() * 1000))
        params["timestamp"] = timestamp
        params["sign"] = sign(secret, timestamp)
    return url, params


def is_msgtype_error(error: str) -> bool:
    """判断错误是否表示机器人不接受当前 msgtype（需降级）。"""
    err = str(error or "").lower()
    return (
        "300001" in err
        or "450001" in err
        or "robot type" in err
        or "not match" in err
        or "不支持的消息类型" in err
        or "msgtype" in err
    )


class DingtalkChannel:
    name = "dingtalk"

    async def send(
        self,
        message: ChannelMessage,
        *,
        options: dict[str, Any] | None = None,
        session: Any = None,
        actor_ref: str = "",
        request_id: str = "",
    ) -> DeliveryResult:
        opts = options or {}
        webhook = str(opts.get("webhook") or "")
        # Stream 入站时保存的 sessionWebhook 比 .env 静态地址更新（后者会过期报 300001）。
        # 有会话上下文时优先用它；显式 options.webhook 仅作无会话时的兜底。
        if session is not None:
            sid = str(message.session_id or "")
            try:
                from app.repositories import chat_repo
                saved = await chat_repo.get_dingtalk_session_webhooks(session)
                if sid:
                    # 有会话上下文时只使用本会话的 sessionWebhook，绝不回落到其它会话
                    # （否则会把回复投递到无关群/个人，造成跨会话串扰）。
                    chosen = saved.get(sid)
                    if chosen:
                        webhook = str(chosen)
                    else:
                        return DeliveryResult(self.name, False, error="no_session_webhook")
                elif saved:
                    # 无会话上下文时也不猜测任意会话，只用显式静态兜底 webhook。
                    pass
            except Exception as exc:  # noqa: BLE001 - 读取失败退回静态配置
                logger.warning("read saved dingtalk webhook failed: %s", exc)
        if not webhook:
            return DeliveryResult(self.name, False, error="no_webhook")
        secret = str(opts.get("secret") or "")
        timeout = float(opts.get("timeout_s") or DEFAULT_TIMEOUT_S)
        text = self._render(message)

        # 默认 markdown；若机器人只收 text，降级一次。
        result = self._post(webhook, secret, text, msgtype="markdown", timeout=timeout)
        if not result.delivered and is_msgtype_error(result.error):
            result = self._post(webhook, secret, text, msgtype="text", timeout=timeout)
        return result

    @staticmethod
    def _render(message: ChannelMessage) -> str:
        """把通道无关消息渲染为钉钉可读文本（标题 + 正文 + 关键字段）。"""
        lines: list[str] = []
        if message.title:
            lines.append(f"### {message.title}")
        lines.append(message.text or "")
        meta: list[str] = []
        if message.status:
            meta.append(f"状态：{message.status}")
        if message.run_id:
            meta.append(f"run：{message.run_id}")
        if getattr(message, "event_id", ""):
            meta.append(f"事件：{message.event_id}")
        if meta:
            lines.append("")
            lines.append(" / ".join(meta))
        return "\n".join(lines).strip()

    def _post(
        self, webhook: str, secret: str, text: str, *, msgtype: str, timeout: float
    ) -> DeliveryResult:
        url, params = split_webhook(webhook, secret=secret)
        full_url = url + ("?" + urllib.parse.urlencode(params) if params else "")
        body = build_payload(text, msgtype)
        req = urllib.request.Request(
            full_url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw else {}
            if isinstance(data, dict) and data.get("errcode") == 0:
                return DeliveryResult(
                    self.name, True,
                    {"msgtype": msgtype, "msg_id": str(data.get("msg_id") or "")},
                )
            code = data.get("errcode") if isinstance(data, dict) else None
            errmsg = data.get("errmsg") if isinstance(data, dict) else "invalid response"
            return DeliveryResult(
                self.name, False, {"msgtype": msgtype},
                f"dingtalk {code}: {errmsg}",
            )
        except Exception as exc:  # noqa: BLE001 - 外部通道失败不阻断 outbox
            logger.warning("dingtalk delivery failed: %s", exc)
            return DeliveryResult(self.name, False, {"msgtype": msgtype}, f"{type(exc).__name__}: {exc}")


channel = DingtalkChannel()
