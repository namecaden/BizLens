"""批次3 (M5.3) 测试: PB估值 · 单轴默认 · bands多选兼容 · UI-9图层顺序 · FEAT-1跨公司/变换链."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest

from bizlens.charts import build_figure
from bizlens.charts.modules import normalize_bands, pb_parent_series

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


# ---------------------------------------------------------------- UI-3 PB 估值

def test_pb_point_in_time(stocked_repo):
    """PB = 总市值/归母净资产, 净资产按披露截止日可用 (无未来函数)."""
    pb = pb_parent_series(stocked_repo, "600900").dropna()
    assert not pb.empty
    # 夹具归母权益恒 380, 首个可用日 2023-04-30 早于行情起点 → 全行情可算
    assert pb.iloc[0] == pytest.approx(5e11 / 380.0)
    # 2024Q1 权益 400 于 2024-04-30 才可用
    stocked_repo.upsert_financial_items("600900", [
        {"period": "2024-03-31", "statement_type": "balance", "item_name": "TOTAL_PARENT_EQUITY", "value": 400.0},
    ])
    stocked_repo.upsert_quotes("600900", [
        {"trade_date": d.strftime("%Y-%m-%d"), "close": 25.0, "total_mv": 6e11}
        for d in pd.bdate_range("2024-04-26", "2024-05-06")
    ])
    pb2 = pb_parent_series(stocked_repo, "600900").dropna()
    assert pb2[pd.Timestamp("2024-04-29")] == pytest.approx(6e11 / 380.0)
    assert pb2[pd.Timestamp("2024-04-30")] == pytest.approx(6e11 / 400.0)


def test_pb_deducts_other_equity_tools(stocked_repo):
    """市场口径: 归母净资产需扣除其他权益工具 (永续债/优先股), 与东财 pb 一致."""
    pb_before = pb_parent_series(stocked_repo, "600900").dropna()
    assert pb_before.iloc[0] == pytest.approx(5e11 / 380.0)
    periods = [f"{y}-{md}" for y in (2023, 2024) for md in ("03-31", "06-30", "09-30", "12-31")]
    stocked_repo.upsert_financial_items("600900", [
        {"period": p, "statement_type": "balance",
         "item_name": "OTHER_EQUITY_TOOL", "value": 80.0}
        for p in periods
    ])
    pb_after = pb_parent_series(stocked_repo, "600900").dropna()
    # 总市值逐日变化, 用比值验证: PB 应放大 380/300 倍
    ratio = (pb_after / pb_before.reindex(pb_after.index)).dropna()
    assert float((ratio - 380.0 / 300.0).abs().max()) < 1e-9


def test_pb_valuation_render_and_bands(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {"module": "pb_valuation"})
    assert [t.name for t in fig.data] == ["PB(归母)"]
    assert "PB估值分析" in fig.layout.title.text
    assert len(fig.layout.shapes) == 6
    assert all(sh.yref == "y" for sh in fig.layout.shapes)
    fig_s = build_figure(stocked_repo, "600900", {"module": "pb_valuation", "bands": "sigma"})
    assert len(fig_s.layout.shapes) == 3


def test_pb_valuation_missing_data(repo):
    repo.stock_upsert("999999", name="空公司")
    with pytest.raises(ValueError, match="PB"):
        build_figure(repo, "999999", {"module": "pb_valuation"})


def test_pb_builtin_preset(stocked_repo):
    from bizlens.charts import seed_builtin_presets

    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("PB估值分析")
    assert preset is not None and preset["builtin"]
    fig = build_figure(stocked_repo, "600900", preset["config"])
    isinstance(fig, go.Figure)


# ---------------------------------------------------------------- UI-4 bands 兼容

def test_normalize_bands_legacy_and_dict():
    assert normalize_bands("both") == dict.fromkeys(
        ("p25", "p50", "p75", "mean", "sigma_up", "sigma_dn"), True)
    q = normalize_bands("quantile")
    assert q["p25"] and q["p50"] and q["p75"] and not q["mean"]
    s = normalize_bands("sigma")
    assert s["mean"] and s["sigma_up"] and s["sigma_dn"] and not s["p25"]
    d = normalize_bands({"p25": True, "p75": True})
    assert d == {"p25": True, "p50": False, "p75": True, "mean": False, "sigma_up": False, "sigma_dn": False}
    assert normalize_bands(None) == normalize_bands("both")  # 未知值兜底 both


def test_bands_partial_combo_lines(stocked_repo):
    fig = build_figure(stocked_repo, "600900", {
        "module": "pe_valuation", "bands": {"p50": True, "sigma_up": True},
    })
    assert len(fig.layout.shapes) == 2
    labels = [a.text for a in fig.layout.annotations]
    assert any("50分位" in t for t in labels) and any("+1σ" in t for t in labels)
    fig_none = build_figure(stocked_repo, "600900", {"module": "pe_valuation", "bands": {}})
    assert len(fig_none.layout.shapes) == 0


# ---------------------------------------------------------------- UI-9 图层顺序

def test_line_drawn_above_bar(stocked_repo):
    """柱先画/线后画 (plotly 后添加在上层), legendrank 保持配置顺序."""
    config = {"series": [
        {"category": "quotes", "name": "close", "freq": "D", "style": "line", "label": "收盘价"},
        {"category": "financial", "name": "income.OPERATE_INCOME", "freq": "Q", "style": "bar", "label": "营收"},
    ]}
    fig = build_figure(stocked_repo, "600900", config)
    assert isinstance(fig.data[0], go.Bar)       # 柱在底层
    assert isinstance(fig.data[1], go.Scatter)   # 线在上层
    assert fig.data[1].legendrank == 0           # 图例仍按配置顺序: 收盘价在前
    assert fig.data[0].legendrank == 1


def test_area_below_line(stocked_repo):
    config = {"series": [
        {"category": "quotes", "name": "close", "freq": "D", "style": "line"},
        {"category": "quotes", "name": "total_mv", "freq": "D", "style": "area", "axis": "right"},
        {"category": "quotes", "name": "pe_ttm", "freq": "D", "style": "bar", "axis": "right"},
    ]}
    fig = build_figure(stocked_repo, "600900", config)
    types = [type(t).__name__ for t in fig.data]
    assert types == ["Bar", "Scatter", "Scatter"]
    assert fig.data[1].fill == "tozeroy"  # area 居中, line 最后


# ---------------------------------------------------------------- FEAT-1 跨公司/变换

def test_cross_company_overlay(stocked_repo):
    stocked_repo.stock_upsert("000651", name="格力电器")
    stocked_repo.watchlist_add("000651")
    stocked_repo.upsert_quotes("000651", [
        {"trade_date": "2024-01-02", "close": 30.0},
        {"trade_date": "2024-01-05", "close": 31.0},
    ])
    config = {"series": [
        {"category": "quotes", "name": "close", "freq": "D"},
        {"category": "quotes", "name": "close", "freq": "D", "code": "000651"},
    ]}
    fig = build_figure(stocked_repo, "600900", config)
    assert len(fig.data) == 2
    assert "000651" in fig.data[1].name and "格力电器" in fig.data[1].name
    assert fig.data[1].y[0] == 30.0  # 数据来自第二家公司


def test_engine_transforms_spec(stocked_repo):
    config = {"series": [
        {"category": "financial", "name": "income.OPERATE_INCOME", "freq": "Q",
         "transforms": ["single_q"]},
    ]}
    fig = build_figure(stocked_repo, "600900", config)
    ys = list(fig.data[0].y)
    assert ys[-1] == 10.0  # 单季: 每季 +10 (夹具)


# ---------------------------------------------------------------- FEAT-1 UI 集成

def _seed(ui_env):
    from bizlens.config import load_settings
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-01-02", "close": 20.0, "total_mv": 5e11},
        {"trade_date": "2024-01-05", "close": 21.0, "total_mv": 5.1e11},
    ])
    repo.upsert_financial_items("600900", [
        {"period": "2023-12-31", "statement_type": "income", "item_name": "OPERATE_INCOME", "value": 100.0},
        {"period": "2024-03-31", "statement_type": "income", "item_name": "OPERATE_INCOME", "value": 110.0},
    ])
    return repo


def test_ui_transform_chain_saved(ui_env):
    """变换链 multiselect: 默认口径回显 TTM, 修改后随配置落库."""
    from streamlit.testing.v1 import AppTest

    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "normalize": False, "series": []}},
        None, None, None,
    ]
    at.session_state["ws_edit_0"] = True
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    at.multiselect(key="ws_0_e0_sel_financial").set_value(["income.OPERATE_INCOME"]).run()
    assert not at.exception
    sp = at.session_state["ws_slots"][0]["config"]["series"][0]
    assert sp["transforms"] == ["ttm"]  # 流量科目默认口径回显
    at.multiselect(key="ws_0_e0_tf_financial:income.OPERATE_INCOME").set_value(["single_q", "ma:4"]).run()
    assert not at.exception
    sp = at.session_state["ws_slots"][0]["config"]["series"][0]
    assert sp["transforms"] == ["single_q", "ma:4"]


def test_ui_cross_company_select(ui_env):
    from streamlit.testing.v1 import AppTest

    repo = _seed(ui_env)
    repo.stock_upsert("000651", name="格力电器")
    repo.watchlist_add("000651")
    repo.upsert_quotes("000651", [{"trade_date": "2024-01-02", "close": 30.0}])
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "normalize": False, "series": []}},
        None, None, None,
    ]
    at.session_state["ws_edit_0"] = True
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    at.multiselect(key="ws_0_e0_sel_quotes").set_value(["close"]).run()
    assert not at.exception
    at.selectbox(key="ws_0_e0_code_quotes:close").set_value("000651").run()
    assert not at.exception
    sp = at.session_state["ws_slots"][0]["config"]["series"][0]
    assert sp["code"] == "000651"
    # 切回当前公司 → code 字段移除 (模板保持公司无关)
    at.selectbox(key="ws_0_e0_code_quotes:close").set_value("(当前公司)").run()
    assert not at.exception
    assert "code" not in at.session_state["ws_slots"][0]["config"]["series"][0]