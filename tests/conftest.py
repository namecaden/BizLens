"""共享 fixtures: 内存 SQLite + 假数据源 (不依赖网络)."""

from __future__ import annotations

import pytest

from bizlens.sources.base import StockInfo
from bizlens.storage.db import make_engine
from bizlens.storage.models import Base
from bizlens.storage.repository import Repository


class FakeSource:
    """可编程假数据源."""

    name = "fake"

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls: list[tuple] = []
        # 市场 PE 可编程数据 (v1.15.0): date → 行; calendar 为交易日历
        self.pe_by_date: dict[str, dict] = {}
        self.calendar: list[str] = []

    def stock_info(self, code: str) -> StockInfo:
        self.calls.append(("stock_info", code))
        if self.fail:
            raise ConnectionError("fake network down")
        return StockInfo(code=code, name=f"公司{code}", industry="测试行业")

    def financial(self, code: str) -> list[dict]:
        self.calls.append(("financial", code))
        if self.fail:
            raise ConnectionError("fake network down")
        return [
            {"period": "2024-12-31", "statement_type": "income", "item_name": "REVENUE", "value": 100.0},
            {"period": "2024-12-31", "statement_type": "income", "item_name": "NET_PROFIT", "value": 20.0},
            {"period": "2025-12-31", "statement_type": "income", "item_name": "REVENUE", "value": 120.0},
        ]

    def quotes(self, code: str) -> list[dict]:
        self.calls.append(("quotes", code))
        if self.fail:
            raise ConnectionError("fake network down")
        return [
            {"trade_date": "2026-12-07", "close": 28.0, "pe": 20.0, "pe_ttm": 19.5, "pb": 2.5,
             "dv_ratio": None, "total_mv": 6.8e11},
            {"trade_date": "2026-12-08", "close": 28.5, "pe": 20.4, "pe_ttm": 19.8, "pb": 2.6,
             "dv_ratio": None, "total_mv": 6.9e11},
        ]

    def segments(self, code: str) -> list[dict]:
        self.calls.append(("segments", code))
        if self.fail:
            raise ConnectionError("fake network down")
        return [
            {"period": "2024-12-31", "classify_type": "按行业分类", "segment_name": "水电",
             "revenue": 80.0, "revenue_ratio": 0.8},
        ]

    def filings(self, code: str, start: str | None = None, end: str | None = None) -> list[dict]:
        self.calls.append(("filings", code, start, end))
        if self.fail:
            raise ConnectionError("fake network down")
        return [
            {"announcement_id": "1219403503", "report_type": "annual", "period": "2023-12-31",
             "title": f"公司{code}2023年度报告", "announce_date": "2024-03-26",
             "detail_url": "http://www.cninfo.com.cn/new/disclosure/detail?stockCode=600900"
                           "&announcementId=1219403503&orgId=gssh0600900&announcementTime=2024-03-26",
             "pdf_url": "http://static.cninfo.com.cn/finalpage/2024-03-26/1219403503.PDF"},
        ]

    def market_pe(self, date: str) -> dict | None:
        self.calls.append(("market_pe", date))
        if self.fail:
            raise ConnectionError("fake network down")
        return self.pe_by_date.get(date)

    def trade_dates(self) -> list[str]:
        self.calls.append(("trade_dates",))
        if self.fail:
            raise ConnectionError("fake network down")
        return list(self.calendar)


@pytest.fixture
def engine():
    eng = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def repo(engine):
    return Repository(engine)


@pytest.fixture
def fake_source():
    return FakeSource()


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BIZLENS_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


@pytest.fixture
def ui_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BIZLENS_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


# M2 fixtures (带假数据的仓储)
from tests.conftest_m2 import stocked_repo  # noqa: E402,F401