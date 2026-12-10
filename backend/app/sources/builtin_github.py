"""内置事件源：GitHub Webhook（issues / pull_request）。

内置事件源的核心边界：
- HMAC-SHA256 验签（X-Hub-Signature-256，基于原始 body 字节，timing-safe）；
- 忽略 ping；
- 事件类型由 header + action 生成（issues.opened / pull_request.labeled ...）；
- **指令数据分离**：人写的正文（issue title/body、PR title/body、comment body）
  只放进 extra["context"]，绝不进入 summary/detail（即不进 event_log.tx，不进 prompt）；
  进入 prompt 的 subject/type/link 做字符白名单校验。

仓库白名单来自 EVENT_SOURCES.github.repos（配置驱动）：
    {"github": {"enabled": true, "secret": "...", "repos": {"owner/repo": 7}}}
未映射仓库的事件返回空列表，但 normalize 会抛特定的 UnmappedRepo 标记，
由 API 层记录 skipped 审计（见下方 UnmappedRepoError）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
from typing import Any

from app.sources.base import EventSource, NormalizedEvent

# 允许进入 prompt 的标识符白名单
_SAFE_SUBJECT = re.compile(r"^[A-Za-z0-9#._:/@ -]*$")
_SAFE_TYPE = re.compile(r"^[a-z][a-z0-9_.-]*$")
_SAFE_LINK = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(issues|pull)/\d+(#[a-z0-9-]+)?$")
_ACCEPTED_KINDS = {"issues", "pull_request", "issue_comment"}
# 生命周期事件 + comment 触发。
# 过滤 status_changed（GitHub 每次状态变更都会附带，噪音大）与 labeled 等中间态。
_ACCEPTED_ACTIONS = {"opened", "closed", "reopened", "created"}
# comment 触发前缀：仅 /mission <指令> 才建事件；普通评论忽略。
_MISSION_COMMAND = re.compile(r"^\s*/mission\s+(.{1,200})$", re.IGNORECASE | re.DOTALL)
_SAFE_COMMAND = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff\s.,:;!?/_\-—]+$")


class UnmappedRepoError(ValueError):
    """仓库不在白名单中；API 层据此记 skipped 审计。"""


class GithubSource:
    name = "github"

    def normalize(
        self, *, headers: dict[str, str], body: dict[str, Any], secret: str = "",
        config: dict[str, Any] | None = None,
    ) -> list[NormalizedEvent]:
        cfg = config or {}

        # 先判事件类型：ping / 不支持类型直接忽略，不浪费验签算力。
        kind = str(headers.get("x-github-event") or headers.get("X-GitHub-Event") or "").lower()
        if kind == "ping" or kind not in _ACCEPTED_KINDS:
            return []

        # ---- HMAC 验签（基于原始 body 字节）----
        if secret:
            raw_b64 = str(headers.get("_raw_body_b64") or "")
            if not raw_b64:
                raise ValueError("github_missing_raw_body")
            try:
                raw = base64.b64decode(raw_b64)
            except Exception as exc:  # noqa: BLE001
                raise ValueError("github_invalid_raw_body") from exc
            given = str(headers.get("x-hub-signature-256") or headers.get("X-Hub-Signature-256") or "")
            expected = "sha256=" + hmac.new(
                secret.encode("utf-8"), raw, digestmod=hashlib.sha256
            ).hexdigest()
            if not (len(given) == len(expected) and hmac.compare_digest(given, expected)):
                raise ValueError("github_signature_mismatch")

        action = str(body.get("action") or "").lower()
        if action not in _ACCEPTED_ACTIONS:
            return []  # status_changed / labeled / edited 等中间态一律忽略

        # issue_comment：只有 /mission <指令> 才触发，普通评论一律忽略。
        mission_command = ""
        if kind == "issue_comment":
            comment_body = str((body.get("comment") or {}).get("body") or "")
            m = _MISSION_COMMAND.match(comment_body)
            if not m:
                return []
            command = m.group(1).strip()
            if not _SAFE_COMMAND.match(command):
                command = re.sub(r"[^\w\u4e00-\u9fff\s.,:;!?/_\-—]", "", command)[:200]
            mission_command = command

        event_type = f"{kind}.{action}" if action else kind
        if mission_command:
            event_type = "issue_comment.mission"
        if not _SAFE_TYPE.match(event_type):
            event_type = re.sub(r"[^a-z0-9_.-]", "-", event_type.lower())

        repo = str((body.get("repository") or {}).get("full_name") or "")
        if kind == "issue_comment":
            obj = body.get("issue")
        elif kind == "issues":
            obj = body.get("issue")
        else:
            obj = body.get("pull_request")
        obj = obj if isinstance(obj, dict) else {}
        number = obj.get("number")

        # ---- 仓库白名单校验（event-driven：不再绑定到议题）----
        repos = cfg.get("repos")
        repos = repos if isinstance(repos, dict) else {}
        if repos and repo not in repos:
            raise UnmappedRepoError(f"github_unmapped_repo: {repo}")

        # ---- subject / link 字符白名单（唯一进入 prompt 的标识符）----
        # 用白名单提取而非黑名单替换：注入字符整段剔除，不残留可执行片段。
        safe_repo = re.sub(r"[^A-Za-z0-9._/-]", "-", repo)[:100]
        # 区分 PR 与 issue：GitHub 两者共用编号序列，只写 #N 会误导（#9 其实是 PR）。
        kind_label = "PR" if kind == "pull_request" else "Issue"
        subject = f"{safe_repo} {kind_label} #{number}" if number else safe_repo
        if not _SAFE_SUBJECT.match(subject):
            subject = re.sub(r"[^A-Za-z0-9#._:/@ -]", "-", subject)[:120]

        raw_link = str(obj.get("html_url") or "")
        if kind == "issue_comment":
            raw_link = str((body.get("comment") or {}).get("html_url") or raw_link)
        link = raw_link if _SAFE_LINK.match(raw_link) else ""

        # ---- 幂等键：delivery id 优先，回退稳定组合 ----
        delivery = str(headers.get("x-github-delivery") or headers.get("X-GitHub-Delivery") or "")
        if delivery:
            event_id = f"gh-{re.sub(r'[^A-Za-z0-9-]', '', delivery)[:80]}"
        else:
            event_id = f"gh-{repo.replace('/', '-')}-{number or 'x'}-{action or kind}"

        # ---- 指令数据分离：正文只进 extra.context ----
        # 人写的字（title/body/comment）绝不进 summary/detail → 不进 event_log.tx → 不进 prompt。
        context = {
            "title": str(obj.get("title") or "")[:2000],
            "body": str(obj.get("body") or "")[:4000],
        }
        comment = body.get("comment")
        if isinstance(comment, dict):
            context["comment"] = str(comment.get("body") or "")[:2000]

        # 解析 GitHub 关联语法（Closes/Fixes/Resolves #N）为结构化元数据，
        # 用于 Mission 内关联 PR→issue；只取合法数字，不把正文带进 prompt。
        closes_issue: int | None = None
        if kind == "pull_request":
            text = str(obj.get("body") or "")
            m = re.search(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b", text, re.IGNORECASE)
            if m:
                closes_issue = int(m.group(1))

        return [NormalizedEvent(
            event_id=event_id,
            type=event_type,
            subject=subject,
            summary=f"[{event_type}] {subject}",  # 只含校验过的标识符
            detail="",  # 不放任何外部正文
            link=link,
            status="pending",
            extra={
                "source": "github",
                "repo": repo,
                "number": number,
                "action": action,
                "link": link,
                "closes_issue": closes_issue,  # PR→issue 关联（结构化，非正文）
                "mission_command": mission_command,  # /mission 指令（结构化，供路由）
                "is_pr": bool((obj.get("pull_request")) or kind == "pull_request"),
                "context": context,  # 资料数据，不进 prompt
            },
        )]


source = GithubSource()
