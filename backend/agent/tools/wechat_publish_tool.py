"""微信公众号发布技能的主聊天 tool-calling 包装器。

把 wechat_publisher.publish_wechat_oa 的 6 步 CLI 流水线暴露为 LLM 可调用的
function calling 工具。工具本身不做门禁：是否可调用、是否 dry_run 由上层
chat_agent 的 manifest guard + invoke_with_tools 统一控制（默认不声明即不可用）。
"""
from __future__ import annotations

from typing import Any

TOOL_NAME = "wechat-publisher"


def publish_wechat_article(
    title: str,
    content: str,
    author: str = "",
    digest: str = "",
    mode: str = "draft",
) -> str:
    """把文章一键排版并发布到微信公众号（草稿箱或群发）。

    当用户明确要求「发公众号 / 推送到公众号 / 公众号发布 / 存到草稿箱 /
    微信图文群发 / 公众号排版美化」时调用。正文支持 Markdown/纯文本，
    可含 ```mermaid 图，会自动本地渲染并注入正文。

    Args:
        title: 文章标题（必填）。
        content: 文章正文（Markdown/纯文本，必填）。
        author: 作者名（可选）。
        digest: 一句话摘要（可选）。
        mode: draft 存入草稿箱（默认，所有号可用）；publish 群发（仅认证服务号）。

    Returns:
        发布结果摘要（含 media_id / 状态）；不可用时返回明确原因。
    """
    from tools.wechat_publisher import publish_wechat_oa

    title = str(title or "").strip()
    content = str(content or "")
    if not title:
        return "公众号发布失败：缺少标题。"
    if not content.strip():
        return "公众号发布失败：正文为空。"
    mode = str(mode or "draft").strip()
    if mode not in ("draft", "publish"):
        return "公众号发布失败：mode 只能是 draft 或 publish。"
    try:
        return publish_wechat_oa(
            title=title, content=content, author=str(author or ""),
            digest=str(digest or ""), mode=mode,
        )
    except Exception as exc:  # noqa: BLE001 - 发布失败降级为可读文本，不中断对话
        return f"公众号发布失败：{type(exc).__name__}: {exc}"


# 传给 LLM.get_response(tools=[...]) 的 callable；docstring 即工具描述。
WECHAT_PUBLISH_TOOL = publish_wechat_article


def dispatch_wechat_publish(
    function_name: str, arguments: dict | None = None, **_: Any
) -> str:
    """execute_tool_fn 回调：把模型发起的发布调用路由到 publish_wechat_article。"""
    args = arguments or {}
    name = str(function_name or "")
    if name in (TOOL_NAME, "publish_wechat_article", "publish_wechat_oa"):
        return publish_wechat_article(
            title=str(args.get("title") or ""),
            content=str(args.get("content") or ""),
            author=str(args.get("author") or ""),
            digest=str(args.get("digest") or ""),
            mode=str(args.get("mode") or "draft"),
        )
    return f"未知工具：{name}"
