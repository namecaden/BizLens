"""CLI 测试: 全部命令走假数据源, 不依赖网络."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from bizlens.cli.main import app
from tests.conftest import FakeSource

runner = CliRunner()


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BIZLENS_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


@pytest.fixture
def mock_source(monkeypatch):
    source = FakeSource()
    monkeypatch.setattr("bizlens.cli.main.get_source", lambda settings: source)
    return source


def test_init(cli_env):
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0, result.output
    assert (cli_env / "data" / "bizlens.db").exists()
    assert "数据库已就绪" in result.output


def test_add_list_remove(cli_env, mock_source):
    runner.invoke(app, ["init"])
    result = runner.invoke(app, ["add", "600900", "000651"])
    assert result.exit_code == 0, result.output
    assert "公司600900" in result.output

    result = runner.invoke(app, ["list"])
    assert "600900" in result.output and "000651" in result.output

    result = runner.invoke(app, ["add", "600900"])  # 重复添加
    assert "已在清单中" in result.output

    result = runner.invoke(app, ["remove", "000651"])
    assert "已移除" in result.output
    result = runner.invoke(app, ["list"])
    assert "000651" not in result.output


def test_add_network_failure_still_adds(cli_env, monkeypatch):
    monkeypatch.setattr("bizlens.cli.main.get_source", lambda s: FakeSource(fail=True))
    runner.invoke(app, ["init"])
    result = runner.invoke(app, ["add", "600900"])
    assert result.exit_code == 0
    assert "已添加" in result.output
    result = runner.invoke(app, ["list"])
    assert "600900" in result.output


def test_fetch_and_sync(cli_env, mock_source):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["add", "600900"])

    result = runner.invoke(app, ["fetch", "600900", "--type", "financial"])
    assert result.exit_code == 0, result.output
    assert "新增 3" in result.output

    result = runner.invoke(app, ["sync"])
    assert result.exit_code == 0, result.output
    # financial 二次抓取为更新; quotes/segments 首次为新增
    assert "600900 financial: 新增 0, 更新 3" in result.output
    assert "600900 quotes: 新增 2" in result.output
    assert "600900 segments: 新增 1" in result.output


def test_sync_failure_exit_code(cli_env, monkeypatch):
    monkeypatch.setattr("bizlens.cli.main.get_source", lambda s: FakeSource(fail=True))
    runner.invoke(app, ["init"])
    runner.invoke(app, ["add", "600900"])
    result = runner.invoke(app, ["sync"])
    assert result.exit_code == 1
    assert "失败" in result.output


def test_status(cli_env, mock_source):
    result = runner.invoke(app, ["status"])  # 未建库
    assert result.exit_code == 1
    assert "bizlens init" in result.output

    runner.invoke(app, ["init"])
    runner.invoke(app, ["add", "600900"])
    runner.invoke(app, ["sync"])
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0, result.output
    assert "600900" in result.output
    assert "财报覆盖" in result.output
    assert "schema" in result.output


def test_sync_empty_watchlist(cli_env):
    runner.invoke(app, ["init"])
    result = runner.invoke(app, ["sync"])
    assert result.exit_code == 1
    assert "清单为空" in result.output