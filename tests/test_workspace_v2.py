"""v1.14.0/v1.14.1 工作台重构测试: 默认三图 / 估值选项卡 / 动态添加 / 现金流负债合并 / 全局屏蔽."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bizlens.charts import build_figure, seed_builtin_presets
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


# ---------------------------------------------------------------- 图表模块

def test_valuation_tabs_preset_replaces_trio(stocked_repo):
    """v1.14.1: 内置预设「估值走势」= 选项卡模块 (默认标准差线); 旧「估值三线走势」自动清理."""
    stocked_repo.preset_save("估值三线走势", {"module": "valuation_trio", "bands": "sigma"}, builtin=True)
    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("估值走势")
    assert preset is not None and preset["builtin"]
    assert preset["config"] == {"module": "valuation_tabs", "bands": "sigma"}
    assert stocked_repo.preset_get("估值三线走势") is None  # 废弃内置清理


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
    """打开工作台默认三图 (估值走势/市值与营收/现金流与负债), 无预留空槽, 纵向排列."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    slots = at.session_state["ws_slots"]
    assert [s["preset"] for s in slots] == ["估值走势", "市值与营收", "现金流与负债"]
    assert all(s is not None for s in slots)  # 无 None 预留槽
    assert any("纵向排列" in c.value for c in at.caption)
    # 底部横向添加按键存在; 无待创建选择器
    assert any(b.key == "ws_add_chart" for b in at.button)
    assert all(not (sb.key or "").startswith("ws_add_") or sb.key == "ws_add_chart"
               for sb in at.selectbox)


def test_ui_valuation_tabs(ui_env):
    """图1 估值走势: 浏览器式选项卡 PE/PS/PB 单指标切换 (不同时显示)."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    tabs = {t.label: t for t in at.tabs}
    for label in ("PE(TTM)", "PS(TTM)", "PB(归母)"):
        assert label in tabs
    # PE tab 内有图 (种子数据含 pe_ttm); PS/PB 缺数据时 tab 内为警告而非异常
    assert len(tabs["PE(TTM)"].get("plotly_chart")) == 1


def test_ui_valuation_tabs_bands_default_sigma(ui_env):
    """估值走势勾选框: 默认标准差线开/分位线关; 勾分位 → 两组全开写回配置 (三 tab 共用)."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "估值走势", "config": {"module": "valuation_tabs"}},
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


def test_ui_add_chart_flow(ui_env):
    """v1.14.1: 底部「＋ 添加图表」→ 新槽选模板 → 关闭移除 (动态列表, 不占位)."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    assert len(at.session_state["ws_slots"]) == 3
    at.button(key="ws_add_chart").click().run()
    assert not at.exception
    slots = at.session_state["ws_slots"]
    assert len(slots) == 4 and slots[3] is None  # 待创建槽
    at.selectbox(key="ws_add_3").set_value("市场表现").run()
    assert not at.exception
    assert at.session_state["ws_slots"][3]["preset"] == "市场表现"
    at.button(key="ws_close_3").click().run()
    assert not at.exception
    assert len(at.session_state["ws_slots"]) == 3  # 关闭即移除, 不留 None


def test_ui_add_chart_cancel(ui_env):
    """待创建槽可取消: 点「× 取消」移除, 恢复原列表."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    at.button(key="ws_add_chart").click().run()
    assert len(at.session_state["ws_slots"]) == 4
    at.button(key="ws_addcancel_3").click().run()
    assert not at.exception
    assert len(at.session_state["ws_slots"]) == 3


def test_ui_chart_cap(ui_env):
    """图数上限 (6 张): 达上限后添加按键消失, 提示先关闭一张."""
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    slot = {"preset": None, "config": {"normalize": False, "series": [
        {"category": "quotes", "name": "close", "freq": "D"}]}}
    at.session_state["ws_slots"] = [dict(slot) for _ in range(6)]
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    assert all(b.key != "ws_add_chart" for b in at.button)
    assert any("上限" in c.value for c in at.caption)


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