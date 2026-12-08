"""akshare 适配器纯解析逻辑测试 (构造 DataFrame, 不依赖网络)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bizlens.sources.akshare_source import _parse_ratio, _to_float, market_prefix, melt_financial


def test_market_prefix():
    assert market_prefix("600900") == "SH"
    assert market_prefix("000651") == "SZ"
    assert market_prefix("300750") == "SZ"
    assert market_prefix("830799") == "BJ"
    with pytest.raises(ValueError):
        market_prefix("999999")


def test_to_float():
    assert _to_float(1.5) == 1.5
    assert _to_float("2.5") == 2.5
    assert _to_float(None) is None
    assert _to_float(float("nan")) is None
    assert _to_float("abc") is None


def test_parse_ratio():
    assert _parse_ratio(0.77) == 0.77
    assert _parse_ratio("77.0%") == pytest.approx(0.77)
    assert _parse_ratio(None) is None


def test_melt_financial():
    df = pd.DataFrame(
        {
            "SECURITY_CODE": ["600900", "600900"],
            "REPORT_DATE": ["2024-12-31 00:00:00", "2025-12-31 00:00:00"],
            "REPORT_TYPE": ["年报", "年报"],
            "TOTAL_ASSETS": [100.0, 120.0],
            "REVENUE": [50.0, np.nan],
        }
    )
    rows = melt_financial(df, "balance")
    # 2 期 × 2 数值列, 其中 1 个 NaN 跳过 → 3 行
    assert len(rows) == 3
    assert all(r["statement_type"] == "balance" for r in rows)
    assert {r["period"] for r in rows} == {"2024-12-31", "2025-12-31"}
    assert {r["item_name"] for r in rows} == {"TOTAL_ASSETS", "REVENUE"}
    assert all("SECURITY_CODE" != r["item_name"] for r in rows)


def test_melt_financial_missing_report_date():
    with pytest.raises(ValueError):
        melt_financial(pd.DataFrame({"X": [1]}), "income")