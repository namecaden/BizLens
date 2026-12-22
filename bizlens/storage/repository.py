"""仓储层: 业务层只认本接口, 不出现 SQL (FR-04 业务与存储分离).

upsert 语义 (FR-03): 唯一键存在则覆盖更新, 不存在则追加.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from bizlens.storage.models import (
    Base,
    BusinessSegment,
    ChartPreset,
    FetchLog,
    FinancialItem,
    ItemMapping,
    MarketPe,
    MarketQuote,
    ReportFiling,
    Stock,
    Watchlist,
)

Row = dict[str, Any]

_FINANCIAL_KEYS = ("code", "period", "statement_type", "item_name")
_QUOTE_KEYS = ("code", "trade_date")
_SEGMENT_KEYS = ("code", "period", "classify_type", "segment_name")
_FILING_KEYS = ("code", "announcement_id")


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

    def financial_items_for_period(self, code: str, period: str) -> list[Row]:
        """指定报告期三表原始科目 (财报原件页速览); 按表别/入库序返回."""
        with self._session_factory() as s:
            rows = s.execute(
                select(
                    FinancialItem.statement_type,
                    FinancialItem.item_name,
                    FinancialItem.value,
                )
                .where(FinancialItem.code == code, FinancialItem.period == period)
                .order_by(FinancialItem.statement_type, FinancialItem.id)
            ).all()
            return [
                {"statement_type": r[0], "item_name": r[1], "value": r[2]}
                for r in rows
            ]

    def financial_periods(self, code: str) -> list[str]:
        """去重报告期列表 (降序): 现金流负债图季度点选切换用."""
        with self._session_factory() as s:
            rows = s.execute(
                select(FinancialItem.period)
                .where(FinancialItem.code == code)
                .distinct()
                .order_by(FinancialItem.period.desc())
            ).all()
            return [r[0] for r in rows]

    # ------------------------------------------------------------------
    # 财报原件公告 (财报原件模块)
    # ------------------------------------------------------------------
    def upsert_filings(self, code: str, rows: list[Row]) -> tuple[int, int]:
        """公告元数据 upsert. 缓存字段 (local_path 等) 不在源行中, 冲突时保留."""
        return self._upsert(ReportFiling, _FILING_KEYS, code, rows)

    def filings_list(self, code: str, report_type: str | None = None, year: str | None = None) -> list[dict]:
        """公告清单 (报告期倒序); 可按类型/年份过滤."""
        with self._session_factory() as s:
            stmt = select(ReportFiling).where(ReportFiling.code == code)
            if report_type:
                stmt = stmt.where(ReportFiling.report_type == report_type)
            if year:
                stmt = stmt.where(ReportFiling.period.startswith(year))
            stmt = stmt.order_by(ReportFiling.period.desc(), ReportFiling.announce_date.desc())
            return [self._filing_dict(f) for f in s.scalars(stmt)]

    def filing_get(self, code: str, announcement_id: str) -> dict | None:
        with self._session_factory() as s:
            f = s.scalar(
                select(ReportFiling).where(
                    ReportFiling.code == code, ReportFiling.announcement_id == announcement_id
                )
            )
            return self._filing_dict(f) if f is not None else None

    def filing_latest_announce(self, code: str) -> str | None:
        """库内最新披露日 (增量抓取起点)."""
        with self._session_factory() as s:
            return s.scalar(
                select(func.max(ReportFiling.announce_date)).where(ReportFiling.code == code)
            )

    def filing_mark_downloaded(
        self, code: str, announcement_id: str, local_path: str | None, size_bytes: int | None
    ) -> None:
        with self._session_factory() as s, s.begin():
            f = s.scalar(
                select(ReportFiling).where(
                    ReportFiling.code == code, ReportFiling.announcement_id == announcement_id
                )
            )
            if f is None:
                raise ValueError(f"公告不存在: {code}/{announcement_id}")
            # OPEN-1: 统一 POSIX 分隔符 (Windows 写入的 '\' 归一为 '/'), 保证 .db 跨系统迁移可用
            f.local_path = local_path.replace("\\", "/") if local_path else local_path
            f.size_bytes = size_bytes
            f.downloaded_at = datetime.utcnow()

    @staticmethod
    def _filing_dict(f: ReportFiling) -> dict:
        return {
            "announcement_id": f.announcement_id,
            "code": f.code,
            "report_type": f.report_type,
            "period": f.period,
            "title": f.title,
            "announce_date": f.announce_date,
            "detail_url": f.detail_url,
            "pdf_url": f.pdf_url,
            # OPEN-1: 旧库可能存 Windows 反斜杠路径, 读取时归一为 POSIX
            "local_path": f.local_path.replace("\\", "/") if f.local_path else f.local_path,
            "size_bytes": f.size_bytes,
            "downloaded_at": f.downloaded_at,
        }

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
    # 全 A 市场市盈率 (v1.15.0, 无代码维度, 按日期唯一)
    # ------------------------------------------------------------------
    def market_pe_upsert(self, rows: list[Row]) -> tuple[int, int]:
        """市场 PE upsert, 返回 (新增, 更新). 同批重复日期以最后一条为准."""
        if not rows:
            return (0, 0)
        now = datetime.utcnow()
        dedup: dict[str, Row] = {}
        for row in rows:
            row = dict(row)
            row.setdefault("source", "akshare")
            row["updated_at"] = now
            dedup[row["date"]] = row
        unique_rows = list(dedup.values())
        with self._session_factory() as s, s.begin():
            existing = set(
                s.scalars(select(MarketPe.date).where(MarketPe.date.in_(list(dedup))))
            )
            matched = len(dedup.keys() & existing)
            added = len(dedup) - matched
            non_keys = [c for c in unique_rows[0] if c != "date"]
            for i in range(0, len(unique_rows), 500):
                chunk = unique_rows[i : i + 500]
                stmt = sqlite_insert(MarketPe).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["date"],
                    set_={c: stmt.excluded[c] for c in non_keys},
                )
                s.execute(stmt)
        return (added, matched)

    def market_pe_rows(self) -> list[Row]:
        """市场 PE 全历史 (日期升序): date/pe_all/pe_ex_bank."""
        with self._session_factory() as s:
            rows = s.execute(
                select(MarketPe.date, MarketPe.pe_all, MarketPe.pe_ex_bank)
                .order_by(MarketPe.date)
            ).all()
        return [{"date": d, "pe_all": a, "pe_ex_bank": b} for d, a, b in rows]

    def market_pe_last_date(self) -> str | None:
        """库内最新市场 PE 日期 (增量同步起点); 空表返回 None."""
        with self._session_factory() as s:
            return s.scalar(select(func.max(MarketPe.date)))

    # ------------------------------------------------------------------
    # 图表模板 / 工作台布局 (FR-16)
    # ------------------------------------------------------------------
    def preset_save(
        self, name: str, config: dict, type_: str = "chart", builtin: bool = False
    ) -> None:
        """保存模板 (同名同类型覆盖). builtin 模板不可被用户覆盖."""
        with self._session_factory() as s, s.begin():
            existing = s.scalar(
                select(ChartPreset).where(ChartPreset.name == name, ChartPreset.type == type_)
            )
            if existing is not None:
                if existing.builtin and not builtin:
                    raise ValueError(f"内置预设 '{name}' 不可覆盖, 请另存为新名称")
                existing.config = json.dumps(config, ensure_ascii=False)
                existing.updated_at = datetime.utcnow()
            else:
                s.add(
                    ChartPreset(
                        name=name,
                        type=type_,
                        config=json.dumps(config, ensure_ascii=False),
                        builtin=int(builtin),
                    )
                )

    def preset_get(self, name: str, type_: str = "chart") -> dict | None:
        with self._session_factory() as s:
            p = s.scalar(
                select(ChartPreset).where(ChartPreset.name == name, ChartPreset.type == type_)
            )
            if p is None:
                return None
            return {
                "name": p.name,
                "type": p.type,
                "config": json.loads(p.config),
                "builtin": bool(p.builtin),
            }

    def preset_list(self, type_: str | None = None) -> list[dict]:
        with self._session_factory() as s:
            stmt = select(ChartPreset).order_by(ChartPreset.builtin.desc(), ChartPreset.id)
            if type_ is not None:
                stmt = stmt.where(ChartPreset.type == type_)
            return [
                {"name": p.name, "type": p.type, "config": json.loads(p.config), "builtin": bool(p.builtin)}
                for p in s.scalars(stmt)
            ]

    def preset_delete(self, name: str, type_: str = "chart", force: bool = False) -> bool:
        """删除预设. 内置预设默认受保护; force=True 仅供 seed 清理更名/下架的旧内置."""
        with self._session_factory() as s, s.begin():
            p = s.scalar(
                select(ChartPreset).where(ChartPreset.name == name, ChartPreset.type == type_)
            )
            if p is None:
                return False
            if p.builtin and not force:
                raise ValueError(f"内置预设 '{name}' 不可删除")
            s.execute(delete(ChartPreset).where(ChartPreset.id == p.id))
            return True

    # ------------------------------------------------------------------
    # 科目合并方案 (FR-19)
    # ------------------------------------------------------------------
    def mapping_save(
        self, name: str, statement_type: str, config: dict, builtin: bool = False
    ) -> None:
        """保存合并方案 (同名覆盖). builtin 方案不可被用户覆盖."""
        from bizlens.series.grouping import validate_mapping

        validate_mapping(config, statement_type)
        with self._session_factory() as s, s.begin():
            existing = s.scalar(select(ItemMapping).where(ItemMapping.name == name))
            if existing is not None:
                if existing.builtin and not builtin:
                    raise ValueError(f"内置方案 '{name}' 不可覆盖, 请另存为新名称")
                existing.statement_type = statement_type
                existing.config = json.dumps(config, ensure_ascii=False)
                existing.updated_at = datetime.utcnow()
            else:
                s.add(
                    ItemMapping(
                        name=name,
                        statement_type=statement_type,
                        config=json.dumps(config, ensure_ascii=False),
                        builtin=int(builtin),
                    )
                )

    def mapping_get(self, name: str) -> dict | None:
        with self._session_factory() as s:
            m = s.scalar(select(ItemMapping).where(ItemMapping.name == name))
            if m is None:
                return None
            return {
                "name": m.name,
                "statement_type": m.statement_type,
                "config": json.loads(m.config),
                "builtin": bool(m.builtin),
            }

    def mapping_list(self, statement_type: str | None = None) -> list[dict]:
        with self._session_factory() as s:
            stmt = select(ItemMapping).order_by(ItemMapping.builtin.desc(), ItemMapping.id)
            if statement_type is not None:
                stmt = stmt.where(ItemMapping.statement_type == statement_type)
            return [
                {
                    "name": m.name,
                    "statement_type": m.statement_type,
                    "config": json.loads(m.config),
                    "builtin": bool(m.builtin),
                }
                for m in s.scalars(stmt)
            ]

    def mapping_delete(self, name: str) -> bool:
        with self._session_factory() as s, s.begin():
            m = s.scalar(select(ItemMapping).where(ItemMapping.name == name))
            if m is None:
                return False
            if m.builtin:
                raise ValueError(f"内置方案 '{name}' 不可删除")
            s.execute(delete(ItemMapping).where(ItemMapping.id == m.id))
            return True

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
                    ("market_pe", MarketPe),
                    ("business_segments", BusinessSegment),
                    ("report_filings", ReportFiling),
                    ("chart_presets", ChartPreset),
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