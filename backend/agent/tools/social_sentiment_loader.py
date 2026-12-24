"""个股社媒情绪加载器（无 key 兜底 + Finnhub 接口预留）。

设计要点：
- 情绪口径与 news 完全一致：positive / negative / neutral（利好 / 利空 / 中性）三档；
- 数据源优先级：
    1) FINNHUB_API_KEY 已配置 → Finnhub stock/social-sentiment（Reddit/X 聚合社媒情绪，
       按 bullish/bearish/neutral 计数判档）——接口预留，配 key 即用；
    2) 无 key / 失败 → AKShare 东方财富股吧人气榜(stock_hot_rank_detail_realtime_em)
       + 千股千评关注度(stock_em_comment) 作为社媒热度代理，结合个股新闻标题关键词
       (infer_sentiment) 判情绪档位；
    3) 全部失败 → 返回带 reason 的降级结构，不抛异常、不阻断工作流。
- lazy import akshare；所有外部调用走超时降级。
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

_FINNHUB_TIMEOUT_S = 8.0
_FINNHUB_URL = "https://finnhub.io/api/v1/stock/social-sentiment"


def _empty(reason: str = "") -> dict[str, Any]:
    return {
        "items": [], "positive": 0, "negative": 0, "neutral": 0,
        "label": "中性", "source": "none", "reason": reason,
    }


def _label_from_counts(pos: int, neg: int) -> str:
    """与 news 一致的三档判定：利好 / 利空 / 中性。"""
    if pos > neg:
        return "利好"
    if neg > pos:
        return "利空"
    return "中性"


class SocialSentimentLoader:
    """社媒情绪加载器（无状态单例 social_loader）。"""

    last_error: str = ""

    def fetch_social_sentiment(self, code: str, limit: int = 10) -> dict[str, Any]:
        self.last_error = ""
        symbol = str(code or "").strip()

        # 1) Finnhub（预留：仅当配置 FINNHUB_API_KEY 时启用）
        api_key = os.getenv("FINNHUB_API_KEY", "").strip()
        if api_key:
            out = self._fetch_finnhub(symbol, api_key)
            if out["items"] or out["source"] != "none":
                return out
            # Finnhub 失败则继续走无 key 兜底

        # 2) 无 key 兜底：东方财富股吧热度 + 新闻标题关键词（仅 A 股）
        from tools import akshare_loader

        bare = symbol.split(".")[0]
        if not akshare_loader._is_a_share(bare):
            reason = "东方财富股吧/新闻仅覆盖 A 股；美股社媒情绪需配置 FINNHUB_API_KEY（当前未启用）"
            self.last_error = reason
            return _empty(reason)
        return self._fetch_eastmoney_proxy(symbol, limit=limit)

    def _fetch_finnhub(self, symbol: str, api_key: str) -> dict[str, Any]:
        """Finnhub 原生社媒情绪（bullish/bearish/neutral）；配 key 即用。"""
        import time

        bare = str(symbol or "").split(".")[0].upper()
        to_ts = int(time.time())
        from_ts = to_ts - 7 * 86400
        qs = urllib.parse.urlencode({
            "symbol": bare, "from": from_ts, "to": to_ts, "token": api_key,
        })
        req = urllib.request.Request(f"{_FINNHUB_URL}?{qs}", headers={"User-Agent": "mission/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=_FINNHUB_TIMEOUT_S) as resp:
                raw = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            self.last_error = f"Finnhub: {type(exc).__name__}: {exc}"
            logger.warning("finnhub 社媒情绪失败 %s: %s", symbol, self.last_error)
            return _empty(self.last_error)

        social = (raw or {}).get("social") or []
        if not social:
            return _empty("Finnhub 无社媒情绪数据")
        pos = sum(int(b.get("bullish", 0) or 0) for b in social)
        neg = sum(int(b.get("bearish", 0) or 0) for b in social)
        neu = sum(int(b.get("neutral", 0) or 0) for b in social)
        return {
            "items": [
                {"label": "利好" if int(b.get("bullish", 0) or 0) > int(b.get("bearish", 0) or 0)
                 else "利空" if int(b.get("bearish", 0) or 0) > int(b.get("bullish", 0) or 0) else "中性",
                 "text": f"社媒情绪点 {b.get('at', '')}：看多 {b.get('bullish', 0)} / 看空 {b.get('bearish', 0)} / 中性 {b.get('neutral', 0)}"}
                for b in social[-limit:]
            ],
            "positive": pos, "negative": neg, "neutral": neu,
            "label": _label_from_counts(pos, neg), "source": "finnhub", "reason": "",
        }

    def _fetch_eastmoney_proxy(self, symbol: str, limit: int = 10) -> dict[str, Any]:
        """无 key 兜底：东方财富股吧人气/千股千评 + 新闻标题关键词判档。"""
        from tools import akshare_loader

        errors: list[str] = []
        hot_rank = akshare_loader._call_with_timeout(
            lambda: self._eastmoney_hot_rank(symbol),
            akshare_loader._FINANCE_TIMEOUT_S, "股吧人气", symbol, errors=errors,
        )
        news = akshare_loader._call_with_timeout(
            lambda: akshare_loader.stock_loader.fetch_news(symbol, limit=limit),
            akshare_loader._FINANCE_TIMEOUT_S, "社媒代理", symbol, errors=errors,
        )
        if hot_rank is None and not news:
            reason = "; ".join(errors) or "东方财富股吧/新闻数据不可用"
            self.last_error = reason
            return _empty(reason)

        items: list[dict[str, str]] = []
        pos = neg = neu = 0
        for n in (news or []):
            if "暂无最新新闻" in str(n.get("title", "")):
                continue
            label = {"positive": "利好", "negative": "利空", "neutral": "中性"}.get(
                n.get("sentiment", "neutral"), "中性"
            )
            pos += label == "利好"
            neg += label == "利空"
            neu += label == "中性"
            items.append({"label": label, "text": f"{n.get('title', '')}" + (f"（{n.get('time', '')}）" if n.get("time") else "")})

        if hot_rank:
            rank_text = "、".join(str(x) for x in hot_rank[:3])
            items.append({"label": "中性", "text": f"股吧人气榜排名（东方财富）：{rank_text}"})

        if not items:
            reason = "股吧人气与新闻均无有效内容"
            self.last_error = reason
            return _empty(reason)

        self.last_error = ""
        return {
            "items": items[:limit],
            "positive": pos, "negative": neg, "neutral": neu,
            "label": _label_from_counts(pos, neg),
            "source": "eastmoney_proxy", "reason": "",
        }

    @staticmethod
    def _eastmoney_hot_rank(symbol: str) -> list[str]:
        """东方财富个股人气榜实时排名（源自 guba.eastmoney.com），取最近若干排名。"""
        import akshare as ak

        bare = str(symbol or "").split(".")[0]
        # 东方财富人气榜要求带 sh/sz 前缀
        from tools.akshare_loader import AKShareLoader
        full = AKShareLoader._a_share_symbol(bare)
        fn = getattr(ak, "stock_hot_rank_detail_realtime_em", None)
        if fn is None:
            return []
        df = fn(symbol=full.upper())
        if df is None or getattr(df, "empty", True):
            return []
        rank_col = next((c for c in df.columns if "排名" in str(c)), None)
        if rank_col is None:
            return []
        return [str(x) for x in df[rank_col].dropna().tolist()[-5:]]


social_loader = SocialSentimentLoader()

__all__ = ["SocialSentimentLoader", "social_loader"]
