"""ORM Base、异步会话工厂与 SQLite 连接参数。

Base.metadata 是 SQLite 建表的唯一 schema 来源；
建表只由 `alembic revision --autogenerate` 生成。
"""
from sqlalchemy import MetaData, event as sa_event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from settings import DB_URI

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


_async_engine = create_async_engine(DB_URI, pool_pre_ping=True)

AsyncSessionFactory = sessionmaker(
    bind=_async_engine,
    class_=AsyncSession,
    autoflush=True,
    expire_on_commit=False,
)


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
