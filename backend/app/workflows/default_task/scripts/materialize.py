"""default 工作流 · 产物落盘 script 节点入口（stdin JSON → stdout JSON）。

引擎以 backend 为 cwd 运行本脚本，stdin 注入完整 inputs，stdout 即节点输出。
dry_run 由引擎直接跳过脚本执行（只出预览），无需在此重复判断。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # backend/

from app.workflows.default_task.materialize import materialize  # noqa: E402


def main() -> int:
    raw = sys.stdin.read()
    try:
        inputs = json.loads(raw) if raw.strip() else {}
    except ValueError:
        inputs = {}
    if not isinstance(inputs, dict):
        inputs = {}
    print(json.dumps(materialize(inputs, Path.cwd()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
