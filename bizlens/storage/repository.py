"""仓储层: 业务层只认本接口, 不出现 SQL (FR-04 业务与存储分离).

upsert 语义 (FR-03): 唯一键存在则覆盖更新, 不存在则追加.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from bizlens.storage.models import (
    Base,
    BusinessSegment,
    FetchLog,
    FinancialItem,
    MarketQuote,
    Stock,
    Watchlist,
)

Row = dict[str, Any]

_FINANCIAL_KEYS = ("code", "period", "statement_type", "item_name")
_QUOTE_KEYS = ("code", "trade_date")
_SEGMENT_KEYS = ("code", "period", "classify_type", "segment_name")


class Repository:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._session_factory = sessionmaker(engine, expire_on_commit=False)

    # ------------------------------------------------------------------
    # 关注清单
    # ------------------------------------------------------------------
    def watchlist_add(self, code: str) -> bool:
        """添加关注. 已存在返回 False."""
        with self._session_factory() as s, s.begin():
            if s.get(Watchlist, code) is not None:
                return False
            s.add(Watchlist(code=code))
            return True

    def watchlist_remove(self, code: str) -> bool:
        with self._session_factory() as s, s.begin():
            if s.get(Watchlist, code) is None:
                return False
            s.execute(delete(Watchlist).where(Watchlist.code == code))
            return True

    def watchlist_list(self) -> list[str]:
        with self._session_factory() as s:
            return list(s.scalars(select(Watchlist.code).order_by(Watchlist.added_at)))

    # ------------------------------------------------------------------
    # 股票信息
    # ------------------------------------------------------------------
    def stock_upsert(self, code: str, name: str = "", industry: str = "") -> None:
        with self._session_factory() as s, s.begin():
            stock = s.get(Stock, code)
            if stock is None:
                s.add(Stock(code=code, name=name, industry=industry))
            else:
                if name:
                    stock.name = name
                if industry:
                    stock.industry = industry

    def stock_get(self, code: str) -> Stock | None:
        with self._session_factory() as s:
            return s.get(Stock, code)

    # ------------------------------------------------------------------
    # 数据 upsert (增量更新核心)
    # ------------------------------------------------------------------
    def upsert_financial_items(self, code: str, rows: list[Row]) -> tuple[int, int]:
        return self._upsert(FinancialItem, _FINANCIAL_KEYS, code, rows)

    def upsert_quotes(self, code: str, rows: list[Row]) -> tuple[int, int]:
        return self._upsert(MarketQuote, _QUOTE_KEYS, code, rows)

    def upsert_segments(self, code: str, rows: list[Row]) -> tuple[int, int]:
        return self._upsert(BusinessSegment, _SEGMENT_KEYS, code, rows)

    def _upsert(self, model: type[Base], keys: tuple[str, ...], code: str, rows: list[Row]) -> tuple[int, int]:
        """批量 upsert, 返回 (新增条数, 更新条数). 同批内重复键以最后一条为准."""
        if not rows:
            return (0, 0)
        now = datetime.utcnow()
        dedup: dict[tuple, Row] = {}
        for row in rows:
            row = dict(row)
            row["code"] = code
            row.setdefault("source", "akshare")
            row["updated_at"] = now
            dedup[tuple(row[k] for k in keys)] = row
        unique_rows = list(dedup.values())

        with self._session_factory() as s, s.begin():
            existing = {
                tuple(getattr(r, k) for k in keys)
                for r in s.scalars(select(model).where(model.code == code))
            }
            matched = len(dedup.keys() & existing)
            added = len(dedup) - matched

            non_keys = [c for c in unique_rows[0] if c not in keys]
            for i in range(0, len(unique_rows), 500):
                chunk = unique_rows[i : i + 500]
                stmt = sqlite_insert(model).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    index_elements=list(keys),
                    set_={c: stmt.excluded[c] for c in non_keys},
                )
                s.execute(stmt)
        return (added, matched)

    # ------------------------------------------------------------------
    # 同步日志
    # ------------------------------------------------------------------
    def fetch_log_record(
        self,
        code: str,
        data_type: str,
        source: str,
        status: str,
        rows_added: int = 0,
        rows_updated: int = 0,
        message: str = "",
    ) -> None:
        with self._session_factory() as s, s.begin():
            s.add(
                FetchLog(
                    code=code,
                    data_type=data_type,
                    source=source,
                    status=status,
                    rows_added=rows_added,
                    rows_updated=rows_updated,
                    message=message[:2000],
                )
            )

    def fetch_log_recent(self, limit: int = 20) -> list[FetchLog]:
        with self._session_factory() as s:
            return list(
                s.scalars(select(FetchLog).order_by(FetchLog.id.desc()).limit(limit))
            )

    # ------------------------------------------------------------------
    # 状态检视 (bizlens status)
    # ------------------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        with self._session_factory() as s:
            counts = {
                t: s.scalar(select(func.count()).select_from(m))
                for t, m in [
                    ("stocks", Stock),
                    ("watchlist", Watchlist),
                    ("financial_items", FinancialItem),
                    ("market_quotes", MarketQuote),
                    ("business_segments", BusinessSegment),
                    ("fetch_log", FetchLog),
                ]
            }
            companies = []
            for code in self.watchlist_list():
                stock = s.get(Stock, code)
                fin_min, fin_max = s.execute(
                    select(func.min(FinancialItem.period), func.max(FinancialItem.period)).where(
                        FinancialItem.code == code
                    )
                ).one()
                q_min, q_max = s.execute(
                    select(func.min(MarketQuote.trade_date), func.max(MarketQuote.trade_date)).where(
                        MarketQuote.code == code
                    )
                ).one()
                last_ok = s.scalar(
                    select(FetchLog.created_at)
                    .where(FetchLog.code == code, FetchLog.status == "success")
                    .order_by(FetchLog.id.desc())
                    .limit(1)
                )
                companies.append(
                    {
                        "code": code,
                        "name": stock.name if stock else "",
                        "industry": stock.industry if stock else "",
                        "financial_coverage": (fin_min, fin_max),
                        "quotes_coverage": (q_min, q_max),
                        "last_success": last_ok,
                    }
                )
            return {"counts": counts, "companies": companies}