"""ORM Base、异步会话工厂与按方言的连接参数。

Base.metadata 是建表的唯一 schema 来源；
建表只由 `alembic revision --autogenerate` 生成。
"""
from sqlalchemy import MetaData, event as sa_event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from settings import DB_DIALECT, DB_ECHO, DB_URI

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


_ENGINE_KWARGS = {"pool_pre_ping": True, "echo": DB_ECHO}
if DB_DIALECT == "sqlite":
    # aiosqlite 在后台线程持有连接；dream-book 同款处理。
    _ENGINE_KWARGS["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL 长连接场景回收空闲连接，避免被代理/服务端掐断。
    _ENGINE_KWARGS["pool_recycle"] = 3600

_async_engine = create_async_engine(DB_URI, **_ENGINE_KWARGS)

AsyncSessionFactory = sessionmaker(
    bind=_async_engine,
    class_=AsyncSession,
    autoflush=True,
    expire_on_commit=False,
)


if DB_DIALECT == "sqlite":
    @sa_event.listens_for(_async_engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        # 并发写入等待窗口：worker 短事务提交前，webhook ingest 等锁而非立即 500。
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()


# event-centric 模型注册
from . import event            # noqa: E402,F401
from . import event_action_log  # noqa: E402,F401
from . import event_case        # noqa: E402,F401
from . import event_approval    # noqa: E402,F401
from . import event_route_rule  # noqa: E402,F401
from . import registry_item     # noqa: E402,F401
from . import audit_log         # noqa: E402,F401
from . import service_heartbeat # noqa: E402,F401
