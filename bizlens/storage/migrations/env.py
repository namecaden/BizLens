"""Alembic 环境 (仅 online 模式, SQLite)."""

from alembic import context
from sqlalchemy import create_engine, pool

from bizlens.storage.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url")
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # SQLite ALTER 支持
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()