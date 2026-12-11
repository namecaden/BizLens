"""数据导入后端 (FR-13): CSV/Excel/JSON → 字段映射 → 校验 → upsert (source=manual).

UI 上传与后端解析分离: 本模块不依赖 streamlit, 可单测.
"""

from __future__ import annotations

import io
import json
from typing import Any

import pandas as pd

from bizlens.storage.repository import Repository

DATA_TYPES = ("financial", "quotes", "segments")

# 各数据类型必需字段与可选字段
REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "financial": ("period", "statement_type", "item_name", "value"),
    "quotes": ("trade_date",),
    "segments": ("period", "classify_type", "segment_name"),
}
OPTIONAL_FIELDS: dict[str, tuple[str, ...]] = {
    "financial": (),
    "quotes": (
        "close", "pe", "pe_ttm", "pb", "dv_ratio", "total_mv",
        "open", "high", "low", "volume", "amount", "turnover_rate",
    ),
    "segments": ("revenue", "revenue_ratio"),
}

# 字段别名 (自动映射猜测, 支持中文表头)
ALIASES: dict[str, tuple[str, ...]] = {
    "period": ("period", "报告期", "报告日期", "日期", "报表日期"),
    "trade_date": ("trade_date", "交易日期", "交易日", "日期", "date"),
    "statement_type": ("statement_type", "报表类型", "报表", "类型"),
    "item_name": ("item_name", "科目", "科目名", "科目名称", "字段"),
    "value": ("value", "值", "数值", "金额"),
    "classify_type": ("classify_type", "分类类型", "分类"),
    "segment_name": ("segment_name", "主营构成", "构成", "业务", "产品名称"),
    "revenue": ("revenue", "主营收入", "收入", "营收"),
    "revenue_ratio": ("revenue_ratio", "收入比例", "占比", "收入占比"),
    "close": ("close", "收盘价", "收盘"),
    "pe": ("pe", "市盈率", "PE静", "PE(静)", "市盈率静"),
    "pe_ttm": ("pe_ttm", "市盈率TTM", "PE(TTM)", "PE_TTM"),
    "pb": ("pb", "市净率", "PB"),
    "dv_ratio": ("dv_ratio", "股息率", "股息率TTM"),
    "total_mv": ("total_mv", "总市值", "市值"),
    "open": ("open", "开盘价", "开盘"),
    "high": ("high", "最高价", "最高"),
    "low": ("low", "最低价", "最低"),
    "volume": ("volume", "成交量", "成交量(手)"),
    "amount": ("amount", "成交额", "成交额(元)"),
    "turnover_rate": ("turnover_rate", "换手率", "换手率(%)"),
}

_STATEMENT_ALIASES = {
    "balance": ("balance", "资产负债表", "资产负债"),
    "income": ("income", "利润表", "利润"),
    "cashflow": ("cashflow", "现金流量表", "现金流"),
}


def parse_file(content: bytes, filename: str) -> pd.DataFrame:
    """按扩展名解析上传文件."""
    name = filename.lower()
    if name.endswith(".csv"):
        return pd.read_csv(io.BytesIO(content))
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(content))
    if name.endswith(".json"):
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict):
            data = [data]
        return pd.DataFrame(data)
    raise ValueError(f"不支持的文件格式: {filename} (支持 CSV/Excel/JSON)")


def guess_mapping(columns: list[str], data_type: str) -> dict[str, str | None]:
    """自动猜测字段映射: 目标字段 → 文件列名 (未匹配为 None)."""
    fields = REQUIRED_FIELDS[data_type] + OPTIONAL_FIELDS[data_type]
    lowered = {c.lower().strip(): c for c in columns}
    mapping: dict[str, str | None] = {}
    for field in fields:
        hit = None
        for alias in ALIASES.get(field, (field,)):
            if alias.lower() in lowered:
                hit = lowered[alias.lower()]
                break
        mapping[field] = hit
    return mapping


def _norm_statement(v: Any) -> str | None:
    s = str(v).strip().lower()
    for canonical, aliases in _STATEMENT_ALIASES.items():
        if s in (a.lower() for a in aliases):
            return canonical
    return None


def _norm_date(v: Any) -> str | None:
    try:
        ts = pd.Timestamp(v)
        if pd.isna(ts):
            return None
        return ts.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def _norm_float(v: Any) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str):
        v = v.strip().rstrip("%")
        if not v:
            return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f


def import_dataframe(
    repo: Repository,
    code: str,
    data_type: str,
    df: pd.DataFrame,
    mapping: dict[str, str | None],
) -> dict[str, Any]:
    """校验并入库. 返回 {added, updated, skipped, errors, total}.

    无效行跳过并记录原因 (最多保留 20 条错误明细).
    """
    if data_type not in DATA_TYPES:
        raise ValueError(f"未知数据类型: {data_type}")
    missing = [f for f in REQUIRED_FIELDS[data_type] if not mapping.get(f)]
    if missing:
        raise ValueError(f"缺少必需字段映射: {missing}")
    if data_type == "quotes":
        value_fields = [f for f in OPTIONAL_FIELDS["quotes"] if mapping.get(f)]
        if not value_fields:
            raise ValueError("行情导入至少需要一个数值字段 (close/pe/pe_ttm/pb/...)")

    rows: list[dict] = []
    errors: list[str] = []
    skipped = 0
    for i, record in enumerate(df.to_dict("records"), start=2):  # 行号含表头
        def col(field: str) -> Any:
            c = mapping.get(field)
            return record.get(c) if c else None

        row: dict[str, Any] = {"source": "manual"}
        if data_type == "financial":
            period = _norm_date(col("period"))
            statement = _norm_statement(col("statement_type"))
            item = str(col("item_name") or "").strip()
            value = _norm_float(col("value"))
            if not period or not statement or not item or value is None:
                skipped += 1
                if len(errors) < 20:
                    errors.append(f"行{i}: 日期/报表类型/科目/数值 无效")
                continue
            row.update(period=period, statement_type=statement, item_name=item, value=value)
        elif data_type == "quotes":
            trade_date = _norm_date(col("trade_date"))
            if not trade_date:
                skipped += 1
                if len(errors) < 20:
                    errors.append(f"行{i}: 交易日期无效")
                continue
            row["trade_date"] = trade_date
            has_value = False
            for f in OPTIONAL_FIELDS["quotes"]:
                if mapping.get(f):
                    v = _norm_float(col(f))
                    row[f] = v
                    has_value = has_value or v is not None
            if not has_value:
                skipped += 1
                if len(errors) < 20:
                    errors.append(f"行{i}: 全部数值字段为空")
                continue
        else:  # segments
            period = _norm_date(col("period"))
            classify = str(col("classify_type") or "").strip()
            segment = str(col("segment_name") or "").strip()
            if not period or not classify or not segment:
                skipped += 1
                if len(errors) < 20:
                    errors.append(f"行{i}: 报告期/分类/构成名 无效")
                continue
            ratio = _norm_float(col("revenue_ratio"))
            if ratio is not None and ratio > 1.0:
                ratio = ratio / 100.0  # 百分数归一
            row.update(
                period=period, classify_type=classify, segment_name=segment,
                revenue=_norm_float(col("revenue")), revenue_ratio=ratio,
            )
        rows.append(row)

    upsert = {
        "financial": repo.upsert_financial_items,
        "quotes": repo.upsert_quotes,
        "segments": repo.upsert_segments,
    }[data_type]
    added, updated = upsert(code, rows)
    repo.fetch_log_record(
        code, data_type, "manual", "success", added, updated,
        f"import: {len(rows)} valid, {skipped} skipped",
    )
    return {"added": added, "updated": updated, "skipped": skipped, "errors": errors, "total": len(df)}