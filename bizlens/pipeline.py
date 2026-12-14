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