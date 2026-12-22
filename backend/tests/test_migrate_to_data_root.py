"""迁移脚本测试：在临时目录验证 apply 幂等、软链切换、rollback 完整还原。"""
import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "migrate_to_data_root.py"
_spec = importlib.util.spec_from_file_location("migrate_to_data_root", _SCRIPT)
mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(mod)


def _setup_root(tmp_path: Path) -> None:
    """构造一个最小的迁移前目录布局。"""
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("log")
    (tmp_path / "data").mkdir()


def test_apply_then_rollback_roundtrip(tmp_path, monkeypatch):
    _setup_root(tmp_path)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "DATA", tmp_path / "data")
    monkeypatch.setattr(mod, "STATE_FILE", tmp_path / "data" / ".migration_state.json")
    monkeypatch.setattr(
        mod, "ITEMS", [("logs", "logs", "logs", True)]
    )

    mod.apply(False)
    old = tmp_path / "logs"
    new = tmp_path / "data" / "logs"
    assert old.is_symlink()
    assert old.resolve() == new.resolve()
    assert (new / "app.log").read_text() == "log"

    # 幂等：再 apply 一次应跳过、不报错
    mod.apply(False)
    assert old.is_symlink()

    mod.rollback(False)
    assert not old.is_symlink()
    assert (old / "app.log").read_text() == "log"
    assert not new.exists()


def test_pick_prefers_symlink_and_new_content(tmp_path):
    from settings.paths import _pick

    old = tmp_path / "old"
    new = tmp_path / "new"
    new.mkdir()
    (new / "x").write_text("1")
    # 新位置有内容 → 用新
    assert _pick(new, old) == new
    # 旧位置是软链 → 用新
    old.symlink_to(new, target_is_directory=True)
    assert _pick(new, old) == new
