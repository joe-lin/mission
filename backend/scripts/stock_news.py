"""新闻舆情节点：固定 aspect=news，委托 stock_market_data.main()。

抓取股票新闻并按关键词推断情感（移植自 uniStock/backend/test.py 的 get_stock_news），
输出给下游多空辩论 agent 作为舆情材料。
"""
from __future__ import annotations

import io
import json
import sys

try:
    _payload = json.loads(sys.stdin.read() or "{}")
except json.JSONDecodeError:
    _payload = {}
_payload["aspect"] = "news"
sys.stdin = io.StringIO(json.dumps(_payload, ensure_ascii=False))

from stock_market_data import main  # noqa: E402

main()
