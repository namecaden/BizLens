"""批次2 (M5.2) 数据口径与变换管线测试: to_ttm/single_q · 默认口径 · 变换链."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.series.access import get_series
from bizlens.series.transforms import (
    apply_transforms,
    default_transforms,
    parse_token,
    qoq,
    to_single_q,
    to_ttm,
    yoy,
)


def _cum_series() -> pd.Series:
    """2023/2024 两年累计口径假数据: 每年 100/210/330/460 (单季 100/110/120/130)."""
    periods = [f"{y}-{md}" for y in (2023, 2024) for md in ("03-31", "06-30", "09-30", "12-31")]
    vals = [100.0, 210.0, 330.0, 460.0, 120.0, 250.0, 390.0, 540.0]
    return pd.Series(vals, index=pd.to_datetime(periods), dtype=float)


# ---------------------------------------------------------------- 纯函数

def test_to_ttm_formula():
    ttm = to_ttm(_cum_series())
    # 2023 缺上年基数 → NaN; 2023 年报 = 460
    assert ttm.iloc[:3].isna().all()
    assert ttm[pd.Timestamp("2023-12-31")] == 460.0
    # TTM(2024Q1) = 120 + 460 - 100 = 480
    assert ttm[pd.Timestamp("2024-03-31")] == 480.0
    # TTM(2024Q2) = 250 + 460 - 210 = 500
    assert ttm[pd.Timestamp("2024-06-30")] == 500.0
    # Q4 即年报
    assert ttm[pd.Timestamp("2024-12-31")] == 540.0


def test_to_ttm_missing_base_nan():
    s = pd.Series([100.0, 210.0], index=pd.to_datetime(["2024-03-31", "2024-06-30"]))
    assert to_ttm(s).isna().all()  # 无上年年报/同期 → 全部 NaN
    assert to_ttm(pd.Series(dtype=float)).empty


def test_to_single_q():
    sq = to_single_q(_cum_series())
    assert sq.tolist() == [100.0, 110.0, 120.0, 130.0, 120.0, 130.0, 140.0, 150.0]


def test_yoy_qoq():
    s = _cum_series()
    y = yoy(s)
    # 2024Q1 累计 120 vs 2023Q1 100 → +20%
    assert y[pd.Timestamp("2024-03-31")] == pytest.approx(20.0)
    q = qoq(s)
    assert q[pd.Timestamp("2024-06-30")] == pytest.approx((250 / 120 - 1) * 100)


def test_parse_token_and_unknown():
    assert parse_token("ttm") == ("ttm", None)
    assert parse_token("ma:8") == ("ma", 8)
    with pytest.raises(ValueError, match="未知数据变换"):
        parse_token("nope")
    with pytest.raises(ValueError, match="参数无效"):
        parse_token("ttm:4")  # ttm 不接受参数
    with pytest.raises(ValueError, match="参数无效"):
        parse_token("ma:0")


def test_apply_transforms_chain_order():
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    out = apply_transforms(s, ["diff", "cumsum"])
    assert pd.isna(out.iloc[0])
    assert out.iloc[1:].tolist() == [1.0, 2.0, 3.0]
    # 入参不被修改
    assert s.tolist() == [1.0, 2.0, 3.0, 4.0]


def test_default_transforms_rules():
    assert default_transforms(statement="income") == ["ttm"]
    assert default_transforms(statement="cashflow") == ["ttm"]
    assert default_transforms(statement="balance") == []
    assert default_transforms(metric="fcf") == ["ttm"]
    assert default_transforms(metric="gross_margin") == []
    assert default_transforms() == []


# ---------------------------------------------------------------- get_series 集成

def test_flow_default_ttm_stock_raw(stocked_repo):
    """UI-5: 流量科目默认 TTM; 存量科目 (balance) 保持原值."""
    rev = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME", freq="Q")
    assert rev[pd.Timestamp("2024-03-31")] == 170.0  # 140+130-100
    assets = get_series(stocked_repo, "600900", "financial", "balance.TOTAL_ASSETS", freq="Q")
    assert len(assets) == 8 and (assets == 1000.0).all()


def test_fcf_default_ttm(stocked_repo):
    """UI-6: FCF 默认 TTM (常数序列 TTM 后仍为常数, 但缺基数的早期季度被剔除)."""
    s = get_series(stocked_repo, "600900", "metric", "fcf", freq="Q")
    assert (s == 30.0).all()
    assert len(s) == 5  # 2023 Q1~Q3 缺上年基数
    raw = get_series(stocked_repo, "600900", "metric", "fcf", freq="Q", transforms=[])
    assert len(raw) == 8


def test_explicit_single_q_and_chain(stocked_repo):
    sq = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME",
                    freq="Q", transforms=["single_q"])
    assert sq[pd.Timestamp("2024-06-30")] == 10.0  # 150-140 (夹具每季+10)
    chained = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME",
                         freq="Q", transforms=["ttm", "normalize"])
    assert chained.iloc[0] == pytest.approx(100.0)


def test_ttm_on_quotes_rejected(stocked_repo):
    with pytest.raises(ValueError, match="季频"):
        get_series(stocked_repo, "600900", "quotes", "close", transforms=["ttm"])


def test_post_transform_on_quotes(stocked_repo):
    s = get_series(stocked_repo, "600900", "quotes", "close", freq="D", transforms=["ma:4"])
    raw = get_series(stocked_repo, "600900", "quotes", "close", freq="D")
    assert len(s) == len(raw)
    assert s.iloc[-1] == pytest.approx(raw.iloc[-4:].mean())


def test_ttm_daily_expansion_no_sawtooth(stocked_repo):
    """TTM 口径日频展开无年内锯齿: 2024 各报告期 TTM 均为 170, 不再年初归零."""
    s = get_series(stocked_repo, "600900", "financial", "income.OPERATE_INCOME", freq="D")
    # 2024Q1 报告期之前阶梯保持 2023 年报 TTM=130 (正常阶梯语义)
    assert s[pd.Timestamp("2024-01-15")] == 130.0
    vals_2024 = s[s.index >= pd.Timestamp("2024-03-31")]
    assert (vals_2024 == 170.0).all()