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

import inspect
import logging
import re
import threading
from typing import Any

logger = logging.getLogger(__name__)

_FINANCE_TIMEOUT_S = 15.0  # 新浪财务摘要常读超时；超过即用已有数据降级，避免拖垮整个 workflow 节点
MAX_SYMBOLS = 3  # 单次工作流最多分析的标的数（串行取数，避免超时与输出膨胀）

# 常见中文名→代码兜底：AKShare 代码名称接口偶发超时/列名变化时仍能解析。
_NAME_ALIAS = {
    "洋河股份": "002304", "贵州茅台": "600519", "五粮液": "000858",
    "泸州老窖": "000568", "山西汾酒": "600809", "宁德时代": "300750",
    "比亚迪": "002594", "招商银行": "600036", "中国平安": "601318",
    "万科A": "000002", "美的集团": "000333", "格力电器": "000651",
}


def _call_with_timeout(fn, timeout_s: float, label: str, code: str, errors: list[str] | None = None):
    """在 daemon 线程里调用 fn，超时返回 None（不阻断进程退出）。

    errors 非空时把超时/异常摘要写入，供上游降级文案暴露真实原因。
    """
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
        msg = f"{label} 超时（{timeout_s:.0f}s）"
        logger.warning("akshare %s %s：已降级", msg, code)
        if errors is not None:
            errors.append(msg)
        return None
    if box["error"] is not None:
        msg = f"{label} 失败 {type(box['error']).__name__}: {box['error']}"
        logger.warning("akshare %s", msg)
        if errors is not None:
            errors.append(msg)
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
    """美股代码：带 .US 后缀，或 1~5 位英文字母的裸 ticker（如 SNDK / AAPL）。"""
    c = str(code or "").strip().upper()
    return c.endswith(".US") or bool(re.fullmatch(r"[A-Z]{1,5}", c))


# 代码形状匹配（按文本出现位置收集，忽略中文说明/噪声词）：
# - sh/sz/bj 前缀 + 6 位 A 股；裸 6 位 / 带 .SH/.SZ/.BJ 后缀
# - 4~5 位 + .HK 港股
# - 1~5 位大写美股 ticker（可带 .US）；禁止前导 . 避免把 600519.SH 的 SH 误认成 ticker
_CODE_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9])(?:sh|sz|bj)\d{6}(?![A-Za-z0-9])", re.I),
    re.compile(r"(?<![A-Za-z0-9])\d{6}(?:\.(?:SH|SZ|BJ))?(?![A-Za-z0-9])", re.I),
    re.compile(r"(?<![A-Za-z0-9])\d{4,5}\.HK(?![A-Za-z0-9])", re.I),
    re.compile(r"(?<![A-Za-z0-9.])[A-Z]{1,5}(?:\.US)?(?![A-Za-z0-9])"),
)
# 大写英文常见词/缩写，不是股票代码
_TICKER_STOPWORDS = frozenset({
    "A", "I", "AI", "US", "UK", "HK", "CN", "ETF", "IPO", "CEO", "CFO",
    "USD", "CNY", "API", "AND", "OR", "THE", "FOR", "BUY", "SELL",
})


def _canonical_code(token: str) -> str:
    """统一代码写法：去掉 sh/sz/bj 前缀与 .SH/.SZ/.BJ 后缀，其余转大写。"""
    t = str(token or "").strip().upper()
    m = re.fullmatch(r"(?:SH|SZ|BJ)(\d{6})", t)
    if m:
        return m.group(1)
    m = re.fullmatch(r"(\d{6})\.(?:SH|SZ|BJ)", t)
    if m:
        return m.group(1)
    return t


def normalize_symbols(
    raw: str | list | tuple | set | None, *, limit: int = MAX_SYMBOLS,
) -> tuple[list[str], list[str]]:
    """把工具/入口/脚本的 symbol 字段归一化为规范代码列表。

    返回 (codes, issues)：
    - codes：按出现顺序去重、最多 limit 个的规范代码；
    - issues：非空表示输入非法或超标，调用方应拒绝启动/快速降级，不得把原串送进 AKShare。

    支持多个代码混排（逗号/空格/中文分隔）、中文别名（_NAME_ALIAS）与中英文噪声；
    无法识别的中文名/混合串与超过 limit 的情况都会给出明确 issues。
    """
    if raw is None:
        return [], []
    if isinstance(raw, (list, tuple, set)):
        text = ", ".join(str(x or "").strip() for x in raw if str(x or "").strip())
    else:
        text = str(raw or "").strip()
    if not text:
        return [], []

    found: list[tuple[int, str]] = []
    for pattern in _CODE_PATTERNS:
        for m in pattern.finditer(text):
            token = _canonical_code(m.group(0))
            if token and token not in _TICKER_STOPWORDS:
                found.append((m.start(), token))
    for name, code in _NAME_ALIAS.items():
        pos = text.find(name)
        if pos >= 0:
            found.append((pos, code))

    found.sort(key=lambda item: item[0])
    codes: list[str] = []
    for _, code in found:
        if code not in codes:
            codes.append(code)

    issues: list[str] = []
    if not codes:
        issues.append(
            f"无法识别股票代码：{text[:60]}（请提供 600519 / 00700.HK / AAPL.US 等规范代码）"
        )
    elif len(codes) > limit:
        issues.append(f"标的数量超过上限 {limit} 个：{', '.join(codes)}；请分批分析")
        codes = codes[:limit]
    return codes, issues


def is_available() -> bool:
    """akshare 是否已安装（不触发网络）；导入失败时打印根因便于定位镜像缺依赖。"""
    try:
        import akshare  # noqa: F401
        return True
    except Exception as exc:  # noqa: BLE001 - 传递依赖缺失/版本冲突都算不可用
        logger.warning("akshare 不可用：%s: %s", type(exc).__name__, exc)
        return False


class AKShareLoader:
    """AKShare 通用行情加载器（OHLCV + 个股基本面，free / no auth）。"""

    name = "akshare"
    requires_auth = False
    last_error: str = ""  # 最近一次取数失败的真实原因，供降级文案暴露

    def fetch(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        *,
        interval: str = "1D",
    ) -> dict[str, Any]:
        """批量取 OHLCV，返回 {code: DataFrame}；单只失败跳过。"""
        self.last_error = ""
        if not is_available():
            self.last_error = "akshare 未安装"
            logger.warning("akshare 未安装，跳过行情抓取；请 pip install akshare")
            return {}
        import akshare as ak

        result: dict[str, Any] = {}
        for code in codes:
            errors: list[str] = []
            df = _call_with_timeout(
                lambda: self._fetch_one(ak, str(code).strip(), start_date, end_date, interval),
                _FINANCE_TIMEOUT_S, "行情", code, errors=errors,
            )
            if df is not None and not df.empty:
                result[code] = df
            elif errors:
                self.last_error = "; ".join(errors)
        return result

    def _fetch_one(self, ak: Any, code: str, start_date: str, end_date: str, interval: str) -> Any:
        code = self._resolve_symbol(ak, code)
        if _is_a_share(code):
            return self._fetch_a_share(ak, code, start_date, end_date)
        if _is_hk(code):
            return self._fetch_hk(ak, code, start_date, end_date)
        if _is_us(code):
            return self._fetch_us(ak, code, start_date, end_date)
        # 无后缀默认按 A 股裸代码处理（如 600519 / 000572）
        return self._fetch_a_share(ak, code, start_date, end_date)

    @staticmethod
    def _resolve_symbol(ak: Any, code: str) -> str:
        """把中文股票名解析为代码（如 洋河股份→002304）；已是代码则原样返回。

        防呆：混合串/多标的/长句绝不进入全市场名称表；单次查表也加 3s 超时，
        避免上游网络挂起拖垮整个 script 节点。
        """
        code = str(code or "").strip()
        if not code or re.fullmatch(r"\d{6}(?:\.(?:SH|SZ|BJ))?", code, re.I) \
                or _is_hk(code) or _is_us(code) or "." in code \
                or code[:2].lower() in ("sh", "sz", "bj"):
            return code
        # 本地别名优先（接口慢/失败时仍可解析常见标的）
        alias = _NAME_ALIAS.get(code)
        if alias:
            return alias
        # 仅纯中文短名值得查全市场代码表；其余（如「闪迪 SNDK, NVDA」）直接返回。
        if not re.fullmatch(r"[\u4e00-\u9fff]{2,10}", code):
            return code
        try:
            df = _call_with_timeout(
                lambda: ak.stock_info_a_code_name(), 3.0, "股票名解析", code,
            )
            if df is None or df.empty:
                return code
            name_col = next((c for c in df.columns if "name" in str(c).lower() or "名称" in str(c)), None)
            code_col = next((c for c in df.columns if "code" in str(c).lower() or "代码" in str(c)), None)
            if not name_col or not code_col:
                return code
            # to_dict 保留原始列名（含中文），itertuples 对中文列名会改名导致匹配失败。
            for row in df.to_dict("records"):
                if str(row.get(name_col, "")).strip() == code:
                    resolved = str(row.get(code_col, "")).strip()
                    if resolved:
                        logger.info("股票名 %s 解析为代码 %s", code, resolved)
                        return resolved
                    break
        except Exception as exc:  # noqa: BLE001
            logger.warning("股票名解析失败 %s: %s", code, exc)
        return code

    @staticmethod
    def _date_slice(df: Any, start_date: str, end_date: str) -> Any:
        """按日期字符串切片（index 为 datetime）。"""
        try:
            return df.loc[start_date:end_date]
        except Exception:  # noqa: BLE001
            return df

    @staticmethod
    def _a_share_symbol(code: str) -> str:
        """把裸 6 位 A 股代码补成新浪接口要求的 sh/sz/bj 前缀格式。

        新浪 stock_zh_a_hist_sina / stock_zh_a_daily 要求 symbol 带交易所前缀；
        裸 "002304" 会请求到不存在的 hisdata 地址并返回空 → 节点永远抓不到数据。
        """
        c = str(code or "").strip().upper()
        if c.endswith((".SH", ".SZ", ".BJ")):
            return ("sh" if c.endswith(".SH") else "sz" if c.endswith(".SZ") else "bj") + c.split(".")[0]
        if c[:2].lower() in ("sh", "sz", "bj"):
            return c.lower()
        digits = c.split(".")[0]
        if digits.isdigit() and len(digits) == 6:
            prefix = "sh" if digits[0] in ("6", "9") else "sz" if digits[0] in ("0", "3") else "bj"
            return prefix + digits
        return c

    def _fetch_a_share(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        """多接口回退取 A 股日线，兼容 AKShare 新旧版本与新浪/东财数据源。

        - 新浪接口要求带 sh/sz/bj 前缀；东财接口要求裸 6 位代码；
        - AKShare 1.20.46 起新浪接口加 _sina 后缀、1.20.64 起 stock_zh_a_daily_sina
          改名为 stock_zh_a_hist_sina，东财 stock_zh_a_hist 也可能改为 _em；
        - 逐候选尝试，任一返回非空即归一化并停止。
        """
        sd, ed = start_date.replace("-", ""), end_date.replace("-", "")
        prefixed = self._a_share_symbol(code)
        bare = code.split(".")[0]
        candidates = [
            ("stock_zh_a_hist_sina", {"symbol": prefixed, "period": "daily", "start_date": sd, "end_date": ed, "adjust": "qfq"}),
            ("stock_zh_a_daily_sina", {"symbol": prefixed, "start_date": sd, "end_date": ed, "adjust": "qfq"}),
            ("stock_zh_a_daily", {"symbol": prefixed, "start_date": sd, "end_date": ed, "adjust": "qfq"}),
            ("stock_zh_a_hist_em", {"symbol": bare, "period": "daily", "start_date": sd, "end_date": ed, "adjust": "qfq"}),
            ("stock_zh_a_hist", {"symbol": bare, "period": "daily", "start_date": sd, "end_date": ed, "adjust": "qfq"}),
        ]
        errors: list[str] = []
        for name, kwargs in candidates:
            fn = getattr(ak, name, None)
            if fn is None:
                continue
            try:
                df = fn(**kwargs)
            except Exception as exc:  # noqa: BLE001 - 逐个候选降级，不阻断回退
                errors.append(f"{name}: {type(exc).__name__}")
                continue
            if df is not None and not df.empty:
                normalized = self._normalize(df)
                if normalized is not None and not normalized.empty:
                    return normalized
                errors.append(f"{name}: 列归一化后为空")
            else:
                errors.append(f"{name}: 空数据")
        if errors:
            self.last_error = "; ".join(errors)
            logger.warning("A 股行情全部候选失败 %s：%s", code, self.last_error)
        return None

    def _fetch_hk(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        symbol = code.upper().replace(".HK", "")
        df = ak.stock_hk_hist_sina(symbol=symbol, adjust="qfq")
        if df is None or df.empty:
            return None
        return self._date_slice(self._normalize(df), start_date, end_date)

    @staticmethod
    def _invoke_ak(fn: Any, kwargs: dict[str, Any]) -> Any:
        """按函数真实签名裁剪参数，兼容 AKShare 各版本接口改名与参数增删。"""
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            return fn(**kwargs)
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
            return fn(**kwargs)
        return fn(**{k: v for k, v in kwargs.items() if k in sig.parameters})

    def _fetch_us(self, ak: Any, code: str, start_date: str, end_date: str) -> Any:
        """美股日线：按 AKShare 版本多候选回退（新浪 / 东财）后按日期切片。

        1.20.64+ 的 stock_us_hist_sina 签名为 (symbol, period, adjust)，
        不接受 start_date/end_date；统一用 _invoke_ak 按签名裁剪，避免 TypeError。
        """
        bare = code.upper().replace(".US", "")
        sd, ed = start_date.replace("-", ""), end_date.replace("-", "")
        candidates = [
            ("stock_us_hist_sina", {"symbol": bare, "period": "daily", "adjust": "qfq"}),
            # 新浪个别标的复权因子异常（见 akshare 源码注释），再试不复权
            ("stock_us_hist_sina", {"symbol": bare, "period": "daily", "adjust": ""}),
            ("stock_us_daily_sina", {"symbol": bare, "adjust": "qfq"}),
            ("stock_us_daily", {"symbol": bare, "adjust": "qfq"}),
            # 东财美股 secid：105 = 纳斯达克、106 = 纽交所
            ("stock_us_hist_em", {"symbol": f"105.{bare}", "period": "daily", "start_date": sd, "end_date": ed, "adjust": "qfq"}),
            ("stock_us_hist_em", {"symbol": f"106.{bare}", "period": "daily", "start_date": sd, "end_date": ed, "adjust": "qfq"}),
        ]
        errors: list[str] = []
        for name, kwargs in candidates:
            fn = getattr(ak, name, None)
            if fn is None:
                continue
            try:
                df = self._invoke_ak(fn, kwargs)
            except Exception as exc:  # noqa: BLE001 - 逐个候选降级，不阻断回退
                errors.append(f"{name}: {type(exc).__name__}")
                continue
            if df is None or df.empty:
                errors.append(f"{name}: 空数据")
                continue
            normalized = self._normalize(df)
            if normalized is not None and not normalized.empty:
                return self._date_slice(normalized, start_date, end_date)
            errors.append(f"{name}: 列归一化后为空")
        if errors:
            self.last_error = "; ".join(errors)
            logger.warning("美股行情全部候选失败 %s：%s", code, self.last_error)
        return None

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

    _US_VALUATION_INDICATORS = ("总市值", "市盈率(TTM)", "市盈率(静)", "市净率", "市现率")

    def _fetch_us_valuation(self, ak: Any, code: str) -> dict[str, str]:
        """美股估值：百度股市通总市值/PE/PB/市现率，逐指标带超时保护。"""
        fn = getattr(ak, "stock_us_valuation_baidu", None)
        if fn is None:
            return {}
        bare = code.upper().replace(".US", "")
        out: dict[str, str] = {}
        for indicator in self._US_VALUATION_INDICATORS:
            df = _call_with_timeout(
                lambda ind=indicator: self._invoke_ak(
                    fn, {"symbol": bare, "indicator": ind, "period": "近一年"}
                ),
                8.0, f"美股估值-{indicator}", code,
            )
            if df is None or df.empty:
                continue
            try:
                last = df.iloc[-1]
                val, dt = last.get("value"), last.get("date")
                if val is not None and str(val) != "nan":
                    out[indicator] = f"{val}" + (f"（{dt}）" if dt is not None else "")
            except Exception:  # noqa: BLE001 - 单指标失败不影响其余
                continue
        return out

    def fetch_fundamentals(self, code: str) -> dict[str, str]:
        """取个股基本面（东财个股信息 + 新浪财务摘要），失败降级为空 dict。"""
        if not is_available():
            return {}
        import akshare as ak

        symbol = self._resolve_symbol(ak, str(code or "").strip()).split(".")[0]
        # 美股走百度股市通估值接口（总市值/PE/PB/市现率），不接入 Finnhub。
        if _is_us(symbol):
            out = self._fetch_us_valuation(ak, symbol)
            if out:
                return out
            return {
                "提示": f"美股估值数据暂不可用（{code}）：上游接口超时或失败，已降级。"
            }
        # 东财个股信息 / 新浪财务摘要均为 A 股专用接口；港股裸代码传进去会卡在
        # 全市场代码表或长重试上，拖到 script 节点 120s 超时。
        if not _is_a_share(symbol):
            return {
                "提示": (
                    f"AKShare 基本面接口仅支持 A 股（{code} 非 A 股代码），已跳过；"
                    "港股请以行情与新闻数据为依据。"
                )
            }
        out: dict[str, str] = {}
        errors: list[str] = []
        # 东财个股信息（公司名/行业/市值/PE/PB 等）
        info = _call_with_timeout(
            lambda: ak.stock_individual_info_em(symbol=symbol),
            _FINANCE_TIMEOUT_S, "个股信息", code, errors=errors,
        )
        if info is not None and not info.empty:
            for _, row in info.iterrows():
                key, val = row.get("item"), row.get("value")
                if key and val is not None:
                    out[str(key)] = str(val)
        # 新浪财务摘要（最近几期关键指标）；超时/失败时保留已取到的东财数据
        fin = _call_with_timeout(
            lambda: ak.stock_financial_abstract(symbol=symbol),
            _FINANCE_TIMEOUT_S, "财务摘要", code, errors=errors,
        )
        if fin is not None and not fin.empty:
            cols = [c for c in fin.columns if "报告期" in str(c) or "202" in str(c)]
            for c in cols[:4]:
                out[f"财务摘要-{c}"] = str(fin[c].dropna().tolist()[:4])
        if not out:
            reason = f"：{'; '.join(errors)}" if errors else ""
            out["提示"] = f"AKShare 基本面数据暂不可用（{code}）：上游接口超时或失败{reason}，已降级。"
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

        symbol = self._resolve_symbol(ak, str(code or "").strip()).split(".")[0]
        if not _is_a_share(symbol):
            return [{"title": f"{code} 暂无最新新闻（AKShare 新闻接口仅支持 A 股）",
                     "sentiment": "neutral", "time": ""}]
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
    "MAX_SYMBOLS", "normalize_symbols",
    "_is_a_share", "_is_hk", "_is_us",
]




# if __name__ == "__main__":
#     import akshare as ak
#     # df = ak.stock_zh_a_hist_sina(symbol="sh600151",start_date='20260526',end_date='20260527')

#     # df = ak.stock_hk_hist_sina(
#     #             symbol="00700",
#     #             adjust="qfq"
#     #         )

#     # df = ak.stock_us_hist_sina(
#     #             symbol="AAPL",
#     #             adjust="qfq"
#     #         )
#     # print(df.tail(5))

#     # usld = DataLoader()
#     # df = usld.fetch(
#     #     ['00700.HK','sh600151','aapl.US']
#     #     ,'2026-05-26'
#     #     ,'2026-05-27'
#     # )
#     # df = stock_loader.fetch(
#     #      ['sz002304']
#     #     ,'2026-12-01'
#     #     ,'2026-12-27'
#     # )
#     # print(df['sz002304'])