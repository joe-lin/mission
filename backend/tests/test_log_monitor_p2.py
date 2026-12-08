"""P2 联调回归：webhook 正文进入 Agent 资料文件、fingerprint 去重键可用。"""
import json

from app.services import event_worker, rule_extensions


class _Row:
    event_id = "p2-webhook-row"
    source = "webhook"
    type = "linux.log.error"
    subject = "prod-01/nginx"
    link = ""
    detail = "ERROR 502 upstream timeout api_key=secret123"
    summary = "nginx err x12"
    payload_json = json.dumps({
        "fingerprint": "fp-abc",
        "count": 12,
        "severity": "error",
    })


def test_webhook_top_level_fields_enter_agent_data_file():
    row = _Row()
    payload = event_worker._load_payload(row)
    path = event_worker._write_data_file(row, payload)
    try:
        data = json.loads(open(path, encoding="utf-8").read())
        assert data["context"]["detail"].startswith("ERROR 502")
        assert data["context"]["fingerprint"] == "fp-abc"
        assert data["context"]["count"] == 12
        assert data["context"]["severity"] == "error"
    finally:
        import os
        os.unlink(path)


def test_ingest_preserves_detail_in_payload(monkeypatch):
    """webhook detail 必须进 payload_json，否则 Agent 资料文件看不到日志正文。"""
    from app.sources.base import NormalizedEvent
    from app.sources import builtin_webhook

    events = builtin_webhook.source.normalize(
        headers={},
        body={"event_id": "e1", "type": "linux.log.error", "detail": "ERROR 502 upstream"},
    )
    assert events[0].detail == "ERROR 502 upstream"
    assert "detail" not in events[0].extra  # extra 不含 detail，需入站层补写


def test_dedupe_key_supports_fingerprint():
    ext = {"dedupe": {"key": "{source}:{type}:{subject}:{fingerprint}", "window_s": 86400}}
    key = rule_extensions.compute_dedupe_key(_Row(), ext)
    assert key == "webhook:linux.log.error:prod-01/nginx:fp-abc"
    assert "{" not in key
