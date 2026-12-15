"""event-centric 测试脚手架：临时库 + alembic 迁移 + FastAPI AsyncClient。"""
import os
import pathlib
import tempfile

_TMP_DB = tempfile.NamedTemporaryFile(prefix="mission_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["MISSION_DB_PATH"] = _TMP_DB.name
# 测试套件锚定临时 SQLite：避免 .env 里的 MISSION_DB_URL 把用例指到生产库。
os.environ["MISSION_DB_URL"] = ""
os.environ["DB_URL"] = ""
os.environ["DB_DRIVER"] = "sqlite"
os.environ["ALEMBIC_DB_URL"] = ""
# CI 无 backend/.env：LLM / Embedding 客户端在 import 期就要校验 api_key 非空。
# 测试全程 dry_run，绝不发起外部请求；注入占位 key 让工厂模块可以安全导入。
for _key in ("EMBEDDING_API_KEY", "CHAT_API_KEY", "PRAISON_API_KEY"):
    os.environ[_key] = "test-placeholder"
for _key, _value in (
    ("EMBEDDING_MODEL", "text-embedding-3-small"),
    ("CHAT_MODEL", "gpt-4o-mini"),
    ("PRAISON_CHAT_MODEL", "gpt-4o-mini"),
    ("EMBEDDING_BASE_URL", "http://127.0.0.1:1"),
    ("CHAT_BASE_URL", "http://127.0.0.1:1"),
    ("PRAISON_BASE_URL", "http://127.0.0.1:1"),
):
    os.environ.setdefault(_key, _value)

import asyncio  # noqa: E402
import pytest  # noqa: E402


def _backend_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def backend_root():
    return _backend_root()


@pytest.fixture(scope="session")
def migrated_engine(backend_root):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.ext.asyncio import create_async_engine
    from settings import DB_URI

    cfg = Config(str(backend_root / "alembic.ini"))
    command.upgrade(cfg, "head")
    engine = create_async_engine(DB_URI)
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture(autouse=True)
def _isolate_runtime(monkeypatch):
    import settings
    monkeypatch.setattr(settings, "agent_live_enabled", False)
    monkeypatch.setattr(settings, "agent_run_token", "")
    monkeypatch.setattr(settings, "event_worker_enabled", False)
    # CI 无 backend/.env：显式注入 github 源配置，使 webhook HMAC 测试可运行。
    # 测试签名与服务端验签都读同一 settings 对象，secret 值本身不重要。
    monkeypatch.setattr(settings, "event_sources", {
        "webhook": {"enabled": True},
        "github": {
            "enabled": True,
            "secret": "test-github-secret",
            "repos": {"joe-lin/agentic-rag": 26, "acme/mission": 7},
        },
    })


@pytest.fixture
async def app_client(migrated_engine):
    from app.main import app
    from dependencies import get_session
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import async_sessionmaker

    TestSession = async_sessionmaker(migrated_engine, expire_on_commit=False)

    async def _override():
        async with TestSession() as s:
            yield s

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
