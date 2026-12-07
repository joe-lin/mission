"""logwatch 采集器回归：错误识别、脱敏、幂等 fingerprint、聚合、断点续传。"""
import pytest

from logwatch import collector, state
from logwatch.run import Aggregator


def test_error_detection_by_regex_and_priority():
    assert collector.is_error_line("2026-12-07 ERROR upstream timeout")
    assert collector.is_error_line("Traceback (most recent call last):")
    assert collector.is_error_line("some info", priority="3")
    assert not collector.is_error_line("some info", priority="6")
    assert not collector.is_error_line("all is fine")


def test_redact_secrets_and_phone_email():
    raw = (
        "api_key=abc123 token=xyz password=p@ss "
        "Authorization: Bearer eyJhbGciOi contact 13800138000 a@b.com"
    )
    out = collector.redact(raw)
    assert "abc123" not in out
    assert "xyz" not in out
    assert "eyJhbGciOi" not in out
    assert "13800138000" not in out
    assert "a@b.com" not in out
    assert "<redacted>" in out


def test_fingerprint_stable_and_distinct():
    a = "ERROR 502 upstream timeout at 18:00:01"
    b = "ERROR 502 upstream timeout at 18:05:59"
    assert collector.fingerprint("nginx", a) == collector.fingerprint("nginx", b)
    assert collector.fingerprint("nginx", a) != collector.fingerprint("redis", a)
    assert collector.fingerprint("nginx", a) != collector.fingerprint("nginx", "ERROR 503")


def test_build_event_shape_and_idempotent_id():
    fp = collector.fingerprint("nginx", "ERROR 502 upstream timeout")
    event = collector.build_event(
        service="nginx", line="ERROR 502 upstream timeout", fp=fp, count=7,
        first_seen="t0", last_seen="t1", host="prod-01",
    )
    assert event["type"] == "linux.log.error"
    assert event["subject"] == "prod-01/nginx"
    assert event["count"] == 7
    assert event["event_id"] == f"linuxlog-nginx-{fp[:12]}"


def test_aggregator_counts_within_window_and_flushes():
    agg = Aggregator(window_s=60)
    now = 1000.0
    for _ in range(5):
        agg.add("fp-1", now=now)
    assert agg.flush(now=now) == []  # 窗口未满不发送

    ready = agg.flush(now=now + 61)
    assert len(ready) == 1
    assert ready[0][0] == "fp-1"
    assert ready[0][1]["count"] == 5


def test_state_roundtrip(tmp_path):
    path = tmp_path / "state.json"
    state.save(str(path), {"cursor": "abc", "offset": 123})
    assert state.load(str(path)) == {"cursor": "abc", "offset": 123}
    assert state.load(str(tmp_path / "missing.json")) == {}
