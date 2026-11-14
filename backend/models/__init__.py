"""ORM Base、异步会话工厂与 SQLite 连接参数。

A-PLAN.md 9.3：Base.metadata 是 SQLite 建表的唯一 schema 来源；
禁止绕过 Alembic 直接建表，建表只由 `alembic revision --autogenerate` 生成。
索引命名键用 SQLAlchemy 2.0 标准 `ix`（参考项目写 `idx`，见待拍板项 ⑦）。
"""
from sqlalchemy import MetaData, event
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


@event.listens_for(_async_engine.sync_engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    # 9.3.5：aiosqlite 需显式开外键，FK ON DELETE CASCADE 才会生效；
    # WAL 对应待拍板项 ⑤「单进程 + WAL」，并发写/多实例列为 v2 非目标。
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


# 必须显式 import 全部 11 个 model：否则 Base.metadata 收不到表，
# autogenerate 会生成空迁移，甚至误判为「删除全部表」。
from . import mission            # noqa: E402,F401
from . import registry_item      # noqa: E402,F401
from . import discussion_item    # noqa: E402,F401
from . import mission_consensus  # noqa: E402,F401
from . import plan_item          # noqa: E402,F401
from . import task_runtime       # noqa: E402,F401
from . import exec_step          # noqa: E402,F401
from . import event_log          # noqa: E402,F401
from . import gate_approval      # noqa: E402,F401
from . import audit_log          # noqa: E402,F401
from . import topic_template     # noqa: E402,F401
