"""AKShare 数据源融合测试：loader 归一化 / 脚本降级 / 工作流节点定义。"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "agent"))


def test_normalize_cn_columns():
    import pandas as pd
    from tools.akshare_loader import AKShareLoader

    df = pd.DataFrame({
        "日期": ["2026-12-01", "2026-12-02"],
        "开盘": ["10", "11"], "最高": ["12", "13"], "最低": ["9", "10"],
        "收盘": ["11", "12"], "成交量": ["100", "200"], "成交额": ["1100", "2400"],
    })
    out = AKShareLoader._normalize(df)
    assert list(out.columns) == ["open", "high", "low", "close", "volume", "amount"]
    assert out.index.name == "date_id"
    assert out.iloc[0]["close"] == 11.0
    assert out.iloc[1]["volume"] == 200.0


def test_symbol_classification():
    from tools.akshare_loader import _is_a_share, _is_hk, _is_us

    assert _is_a_share("600519") and _is_a_share("sz000572.SH")
    assert _is_hk("00700.HK")
    assert _is_us("AAPL.US")
    assert _is_us("SNDK") and _is_us("aapl")
    assert not _is_us("600519") and not _is_us("00700.HK") and not _is_us("洋河股份")
    assert not _is_a_share("SNDK")


def _run_script(script: str, payload: dict, *, env: dict | None = None) -> str:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    proc = subprocess.run(
        [sys.executable, str(BACKEND / "scripts" / script)],
        input=json.dumps(payload, ensure_ascii=False), text=True,
        capture_output=True, timeout=30, env=run_env,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_market_script_missing_symbol():
    out = _run_script("stock_market.py", {})
    assert "缺少 symbol" in out


def test_market_script_degrades_without_akshare():
    # 当前测试环境未装 akshare：应输出提示而非崩溃
    out = _run_script("stock_market.py", {"symbol": "600519"})
    assert "600519" in out
    assert ("AKShare 未安装" in out) or ("行情" in out) or ("格式化" in out)


def test_fundamentals_script_runs():
    out = _run_script("stock_fundamentals.py", {"symbol": "600519"})
    assert "600519" in out


def test_workflow_definition_has_akshare_nodes():
    from app.workflows.stock_investment.workflow import stock_investment_workflow

    wf = stock_investment_workflow()
    nodes = {n.id: n for n in wf.nodes}
    assert nodes["market-data"].script_path == "scripts/stock_market.py"
    assert nodes["fundamentals-data"].script_path == "scripts/stock_fundamentals.py"
    assert nodes["news-data"].script_path == "scripts/stock_news.py"
    assert nodes["run-params"].meta["form_fields"][0]["key"] == "symbol"
    # P0：8 个角色辩论由单个 agent_flow 节点编排，依赖四路数据
    debate = nodes["debate"]
    assert debate.kind == "agent_flow"
    assert set(debate.depends_on) == {"market-data", "social-data", "news-data", "fundamentals-data"}
    roles = [s["role"] for s in debate.meta["steps"]]
    assert roles == [
        "bull_researcher", "bear_researcher", "research_manager", "stock_trader",
        "aggressive_risk", "neutral_risk", "conservative_risk", "portfolio_manager",
    ]
    # 人工关口仍在，且依赖辩论节点
    assert nodes["confirm"].kind == "human_gate"
    assert nodes["confirm"].depends_on == ["debate"]
    # 校验定义合法性（depends_on/边端点）
    assert len(wf.edges) >= len(wf.nodes)


def test_sentiment_inference():
    """uniStock test.py 的关键词情感推断已移植。"""
    from tools.akshare_loader import infer_sentiment

    assert infer_sentiment("公司业绩超预期，股价大涨创新高") == "positive"
    assert infer_sentiment("监管处罚，业绩亏损面临退市风险") == "negative"
    assert infer_sentiment("公司发布季度报告") == "neutral"


def test_news_script_runs():
    out = _run_script("stock_news.py", {"symbol": "600519"})
    assert "600519" in out
    assert ("新闻" in out) or ("AKShare" in out)


def test_fetch_news_degrades_without_akshare(monkeypatch):
    from tools import akshare_loader

    monkeypatch.setattr(akshare_loader, "is_available", lambda: False)
    result = akshare_loader.stock_loader.fetch_news("600519")
    assert len(result) == 1
    assert result[0]["sentiment"] == "neutral"
    assert "暂无最新新闻" in result[0]["title"]


def test_workflow_script_path_validation():
    from app.schemas.workflow import WorkflowNode

    with pytest.raises(ValueError):
        WorkflowNode(id="x", kind="script", script_path="../evil.py")


def test_resolve_chinese_stock_name():
    """不依赖 pandas：用轻量假对象覆盖真名解析，防止 re/列名等低级 bug 漏测。"""
    from tools.akshare_loader import AKShareLoader

    class _FakeDf:
        columns = ("code", "name")

        def __init__(self):
            self.empty = False

        def to_dict(self, orient):
            return [
                {"code": "002304", "name": "某测试股票"},
                {"code": "600519", "name": "其他股票"},
            ]

    class _FakeAk:
        @staticmethod
        def stock_info_a_code_name():
            return _FakeDf()

    # 别名表命中（不依赖 AKShare 接口）
    assert AKShareLoader._resolve_symbol(_FakeAk, "洋河股份") == "002304"
    # 接口映射（用不在别名表里的名字）
    assert AKShareLoader._resolve_symbol(_FakeAk, "某测试股票") == "002304"
    assert AKShareLoader._resolve_symbol(_FakeAk, "600519") == "600519"
    assert AKShareLoader._resolve_symbol(_FakeAk, "00700.HK") == "00700.HK"
    assert AKShareLoader._resolve_symbol(_FakeAk, "") == ""


def test_dockerfile_installs_market_extras():
    """镜像必须装 market/dingtalk，否则产出无效的降级结果或 Stream 被禁用。"""
    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text(encoding="utf-8")
    assert ".[v2,rag,market,dingtalk]" in dockerfile
    assert "|| echo" not in dockerfile

    pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dingtalk-stream' in pyproject
    assert '^dingtalk = [' in pyproject or '\ndingtalk = [' in pyproject


def test_call_with_timeout_degrades():
    import time
    from tools.akshare_loader import _call_with_timeout

    assert _call_with_timeout(lambda: 42, 1.0, "fast", "x") == 42
    start = time.monotonic()
    assert _call_with_timeout(lambda: time.sleep(5), 0.2, "slow", "x") is None
    assert time.monotonic() - start < 1.0  # 未卡住调用方


def test_fundamentals_timeout_returns_degraded_hint(monkeypatch):
    import time
    from tools import akshare_loader

    class _FakeAk:
        @staticmethod
        def stock_individual_info_em(symbol):
            time.sleep(5)

        @staticmethod
        def stock_financial_abstract(symbol):
            time.sleep(5)

    import sys
    fake = type(sys)("akshare")
    fake.stock_individual_info_em = _FakeAk.stock_individual_info_em
    fake.stock_financial_abstract = _FakeAk.stock_financial_abstract
    monkeypatch.setattr(akshare_loader, "is_available", lambda: True)
    monkeypatch.setitem(sys.modules, "akshare", fake)
    monkeypatch.setattr(akshare_loader, "_FINANCE_TIMEOUT_S", 0.15)

    out = akshare_loader.stock_loader.fetch_fundamentals("002304")
    assert "提示" in out and "降级" in out["提示"]


def test_fetch_us_falls_back_across_interfaces(monkeypatch):
    """裸美股代码应路由美股接口并按真实签名调用，避免 TypeError。"""
    from tools.akshare_loader import AKShareLoader

    calls: list[tuple[str, str]] = []

    class _FakeDf:
        empty = False
        columns = ("date", "open", "high", "low", "close", "volume")

    class _FakeAk:
        # 1.20.64+ 真实签名：不接受 start_date/end_date
        @staticmethod
        def stock_us_hist_sina(symbol, period, adjust):
            calls.append(("stock_us_hist_sina", symbol))
            raise RuntimeError("上游暂时不可用")

        @staticmethod
        def stock_us_daily(symbol, adjust):
            calls.append(("stock_us_daily", symbol))
            return _FakeDf()

    loader = AKShareLoader()
    monkeypatch.setattr(loader, "_normalize", lambda df: df)
    monkeypatch.setattr(loader, "_date_slice", lambda df, s, e: df)
    out = loader._fetch_one(_FakeAk, "SNDK", "2026-08-01", "2026-12-01", "1D")
    assert out is not None
    assert calls == [
        ("stock_us_hist_sina", "SNDK"), ("stock_us_hist_sina", "SNDK"),
        ("stock_us_daily", "SNDK"),
    ]


def test_fetch_us_sina_signature_and_date_slice(monkeypatch):
    """新浪美股接口不接受日期参数，取全量历史后再按区间切片。"""
    from tools.akshare_loader import AKShareLoader

    calls: list[dict] = []

    class _FakeDf:
        empty = False

    class _FakeAk:
        @staticmethod
        def stock_us_hist_sina(symbol, period, adjust):
            calls.append({"symbol": symbol, "period": period, "adjust": adjust})
            return _FakeDf()

    loader = AKShareLoader()
    monkeypatch.setattr(loader, "_normalize", lambda df: df)
    monkeypatch.setattr(loader, "_date_slice", lambda df, s, e: ("sliced", s, e))
    out = loader._fetch_one(_FakeAk, "NVDA", "2026-11-01", "2026-12-24", "1D")
    assert calls == [{"symbol": "NVDA", "period": "daily", "adjust": "qfq"}]
    assert out == ("sliced", "2026-11-01", "2026-12-24")


def test_invoke_ak_filters_kwargs_by_signature():
    """签名裁剪：只传函数实际接受的参数，兼容 AKShare 版本差异。"""
    from tools.akshare_loader import AKShareLoader

    assert AKShareLoader._invoke_ak(
        lambda symbol, period, adjust: (symbol, period, adjust),
        {"symbol": "NVDA", "period": "daily", "adjust": "qfq", "start_date": "20261101"},
    ) == ("NVDA", "daily", "qfq")


def test_fundamentals_skips_a_share_endpoints_for_us_ticker(monkeypatch):
    """美股裸代码（如 SNDK）走百度估值，不得调用 A 股专用基本面接口。"""
    import sys
    from tools import akshare_loader

    called: list[str] = []

    class _FakeDf:
        empty = False

        @property
        def iloc(self):
            return _FakeIloc()

    class _FakeIloc:
        def __getitem__(self, idx):
            return {"value": 123.45, "date": "2026-12-23"}

    class _FakeAk:
        @staticmethod
        def stock_individual_info_em(symbol):
            called.append("info")
            raise AssertionError("美股代码不应调用 A 股个股信息接口")

        @staticmethod
        def stock_financial_abstract(symbol):
            called.append("fin")
            raise AssertionError("美股代码不应调用 A 股财务摘要接口")

        @staticmethod
        def stock_us_valuation_baidu(symbol, indicator, period):
            called.append(f"us:{symbol}:{indicator}")
            return _FakeDf()

    fake = type(sys)("akshare")
    fake.stock_individual_info_em = _FakeAk.stock_individual_info_em
    fake.stock_financial_abstract = _FakeAk.stock_financial_abstract
    fake.stock_us_valuation_baidu = _FakeAk.stock_us_valuation_baidu
    monkeypatch.setattr(akshare_loader, "is_available", lambda: True)
    monkeypatch.setitem(sys.modules, "akshare", fake)

    out = akshare_loader.stock_loader.fetch_fundamentals("SNDK")
    assert not any(c in ("info", "fin") for c in called)
    assert "总市值" in out and "123.45" in out["总市值"]
    assert "市盈率(TTM)" in out


def test_us_ticker_skips_a_share_news_and_social(monkeypatch):
    """美股代码不应调用 A 股新闻/股吧接口（Finnhub 未配置时给出明确原因）。"""
    from tools import akshare_loader, social_sentiment_loader

    monkeypatch.setattr(akshare_loader, "is_available", lambda: True)
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    monkeypatch.setattr(
        akshare_loader.AKShareLoader, "_resolve_symbol",
        staticmethod(lambda ak, code: code),
    )
    called: list[str] = []
    fake = type(sys)("akshare")
    fake.stock_news_em = lambda symbol: called.append("news") or None
    fake.stock_hot_rank_detail_realtime_em = lambda symbol: called.append("hot_rank") or None
    monkeypatch.setitem(sys.modules, "akshare", fake)

    news = akshare_loader.stock_loader.fetch_news("SNDK")
    assert called == []
    assert "仅支持 A 股" in news[0]["title"]

    social = social_sentiment_loader.social_loader.fetch_social_sentiment("SNDK")
    assert called == []
    assert "仅覆盖 A 股" in social["reason"]


def test_a_share_symbol_adds_exchange_prefix():
    """裸 6 位代码必须补 sh/sz/bj 前缀，否则新浪 hisdata 接口永远返回空。"""
    from tools.akshare_loader import AKShareLoader

    f = AKShareLoader._a_share_symbol
    assert f("002304") == "sz002304"   # 洋河股份（深主板）
    assert f("600519") == "sh600519"   # 贵州茅台（沪主板）
    assert f("300750") == "sz300750"   # 宁德时代（创业板）
    assert f("688981") == "sh688981"   # 中芯国际（科创板）
    assert f("830001") == "bj830001"   # 北交所
    assert f("600519.SH") == "sh600519"
    assert f("sz002304") == "sz002304"
    assert f("002304.SZ") == "sz002304"


def test_fetch_a_share_falls_back_across_interfaces(monkeypatch):
    """新版新浪接口缺失/失败时，回退到东财接口并归一化。"""
    from tools import akshare_loader
    from tools.akshare_loader import AKShareLoader

    calls: list[str] = []

    class _FakeDf:
        empty = False

        def __init__(self, col):
            self.columns = (col, "open", "high", "low", "close", "volume")
        def copy(self):
            return self
        def rename(self, columns):
            return self
        def __getitem__(self, key):
            return [1, 2]

    class _FakeAk:
        @staticmethod
        def stock_zh_a_hist_sina(symbol, period, start_date, end_date, adjust):
            calls.append(("sina", symbol))
            raise AttributeError("接口已下线")

        @staticmethod
        def stock_zh_a_hist_em(symbol, period, start_date, end_date, adjust):
            calls.append(("em", symbol))
            return _FakeDf("date")

    loader = AKShareLoader()
    monkeypatch.setattr(loader, "_normalize", lambda df: df)
    out = loader._fetch_a_share(_FakeAk, "002304", "2026-08-01", "2026-12-01")
    assert out is not None
    assert calls == [("sina", "sz002304"), ("em", "002304")]


def test_call_with_timeout_collects_error_reason():
    """超时/异常时把真实原因写入 errors，供降级文案暴露。"""
    from tools.akshare_loader import _call_with_timeout

    errs: list[str] = []
    assert _call_with_timeout(lambda: 1 / 0, 1.0, "行情", "002304", errors=errs) is None
    assert errs and "ZeroDivisionError" in errs[0]

    errs.clear()
    import time
    assert _call_with_timeout(lambda: time.sleep(3), 0.1, "行情", "002304", errors=errs) is None
    assert errs and "超时" in errs[0]


def test_degraded_output_exposes_real_reason(monkeypatch):
    """无 akshare 时降级文案应带真实原因，而不是掩盖成笼统提示。

    显式 mock is_available()，避免依赖本机是否恰好安装了 akshare
    （CI 装了 market extra 且联网，裸测 fetch 会真抓到数据导致断言不稳定）。
    """
    from tools import akshare_loader

    monkeypatch.setattr(akshare_loader, "is_available", lambda: False)
    data = akshare_loader.stock_loader.fetch(["002304"], "2026-08-01", "2026-12-01")
    assert data == {}
    assert "akshare 未安装" in akshare_loader.stock_loader.last_error


def test_normalize_symbols_mixed_multi_targets():
    """A2：中文名/代码混合串拆成规范代码，去重并限制上限。"""
    from tools.akshare_loader import MAX_SYMBOLS, normalize_symbols

    codes, issues = normalize_symbols("闪迪 SNDK, NVDA")
    assert codes == ["SNDK", "NVDA"] and issues == []

    codes, issues = normalize_symbols("洋河股份 002304, 600519.SH, sh000858, 00700.HK, aapl.us")
    assert codes == ["002304", "600519", "000858", "00700.HK", "AAPL.US"][:MAX_SYMBOLS]
    assert issues and "上限" in issues[0]

    codes, issues = normalize_symbols("分析 SNDK 和 NVDA 的行情，SNDK 优先")
    assert codes == ["SNDK", "NVDA"] and issues == []

    codes, issues = normalize_symbols("洋河股份")
    assert codes == ["002304"] and issues == []

    codes, issues = normalize_symbols("闪迪")
    assert codes == [] and issues and "无法识别" in issues[0]

    # 大写英文通用词不应被当成美股 ticker
    codes, issues = normalize_symbols("AI ETF IPO")
    assert codes == [] and issues


def test_resolve_symbol_skips_full_market_call_for_mixed_string():
    """D：混合串不得触发无超时的全市场股票名表。"""
    from tools.akshare_loader import AKShareLoader

    class _BoomAk:
        @staticmethod
        def stock_info_a_code_name():
            raise AssertionError("混合串不应调用全市场代码表")

    assert AKShareLoader._resolve_symbol(_BoomAk, "闪迪 SNDK, NVDA") == "闪迪 SNDK, NVDA"
    assert AKShareLoader._resolve_symbol(_BoomAk, "600519, 000858") == "600519, 000858"
    assert AKShareLoader._resolve_symbol(_BoomAk, "洋河股份") == "002304"


def test_resolve_symbol_name_lookup_is_bounded(monkeypatch):
    """D：中文名查全市场表时加超时保护，超时直接降级返回原名。"""
    from tools import akshare_loader

    called = []
    monkeypatch.setattr(
        akshare_loader, "_call_with_timeout",
        lambda fn, timeout_s, label, code, errors=None: (
            called.append(timeout_s) or None
        ),
    )

    class _BoomAk:
        @staticmethod
        def stock_info_a_code_name():
            raise AssertionError("超时保护下不应执行全市场查询")

    assert akshare_loader.AKShareLoader._resolve_symbol(_BoomAk, "某测试股票") == "某测试股票"
    assert called and called[0] <= 5.0


def test_market_script_rejects_invalid_symbol_fast():
    """D：非法/混合标的在脚本入口快速输出明确提示，不进入长耗时取数。"""
    out = _run_script("stock_market.py", {"symbol": "闪迪"})
    assert "无法识别" in out
    assert "规范股票代码" in out

    out = _run_script("stock_market.py", {"symbol": "600519,000858,300750,002304"})
    assert "上限" in out


def test_market_script_normalizes_mixed_symbol_string():
    """A2：脚本入口把混合串归一化为规范代码列表，而非原样透传。

    CI 装有 akshare 时会逐标的输出行情/降级结果，本地无 akshare 时输出未安装提示；
    断言只校验规范化后的代码与噪声剔除，不依赖数据源是否可用。
    """
    out = _run_script("stock_market.py", {"symbol": "闪迪 SNDK, NVDA"})
    assert "闪迪" not in out
    assert "SNDK" in out and "NVDA" in out
    assert "无法识别" not in out


def test_collect_parts_renders_each_symbol():
    """A2：逐标的取数并拼接，每段带自己的代码标题；单只失败不影响其余。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "stock_market_data", BACKEND / "scripts" / "stock_market_data.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # pandas 未安装时也能跑的轻量假 df：只覆盖 _fmt_market 用到的接口
    class _CloseSeries:
        def __len__(self):
            return 2

        @property
        def iloc(self):
            return self

        def __getitem__(self, idx):
            return 11.0 if idx == 0 else 12.0

        def max(self):
            return 12.0

        def min(self):
            return 11.0

    class _Df(dict):
        def tail(self, n):
            return self

        def iterrows(self):
            return iter([
                (0, {"open": 10.0, "high": 12.0, "low": 9.0, "close": 11.0, "volume": 100}),
                (1, {"open": 11.0, "high": 13.0, "low": 10.0, "close": 12.0, "volume": 120}),
            ])

    df = _Df({"close": _CloseSeries()})

    class _FakeLoader:
        last_error = ""

        def fetch(self, codes, start, end):
            return {codes[0]: df} if codes[0] == "SNDK" else {}

        def fetch_fundamentals(self, code):
            return {"名称": code}

        def fetch_news(self, code, limit=5):
            return [{"title": f"{code} 新闻", "sentiment": "neutral", "time": ""}]

    class _FakeSocialLoader:
        def fetch_social_sentiment(self, code, limit=10):
            return {
                "source": "none", "items": [], "reason": "未配置 Finnhub",
                "positive": 0, "negative": 0, "neutral": 0, "label": "中性",
            }

    parts = mod._collect_parts(
        _FakeLoader(), ["SNDK", "NVDA"],
        aspect="all", start="2026-08-01", end="2026-12-01", payload={},
        social_loader=_FakeSocialLoader(),
    )
    text = "\n\n".join(parts)
    assert "【行情 SNDK" in text
    assert "【行情 NVDA】AKShare 未返回数据" in text
    assert "【基本面 SNDK" in text and "【基本面 NVDA" in text
    assert "【新闻舆情 SNDK" in text and "【新闻舆情 NVDA" in text
    assert "【社媒情绪 SNDK" in text and "【社媒情绪 NVDA" in text
