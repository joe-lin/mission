"""行情节点薄入口：固定 aspect=market，委托 stock_market_data.main()。"""
from __future__ import annotations

import json
import sys

sys.argv = [sys.argv[0]]
_stdin = sys.stdin.read()
try:
    _payload = json.loads(_stdin or "{}")
except json.JSONDecodeError:
    _payload = {}
_payload["aspect"] = "market"

import io

sys.stdin = io.StringIO(json.dumps(_payload, ensure_ascii=False))

from stock_market_data import main  # noqa: E402

main()
