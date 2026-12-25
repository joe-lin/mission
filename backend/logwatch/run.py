"""logwatch 主循环：读日志 → 聚合 → 推送 → 存断点。

用法：
    python -m logwatch.run --service nginx --source journal --unit nginx \
        --url https://mission.example/api/v1/sources/webhook/ingest \
        --token "$LOGWATCH_TOKEN" --state-file /var/lib/logwatch/nginx.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

from . import collector, sender, state

_RUNNING = True


def _stop(signum, frame):  # noqa: ARG001
    global _RUNNING
    _RUNNING = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _journal_lines(unit: str, cursor: str):
    """yield (line, cursor, priority)；从上次 cursor 续读。"""
    cmd = ["journalctl", "-u", unit, "-f", "--output=json", "--no-pager"]
    if cursor:
        cmd.extend(["--after-cursor", cursor])
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            raw = raw.strip()
            if not raw:
                continue
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            line = str(entry.get("MESSAGE") or "")
            next_cursor = str(entry.get("__CURSOR") or cursor)
            priority = str(entry.get("PRIORITY") or "")
            yield line, next_cursor, priority
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _file_lines(path: str, offset: int):
    """yield (line, offset, priority='')；记录字节 offset，兼容轮转。"""
    with open(path, "rb") as f:
        f.seek(offset)
        while _RUNNING:
            raw = f.readline()
            if not raw:
                time.sleep(0.5)
                continue
            offset += len(raw)
            yield raw.decode("utf-8", errors="replace").rstrip("\r\n"), offset, ""


class Aggregator:
    """滑动窗口聚合：同 fingerprint 在窗口内只发一次，带 count 累加。"""

    def __init__(self, window_s: int = 60):
        self.window_s = max(1, window_s)
        self._buckets: dict[str, dict] = {}

    def add(self, fp: str, *, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        bucket = self._buckets.get(fp)
        if bucket is None or now - bucket["start"] >= self.window_s:
            self._buckets[fp] = {"start": now, "count": 1, "first": _now(), "last": _now()}
            return None  # 窗口开始，等窗口结束再发
        bucket["count"] += 1
        bucket["last"] = _now()
        return None

    def flush(self, *, now: float | None = None) -> list[tuple[str, dict]]:
        now = time.time() if now is None else now
        ready = [(fp, b) for fp, b in self._buckets.items() if now - b["start"] >= self.window_s]
        for fp, _ in ready:
            self._buckets.pop(fp, None)
        return ready


def run(args) -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    saved = state.load(args.state_file)
    agg = Aggregator(window_s=args.window_s)
    last_cursor = str(saved.get("cursor") or "")
    last_offset = int(saved.get("offset") or 0)

    pattern = re.compile(args.pattern, re.IGNORECASE) if args.pattern else None
    security_rules = collector.load_alert_rules() if args.security_rules else None
    source = _journal_lines(args.unit or "", last_cursor) if args.source == "journal" \
        else _file_lines(args.path or "", last_offset)

    def persist(cursor: str = "", offset: int = 0) -> None:
        data = state.load(args.state_file)
        if cursor:
            data["cursor"] = cursor
        if offset:
            data["offset"] = offset
        data["updated_at"] = _now()
        state.save(args.state_file, data)

    last_flush = time.time()
    for line, position, priority in source:
        if not _RUNNING:
            break
        security_hits = collector.security_matches(line, rules=security_rules) if security_rules else []
        is_error = bool(security_hits) or collector.is_error_line(line, priority=priority, pattern=pattern)
        if not is_error:
            if args.source == "file":
                persist(offset=int(position))
            elif position:
                persist(cursor=str(position))
            continue
        if security_hits:
            line = f"[security:{','.join(h['id'] for h in security_hits)}] {line}"

        fp = collector.fingerprint(args.service, line)
        agg.add(fp)

        if args.source == "file":
            persist(offset=int(position))
        elif position:
            persist(cursor=str(position))

        # 窗口到点即冲刷；与循环间隔解耦，保证低峰也有输出。
        if time.time() - last_flush >= args.window_s:
            for ready_fp, bucket in agg.flush():
                event = collector.build_event(
                    service=args.service, line=args.line or line, fp=ready_fp,
                    count=bucket["count"], first_seen=bucket["first"],
                    last_seen=bucket["last"], priority=priority, host=args.host,
                )
                result = sender.post_event(args.url, args.token, event, retries=args.retries)
                print(f"[logwatch] {ready_fp[:12]} x{bucket['count']} -> {result}", flush=True)
            last_flush = time.time()

    # 退出前冲刷剩余桶（即使没到窗口），避免漏报最后一条。
    for ready_fp, bucket in agg.flush():
        event = collector.build_event(
            service=args.service, line=args.line or "日志错误（详见服务日志）", fp=ready_fp,
            count=bucket["count"], first_seen=bucket["first"], last_seen=bucket["last"],
            host=args.host,
        )
        result = sender.post_event(args.url, args.token, event, retries=args.retries)
        print(f"[logwatch] flush-on-exit {ready_fp[:12]} x{bucket['count']} -> {result}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Mission logwatch collector")
    parser.add_argument("--service", required=True, help="服务名，用于 subject/fingerprint")
    parser.add_argument("--source", choices=("journal", "file"), default="journal")
    parser.add_argument("--unit", default="", help="systemd unit（source=journal）")
    parser.add_argument("--path", default="", help="日志文件路径（source=file）")
    parser.add_argument("--url", required=True, help="Mission ingest webhook URL")
    parser.add_argument("--token", default=os.environ.get("LOGWATCH_TOKEN", ""))
    parser.add_argument("--state-file", required=True)
    parser.add_argument("--window-s", type=int, default=60)
    parser.add_argument("--pattern", default="", help="覆盖默认错误正则")
    parser.add_argument("--security-rules", action="store_true", help="启用 alert_rules.yaml 安全告警识别")
    parser.add_argument("--line", default="", help="覆盖推送到 Mission 的样例行（脱敏前）")
    parser.add_argument("--host", default="")
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args()

    if not args.token:
        parser.error("需要 --token 或环境变量 LOGWATCH_TOKEN")
    if args.source == "journal" and not args.unit:
        parser.error("source=journal 需要 --unit")
    if args.source == "file" and not args.path:
        parser.error("source=file 需要 --path")
    if not args.url.startswith(("http://", "https://")):
        parser.error("--url 必须是 http(s) 地址")

    run(args)


if __name__ == "__main__":
    main()
