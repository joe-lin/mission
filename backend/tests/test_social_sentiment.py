"""社媒情绪接入契约测试（无 key 兜底 + Finnhub 接口预留 + 三档口径）。"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND / "agent"))
sys.path.insert(0, str(_BACKEND / "scripts"))


def test_label_from_counts_three_tiers():
    from tools.social_sentiment_loader import _label_from_counts
    assert _label_from_counts(5, 2) == "利好"
    assert _label_from_counts(1, 4) == "利空"
    assert _label_from_counts(3, 3) == "中性"
    assert _label_from_counts(0, 0) == "中性"


def test_finnhub_prewired_and_used_when_key_present(monkeypatch):
    """配 FINNHUB_API_KEY 时优先 Finnhub，bullish/bearish 聚合为三档。"""
    from tools import social_sentiment_loader as mod

    monkeypatch.setenv("FINNHUB_API_KEY", "test-key")
    monkeypatch.setattr(
        social_sentiment_loader_class := mod.SocialSentimentLoader,
        "_fetch_finnhub",
        lambda self, symbol, key: {
            "items": [{"label": "利好", "text": "社媒情绪点"}],
            "positive": 8, "negative": 2, "neutral": 1,
            "label": "利好", "source": "finnhub", "reason": "",
        },
    )
    out = social_sentiment_loader_class().fetch_social_sentiment("600519")
    assert out["source"] == "finnhub"
    assert out["label"] == "利好"
    assert out["positive"] == 8 and out["negative"] == 2


def test_no_key_falls_back_to_proxy(monkeypatch):
    """无 key 时走东方财富股吧热度+新闻关键词兜底。"""
    from tools import social_sentiment_loader as mod

    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    loader = mod.SocialSentimentLoader()
    monkeypatch.setattr(loader, "_fetch_eastmoney_proxy", lambda symbol, limit=10: {
        "items": [{"label": "利空", "text": "监管处罚"}],
        "positive": 0, "negative": 1, "neutral": 0,
        "label": "利空", "source": "eastmoney_proxy", "reason": "",
    })
    out = loader.fetch_social_sentiment("002304")
    assert out["source"] == "eastmoney_proxy"
    assert out["label"] == "利空"


def test_proxy_degrades_without_crashing(monkeypatch):
    """股吧/新闻全部不可用时返回带 reason 的降级结构，不抛异常。"""
    from tools import akshare_loader, social_sentiment_loader as mod

    monkeypatch.setattr(akshare_loader, "_call_with_timeout", lambda *a, **k: None)
    out = mod.social_loader._fetch_eastmoney_proxy("002304")
    assert out["items"] == [] and out["source"] == "none"
    assert out["label"] == "中性" and out["reason"]


def test_format_social_three_tiers_and_reason():
    from stock_market_data import _fmt_social
    text = _fmt_social({
        "items": [{"label": "利好", "text": "业绩超预期"}],
        "positive": 3, "negative": 1, "neutral": 2,
        "label": "利好", "source": "eastmoney_proxy", "reason": "部分降级",
    }, "600519")
    assert "社媒情绪 600519" in text
    assert "[利好] 业绩超预期" in text
    assert "利好 3 / 利空 1 / 中性 2" in text
    assert "降级说明：部分降级" in text


def test_workflow_social_data_has_script():
    from app.workflows.stock_investment.workflow import stock_investment_workflow
    nodes = {n.id: n for n in stock_investment_workflow().nodes}
    sd = nodes["social-data"]
    assert sd.script_path == "scripts/stock_social.py"
    assert "social-data" in nodes["debate"].depends_on


def test_stock_social_script_injects_aspect():
    """薄壳脚本注入 aspect=social 后委托主脚本。"""
    out = subprocess.run(
        [sys.executable, str(_BACKEND / "scripts" / "stock_social.py")],
        input=json.dumps({"symbol": "600519"}),
        capture_output=True, text=True, timeout=30,
    )
    assert out.returncode == 0
    assert "社媒情绪" in out.stdout
