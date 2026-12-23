"""社媒情绪节点：固定 aspect=social，委托 stock_market_data.main()。

优先 Finnhub（配 FINNHUB_API_KEY 即用），无 key 时降级东方财富股吧热度 +
新闻标题关键词（三档：利好/利空/中性）。输出给下游多空辩论 agent 作为材料。
"""
from __future__ import annotations

import io
import json
import sys

try:
    _payload = json.loads(sys.stdin.read() or "{}")
except json.JSONDecodeError:
    _payload = {}
_payload["aspect"] = "social"
sys.stdin = io.StringIO(json.dumps(_payload, ensure_ascii=False))

from stock_market_data import main  # noqa: E402

main()
