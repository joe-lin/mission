"""AKShare 数据源融合测试：loader 归一化 / 脚本降级 / 工作流节点定义。"""
import json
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


def _run_script(script: str, payload: dict) -> str:
    proc = subprocess.run(
        [sys.executable, str(BACKEND / "scripts" / script)],
        input=json.dumps(payload, ensure_ascii=False), text=True,
        capture_output=True, timeout=30,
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
    """裸美股代码应路由美股接口并支持多版本回退，而非走 A 股接口。"""
    from tools import akshare_loader
    from tools.akshare_loader import AKShareLoader

    calls: list[tuple[str, str]] = []

    class _FakeDf:
        empty = False
        columns = ("date", "open", "high", "low", "close", "volume")

        def copy(self):
            return self

        def rename(self, columns):
            return self

        def __getitem__(self, key):
            return ["2026-12-22", 1, 2, 0.5, 1.5, 100]

    class _FakeAk:
        @staticmethod
        def stock_us_hist_sina(symbol, period, start_date, end_date, adjust):
            calls.append(("stock_us_hist_sina", symbol))
            raise AttributeError("接口已下线")

        @staticmethod
        def stock_us_daily(symbol, adjust):
            calls.append(("stock_us_daily", symbol))
            return _FakeDf()

    loader = AKShareLoader()
    monkeypatch.setattr(loader, "_normalize", lambda df: df)
    monkeypatch.setattr(loader, "_date_slice", lambda df, s, e: df)
    out = loader._fetch_one(_FakeAk, "SNDK", "2026-08-01", "2026-12-01", "1D")
    assert out is not None
    assert calls == [("stock_us_hist_sina", "SNDK"), ("stock_us_daily", "SNDK")]


def test_fundamentals_skips_a_share_endpoints_for_us_ticker(monkeypatch):
    """美股裸代码（如 SNDK）不得调用 A 股专用基本面接口，避免 120s 节点超时。"""
    import sys
    from tools import akshare_loader

    called: list[str] = []

    class _FakeAk:
        @staticmethod
        def stock_individual_info_em(symbol):
            called.append("info")
            raise AssertionError("美股代码不应调用 A 股个股信息接口")

        @staticmethod
        def stock_financial_abstract(symbol):
            called.append("fin")
            raise AssertionError("美股代码不应调用 A 股财务摘要接口")

    fake = type(sys)("akshare")
    fake.stock_individual_info_em = _FakeAk.stock_individual_info_em
    fake.stock_financial_abstract = _FakeAk.stock_financial_abstract
    monkeypatch.setattr(akshare_loader, "is_available", lambda: True)
    monkeypatch.setitem(sys.modules, "akshare", fake)

    out = akshare_loader.stock_loader.fetch_fundamentals("SNDK")
    assert called == []
    assert "提示" in out and "仅支持 A 股" in out["提示"]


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
