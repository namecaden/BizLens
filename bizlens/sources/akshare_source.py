"""akshare 数据源适配器 (FR-01, 唯一数据源).

接口变动时只需修改本文件 (NFR-05).
已验证 akshare 1.18.88:
- 财报: stock_{balance_sheet,profit_sheet,cash_flow_sheet}_by_report_em (东财, 宽表)
- 估值: stock_value_em (东财, 含收盘价/PE静/PE TTM/PB/总市值)
- 主营构成: stock_zygc_em (东财)
- 个股信息: stock_individual_info_em (东财, 偶发连接重置, 依赖重试)
"""

from __future__ import annotations

import math
import time
from typing import Any, Callable

import akshare as ak
import pandas as pd

from bizlens.sources.base import StockInfo

Row = dict[str, Any]

_STATEMENTS: tuple[tuple[str, str], ...] = (
    ("balance", "stock_balance_sheet_by_report_em"),
    ("income", "stock_profit_sheet_by_report_em"),
    ("cashflow", "stock_cash_flow_sheet_by_report_em"),
)


def market_prefix(code: str) -> str:
    """A 股市场前缀: 6→SH, 0/3→SZ, 4/8→BJ."""
    if code.startswith("6"):
        return "SH"
    if code.startswith(("0", "3")):
        return "SZ"
    if code.startswith(("4", "8")):
        return "BJ"
    raise ValueError(f"无法识别的 A 股代码: {code}")


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _parse_ratio(value: Any) -> float | None:
    """比例字段: 兼容 0.77 小数与 '77.0%' 字符串, 统一为 0~1 小数."""
    if isinstance(value, str) and value.strip().endswith("%"):
        f = _to_float(value.strip().rstrip("%"))
        return None if f is None else f / 100.0
    return _to_float(value)


def melt_financial(df: pd.DataFrame, statement_type: str) -> list[Row]:
    """财报宽表 → 窄表行. 仅取数值列, 跳过 NaN, 科目名保留东财字段名."""
    if "REPORT_DATE" not in df.columns:
        raise ValueError(f"财报数据缺少 REPORT_DATE 列: {list(df.columns)[:10]}")
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    rows: list[Row] = []
    for record in df.to_dict("records"):
        period = str(record["REPORT_DATE"])[:10]
        for col in numeric_cols:
            value = _to_float(record[col])
            if value is None:
                continue
            rows.append(
                {
                    "period": period,
                    "statement_type": statement_type,
                    "item_name": col,
                    "value": value,
                }
            )
    return rows


class AkshareSource:
    name = "akshare"

    def __init__(self, interval: float = 0.5, retries: int = 2):
        self.interval = interval
        self.retries = retries
        self._name_hints: dict[str, str] = {}

    def stock_name_hint(self, code: str) -> str | None:
        """财报中附带的公司简称 (个股信息接口不可用时的名称兜底)."""
        return self._name_hints.get(code)

    def _call(self, func: Callable, **kwargs: Any) -> pd.DataFrame:
        """限速 + 重试."""
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            time.sleep(self.interval)
            try:
                return func(**kwargs)
            except Exception as exc:  # noqa: BLE001 - 网络异常类型繁杂, 统一重试
                last_exc = exc
                time.sleep(self.interval * (attempt + 1))
        assert last_exc is not None
        raise last_exc

    # ------------------------------------------------------------------
    def stock_info(self, code: str) -> StockInfo:
        df = self._call(ak.stock_individual_info_em, symbol=code)
        info = dict(zip(df["item"], df["value"]))
        return StockInfo(
            code=code,
            name=str(info.get("股票简称", "")),
            industry=str(info.get("行业", "")),
        )

    def financial(self, code: str) -> list[Row]:
        symbol = market_prefix(code) + code
        rows: list[Row] = []
        for statement_type, func_name in _STATEMENTS:
            df = self._call(getattr(ak, func_name), symbol=symbol)
            if "SECURITY_NAME_ABBR" in df.columns and len(df) > 0:
                self._name_hints[code] = str(df["SECURITY_NAME_ABBR"].iloc[0])
            rows.extend(melt_financial(df, statement_type))
        return rows

    def quotes(self, code: str) -> list[Row]:
        df = self._call(ak.stock_value_em, symbol=code)
        rows: list[Row] = []
        for record in df.to_dict("records"):
            rows.append(
                {
                    "trade_date": str(record["数据日期"])[:10],
                    "close": _to_float(record.get("当日收盘价")),
                    "pe": _to_float(record.get("PE(静)")),
                    "pe_ttm": _to_float(record.get("PE(TTM)")),
                    "pb": _to_float(record.get("市净率")),
                    "dv_ratio": None,  # 东财估值接口不含股息率, 留空
                    "total_mv": _to_float(record.get("总市值")),
                }
            )
        return rows

    def segments(self, code: str) -> list[Row]:
        symbol = market_prefix(code) + code
        df = self._call(ak.stock_zygc_em, symbol=symbol)
        rows: list[Row] = []
        for record in df.to_dict("records"):
            rows.append(
                {
                    "period": str(record["报告日期"])[:10],
                    "classify_type": str(record["分类类型"]),
                    "segment_name": str(record["主营构成"]),
                    "revenue": _to_float(record.get("主营收入")),
                    "revenue_ratio": _parse_ratio(record.get("收入比例")),
                }
            )
        return rows