"""Alembic 迁移管理 (程序化调用, 无需 alembic.ini).

FR-04: schema 版本随库走, 软件启动时自动检测并升级.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from bizlens.storage.db import make_engine

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _alembic_config(db_url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def upgrade_to_head(db_url: str) -> None:
    """建库/升级到最新 schema."""
    command.upgrade(_alembic_config(db_url), "head")


def current_revision(db_url: str) -> str | None:
    """读取库内当前 schema 版本 (空库返回 None)."""
    engine = make_engine(db_url)
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()


def head_revision() -> str:
    script = ScriptDirectory.from_config(_alembic_config("sqlite://"))
    head = script.get_current_head()
    assert head is not None, "no migration head found"
    return head


def ensure_schema(db_url: str) -> None:
    """自动检测库版本, 落后则升级 (旧库拷到新代码上自动迁移)."""
    if current_revision(db_url) != head_revision():
        upgrade_to_head(db_url)