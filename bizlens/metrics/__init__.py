"""指标注册表 (FR-05/FR-12).

自定义指标两种方式:
a) 在 bizlens/metrics/custom/ 下新增模块, 用 @register_metric 装饰器注册
b) config.toml [metrics] 表达式: my_margin = "net_profit / revenue"
   通过 register_expression_metrics(mapping) 注册
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd

from bizlens.storage.repository import Repository


@dataclass
class MetricDef:
    name: str
    label: str
    unit: str
    kind: str  # computed / expression
    func: Callable | None = None
    expr: str = ""


_REGISTRY: dict[str, MetricDef] = {}


def register_metric(name: str, label: str, unit: str = "") -> Callable:
    """装饰器: 注册计算指标. 函数签名 f(ctx: MetricContext) -> pd.Series (季频)."""

    def decorator(func: Callable) -> Callable:
        _REGISTRY[name] = MetricDef(name=name, label=label, unit=unit, kind="computed", func=func)
        return func

    return decorator


def register_expression_metrics(mapping: dict[str, str]) -> None:
    """FR-12 方式 b: 从配置注册表达式指标 (仅已有字段别名/指标的四则运算)."""
    from bizlens.metrics.expression import validate_expression

    for name, expr in mapping.items():
        validate_expression(expr)
        _REGISTRY[name] = MetricDef(name=name, label=name, unit="", kind="expression", expr=expr)


def list_metrics() -> list[MetricDef]:
    return list(_REGISTRY.values())


def get_metric(name: str) -> MetricDef:
    if name not in _REGISTRY:
        raise ValueError(f"未知指标: {name}, 可选: {sorted(_REGISTRY)}")
    return _REGISTRY[name]


class MetricContext:
    """指标计算上下文: 按 (报表, 科目) 取季频序列."""

    def __init__(self, repo: Repository, code: str):
        self.repo = repo
        self.code = code
        self._cache: dict[tuple[str, str], pd.Series] = {}

    def get(self, statement: str, item: str) -> pd.Series:
        from bizlens.series.access import financial_series

        key = (statement, item)
        if key not in self._cache:
            self._cache[key] = financial_series(self.repo, self.code, statement, item)
        return self._cache[key]


def compute_series(repo: Repository, code: str, name: str) -> pd.Series:
    """计算指标季频序列."""
    metric = get_metric(name)
    ctx = MetricContext(repo, code)
    if metric.kind == "computed":
        assert metric.func is not None
        s = metric.func(ctx)
    else:
        from bizlens.metrics.expression import eval_expression

        s = eval_expression(metric.expr, ctx)
    s.name = name
    return s.sort_index()


def load_custom_metrics() -> None:
    """加载用户自定义指标模块 (FR-12 方式 a)."""
    import bizlens.metrics.custom  # noqa: F401 - 包内自动发现


# 内置指标注册
from bizlens.metrics import builtin as _builtin  # noqa: E402,F401