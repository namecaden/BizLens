"""迁移与可移植性测试 (FR-04): 建库 / 版本检测 / 拷库即用."""

from __future__ import annotations

import shutil

from bizlens.storage.db import make_engine
from bizlens.storage.migrate import current_revision, ensure_schema, head_revision, upgrade_to_head
from bizlens.storage.repository import Repository


def test_init_creates_schema(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'bizlens.db'}"
    assert current_revision(db_url) is None
    upgrade_to_head(db_url)
    assert current_revision(db_url) == head_revision()
    assert (tmp_path / "bizlens.db").exists()


def test_ensure_schema_idempotent(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'bizlens.db'}"
    ensure_schema(db_url)
    ensure_schema(db_url)  # 第二次不应报错/重复建表
    assert current_revision(db_url) == head_revision()


def test_copy_db_to_new_location(tmp_path, fake_source):
    """场景 B: 单独拷贝 .db 文件后, 新位置可直接打开使用."""
    old_dir = tmp_path / "old_machine"
    new_dir = tmp_path / "new_machine"
    old_dir.mkdir()
    new_dir.mkdir()

    old_url = f"sqlite:///{old_dir / 'bizlens.db'}"
    upgrade_to_head(old_url)
    repo = Repository(make_engine(old_url))
    repo.watchlist_add("600900")
    repo.stock_upsert("600900", name="长江电力")
    repo.upsert_financial_items("600900", fake_source.financial("600900"))
    repo.engine.dispose()

    # 只拷贝单文件 (模拟换机器)
    shutil.copy(old_dir / "bizlens.db", new_dir / "bizlens.db")

    new_url = f"sqlite:///{new_dir / 'bizlens.db'}"
    ensure_schema(new_url)  # 自动检测版本, 已是最新则不动
    repo2 = Repository(make_engine(new_url))
    assert repo2.watchlist_list() == ["600900"]
    assert repo2.stock_get("600900").name == "长江电力"
    assert repo2.summary()["counts"]["financial_items"] == 3
    repo2.engine.dispose()


def test_wal_mode_enabled(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'bizlens.db'}"
    upgrade_to_head(db_url)
    engine = make_engine(db_url)
    with engine.connect() as conn:
        mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
    assert mode.lower() == "wal"
    engine.dispose()