"""Alembic 环境：async engine + Base.metadata（参考 uniStockend/alembic/env.py）。

9.3.3 相对参考配置补强：offline / online 两处都传
render_as_batch / compare_type / compare_server_default / target_metadata。
SQLite 不支持 ALTER，缺 render_as_batch 会让生成的 op.alter_column 不可执行。
"""
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
import settings
from models import Base

config = context.config

# ALEMBIC_DB_URL 只覆盖迁移目标（测试指到临时库）；运行时引擎仍由 settings.DB_URI 决定。
# DB_URI 已是异步 driver URL（sqlite+aiosqlite / postgresql+psycopg），
# Alembic 这里用 async_engine_from_config 执行，不需要再转同步 URL。
database_url = settings.ALEMBIC_DB_URL or settings.DB_URI
if not database_url:
    raise ValueError("数据库 URL 未设置（settings.ALEMBIC_DB_URL / settings.DB_URI）")
config.set_main_option("sqlalchemy.url", database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Base.metadata 是 autogenerate 的唯一 schema 来源；
# models/__init__.py 末尾已显式 import 全部 11 个 model。
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Offline：只渲染 SQL，不创建 Engine。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
