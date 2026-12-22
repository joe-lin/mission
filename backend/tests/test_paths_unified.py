"""P0 统一路径入口测试：口径一致、无重复实现、不依赖进程 cwd。"""
from pathlib import Path

import settings
from settings import paths
from utils.path_tool import get_abs_path, get_project_root


def test_backend_dir_is_single_anchor():
    assert settings.backend_dir == Path(__file__).resolve().parents[1]
    assert settings.root_dir == settings.backend_dir
    assert get_project_root() == str(settings.backend_dir)


def test_mission_specific_paths_anchored_to_backend(monkeypatch):
    monkeypatch.chdir("/tmp")
    assert paths.resolve("data/chroma_db") == settings.backend_dir / "data/chroma_db"
    # 迁移前：旧位置存在、新位置无数据 → 回退旧位置（零行为变化）
    assert paths.logs_dir() == settings.backend_dir / "logs"
    assert paths.output_dir() == settings.backend_dir / "output"
    assert paths.md5_store_path() == settings.backend_dir / "rag/md5.txt"
    assert get_abs_path("prompts/report_prompt.txt") == str(
        settings.backend_dir / "prompts/report_prompt.txt"
    )


def test_data_root_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("MISSION_DATA_DIR", str(tmp_path / "droot"))
    assert paths.mission_data_dir() == tmp_path / "droot"
    assert paths.logs_dir() == tmp_path / "droot/logs"
    assert paths.output_dir() == tmp_path / "droot/output"


def test_individual_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("MISSION_MEMORY_DIR", str(tmp_path / "mem"))
    assert paths.memory_dir() == tmp_path / "mem"


def test_pick_prefers_new_when_old_is_symlink(tmp_path):
    old = tmp_path / "old"
    new = tmp_path / "new"
    new.mkdir()
    (new / "f.txt").write_text("x")
    old.symlink_to(new, target_is_directory=True)
    assert paths._pick(new, old) == new


def test_absolute_paths_are_not_reanchored(tmp_path):
    assert paths.resolve(tmp_path) == tmp_path
    assert paths.resolve(str(tmp_path)) == tmp_path


def test_project_local_helpers_ignore_cwd(monkeypatch):
    monkeypatch.chdir("/tmp")
    assert paths.get_project_data_dir() == settings.backend_dir / ".praisonai"
    assert paths.get_project_knowledge_dir() == settings.backend_dir / ".praisonai/knowledge"
    assert paths.get_project_sessions_dir() == settings.backend_dir / ".praisonai/sessions"


def test_official_helpers_match_upstream():
    """有 praisonaiagents 的环境里，再导出必须与官方 helper 完全一致。"""
    try:
        from praisonaiagents import paths as official
    except ImportError:
        return
    assert paths.get_data_dir() == official.get_data_dir()
    assert paths.get_memory_dir() == official.get_memory_dir()
    assert paths.get_cache_dir() == official.get_cache_dir()
    assert paths.get_runs_dir() == official.get_runs_dir()
    assert paths.get_project_data_dir() == official.get_project_data_dir(settings.backend_dir)
