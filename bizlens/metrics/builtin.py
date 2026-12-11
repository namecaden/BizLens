"""内置计算指标 (FR-05, 季频).

科目名已对照真实库验证 (东财字段):
income: OPERATE_INCOME / OPERATE_COST / NETPROFIT
cashflow: NETCASH_OPERATE / CONSTRUCT_LONG_ASSET
balance: TOTAL_ASSETS / TOTAL_LIABILITIES / TOTAL_EQUITY
"""

from __future__ import annotations

import pandas as pd

from bizlens.metrics import MetricContext, register_metric


def _yoy(s: pd.Series) -> pd.Series:
    """同比增速 %: 补齐季度网格后与 4 个季度前对比 (缺季自然为 NaN)."""
    if s.empty:
        return s
    full = s.sort_index().resample("QE").last()
    return (full / full.shift(4) - 1.0) * 100.0


@register_metric("revenue_growth", "营收增速(同比)", "%")
def revenue_growth(ctx: MetricContext) -> pd.Series:
    return _yoy(ctx.get("income", "OPERATE_INCOME"))


@register_metric("profit_growth", "净利润增速(同比)", "%")
def profit_growth(ctx: MetricContext) -> pd.Series:
    return _yoy(ctx.get("income", "NETPROFIT"))


@register_metric("gross_margin", "毛利率", "%")
def gross_margin(ctx: MetricContext) -> pd.Series:
    rev = ctx.get("income", "OPERATE_INCOME")
    cost = ctx.get("income", "OPERATE_COST")
    return (rev - cost) / rev * 100.0


@register_metric("net_margin", "净利率", "%")
def net_margin(ctx: MetricContext) -> pd.Series:
    return ctx.get("income", "NETPROFIT") / ctx.get("income", "OPERATE_INCOME") * 100.0


@register_metric("roe", "ROE(期末净资产)", "%")
def roe(ctx: MetricContext) -> pd.Series:
    return ctx.get("income", "NETPROFIT") / ctx.get("balance", "TOTAL_EQUITY") * 100.0


@register_metric("roe_parent_annual", "ROE(归母年化)", "%")
def roe_parent_annual(ctx: MetricContext) -> pd.Series:
    """归母净利年化 / 期末归母权益.

    累计利润年化系数: Q1×4, 中报×2, Q3×4/3, 年报×1 ——
    消除累计口径下 Q1 与年报直接对比的失真 (M4).
    """
    profit = ctx.get("income", "PARENT_NETPROFIT")
    equity = ctx.get("balance", "TOTAL_PARENT_EQUITY")
    if profit.empty:
        return profit
    factor = pd.Series(profit.index.month, index=profit.index).map(
        {3: 4.0, 6: 2.0, 9: 4.0 / 3.0, 12: 1.0}
    )
    return profit * factor / equity * 100.0


@register_metric("fcf", "自由现金流", "元")
def fcf(ctx: MetricContext) -> pd.Series:
    """FCF = 经营现金流净额 - 购建长期资产现金支出."""
    return ctx.get("cashflow", "NETCASH_OPERATE") - ctx.get("cashflow", "CONSTRUCT_LONG_ASSET")


@register_metric("cash_quality", "现金含量(经营现金流/净利润)", "")
def cash_quality(ctx: MetricContext) -> pd.Series:
    return ctx.get("cashflow", "NETCASH_OPERATE") / ctx.get("income", "NETPROFIT")


@register_metric("debt_ratio", "资产负债率", "%")
def debt_ratio(ctx: MetricContext) -> pd.Series:
    return ctx.get("balance", "TOTAL_LIABILITIES") / ctx.get("balance", "TOTAL_ASSETS") * 100.0