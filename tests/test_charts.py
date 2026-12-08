"""模板引擎与内置预设测试 (M2 验收: 预设 1/2 可渲染, 8 预设全通过)."""

from __future__ import annotations

import plotly.graph_objects as go
import pytest

from bizlens.charts import BUILTIN_PRESETS, build_figure, seed_builtin_presets


def test_seed_idempotent(stocked_repo):
    assert seed_builtin_presets(stocked_repo) == 8
    assert seed_builtin_presets(stocked_repo) == 0
    assert len(stocked_repo.preset_list()) == 8


def test_preset1_price_vs_revenue(stocked_repo):
    """验收: 近8年周五收盘价 + 营收 双轴渲染."""
    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("价格vs营收(近8年)")
    fig = build_figure(stocked_repo, "600900", preset["config"],
                       start="2024-01-01", end="2024-03-29")
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2
    names = [t.name for t in fig.data]
    assert "周五收盘价" in names and "营业收入(季)" in names
    # 双 Y 轴
    assert fig.layout.yaxis2 is not None
    # 周频序列全部周五标签
    close_trace = next(t for t in fig.data if t.name == "周五收盘价")
    assert all(pd_dayofweek(d) == 4 for d in close_trace.x)


def pd_dayofweek(d):
    import pandas as pd
    return pd.Timestamp(d).dayofweek


def test_preset2_fcf_vs_revenue(stocked_repo):
    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("自由现金流vs营收")
    fig = build_figure(stocked_repo, "600900", preset["config"])
    assert len(fig.data) == 2
    fcf_trace = next(t for t in fig.data if t.name == "自由现金流(季)")
    assert isinstance(fcf_trace, go.Bar)
    assert all(v == 30.0 for v in fcf_trace.y)


def test_all_builtin_presets_render(stocked_repo):
    seed_builtin_presets(stocked_repo)
    for name, config in BUILTIN_PRESETS:
        if config.get("module") == "multi_compare":
            stocked_repo.stock_upsert("000651", name="格力电器")
            stocked_repo.watchlist_add("000651")
            # 给第二家公司少量行情, 保证对比图有两条线
            stocked_repo.upsert_quotes("000651", [
                {"trade_date": "2024-01-02", "close": 30.0},
                {"trade_date": "2024-01-05", "close": 31.0},
            ])
        fig = build_figure(stocked_repo, "600900", config,
                           start="2023-01-01", end="2024-12-31")
        assert isinstance(fig, go.Figure), name
        assert len(fig.data) >= 1, name


def test_free_overlay_config(stocked_repo):
    """FR-14: 任意序列自由叠加 + 归一化."""
    config = {
        "range": "all",
        "normalize": True,
        "series": [
            {"category": "quotes", "name": "close", "freq": "W-FRI", "axis": "left"},
            {"category": "quotes", "name": "pe_ttm", "freq": "W-FRI", "axis": "right"},
            {"category": "metric", "name": "revenue_growth", "freq": "Q", "axis": "right", "style": "bar"},
        ],
    }
    fig = build_figure(stocked_repo, "600900", config,
                       start="2024-01-01", end="2024-04-30")
    assert len(fig.data) == 3
    close_trace = fig.data[0]
    assert close_trace.y[0] == pytest.approx(100.0)  # 归一化起点=100


def test_empty_series_skipped(stocked_repo):
    config = {"series": [
        {"category": "quotes", "name": "close", "freq": "D"},
        {"category": "quotes", "name": "dv_ratio", "freq": "D"},  # 全空
    ]}
    fig = build_figure(stocked_repo, "600900", config)
    assert len(fig.data) == 1  # 空序列跳过不报错


def test_invalid_config(stocked_repo):
    with pytest.raises(ValueError):
        build_figure(stocked_repo, "600900", {"series": []})
    with pytest.raises(ValueError):
        build_figure(stocked_repo, "600900", {"module": "nope"})


def test_pe_valuation_quantile_lines(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {"module": "pe_valuation", "range": "all"})
    assert len(fig.layout.shapes) == 3  # 25/50/75 分位线


def test_segments_stacked(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {"module": "segments_composition"})
    assert fig.layout.barmode == "stack"
    assert len(fig.data) == 2  # 水电 + 其他