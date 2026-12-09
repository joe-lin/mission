"""数据库 URL 派生规则：生产 MISSION_DB_URL / 开发 SQLite 切换。"""
import settings


def test_mission_db_url_has_priority_and_normalizes_postgres_scheme(monkeypatch):
    monkeypatch.setattr(
        settings, "MISSION_DB_URL",
        "postgres://mission:Mission_2026@postgres:5432/mission",
    )
    monkeypatch.setattr(settings, "DB_URL", "sqlite:////tmp/ignored.db")
    monkeypatch.setattr(settings, "DB_DRIVER", "sqlite")

    assert settings._resolve_db_uri() == (
        "postgresql+psycopg://mission:Mission_2026@postgres:5432/mission"
    )


def test_sqlite_uri_and_sync_uri(monkeypatch):
    monkeypatch.setattr(settings, "MISSION_DB_URL", "")
    monkeypatch.setattr(settings, "DB_URL", "")
    monkeypatch.setattr(settings, "DB_DRIVER", "sqlite")
    monkeypatch.setattr(settings, "db_path", "/tmp/mission.db")

    assert settings._resolve_db_uri() == "sqlite+aiosqlite:////tmp/mission.db"
    assert settings._to_sync_url("sqlite+aiosqlite:////tmp/mission.db") == "sqlite:////tmp/mission.db"


def test_postgres_uri_from_parts(monkeypatch):
    monkeypatch.setattr(settings, "MISSION_DB_URL", "")
    monkeypatch.setattr(settings, "DB_URL", "")
    monkeypatch.setattr(settings, "DB_DRIVER", "postgresql")
    monkeypatch.setattr(settings, "POSTGRES_HOST", "db.example.com")
    monkeypatch.setattr(settings, "POSTGRES_PORT", 5433)
    monkeypatch.setattr(settings, "POSTGRES_USER", "mission")
    monkeypatch.setattr(settings, "POSTGRES_PASSWORD", "p@ss/w")
    monkeypatch.setattr(settings, "POSTGRES_DB", "mission_prod")

    assert settings._resolve_db_uri() == (
        "postgresql+psycopg://mission:p%40ss%2Fw@db.example.com:5433/mission_prod"
    )


def test_url_override_normalizes_driver():
    assert settings._to_async_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert settings._to_async_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert settings._to_async_url("sqlite:///./data/mission.db") == "sqlite+aiosqlite:///./data/mission.db"
    assert settings._to_sync_url("postgresql+asyncpg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_unsupported_driver_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "MISSION_DB_URL", "")
    monkeypatch.setattr(settings, "DB_URL", "")
    monkeypatch.setattr(settings, "DB_DRIVER", "mysql")
    try:
        settings._resolve_db_uri()
    except RuntimeError as exc:
        assert "DB_DRIVER" in str(exc)
    else:
        raise AssertionError("未知 DB_DRIVER 必须 fail-fast")


def test_mask_url():
    assert settings.mask_url("postgresql+psycopg://u:secret@h/db") == "postgresql+psycopg://u:***@h/db"
