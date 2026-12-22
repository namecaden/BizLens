"""模板引擎与内置预设测试 (M2 验收: 预设 1/2 可渲染, 10 预设全通过)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import pytest

from bizlens.charts import BUILTIN_PRESETS, build_figure, seed_builtin_presets


def test_seed_idempotent(stocked_repo):
    assert seed_builtin_presets(stocked_repo) == len(BUILTIN_PRESETS)
    assert seed_builtin_presets(stocked_repo) == 0
    assert len(stocked_repo.preset_list()) == len(BUILTIN_PRESETS)


def test_seed_upgrades_outdated_builtin(stocked_repo):
    """内置预设配置落后于代码定义时, init 自动升级."""
    from bizlens.storage.models import ChartPreset
    from sqlalchemy import select

    seed_builtin_presets(stocked_repo)
    # 模拟旧版 PE 预设 (无 bands/window 字段)
    with stocked_repo._session_factory() as s, s.begin():
        p = s.scalar(select(ChartPreset).where(ChartPreset.name == "PE估值分析"))
        p.config = '{"module": "pe_valuation", "range": "all"}'
    assert seed_builtin_presets(stocked_repo) == 0  # 无新增
    cfg = stocked_repo.preset_get("PE估值分析")["config"]
    assert cfg["bands"] == "both" and "window" not in cfg and "range" not in cfg  # 已升级


def test_preset1_price_vs_revenue(stocked_repo):
    """验收: 周五收盘价 + 营收 双轴渲染 (显示范围由调用方 start/end 决定)."""
    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("价格vs营收")
    fig = build_figure(stocked_repo, "600900", preset["config"],
                       start="2024-01-01", end="2024-03-29")
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2
    names = [t.name for t in fig.data]
    assert "周五收盘价" in names and "营业收入(TTM)" in names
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
    fcf_trace = next(t for t in fig.data if t.name == "自由现金流(TTM)")
    assert isinstance(fcf_trace, go.Bar)
    assert all(v == 30.0 for v in fcf_trace.y)


def test_all_builtin_presets_render(stocked_repo):
    from bizlens.charts import seed_builtin_mappings

    seed_builtin_mappings(stocked_repo)
    seed_builtin_presets(stocked_repo)
    for name, config in BUILTIN_PRESETS:
        if config.get("module") == "valuation_tabs":
            continue  # UI 层选项卡模块 (tab 内分发 PE/PS/PB 单指标模块), 见 test_workspace_v2
        if config.get("module") == "multi_compare":
            stocked_repo.stock_upsert("000651", name="格力电器")
            stocked_repo.watchlist_add("000651")
            # 给第二家公司少量行情, 保证对比图有两条线
            stocked_repo.upsert_quotes("000651", [
                {"trade_date": "2024-01-02", "close": 30.0},
                {"trade_date": "2024-01-05", "close": 31.0},
            ])
        if config.get("module") == "ps_valuation":
            # PS(TTM) 首个可用日 = 2024-04-30 (年报/Q1 法定披露截止), 需补充其后行情
            stocked_repo.upsert_quotes("600900", [
                {"trade_date": d.strftime("%Y-%m-%d"), "close": 25.0, "total_mv": 6e11}
                for d in pd.bdate_range("2024-04-30", "2024-06-28")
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


def test_exclude_ranges_engine(stocked_repo):
    """FR-17: 屏蔽时间段后曲线不含该段数据, 每图独立."""
    config = {
        "series": [{"category": "quotes", "name": "close", "freq": "D"}],
        "exclude": [{"start": "2024-02-01", "end": "2024-02-29"}],
    }
    fig = build_figure(stocked_repo, "600900", config)
    xs = [pd.Timestamp(d) for d in fig.data[0].x]
    assert not any(pd.Timestamp("2024-02-01") <= x <= pd.Timestamp("2024-02-29") for x in xs)
    assert any(x < pd.Timestamp("2024-02-01") for x in xs)
    assert any(x > pd.Timestamp("2024-02-29") for x in xs)
    # 无屏蔽配置 → 全量
    fig_full = build_figure(stocked_repo, "600900", {"series": config["series"]})
    assert len(fig_full.data[0].x) > len(fig.data[0].x)


def test_exclude_normalize_base(stocked_repo):
    """屏蔽后归一化基准 = 剩余首点."""
    config = {
        "normalize": True,
        "series": [{"category": "quotes", "name": "close", "freq": "D"}],
        "exclude": [{"start": "2024-01-01", "end": "2024-01-31"}],
    }
    fig = build_figure(stocked_repo, "600900", config)
    assert fig.data[0].y[0] == pytest.approx(100.0)
    assert pd.Timestamp(fig.data[0].x[0]) >= pd.Timestamp("2024-02-01")


def test_exclude_open_ended(stocked_repo):
    """缺省 start/end = 开区间."""
    from bizlens.series.access import apply_exclude, get_series

    s = get_series(stocked_repo, "600900", "quotes", "close", freq="D")
    s1 = apply_exclude(s, [{"end": "2024-01-31"}])
    assert s1.index.min() >= pd.Timestamp("2024-02-01")
    s2 = apply_exclude(s, [{"start": "2024-03-01"}])
    assert s2.index.max() <= pd.Timestamp("2024-02-29")
    assert apply_exclude(s, None).equals(s)
    assert apply_exclude(s, []).equals(s)


def test_pe_valuation_exclude_changes_bands(stocked_repo):
    """屏蔽高估值段后, 参考线统计量随之变化."""
    base = {"module": "pe_valuation", "bands": "sigma"}
    fig_all = build_figure(stocked_repo, "600900", base)
    fig_ex = build_figure(stocked_repo, "600900", {
        **base, "exclude": [{"start": "2024-03-01", "end": "2024-03-31"}],
    })
    mean_all = sorted(sh.y0 for sh in fig_all.layout.shapes)[1]
    mean_ex = sorted(sh.y0 for sh in fig_ex.layout.shapes)[1]
    assert mean_ex < mean_all  # 剔除末端高 PE 段 → 均值下移
    # 曲线也不含屏蔽段
    pe_trace = next(t for t in fig_ex.data if t.name == "PE(TTM)")
    assert all(pd.Timestamp(d) < pd.Timestamp("2024-03-01") for d in pe_trace.x)


def test_segments_and_multi_compare_exclude(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {
        "module": "segments_composition",
        "exclude": [{"start": "2024-01-01", "end": "2024-12-31"}],
    })
    assert all(pd.Timestamp(d) < pd.Timestamp("2024-01-01") for d in fig.data[0].x)

    stocked_repo.stock_upsert("000651", name="格力电器")
    stocked_repo.watchlist_add("000651")
    stocked_repo.upsert_quotes("000651", [
        {"trade_date": "2024-01-02", "close": 30.0},
        {"trade_date": "2024-02-05", "close": 31.0},
    ])
    fig2 = build_figure(stocked_repo, "600900", {
        "module": "multi_compare",
        "series": [{"category": "quotes", "name": "close", "freq": "D"}],
        "exclude": [{"start": "2024-02-01", "end": "2024-02-29"}],
    })
    for t in fig2.data:
        assert all(not (pd.Timestamp("2024-02-01") <= pd.Timestamp(d) <= pd.Timestamp("2024-02-29")) for d in t.x)


def test_invalid_config(stocked_repo):
    with pytest.raises(ValueError):
        build_figure(stocked_repo, "600900", {"series": []})
    with pytest.raises(ValueError):
        build_figure(stocked_repo, "600900", {"module": "nope"})


def test_pe_valuation_bands_configurable(stocked_repo):
    """UI-1/4: 默认单轴单序列 PE(TTM), 参考线画估值轴 y; 口径兼容旧字符串."""
    # both (默认): 3 分位 + 均值±1σ 共 6 条, 单轴 → yref="y"
    fig = build_figure(stocked_repo, "600900", {"module": "pe_valuation", "range": "all"})
    assert [t.name for t in fig.data] == ["PE(TTM)"]  # 无收盘价/PE静干扰
    assert len(fig.layout.shapes) == 6
    assert all(sh.yref == "y" for sh in fig.layout.shapes)
    labels = [a.text for a in fig.layout.annotations]
    assert any("均值" in t for t in labels)
    assert any("+1σ" in t and "高估" in t for t in labels)
    assert any("-1σ" in t and "低估" in t for t in labels)
    assert any("25分位" in t for t in labels)

    # 仅分位: 3 条
    fig_q = build_figure(stocked_repo, "600900", {"module": "pe_valuation", "bands": "quantile"})
    assert len(fig_q.layout.shapes) == 3
    assert not any("均值" in a.text for a in fig_q.layout.annotations)

    # 仅 sigma: 3 条, 数值 = mean ± std
    fig_s = build_figure(stocked_repo, "600900", {"module": "pe_valuation", "bands": "sigma"})
    assert len(fig_s.layout.shapes) == 3
    import pandas as pd

    from bizlens.series.access import get_series

    pe = get_series(stocked_repo, "600900", "quotes", "pe_ttm", freq="D").dropna()
    levels = sorted(sh.y0 for sh in fig_s.layout.shapes)
    assert levels[0] == pytest.approx(pe.mean() - pe.std())
    assert levels[1] == pytest.approx(pe.mean())
    assert levels[2] == pytest.approx(pe.mean() + pe.std())

    # 布尔字典任意组合: 只要 25/75 分位 → 2 条
    fig_d = build_figure(stocked_repo, "600900", {
        "module": "pe_valuation", "bands": {"p25": True, "p75": True},
    })
    assert len(fig_d.layout.shapes) == 2

    # show_price/show_static 开启 → 恢复双轴, 参考线画右轴 y2
    fig_dual = build_figure(stocked_repo, "600900", {
        "module": "pe_valuation", "show_price": True, "show_static": True,
    })
    names = [t.name for t in fig_dual.data]
    assert "收盘价" in names and "PE(静)" in names and "PE(TTM)" in names
    assert all(sh.yref == "y2" for sh in fig_dual.layout.shapes)


def test_pe_valuation_reference_follows_displayed_range(stocked_repo):
    """参考线统计基于图上实际显示的时间段; 旧 window 配置字段不再生效."""
    import pandas as pd

    from bizlens.series.access import get_series

    pe = get_series(stocked_repo, "600900", "quotes", "pe_ttm", freq="D").dropna()
    # 显式时间范围 (子图/顶部时间窗口) → 参考线只用范围内的数据
    fig = build_figure(
        stocked_repo, "600900", {"module": "pe_valuation", "bands": "sigma", "window": "3y"},
        start="2024-02-01", end="2024-03-31",
    )
    pe_win = pe[(pe.index >= pd.Timestamp("2024-02-01")) & (pe.index <= pd.Timestamp("2024-03-31"))]
    levels = sorted(sh.y0 for sh in fig.layout.shapes)
    assert levels[1] == pytest.approx(pe_win.mean())
    assert "统计窗口" not in fig.layout.title.text


def _extend_quotes_for_ps(repo):
    """PS(TTM) 首个可用日 = 2024-04-30, 补充其后行情 (夹具原行情止于 2024-03-29)."""
    repo.upsert_quotes("600900", [
        {"trade_date": d.strftime("%Y-%m-%d"), "close": 25.0 + i * 0.1, "total_mv": 6e11 + i * 1e9}
        for i, d in enumerate(pd.bdate_range("2024-04-30", "2024-06-28"))
    ])


def test_ps_ttm_point_in_time(stocked_repo):
    """PS(TTM) = 总市值 / TTM营收, 按法定披露截止日可用 (无未来函数)."""
    from bizlens.charts.modules import ps_ttm_series

    _extend_quotes_for_ps(stocked_repo)
    ps = ps_ttm_series(stocked_repo, "600900").dropna()
    assert not ps.empty
    # 2023 年报与 2024Q1 均于 2024-04-30 才可用, 之前无 PS (即使 1-3 月有行情)
    assert ps.index.min() >= pd.Timestamp("2024-04-30")
    # TTM(2024Q1) = 140 + 130(2023年报) - 100(2023Q1) = 170; 同日年报 130 被 Q1 覆盖
    assert ps.loc[pd.Timestamp("2024-04-30")] == pytest.approx(6e11 / 170.0)
    assert ps.iloc[-1] == pytest.approx((6e11 + (len(ps) - 1) * 1e9) / 170.0)


def test_ps_valuation_render_and_bands(stocked_repo):
    """UI-2: PS 估值图默认单轴单序列 PS(TTM), 参考线画估值轴 y; show_price 可选."""
    _extend_quotes_for_ps(stocked_repo)
    fig = build_figure(stocked_repo, "600900", {"module": "ps_valuation"})
    names = [t.name for t in fig.data]
    assert names == ["PS(TTM)"]
    assert "PS估值分析" in fig.layout.title.text
    assert len(fig.layout.shapes) == 6
    assert all(sh.yref == "y" for sh in fig.layout.shapes)

    from bizlens.charts.modules import ps_ttm_series

    ps = ps_ttm_series(stocked_repo, "600900").dropna()
    fig_s = build_figure(stocked_repo, "600900", {"module": "ps_valuation", "bands": "sigma"})
    levels = sorted(sh.y0 for sh in fig_s.layout.shapes)
    assert levels[0] == pytest.approx(ps.mean() - ps.std())
    assert levels[1] == pytest.approx(ps.mean())
    assert levels[2] == pytest.approx(ps.mean() + ps.std())

    fig_dual = build_figure(stocked_repo, "600900", {"module": "ps_valuation", "show_price": True})
    assert "收盘价" in [t.name for t in fig_dual.data]
    assert all(sh.yref == "y2" for sh in fig_dual.layout.shapes)


def test_ps_valuation_exclude(stocked_repo):
    """FR-17 屏蔽同样作用于 PS 曲线与参考线."""
    _extend_quotes_for_ps(stocked_repo)
    base = {"module": "ps_valuation", "bands": "sigma"}
    fig_all = build_figure(stocked_repo, "600900", base)
    fig_ex = build_figure(stocked_repo, "600900", {
        **base, "exclude": [{"start": "2024-06-01", "end": "2024-06-30"}],
    })
    ps_trace = next(t for t in fig_ex.data if t.name == "PS(TTM)")
    assert all(pd.Timestamp(d) < pd.Timestamp("2024-06-01") for d in ps_trace.x)
    mean_all = sorted(sh.y0 for sh in fig_all.layout.shapes)[1]
    mean_ex = sorted(sh.y0 for sh in fig_ex.layout.shapes)[1]
    assert mean_ex < mean_all  # 剔除末端高市值段 → 均值下移


def test_ps_valuation_missing_data(stocked_repo):
    """行情止于首个披露截止日之前 → 无可用 PS, 明确报错."""
    with pytest.raises(ValueError, match="PS"):
        build_figure(stocked_repo, "600900", {"module": "ps_valuation"})


def test_segments_stacked(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {"module": "segments_composition"})
    assert fig.layout.barmode == "stack"
    assert len(fig.data) == 2  # 水电 + 其他