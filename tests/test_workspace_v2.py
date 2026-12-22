"""v1.14.0 工作台纵向重构测试: 默认三图 / 估值三线 / 现金流负债合并 / 全局屏蔽."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bizlens.charts import build_figure, seed_builtin_presets
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


def _extend_quotes(repo):
    """PS/PB 首个可用日 = 2024-04-30 (年报/Q1 法定披露截止), 补充其后行情."""
    repo.upsert_quotes("600900", [
        {"trade_date": d.strftime("%Y-%m-%d"), "close": 25.0, "pe_ttm": 14.0, "total_mv": 6e11}
        for d in pd.bdate_range("2024-04-30", "2024-06-28")
    ])


# ---------------------------------------------------------------- 图表模块

def test_valuation_trio_default_sigma(stocked_repo):
    """三线走势: PE/PS/PB 三行子图; 缺省方差线 (均值±1σ), 无分位线."""
    seed_builtin_presets(stocked_repo)
    _extend_quotes(stocked_repo)
    fig = build_figure(stocked_repo, "600900", {"module": "valuation_trio"})
    assert len(fig.data) == 3
    assert {t.name for t in fig.data} == {"PE(TTM)", "PS(TTM)", "PB(归母)"}
    colors = {s.line.color for s in fig.layout.shapes}
    assert colors == {"red", "green", "gray"}  # +1σ红 / -1σ绿 / 均值灰, 无分位橙
    assert fig.layout.height == 720


def test_valuation_trio_quantile_toggle(stocked_repo):
    """勾选分位线组 → 25/50/75 三条 (绿/橙/红) 与方差组共存."""
    seed_builtin_presets(stocked_repo)
    _extend_quotes(stocked_repo)
    fig = build_figure(stocked_repo, "600900", {"module": "valuation_trio", "bands": "both"})
    colors = {s.line.color for s in fig.layout.shapes}
    assert {"green", "orange", "red", "gray"} <= colors
    # 三行子图各自有参考线 (每行 6 条 = 18)
    assert len(fig.layout.shapes) == 18


def test_cashflow_debt_merge_and_period(stocked_repo):
    """现金流负债: 同类合并 (有息负债=短借+长借), 单季口径, 季度点选切换."""
    seed_builtin_presets(stocked_repo)
    fig = build_figure(stocked_repo, "600900", {"module": "cashflow_debt"})
    assert "2024-12-31" in fig.layout.title.text  # 默认最新期
    assert fig.layout.hovermode == "closest"
    assert len(fig.data) == 2  # 左现金流 / 右负债 各一条 bar trace
    cf, debt = fig.data
    d = dict(zip(debt.y, debt.x))
    assert d["有息负债"] == pytest.approx(300 / 1e8)  # SHORT_LOAN 100 + LONG_LOAN 200
    assert d["经营负债"] == pytest.approx(200 / 1e8)  # ACCOUNTS_PAYABLE 180 + TAX_PAYABLE 20
    # 现金流净额恒 50 (累计) → Q4 单季 = 50 - 50 = 0
    c = dict(zip(cf.y, cf.x))
    assert c["经营现金流净额"] == pytest.approx(0.0)
    # hover 显示合并成员 (中文科目)
    assert "短期借款" in debt.customdata[0] and "长期借款" in debt.customdata[0]
    # 切到 Q1 → 单季 = 本期 50
    fig2 = build_figure(stocked_repo, "600900", {"module": "cashflow_debt", "period": "2024-03-31"})
    assert "2024-03-31" in fig2.layout.title.text
    c2 = dict(zip(fig2.data[0].y, fig2.data[0].x))
    assert c2["经营现金流净额"] == pytest.approx(50 / 1e8)


def test_cashflow_debt_no_double_count(stocked_repo):
    """汇总项与明细项互斥: 有 NOTE_ACCOUNTS_PAYABLE 时不再加 ACCOUNTS_PAYABLE/NOTE_PAYABLE."""
    periods = [f"{y}-{md}" for y in (2023, 2024) for md in ("03-31", "06-30", "09-30", "12-31")]
    stocked_repo.upsert_financial_items("600900", [
        {"period": p, "statement_type": "balance", "item_name": "NOTE_ACCOUNTS_PAYABLE", "value": 500.0}
        for p in periods
    ])
    fig = build_figure(stocked_repo, "600900", {"module": "cashflow_debt"})
    debt = fig.data[1]
    d = dict(zip(debt.y, debt.x))
    # 经营负债 = 汇总项 500 + TAX_PAYABLE 20 (ACCOUNTS_PAYABLE 180 不重复计入)
    assert d["经营负债"] == pytest.approx(520 / 1e8)


# ---------------------------------------------------------------- UI 集成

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
        {"trade_date": "2024-01-02", "close": 20.0, "pe_ttm": 15.0, "total_mv": 5e11},
        {"trade_date": "2024-01-05", "close": 21.0, "pe_ttm": 15.5, "total_mv": 5.1e11},
    ])
    return repo


def test_ui_default_three_charts(ui_env):
    """打开工作台默认三图 (估值三线/市值与营收/现金流与负债) + 1 空槽, 纵向排列."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    slots = at.session_state["ws_slots"]
    assert [s["preset"] if s else None for s in slots] == [
        "估值三线走势", "市值与营收", "现金流与负债", None,
    ]
    assert any("纵向排列" in c.value for c in at.caption)


def test_ui_trio_bands_default_sigma(ui_env):
    """三线走势勾选框: 默认方差线开/分位线关; 勾分位 → 两组全开写回配置."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "估值三线走势", "config": {"module": "valuation_trio"}},
        None, None, None,
    ]
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    assert at.checkbox(key="ws_0_e0_bandq").value is False
    assert at.checkbox(key="ws_0_e0_bandsigma").value is True
    at.checkbox(key="ws_0_e0_bandq").check().run()
    assert not at.exception
    from bizlens.charts.modules import normalize_bands

    assert at.session_state["ws_slots"][0]["config"]["bands"] == normalize_bands("both")


def test_ui_cashflow_debt_period_switch(ui_env):
    """现金流负债: 季度下拉默认最新期, 点选切换写入 config['period']."""
    repo = _seed(ui_env)
    repo.upsert_financial_items("600900", [
        {"period": p, "statement_type": "cashflow", "item_name": "NETCASH_OPERATE", "value": 50.0}
        for p in ("2024-03-31", "2024-06-30")
    ] + [
        {"period": p, "statement_type": "balance", "item_name": "SHORT_LOAN", "value": 100.0}
        for p in ("2024-03-31", "2024-06-30")
    ])
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "现金流与负债", "config": {"module": "cashflow_debt"}},
        None, None, None,
    ]
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    sb = next(s for s in at.selectbox if s.key and s.key.startswith("ws_0_e0_period"))
    assert sb.value == "2024-06-30"  # 默认最新
    sb.set_value("2024-03-31").run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["period"] == "2024-03-31"