"""股票投资工作流 · 行情/基本面数据 script 节点。

由 workflow_engine 以 `sys.executable <script_path>` 执行，stdin 为 inputs JSON：
  {"symbol": "600519", "start_date": "2026-09-01", "end_date": "2026-12-01", "aspect": "market"}
  {"symbol": "SNDK, NVDA", "symbols": ["SNDK", "NVDA"], "aspect": "market"}
stdout 为节点输出（下游 agent 作为材料消费）；多标的时逐只输出并带代码标题。

aspect:
  - market        : OHLCV 行情（末 30 根 + 区间统计）
  - fundamentals  : 个股基本面（市值/PE/PB + 财务摘要）
  - news          : 个股新闻 + 关键词情感（stock_news_em）
  - social        : 社媒情绪（Finnhub 预留 / 无 key 股吧热度+新闻关键词兜底）
  - all           : 四者拼接

安全：akshare 未安装或取数失败时输出明确提示文本，不抛异常（不阻断工作流）。
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# 本脚本以独立进程运行，stderr 非空会被 workflow_engine 判为节点失败。
# AKShare 内部用 tqdm 写进度条、用 logging 写 warning，都会污染 stderr 导致误判 failed；
# 脚本的真实结果/错误已由 main() 的 try/except 输出到 stdout，故这里静默 stderr。
logging.getLogger().setLevel(logging.ERROR)
sys.stderr = open(os.devnull, "w")

# 允许 script 直接执行时 import agent.tools（backend 根在 sys.path）
_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))
if str(_BACKEND / "agent") not in sys.path:
    sys.path.insert(0, str(_BACKEND / "agent"))


def _default_dates() -> tuple[str, str]:
    end = date.today()
    start = end - timedelta(days=120)
    return start.isoformat(), end.isoformat()


def _fmt_market(df, symbol: str, start: str, end: str) -> str:
    try:
        tail = df.tail(30)
        lines = [f"【行情 {symbol} · {start}~{end} · 前复权 · 最近{len(tail)}根日线】"]
        lines.append("日期        开盘    最高    最低    收盘    成交量")
        for idx, row in tail.iterrows():
            lines.append(
                f"{str(idx)[:10]}  {row.get('open', 0):>7.2f} {row.get('high', 0):>7.2f} "
                f"{row.get('low', 0):>7.2f} {row.get('close', 0):>7.2f} {int(row.get('volume', 0)):>12,}"
            )
        close = df["close"]
        if len(close) >= 2:
            first, last = float(close.iloc[0]), float(close.iloc[-1])
            change = (last - first) / first * 100 if first else 0.0
            lines.append(
                f"区间统计：起 {first:.2f} → 末 {last:.2f}，涨跌 {change:+.2f}%；"
                f"最高 {float(close.max()):.2f}，最低 {float(close.min()):.2f}"
            )
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        return f"【行情 {symbol}】格式化失败：{type(exc).__name__}: {exc}"


def _fmt_fundamentals(info: dict[str, str], symbol: str) -> str:
    if not info:
        return f"【基本面 {symbol}】AKShare 未返回数据（可能未安装或非 A 股代码）。"
    lines = [f"【基本面 {symbol} · AKShare】"]
    for key, val in list(info.items())[:20]:
        lines.append(f"- {key}: {val}")
    return "\n".join(lines)


_SENTIMENT_LABEL = {"positive": "利好", "negative": "利空", "neutral": "中性"}


def _fmt_news(news: list[dict[str, str]], symbol: str) -> str:
    """把新闻列表渲染成带情感标注的文本，供多空辩论 agent 消费。"""
    lines = [f"【新闻舆情 {symbol} · AKShare stock_news_em】"]
    for item in news[:20]:
        label = _SENTIMENT_LABEL.get(item.get("sentiment", "neutral"), "中性")
        t = item.get("time", "")
        lines.append(f"[{label}] {item.get('title', '')}" + (f"（{t}）" if t else ""))
    pos = sum(1 for n in news if n.get("sentiment") == "positive")
    neg = sum(1 for n in news if n.get("sentiment") == "negative")
    neu = len(news) - pos - neg
    lines.append(f"情感统计：利好 {pos} / 利空 {neg} / 中性 {neu}（基于标题关键词推断，仅供参考）")
    return "\n".join(lines)


_SOURCE_NAME = {"finnhub": "Finnhub 社媒", "eastmoney_proxy": "东方财富股吧热度+新闻关键词", "none": "无数据"}


def _fmt_social(data: dict, symbol: str) -> str:
    """把社媒情绪渲染成与 news 一致的三档文本，供多空辩论 agent 消费。"""
    if not data or (not data.get("items") and not data.get("reason")):
        return f"【社媒情绪 {symbol}】暂无数据。"
    src = _SOURCE_NAME.get(data.get("source", "none"), data.get("source", "none"))
    lines = [f"【社媒情绪 {symbol} · {src}】"]
    for item in (data.get("items") or [])[:20]:
        lines.append(f"[{item.get('label', '中性')}] {item.get('text', '')}")
    pos, neg, neu = data.get("positive", 0), data.get("negative", 0), data.get("neutral", 0)
    lines.append(
        f"情感统计：利好 {pos} / 利空 {neg} / 中性 {neu}；综合倾向：{data.get('label', '中性')}"
        "（社媒热度/标题关键词推断，仅供参考）"
    )
    if data.get("reason"):
        lines.append(f"降级说明：{data['reason']}")
    return "\n".join(lines)


def _collect_parts(
    stock_loader, symbols: list[str], *, aspect: str, start: str, end: str,
    payload: dict, social_loader=None,
) -> list[str]:
    """逐标的取数并拼接：每段自带代码标题，单只失败不影响其余标的（A2）。"""
    parts: list[str] = []
    for symbol in symbols:
        if aspect in ("market", "all"):
            data = stock_loader.fetch([symbol], start, end)
            if symbol in data:
                parts.append(_fmt_market(data[symbol], symbol, start, end))
            else:
                hint = f"；原因：{stock_loader.last_error}" if getattr(stock_loader, "last_error", "") else ""
                parts.append(f"【行情 {symbol}】AKShare 未返回数据（代码或日期区间可能有误）{hint}。")
        if aspect in ("fundamentals", "all"):
            parts.append(_fmt_fundamentals(stock_loader.fetch_fundamentals(symbol), symbol))
        if aspect in ("news", "all"):
            limit = int(payload.get("news_limit", 5) or 5)
            parts.append(_fmt_news(stock_loader.fetch_news(symbol, limit=limit), symbol))
        if aspect in ("social", "all"):
            limit = int(payload.get("social_limit", 10) or 10)
            social = social_loader.fetch_social_sentiment(symbol, limit=limit)
            parts.append(_fmt_social(social, symbol))
    return parts


def main() -> None:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}
    aspect = str(payload.get("aspect") or "market").strip().lower()
    end = str(payload.get("end_date") or "").strip()
    start = str(payload.get("start_date") or "").strip()
    if not end or not start:
        d0, d1 = _default_dates()
        start = start or d0
        end = end or d1

    label = ""
    try:
        # 用文件路径显式加载：script 节点以独立进程运行，sys.path 注入属于运行时行为，
        # 显式 spec 加载避免静态解析告警，也不依赖 agent/ 是否在 sys.path。
        import importlib.util

        _spec = importlib.util.spec_from_file_location(
            "akshare_loader", _BACKEND / "agent" / "tools" / "akshare_loader.py"
        )
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        stock_loader, is_available = _mod.stock_loader, _mod.is_available

        raw_symbol = str(payload.get("symbol") or payload.get("input") or payload.get("ticker") or "").strip()
        raw_symbols = payload.get("symbols")
        if not raw_symbol and not raw_symbols:
            # 兜底：从需求文本里提取代码（老 run 无 inputs 快照 / 工具未传 symbol 时）。
            raw_symbol = str(payload.get("request") or payload.get("input") or "")
        symbols, issues = _mod.normalize_symbols(raw_symbols or raw_symbol)
        label = ", ".join(symbols) if symbols else str(raw_symbol or raw_symbols or "")[:60]
        if issues:
            print(
                f"【股票数据】{'；'.join(issues)}。"
                f"请在运行参数中填写规范股票代码（如 600519 / 00700.HK / AAPL.US，最多 {_mod.MAX_SYMBOLS} 个）。"
            )
            return
        if not symbols:
            print(
                "【股票数据】缺少 symbol 参数：请在运行参数中填写规范股票代码"
                f"（如 600519 / 00700.HK / AAPL.US，最多 {_mod.MAX_SYMBOLS} 个）。"
            )
            return

        # social aspect 的 Finnhub 主源走 urllib 不依赖 akshare，故不受此短路限制；
        # 无 key 时会降级到股吧代理（依赖 akshare），不可用时降级文案说明原因。
        if aspect != "social" and not is_available():
            _kind = {"news": "新闻舆情", "fundamentals": "基本面", "market": "行情"}.get(aspect, "股票数据")
            print(
                f"【{_kind} {label}】AKShare 未安装，无法抓取数据。"
                "请在生产镜像安装 akshare 后重试；本节点不阻断工作流。"
            )
            return

        social_loader = None
        if aspect in ("social", "all"):
            _soc_spec = importlib.util.spec_from_file_location(
                "social_sentiment_loader",
                _BACKEND / "agent" / "tools" / "social_sentiment_loader.py",
            )
            _soc_mod = importlib.util.module_from_spec(_soc_spec)
            _soc_spec.loader.exec_module(_soc_mod)
            social_loader = _soc_mod.social_loader
        parts = _collect_parts(
            stock_loader, symbols, aspect=aspect, start=start, end=end,
            payload=payload, social_loader=social_loader,
        )
        print("\n\n".join(parts) if parts else f"【股票数据 {label}】aspect={aspect} 无匹配输出。")
    except Exception as exc:  # noqa: BLE001 - 永不阻断工作流
        print(f"【股票数据 {label}】抓取异常：{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    # akshare 的超时降级使用 daemon 线程，挂起的上游 HTTP 连接可能拖住解释器退出，
    # 进而触发 workflow_engine 的 120s 子进程超时误判；正文已写入 stdout，直接退出。
    os._exit(0)
