"""模板仓储测试: CRUD / 内置保护 / 工作台布局 / 迁移 0001→0002."""

from __future__ import annotations

import pytest
from alembic import command

from bizlens.storage.db import make_engine
from bizlens.storage.migrate import _alembic_config, current_revision, ensure_schema, head_revision
from bizlens.storage.repository import Repository


def test_preset_crud(repo):
    config = {"series": [{"category": "quotes", "name": "close", "freq": "D"}]}
    repo.preset_save("我的模板", config)
    got = repo.preset_get("我的模板")
    assert got["config"] == config
    assert got["builtin"] is False

    config2 = {"series": [], "normalize": True}
    repo.preset_save("我的模板", config2)  # 同名覆盖
    assert repo.preset_get("我的模板")["config"] == config2

    assert repo.preset_delete("我的模板") is True
    assert repo.preset_get("我的模板") is None
    assert repo.preset_delete("我的模板") is False


def test_builtin_protection(repo):
    repo.preset_save("内置示例", {"series": []}, builtin=True)
    with pytest.raises(ValueError, match="不可覆盖"):
        repo.preset_save("内置示例", {"series": []})
    with pytest.raises(ValueError, match="不可删除"):
        repo.preset_delete("内置示例")


def test_workspace_layout(repo):
    layout = {"slots": ["价格vs营收", "自由现金流vs营收", None, None]}
    repo.preset_save("我的工作台", layout, type_="workspace")
    got = repo.preset_get("我的工作台", type_="workspace")
    assert got["config"]["slots"][0] == "价格vs营收"
    assert repo.preset_get("我的工作台") is None  # type 隔离
    assert len(repo.preset_list(type_="workspace")) == 1


def test_migration_0001_to_0002(tmp_path):
    """开发期 schema 变更: 旧库(0001) 自动升级到最新."""
    db_url = f"sqlite:///{tmp_path / 'old.db'}"
    command.upgrade(_alembic_config(db_url), "0001")
    assert current_revision(db_url) == "0001"
    ensure_schema(db_url)
    assert current_revision(db_url) == head_revision()
    repo = Repository(make_engine(db_url))
    repo.preset_save("升级后模板", {"series": []})  # 新表可用
    assert repo.preset_get("升级后模板") is not None
    repo.engine.dispose()


def test_cli_init_seeds_presets(cli_env):
    from typer.testing import CliRunner

    from bizlens.cli.main import app

    result = CliRunner().invoke(app, ["init"])
    assert result.exit_code == 0, result.output
    assert "内置图表预设" in result.output
    from bizlens.charts.presets import BUILTIN_PRESETS

    repo = Repository(make_engine(f"sqlite:///{cli_env / 'data' / 'bizlens.db'}"))
    assert len(repo.preset_list()) == len(BUILTIN_PRESETS)
    assert len(repo.mapping_list()) == 1  # 内置合并方案同步播种
    repo.engine.dispose()