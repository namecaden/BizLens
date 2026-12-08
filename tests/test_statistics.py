"""描述统计测试."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.core.statistics import describe


def test_describe_known_values():
    idx = pd.date_range("2024-01-01", periods=5)
    s = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0], index=idx)
    st = describe(s)
    assert st.count == 5
    assert st.max == 50.0 and st.max_date == idx[-1]
    assert st.min == 10.0 and st.min_date == idx[0]
    assert st.mean == 30.0
    assert st.median == 30.0
    assert st.current == 50.0
    assert st.percentile == 80.0  # 4/5 历史值小于当前
    assert st.std == pytest.approx(pd.Series([10, 20, 30, 40, 50]).std())


def test_describe_with_nan():
    idx = pd.date_range("2024-01-01", periods=3)
    s = pd.Series([float("nan"), 5.0, 15.0], index=idx)
    st = describe(s)
    assert st.count == 2
    assert st.min == 5.0


def test_describe_empty_raises():
    with pytest.raises(ValueError):
        describe(pd.Series(dtype=float))


def test_describe_single_value():
    s = pd.Series([7.0], index=pd.date_range("2024-01-01", periods=1))
    st = describe(s)
    assert st.std == 0.0
    assert st.percentile == 0.0