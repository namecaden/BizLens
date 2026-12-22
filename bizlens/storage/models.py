"""ORM 模型定义 (SQLAlchemy 2.x, 仅 SQLite 方言).

窄表设计: 财报到科目粒度, 适应不同报表科目差异.
所有数据自包含于单文件库中, 随 .db 文件迁移 (FR-04).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.utcnow()


class Base(DeclarativeBase):
    pass


class Stock(Base):
    """股票基本信息."""

    __tablename__ = "stocks"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), default="")
    industry: Mapped[str] = mapped_column(String(64), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class Watchlist(Base):
    """关注清单 (CLI/UI 共享)."""

    __tablename__ = "watchlist"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class FinancialItem(Base):
    """财报科目 (窄表): (代码, 报告期, 报表类型, 科目) 唯一."""

    __tablename__ = "financial_items"
    __table_args__ = (
        UniqueConstraint("code", "period", "statement_type", "item_name", name="uq_financial_item"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), index=True)
    period: Mapped[str] = mapped_column(String(10))  # ISO 日期, 如 2024-12-31
    statement_type: Mapped[str] = mapped_column(String(20))  # balance / income / cashflow
    item_name: Mapped[str] = mapped_column(String(128))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="akshare")  # akshare / manual
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class MarketQuote(Base):
    """日线行情与估值: (代码, 交易日) 唯一."""

    __tablename__ = "market_quotes"
    __table_args__ = (UniqueConstraint("code", "trade_date", name="uq_market_quote"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), index=True)
    trade_date: Mapped[str] = mapped_column(String(10))
    close: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    pb: Mapped[float | None] = mapped_column(Float, nullable=True)
    dv_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)  # 股息率TTM(%), 分红明细自算
    total_mv: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 量价字段 (0004, 东财日线): 成交量单位手, 成交额元, 换手率%
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    turnover_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="akshare")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class BusinessSegment(Base):
    """主营构成: (代码, 报告期, 分类类型, 构成名) 唯一."""

    __tablename__ = "business_segments"
    __table_args__ = (
        UniqueConstraint("code", "period", "classify_type", "segment_name", name="uq_business_segment"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), index=True)
    period: Mapped[str] = mapped_column(String(10))
    classify_type: Mapped[str] = mapped_column(String(32))  # 按行业 / 按产品 / 按地区
    segment_name: Mapped[str] = mapped_column(String(128))
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0~1 小数
    source: Mapped[str] = mapped_column(String(16), default="akshare")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ChartPreset(Base):
    """图表模板 / 工作台布局 (FR-16, 公司无关, 随 .db 迁移).

    type: chart (单图模板) / workspace (工作台布局, v1.14.0 起纵向排列)
    config: JSON 字符串
    builtin: 内置预设标记, 不可删除
    """

    __tablename__ = "chart_presets"
    __table_args__ = (UniqueConstraint("name", "type", name="uq_chart_preset"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    type: Mapped[str] = mapped_column(String(16), default="chart")
    config: Mapped[str] = mapped_column(Text)
    builtin: Mapped[bool] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ItemMapping(Base):
    """科目合并方案 (FR-19, 公司无关, 随 .db 迁移).

    statement_type: balance / income / cashflow
    config: JSON {"groups": [{"name": "组名", "items": ["科目", ...]}, ...]}
    虚拟聚合: 分析时按方案求和, 原始数据不变.
    """

    __tablename__ = "item_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    statement_type: Mapped[str] = mapped_column(String(20))
    config: Mapped[str] = mapped_column(Text)
    builtin: Mapped[bool] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ReportFiling(Base):
    """财报原件公告 (巨潮资讯): (代码, 公告ID) 唯一.

    PDF 原件不入 .db, 缓存于 data/reports/{code}/ (local_path 相对 data_dir);
    元数据随 .db 迁移, 换机后按 pdf_url 按需重新下载.
    """

    __tablename__ = "report_filings"
    __table_args__ = (UniqueConstraint("code", "announcement_id", name="uq_report_filing"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), index=True)
    announcement_id: Mapped[str] = mapped_column(String(32))
    report_type: Mapped[str] = mapped_column(String(16))  # annual / interim / q1 / q3
    period: Mapped[str] = mapped_column(String(10))  # 报告期 ISO, 如 2023-12-31
    title: Mapped[str] = mapped_column(String(256))
    announce_date: Mapped[str] = mapped_column(String(10))  # 披露日 ISO
    detail_url: Mapped[str] = mapped_column(String(512))  # 巨潮详情页
    pdf_url: Mapped[str] = mapped_column(String(512))  # static.cninfo.com.cn 直链
    local_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="akshare")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class MarketPe(Base):
    """全 A 市场市盈率 (v1.15.0, 巨潮行业市盈率聚合): 每交易日一行, 无代码维度.

    加权静态 PE = Σ总市值 ÷ Σ净利润 (巨潮口径已剔除亏损/暂停上市公司);
    双口径同行存储: pe_all 含银行, pe_ex_bank 剔除货币金融服务 (J66, 全部上市银行).
    历史月采样回填 (2023-06 起) + 每日增量, 随 .db 迁移.
    """

    __tablename__ = "market_pe"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    pe_all: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_ex_bank: Mapped[float | None] = mapped_column(Float, nullable=True)
    n_all: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 纳入计算公司数 (全)
    n_ex_bank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="akshare")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class FetchLog(Base):
    """同步/导入记录."""

    __tablename__ = "fetch_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), index=True)
    data_type: Mapped[str] = mapped_column(String(20))  # financial / quotes / segments / filings
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(10))  # success / failed
    rows_added: Mapped[int] = mapped_column(Integer, default=0)
    rows_updated: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)