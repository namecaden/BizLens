"""数据源接口定义: 抓取层可替换/可 mock."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

Row = dict[str, Any]


@dataclass
class StockInfo:
    code: str
    name: str = ""
    industry: str = ""


@runtime_checkable
class DataSource(Protocol):
    name: str

    def stock_info(self, code: str) -> StockInfo:
        """股票基本信息 (名称/行业)."""
        ...

    def financial(self, code: str) -> list[Row]:
        """财报窄表行: period/statement_type/item_name/value."""
        ...

    def quotes(self, code: str) -> list[Row]:
        """行情估值行: trade_date/close/pe/pe_ttm/pb/dv_ratio(TTM%)/total_mv
        + 量价 open/high/low/volume(手)/amount(元)/turnover_rate(%)."""
        ...

    def segments(self, code: str) -> list[Row]:
        """主营构成行: period/classify_type/segment_name/revenue/revenue_ratio."""
        ...

    def filings(self, code: str, start: str | None = None, end: str | None = None) -> list[Row]:
        """财报原件公告行: announcement_id/report_type/period/title/announce_date/
        detail_url/pdf_url. start/end 为 YYYYMMDD (缺省近8年→今天)."""
        ...

    def market_pe(self, date: str) -> Row | None:
        """全 A 市场市盈率行 (v1.15.0): date/pe_all/pe_ex_bank/n_all/n_ex_bank.
        非交易日或无数据返回 None."""
        ...

    def trade_dates(self) -> list[str]:
        """交易日历 (ISO 升序)."""
        ...