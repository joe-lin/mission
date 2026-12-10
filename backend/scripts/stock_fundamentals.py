"""基本面节点薄入口：固定 aspect=fundamentals，委托 stock_market_data.main()。"""
from __future__ import annotations

import io
import json
import sys

try:
    _payload = json.loads(sys.stdin.read() or "{}")
except json.JSONDecodeError:
    _payload = {}
_payload["aspect"] = "fundamentals"
sys.stdin = io.StringIO(json.dumps(_payload, ensure_ascii=False))

from stock_market_data import main  # noqa: E402

main()
