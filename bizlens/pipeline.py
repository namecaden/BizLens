"""抓取管线: 抓取 → upsert → 日志 (CLI 与未来 UI 共用)."""

from __future__ import annotations

import pandas as pd

from bizlens.sources.base import DataSource
from bizlens.storage.repository import Repository

DATA_TYPES = ("financial", "quotes", "segments", "filings")


def fetch_and_store(
    repo: Repository, source: DataSource, code: str, data_type: str
) -> tuple[int, int]:
    """抓取单公司单类型数据并入库. 失败记录日志后抛出异常."""
    if data_type not in DATA_TYPES:
        raise ValueError(f"未知数据类型: {data_type}, 可选: {DATA_TYPES}")
    try:
        kwargs: dict = {}
        if data_type == "filings":
            # 增量: 库内最新披露日起 (当日重抓, 按公告ID幂等); 首次近8年
            latest = repo.filing_latest_announce(code)
            today = pd.Timestamp.today().normalize()
            start = latest.replace("-", "") if latest else (today - pd.DateOffset(years=8)).strftime("%Y%m%d")
            kwargs = {"start": start, "end": today.strftime("%Y%m%d")}
        rows = getattr(source, data_type)(code, **kwargs)
        upsert = {
            "financial": repo.upsert_financial_items,
            "quotes": repo.upsert_quotes,
            "segments": repo.upsert_segments,
            "filings": repo.upsert_filings,
        }[data_type]
        added, updated = upsert(code, rows)
        if data_type == "financial":
            # 财报附带公司简称, 兜底补全 (个股信息接口可能不可用)
            stock = repo.stock_get(code)
            hint = getattr(source, "stock_name_hint", lambda c: None)(code)
            if hint and (stock is None or not stock.name):
                repo.stock_upsert(code, name=hint)
        notes = getattr(source, "pop_notes", lambda: [])()
        message = f"fetched {len(rows)} rows"
        if notes:
            message += "; " + "; ".join(notes)
        repo.fetch_log_record(
            code, data_type, source.name, "success", added, updated, message,
        )
        return added, updated
    except Exception as exc:
        repo.fetch_log_record(code, data_type, source.name, "failed", 0, 0, str(exc))
        raise


# ----------------------------------------------------------------------
# 全 A 市场市盈率 (v1.15.0, 总览页市场温度计)
# ----------------------------------------------------------------------
MARKET_PE_START = "2023-06-01"  # 巨潮行业市盈率历史起点 (实测 2023-05 无数据, 2023-06 有)


def month_end_trade_dates(calendar: list[str], start: str, end: str) -> list[str]:
    """[start, end] 内每月最后一个交易日 (首次回填月采样, 控制请求数)."""
    by_month: dict[str, str] = {}
    for d in calendar:
        if start <= d <= end:
            by_month[d[:7]] = d
    return [by_month[m] for m in sorted(by_month)]


def sync_market_pe(repo: Repository, source: DataSource, progress=None) -> tuple[int, int]:
    """全 A 市场 PE 同步: 首次月采样回填 (2023-06 起) + 当月逐日; 此后每日增量.

    progress: 可选回调 (message: str), UI 用于展示进度.
    非交易日自动跳过 (source.market_pe 返回 None); 失败记日志后抛出.
    """
    today = pd.Timestamp.today().strftime("%Y-%m-%d")
    try:
        calendar = [d for d in source.trade_dates() if MARKET_PE_START <= d <= today]
        last = repo.market_pe_last_date()
        if last is None:
            dates = set(month_end_trade_dates(calendar, MARKET_PE_START, today))
            dates |= {d for d in calendar if d >= today[:8] + "01"}  # 当月逐日, 保证最新值
            dates = sorted(dates)
        else:
            dates = [d for d in calendar if last < d <= today]
        rows: list[dict] = []
        for i, d in enumerate(dates):
            if progress is not None:
                progress(f"市场PE {i + 1}/{len(dates)}: {d}")
            row = source.market_pe(d)
            if row is not None:
                rows.append(row)
        added, updated = repo.market_pe_upsert(rows)
        repo.fetch_log_record(
            "MARKET", "market_pe", source.name, "success", added, updated,
            f"market_pe queried {len(dates)} dates, stored {len(rows)} rows",
        )
        return added, updated
    except Exception as exc:
        repo.fetch_log_record(
            "MARKET", "market_pe", getattr(source, "name", "akshare"), "failed", 0, 0, str(exc),
        )
        raise