"""B11 · audit_log only-append 应用层保证（静态断言，无需 DB）。

9.3.5 / A-PLAN B09：audit_log 只暴露 INSERT，不暴露 UPDATE/DELETE，不写 DB 触发器。
本测试扫描 app/ 与后端服务/仓库/模型源码，断言不存在对 audit_log 的改/删操作。
"""
import pathlib

import pytest

_BACKEND = pathlib.Path(__file__).resolve().parent.parent
_SCAN_DIRS = ["app", "models", "services", "repositories"]


def _source_files():
    files = []
    for d in _SCAN_DIRS:
        base = _BACKEND / d
        if base.exists():
            files.extend(base.rglob("*.py"))
    return [f for f in files if "tests" not in str(f) and not f.name.startswith("alembic")]


@pytest.mark.parametrize("path", _source_files(), ids=lambda p: str(p.relative_to(_BACKEND)))
def test_no_audit_log_update_or_delete(path):
    text = path.read_text(encoding="utf-8")
    if "AuditLog" not in text and "audit_log" not in text:
        pytest.skip("未引用 audit_log")
    forbidden = [
        "AuditLog).update(", "AuditLog).delete(",
        ".update(AuditLog", ".delete(AuditLog",
        "UPDATE audit_log", "DELETE FROM audit_log", "DELETE * FROM audit_log",
    ]
    for pat in forbidden:
        assert pat not in text, f"{path.name} 含 audit_log 改/删操作（违反 only-append）：{pat}"
