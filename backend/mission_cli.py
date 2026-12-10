#!/usr/bin/env python3
"""Mission CLI：包装现有 HTTP API（零新增依赖，标准库 argparse + urllib）。

用法：
  export MISSION_URL=http://127.0.0.1:8000
  export AGENT_RUN_TOKEN=...        # 服务端配置时才需要
  mission-cli events --status waiting --limit 10
  mission-cli approve <event_key> --decision approved --reason "OK"
  mission-cli workflow start default --request "跑一遍默认流程"
  mission-cli workflow start stock-investment --request "分析洋河" --symbol 002304
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8000"


def _request(method: str, path: str, *, body: dict | None = None) -> dict:
    base = os.environ.get("MISSION_URL", DEFAULT_URL).rstrip("/")
    token = os.environ.get("AGENT_RUN_TOKEN", "")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if token:
        headers["X-Agent-Token"] = token
    data = json.dumps(body or {}).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {detail[:400]}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"无法连接 {base}：{exc}") from exc
    if int(payload.get("code", 0)) != 0:
        raise SystemExit(f"API 错误 {payload.get('code')}: {payload.get('message')}")
    return payload.get("data") or {}


def _print(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_events(args) -> None:
    query = urllib.parse.urlencode({
        "status": args.status, "source": args.source,
        "page": args.page, "page_size": args.limit,
    })
    data = _request("GET", f"/api/v1/cli/events?{query}")
    items = data.get("items") or data.get("events") or data.get("list") or []
    if args.plain:
        for item in items:
            print(f"{item.get('event_id', '')}\t{item.get('status', '')}\t{item.get('subject', '')}")
    else:
        _print(data)


def cmd_approve(args) -> None:
    data = _request("POST", f"/api/v1/cli/events/{urllib.parse.quote(args.event_key)}/approve", body={
        "action_type": args.action_type, "decision": args.decision,
        "approver_ref": args.approver or "cli", "reason": args.reason or "",
    })
    _print(data)


def cmd_workflow_start(args) -> None:
    data = _request("POST", f"/api/v1/cli/workflows/{urllib.parse.quote(args.workflow_id)}/start", body={
        "request": args.request or "", "symbol": args.symbol or "",
        "group_id": args.group_id or "", "mode": args.mode,
    })
    _print(data)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mission-cli", description="Mission 命令行客户端")
    sub = parser.add_subparsers(dest="command", required=True)

    events = sub.add_parser("events", help="列出事件")
    events.add_argument("--status", default="all")
    events.add_argument("--source", default="")
    events.add_argument("--page", type=int, default=1)
    events.add_argument("--limit", type=int, default=20)
    events.add_argument("--plain", action="store_true", help="每行输出 event_id/status/subject")
    events.set_defaults(func=cmd_events)

    approve = sub.add_parser("approve", help="审批事件 gate")
    approve.add_argument("event_key")
    approve.add_argument("--decision", choices=["approved", "rejected"], required=True)
    approve.add_argument("--action-type", default="deploy")
    approve.add_argument("--approver", default="")
    approve.add_argument("--reason", default="")
    approve.set_defaults(func=cmd_approve)

    workflow = sub.add_parser("workflow", help="工作流操作")
    wsub = workflow.add_subparsers(dest="workflow_command", required=True)
    start = wsub.add_parser("start", help="启动工作流")
    start.add_argument("workflow_id")
    start.add_argument("--request", default="")
    start.add_argument("--symbol", default="")
    start.add_argument("--group-id", default="")
    start.add_argument("--mode", choices=["live", "dry_run"], default="live")
    start.set_defaults(func=cmd_workflow_start)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
