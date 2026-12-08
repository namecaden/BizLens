"""描述统计 (FR-05): 任意序列的最大/最小/均值/中位数/标准差/分位/当前值/历史分位."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class SeriesStats:
    count: int
    start: pd.Timestamp
    end: pd.Timestamp
    max: float
    max_date: pd.Timestamp
    min: float
    min_date: pd.Timestamp
    mean: float
    median: float
    std: float
    current: float
    current_date: pd.Timestamp
    percentile: float  # 当前值在历史中的分位 (0~100)


def describe(series: pd.Series) -> SeriesStats:
    s = series.dropna().sort_index()
    if s.empty:
        raise ValueError("序列为空, 无法统计")
    current = float(s.iloc[-1])
    return SeriesStats(
        count=len(s),
        start=s.index[0],
        end=s.index[-1],
        max=float(s.max()),
        max_date=s.idxmax(),
        min=float(s.min()),
        min_date=s.idxmin(),
        mean=float(s.mean()),
        median=float(s.median()),
        std=float(s.std()) if len(s) > 1 else 0.0,
        current=current,
        current_date=s.index[-1],
        percentile=float((s < current).mean() * 100.0),
    )