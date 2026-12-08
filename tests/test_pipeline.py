"""抓取管线测试: 成功入库 / 失败日志 (mock 数据源, 不依赖网络)."""

from __future__ import annotations

import pytest

from bizlens.pipeline import fetch_and_store
from tests.conftest import FakeSource


def test_fetch_and_store_success(repo, fake_source):
    added, updated = fetch_and_store(repo, fake_source, "600900", "financial")
    assert (added, updated) == (3, 0)
    assert repo.summary()["counts"]["financial_items"] == 3
    log = repo.fetch_log_recent(1)[0]
    assert log.status == "success"
    assert log.rows_added == 3


def test_fetch_and_store_incremental(repo, fake_source):
    fetch_and_store(repo, fake_source, "600900", "financial")
    added, updated = fetch_and_store(repo, fake_source, "600900", "financial")
    assert (added, updated) == (0, 3)  # 二次抓取全部为更新, 不重复


def test_fetch_and_store_failure_logged(repo):
    source = FakeSource(fail=True)
    with pytest.raises(ConnectionError):
        fetch_and_store(repo, source, "600900", "quotes")
    log = repo.fetch_log_recent(1)[0]
    assert log.status == "failed"
    assert "fake network down" in log.message
    assert repo.summary()["counts"]["market_quotes"] == 0


def test_fetch_unknown_type(repo, fake_source):
    with pytest.raises(ValueError):
        fetch_and_store(repo, fake_source, "600900", "unknown")