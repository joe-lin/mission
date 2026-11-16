"""B11 · 契约测试脚手架（P0）。

pythonpath=["."] 由 pyproject [tool.pytest.ini_options] 注入 backend/ 根，使
`import settings` / `from models import Base` / `from app.main import app` 解析。

临时测试库：在模块导入期把 MISSION_DB_PATH 指向临时文件，先于 settings 首次导入，
确保 models 模块级引擎与 alembic 都指向临时库，与真实 mission.db 隔离。

异步用例由 pytest-asyncio(auto) 驱动；app_client 用 httpx AsyncClient + ASGITransport，
覆盖 dependencies.get_session，供 B11-P2 / B12 行为测试复用。
"""
import os
import pathlib
import tempfile

# 必须在 settings 首次导入前设置，否则 models 模块级引擎会指向真实 mission.db。
_TMP_DB = tempfile.NamedTemporaryFile(prefix="mission_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["MISSION_DB_PATH"] = _TMP_DB.name

import asyncio  # noqa: E402
import pytest  # noqa: E402


def _backend_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def backend_root():
    return _backend_root()


@pytest.fixture(scope="session")
def migrated_engine(backend_root):
    """对临时库跑 alembic upgrade head，返回已迁移的异步引擎（session 级复用）。"""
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
def _isolate_b10_runtime(monkeypatch):
    """把测试环境与本机 `backend/.env` 的 B10 运行时配置隔离。

    ① C（2026-11-15）后本机 `.env` 同时配了 `AGENT_LIVE_ENABLED=true` 与
    `AGENT_RUN_TOKEN`；若被测试直接读到，所有 live 端点请求都会在
    `_require_agent_token` 处返回 401，污染 B10 契约测试。这里统一回到代码默认
    （总闸关 / 无凭证），各用例在测试体内按需 monkeypatch 覆盖（后执行者优先）。
    """
    import settings

    monkeypatch.setattr(settings, "agent_live_enabled", False)
    monkeypatch.setattr(settings, "agent_run_token", "")


@pytest.fixture
async def app_client(migrated_engine):
    """FastAPI AsyncClient：get_session 覆盖到临时库，供 B11-P2 / B12 复用。"""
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
