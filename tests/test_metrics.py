"""指标注册表测试: 内置指标 / 自定义装饰器 / 表达式 (FR-12)."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.metrics import (
    compute_series,
    get_metric,
    list_metrics,
    register_expression_metrics,
    register_metric,
)


def test_builtin_metrics_registered():
    names = {m.name for m in list_metrics()}
    assert {"revenue_growth", "profit_growth", "gross_margin", "net_margin",
            "roe", "fcf", "cash_quality", "debt_ratio"} <= names


def test_fcf(stocked_repo):
    s = compute_series(stocked_repo, "600900", "fcf")
    assert len(s) == 8
    assert (s == 30.0).all()


def test_margins(stocked_repo):
    gm = compute_series(stocked_repo, "600900", "gross_margin")
    assert gm.iloc[-1] == pytest.approx(40.0)  # (rev - 0.6rev)/rev
    nm = compute_series(stocked_repo, "600900", "net_margin")
    assert nm.iloc[-1] == pytest.approx(20.0)
    dr = compute_series(stocked_repo, "600900", "debt_ratio")
    assert dr.iloc[-1] == pytest.approx(60.0)


def test_revenue_growth_yoy(stocked_repo):
    s = compute_series(stocked_repo, "600900", "revenue_growth")
    # 2024Q1 营收 140 vs 2023Q1 100 → 40%
    assert s[pd.Timestamp("2024-03-31")] == pytest.approx(40.0)
    # 2023 各季无同期数据 → NaN
    assert s[pd.Timestamp("2023-03-31")] != s[pd.Timestamp("2023-03-31")]  # NaN


def test_custom_metric_decorator(stocked_repo):
    @register_metric("test_double_profit", "双倍净利润", "元")
    def double_profit(ctx):
        return ctx.get("income", "NETPROFIT") * 2

    s = compute_series(stocked_repo, "600900", "test_double_profit")
    assert s.iloc[-1] == pytest.approx(170.0 * 0.2 * 2)
    assert get_metric("test_double_profit").label == "双倍净利润"


def test_expression_metric(stocked_repo):
    register_expression_metrics({"test_margin": "net_profit / revenue"})
    s = compute_series(stocked_repo, "600900", "test_margin")
    assert s.iloc[-1] == pytest.approx(0.2)
    assert get_metric("test_margin").kind == "expression"


def test_expression_with_metric_operand(stocked_repo):
    register_expression_metrics({"test_fcf_ratio": "fcf / revenue"})
    s = compute_series(stocked_repo, "600900", "test_fcf_ratio")
    assert s.iloc[-1] == pytest.approx(30.0 / 170.0)


def test_expression_rejects_unsafe():
    with pytest.raises(ValueError):
        register_expression_metrics({"bad": "__import__('os').system('ls')"})
    with pytest.raises(ValueError):
        register_expression_metrics({"bad2": "unknown_field / revenue"})
    with pytest.raises(ValueError):
        register_expression_metrics({"bad3": "revenue ** 2"})


def test_unknown_metric(stocked_repo):
    with pytest.raises(ValueError, match="未知指标"):
        compute_series(stocked_repo, "600900", "no_such_metric")