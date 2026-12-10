"""AKShare 股票数据源（从 uniStock 移植并适配 Mission）。

设计要点：
- 免费、无需 token，覆盖 A 股 / 港股 / 美股 OHLCV + 个股基本面 + 新闻舆情；
- **lazy import akshare**：未安装时模块仍可 import，仅在真正取数时报可用性与降级；
- 失败降级不抛异常（与 chat_tools 工具契约一致）：单只失败只记 warning，不影响其余；
- 输出统一 normalize 成 open/high/low/close/volume/amount，供下游 Agent 稳定消费。

来源：uniStock/backend/akshare_loader.py 与 uniStock/backend/test.py（新闻）
      https://github.com/akfamily/akshare
"""
from __future__ import annotations

import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

_FINANCE_TIMEOUT_S = 15.0  # 新浪财务摘要常读超时；超过即用已有数据降级，避免拖垮整个 workflow 节点


def _call_with_timeout(fn, timeout_s: float, label: str, code: str):
    """在 daemon 线程里调用 fn，超时返回 None（不阻断进程退出）。"""
    box: dict[str, Any] = {"done": False, "value": None, "error": None}

    def _run():
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            box["done"] = True

    t = threading.Thread(target=_run, daemon=True, name=f"akshare-{label}")
    t.start()
    t.join(timeout_s)
    if not box["done"]:
        logger.warning("akshare %s 超时（%.0fs）%s：已降级", label, timeout_s, code)
        return None
    if box["error"] is not None:
        logger.warning("akshare %s失败 %s: %s", label, code, box["error"])
        return None
    return box["value"]

_INTERVAL_MAP = {"1D": "daily", "1W": "weekly", "1M": "monthly"}


def _is_a_share(code: str) -> bool:
    c = str(code or "").strip()
    if c.upper().endswith((".SZ", ".SH", ".BJ")) or c.lower().startswith(("sz", "sh", "bj")):
        return True
    # 裸 6 位数字（沪深京 A 股代码），如 600519 / 000572 / 830001
    return c.isdigit() and len(c) == 6


def _is_hk(code: str) -> bool:
    return str(code or "").strip().upper().endswith(".HK")


def _is_us(code: str) -> bool:
    return str(code or "").strip().upper().endswith(".US")


def is_available() -> bool:
    """akshare 是否已安装（不触发网络）。"""
    try:
        import akshare  # noqa: F401
        return True
    except ImportError:
        return False


class AKShareLoader:
    """AKShare 通用行情加载器（OHLCV + 个股基本面，free / no auth）。"""

    name = "akshare"
    requires_auth = False

    def fetch(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        *,
        interval: str = "1D",
    ) -> dict[str, Any]:
        """批量取 OHLCV，返回 {code: DataFrame}；单只失败跳过。"""
        if not is_available():
            logger.warning("akshare 未安装，跳过行情抓取；请 pip install akshare")
            return {}
        import akshare as ak

        result: dict[str, Any] = {}
        for code in codes:
            df = _call_with_timeout(
                lambda: self._fetch_one(ak, str(code).strip(), start_date, end_date, interval),
                _FINANCE_TIMEOUT_S, "行情", code,
            )
            if df is not None and not df.empty:
                result[code] = df
        return result

    def _fetch_one(self, ak: Any, code: str, start_date: str, end_date: str, interval: str) -> Any:
        if _is_a_share(code):
            return self._fetch_a_share(ak, code, start_date, end_date)
        if _is_hk(code):
            return self._fetch_hk(ak, code, start_date, end_date)
        if _is_us(code):
            return self._fetch_us(ak, code, start_date, end_date)
        # 无后缀默认按 A 股裸代码处理（如 600519 / 000572）
        return self._fetch_a_share(ak, code, start_date, end_date)

    @staticmethod
    def _date_slice(df: Any, start_date: str, end_date: str) -> Any:
        """按日期字符串切片（index 为 datetime）。"""
        try:
            return df.loc[start_date:end_date]
        except Exception:  # noqa: BLE001
            return df

    def _fetch_a_share(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        symbol = code.split(".")[0]
        sd, ed = start_date.replace("-", ""), end_date.replace("-", "")
        df = ak.stock_zh_a_daily(symbol=symbol, start_date=sd, end_date=ed, adjust="qfq")
        return self._normalize(df) if df is not None and not df.empty else None

    def _fetch_hk(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        symbol = code.upper().replace(".HK", "")
        df = ak.stock_hk_daily(symbol=symbol, adjust="qfq")
        if df is None or df.empty:
            return None
        return self._date_slice(self._normalize(df), start_date, end_date)

    def _fetch_us(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        symbol = code.upper().replace(".US", "")
        df = ak.stock_us_daily(symbol=symbol, adjust="qfq")
        if df is None or df.empty:
            return None
        return self._date_slice(self._normalize(df), start_date, end_date)

    @staticmethod
    def _normalize(df: Any) -> Any:
        """把 AKShare 中英文列名统一成 open/high/low/close/volume/amount，datetime 索引。"""
        import pandas as pd

        df = df.copy()
        col_map_cn = {
            "开盘": "open", "最高": "high", "最低": "low", "收盘": "close",
            "成交量": "volume", "成交额": "amount", "日期": "date_id",
        }
        col_map_en = {
            "date": "date_id", "open": "open", "high": "high", "low": "low",
            "close": "close", "volume": "volume", "amount": "amount",
        }
        df = df.rename(columns=col_map_cn)
        df = df.rename(columns=col_map_en)
        if "date_id" not in df.columns:
            for candidate in ("日期", "date", "trade_date"):
                if candidate in df.columns:
                    df = df.rename(columns={candidate: "date_id"})
                    break
        if "date_id" not in df.columns:
            return df
        df["date_id"] = pd.to_datetime(df["date_id"])
        df = df.set_index("date_id").sort_index()
        for col in ("open", "high", "low", "close", "volume", "amount"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        cols = [c for c in ("open", "high", "low", "close", "volume", "amount") if c in df.columns]
        df = df[cols].dropna(subset=["open", "high", "low", "close"])
        if "amount" not in df.columns:
            df["amount"] = 0.0
        return df

    def fetch_fundamentals(self, code: str) -> dict[str, str]:
        """取个股基本面（东财个股信息 + 新浪财务摘要），失败降级为空 dict。"""
        if not is_available():
            return {}
        import akshare as ak

        symbol = str(code or "").strip().split(".")[0]
        out: dict[str, str] = {}
        # 东财个股信息（公司名/行业/市值/PE/PB 等）
        info = _call_with_timeout(
            lambda: ak.stock_individual_info_em(symbol=symbol),
            _FINANCE_TIMEOUT_S, "个股信息", code,
        )
        if info is not None and not info.empty:
            for _, row in info.iterrows():
                key, val = row.get("item"), row.get("value")
                if key and val is not None:
                    out[str(key)] = str(val)
        # 新浪财务摘要（最近几期关键指标）；超时/失败时保留已取到的东财数据
        fin = _call_with_timeout(
            lambda: ak.stock_financial_abstract(symbol=symbol),
            _FINANCE_TIMEOUT_S, "财务摘要", code,
        )
        if fin is not None and not fin.empty:
            cols = [c for c in fin.columns if "报告期" in str(c) or "202" in str(c)]
            for c in cols[:4]:
                out[f"财务摘要-{c}"] = str(fin[c].dropna().tolist()[:4])
        if not out:
            out["提示"] = f"AKShare 基本面数据暂不可用（{code}）：上游接口超时或失败，已降级。"
        return out

    def fetch_news(self, code: str, limit: int = 5) -> list[dict[str, str]]:
        """取个股新闻并按关键词推断情感（移植 uniStock/test.py 的 get_stock_news）。

        返回 [{"title": ..., "sentiment": positive/negative/neutral, "time": ...}, ...]；
        失败/无数据时返回带 neutral 提示的单条，不抛异常。
        """
        fallback = [{"title": f"{code} 暂无最新新闻", "sentiment": "neutral", "time": ""}]
        if not is_available():
            return fallback
        import akshare as ak

        symbol = str(code or "").strip().split(".")[0]
        try:
            try:
                import pandas as pd
                pd.set_option("string_storage", "python")  # 规避 pyarrow backend 下的 str 异常
            except Exception:  # noqa: BLE001
                pass
            df = _call_with_timeout(
                lambda: ak.stock_news_em(symbol=symbol),
                _FINANCE_TIMEOUT_S, "新闻", code,
            )
            if df is None or df.empty:
                return fallback
            news: list[dict[str, str]] = []
            for _, row in df.head(max(1, min(int(limit or 5), 20))).iterrows():
                title = str(row.get("新闻标题", "") or "")
                t = str(row.get("发布时间", "") or "")
                news.append({"title": title, "sentiment": infer_sentiment(title), "time": t})
            return news or fallback
        except Exception as exc:  # noqa: BLE001
            logger.warning("akshare 新闻失败 %s: %s", code, exc)
            return fallback


# 情感关键词（移植 uniStock/backend/test.py）
_POSITIVE_KEYWORDS = [
    "增长", "上涨", "利好", "突破", "创新高", "超预期", "大涨", "强劲",
    "盈利", "买入", "增持", "上调", "回暖", "反弹", "新高", "看好",
    "加速", "扩张", "丰收", "提升",
]
_NEGATIVE_KEYWORDS = [
    "下跌", "利空", "下调", "减持", "亏损", "暴跌", "风险", "承压",
    "下滑", "缩水", "卖出", "警告", "处罚", "违规", "退市", "低迷",
    "萎缩", "收缩", "恶化", "负增长",
]


def infer_sentiment(title: str) -> str:
    """按关键词数量判断标题情感：positive / negative / neutral。"""
    text = str(title or "")
    pos = sum(1 for kw in _POSITIVE_KEYWORDS if kw in text)
    neg = sum(1 for kw in _NEGATIVE_KEYWORDS if kw in text)
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    return "neutral"


stock_loader = AKShareLoader()

__all__ = [
    "AKShareLoader", "stock_loader", "is_available", "infer_sentiment",
    "_is_a_share", "_is_hk", "_is_us",
]
