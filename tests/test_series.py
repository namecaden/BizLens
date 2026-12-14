"""统一取数测试: 重采样 / 周五节假日处理 / 季频阶梯展开 / 范围过滤."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.series.access import get_series, list_series, resolve_range


def test_friday_close_no_gap(stocked_repo):
    """M2 验收: 周五收盘价序列无缺口; 节假日周五取该周最后交易日."""
    s = get_series(stocked_repo, "600900", "quotes", "close", freq="W-FRI")
    assert not s.empty
    assert s.index.dayofweek.unique().tolist() == [4]  # 全部为周五标签
    assert not s.isna().any()

    # 2024-02-09 周五休市 → 该周值应为 2024-02-08(周四) 收盘价
    week = s[s.index == pd.Timestamp("2024-02-09")]
    daily = get_series(stocked_repo, "600900", "quotes", "close", freq="D")
    assert len(week) == 1
    assert week.iloc[0] == daily[daily.index == pd.Timestamp("2024-02-08")].iloc[0]


def test_daily_to_monthly(stocked_repo):
    s = get_series(stocked_repo, "600900", "quotes", "close", freq="M")
    assert len(s) == 3  # 1/2/3 月
    assert s.index[0] == pd.Timestamp("2024-01-31")


def test_quarterly_step_expansion(stocked_repo):
    """季频营收 → 日频阶梯展开: 默认 TTM 口径 (UI-5), 两个报告期之间值保持."""
    s = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME", freq="D")
    # TTM(2024Q2) = 150 + 130(2023年报) - 110(2023Q2) = 170
    assert s[pd.Timestamp("2024-06-30")] == 170.0
    assert s[pd.Timestamp("2024-08-15")] == 170.0  # 阶梯保持到下一期
    assert s[pd.Timestamp("2024-09-30")] == 170.0
    # 显式 transforms=[] → 原始累计口径
    raw = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME",
                     freq="D", transforms=[])
    assert raw[pd.Timestamp("2024-06-30")] == 150.0


def test_quarterly_to_weekly(stocked_repo):
    s = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME", freq="W-FRI")
    assert not s.isna().any()
    assert s.index.dayofweek.unique().tolist() == [4]


def test_range_filter(stocked_repo):
    s = get_series(
        stocked_repo, "600900", "quotes", "close",
        start="2024-02-01", end="2024-02-29", freq="D",
    )
    assert s.index.min() >= pd.Timestamp("2024-02-01")
    assert s.index.max() <= pd.Timestamp("2024-02-29")


def test_financial_bare_name_and_ambiguity(stocked_repo):
    s = get_series(stocked_repo, "600900", "financial", "OPERATE_INCOME", freq="Q")
    # 默认 TTM: 2023 Q1~Q3 缺上年基数 → NaN 剔除, 剩 2023 年报 + 2024 四季
    assert len(s) == 5
    # 构造跨表同名科目 → 裸名应报错
    stocked_repo.upsert_financial_items("600900", [
        {"period": "2024-12-31", "statement_type": "balance", "item_name": "OPERATE_INCOME", "value": 1.0},
    ])
    with pytest.raises(ValueError, match="多张报表"):
        get_series(stocked_repo, "600900", "financial", "OPERATE_INCOME")


def test_unknown_category_field_freq(stocked_repo):
    with pytest.raises(ValueError):
        get_series(stocked_repo, "600900", "unknown", "x")
    with pytest.raises(ValueError):
        get_series(stocked_repo, "600900", "quotes", "not_a_field")
    with pytest.raises(ValueError):
        get_series(stocked_repo, "600900", "quotes", "close", freq="Y")


def test_segment_series(stocked_repo):
    s = get_series(stocked_repo, "600900", "segment", "按产品分类:水电", freq="Q")
    assert len(s) == 2
    assert s.iloc[-1] == 80.0
    with pytest.raises(ValueError):
        get_series(stocked_repo, "600900", "segment", "水电")


def test_metric_series_via_get_series(stocked_repo):
    s = get_series(stocked_repo, "600900", "metric", "fcf", freq="Q")
    assert (s == 30.0).all()  # 50 - 20


def test_resolve_range():
    start, end = resolve_range("8y")
    assert (end - start).days >= 8 * 365 - 2
    assert resolve_range("all") == (None, None)
    assert resolve_range("8y", start="2020-01-01") == (pd.Timestamp("2020-01-01"), None)
    with pytest.raises(ValueError):
        resolve_range("bad")


def test_list_series_catalog(stocked_repo):
    catalog = list_series(stocked_repo, "600900")
    assert "close" in catalog["quotes"]
    assert "income.OPERATE_INCOME" in catalog["financial"]
    assert "fcf" in catalog["metric"]
    assert "按产品分类:水电" in catalog["segment"]