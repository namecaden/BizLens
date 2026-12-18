"""时间范围选择修复测试: 顶栏全局范围唯一权威 · 默认近8年 · 全部真正全历史 · 实时刷新."""

from __future__ import annotations

import datetime
from pathlib import Path

import pandas as pd
import pytest

from bizlens.charts import build_figure, seed_builtin_presets
from bizlens.charts.presets import BUILTIN_PRESETS
from bizlens.series.access import resolve_range
from bizlens.ui.common import DEFAULT_RANGE_LABEL, RANGE_OPTIONS, resolve_ui_range
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


# ---------------------------------------------------------------- 范围解析

def test_resolve_range_1y():
    start, end = resolve_range("1y")
    assert end == pd.Timestamp.today().normalize()
    assert start == end - pd.DateOffset(years=1)


def test_range_options_order_and_default():
    assert list(RANGE_OPTIONS) == ["近1年", "近5年", "近8年", "全部", "自定义"]
    assert DEFAULT_RANGE_LABEL == "近8年"
    assert RANGE_OPTIONS[DEFAULT_RANGE_LABEL] == "8y"
    assert resolve_ui_range("全部") == (None, None)
    assert resolve_ui_range("近1年")[0] == pd.Timestamp.today().normalize() - pd.DateOffset(years=1)


def test_custom_open_boundaries():
    # 未填日期 = 开放边界 (不再默认今天)
    assert resolve_ui_range("自定义", None, None) == (None, None)
    s, e = resolve_ui_range("自定义", datetime.date(2024, 1, 1), datetime.date(2024, 6, 30))
    assert s == pd.Timestamp("2024-01-01") and e == pd.Timestamp("2024-06-30")


# ---------------------------------------------------------------- 预设无自带范围

def test_builtin_presets_have_no_own_range():
    """顶栏全局范围为唯一权威: 内置预设不再携带 range (否则选'全部'会被模板范围劫持)."""
    for name, config in BUILTIN_PRESETS:
        assert "range" not in config, name


def test_full_range_shows_all_history(stocked_repo):
    """回归: 选'全部' → (None, None) → 预设图真正渲染全历史 (旧 bug: 被模板自带 8y 劫持)."""
    seed_builtin_presets(stocked_repo)
    config = stocked_repo.preset_get("价格vs营收")["config"]
    fig = build_figure(stocked_repo, "600900", config)  # 不传 start/end = 全部
    close = next(t for t in fig.data if t.name == "周五收盘价")
    xs = [pd.Timestamp(d) for d in close.x]
    assert min(xs) == pd.Timestamp("2024-01-05")  # 行情起点后首个周五
    assert max(xs) == pd.Timestamp("2024-03-29")  # 行情末日


def test_explicit_range_clips_data(stocked_repo):
    seed_builtin_presets(stocked_repo)
    config = stocked_repo.preset_get("价格vs营收")["config"]
    fig = build_figure(stocked_repo, "600900", config, start="2024-02-01", end="2024-02-29")
    close = next(t for t in fig.data if t.name == "周五收盘价")
    xs = [pd.Timestamp(d) for d in close.x]
    assert min(xs) >= pd.Timestamp("2024-02-01")
    assert max(xs) <= pd.Timestamp("2024-02-29")


# ---------------------------------------------------------------- seed 更名清理

def test_seed_cleans_renamed_builtin(repo):
    repo.preset_save("价格vs营收(近8年)", {"range": "8y", "series": []}, builtin=True)
    repo.preset_save("我的模板", {"series": []})  # 用户模板不受清理影响
    seed_builtin_presets(repo)
    assert repo.preset_get("价格vs营收(近8年)") is None  # 旧内置名自动清理
    assert repo.preset_get("价格vs营收") is not None
    assert repo.preset_get("我的模板") is not None
    assert len(repo.preset_list()) == len(BUILTIN_PRESETS) + 1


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
        {"trade_date": "2024-01-02", "close": 20.0, "total_mv": 5e11},
        {"trade_date": "2024-01-05", "close": 21.0, "total_mv": 5.1e11},
    ])
    return repo


def _at_with_slot():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"normalize": False, "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        None, None, None,
    ]
    return at


def _default_span():
    end = pd.Timestamp.today().normalize()
    return (end - pd.DateOffset(years=8)).date(), end.date()


def test_ui_default_range_8y(ui_env):
    """顶部不再是下拉框: 起/止日期直接调整, 默认近8年."""
    _seed(ui_env)
    at = _at_with_slot()
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    d_start, d_end = _default_span()
    assert at.date_input(key="ws_start").value == d_start
    assert at.date_input(key="ws_end").value == d_end


def test_ui_stale_range_state_recovered(ui_env):
    """旧会话残留 (ws_start=None / 已下架下拉 ws_range) → 兜底重置默认, 不抛异常."""
    _seed(ui_env)
    at = _at_with_slot()
    at.session_state["ws_range"] = "近3年"
    at.session_state["ws_start"] = None
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    d_start, _ = _default_span()
    assert at.date_input(key="ws_start").value == d_start


def test_ui_range_switch_realtime(ui_env):
    """顶部起/止日期即时生效, 无异常."""
    _seed(ui_env)
    at = _at_with_slot()
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    at.date_input(key="ws_start").set_value(datetime.date(2024, 1, 1)).run()
    assert not at.exception
    at.date_input(key="ws_end").set_value(datetime.date(2024, 1, 31)).run()
    assert not at.exception
    assert at.session_state["ws_start"] == datetime.date(2024, 1, 1)
    assert at.session_state["ws_end"] == datetime.date(2024, 1, 31)


def test_ui_slot_time_window_inherit_and_override(ui_env):
    """子图时间窗口: 未设置跟随顶部; 设置后按子图配置; 可切回跟随."""
    _seed(ui_env)
    at = _at_with_slot()
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    assert at.selectbox(key="ws_0_e0_tw").value == "inherit"
    # 子图独立窗口
    at.selectbox(key="ws_0_e0_tw").set_value("all").run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["time_window"] == "all"
    # 自定义起止日期
    at.selectbox(key="ws_0_e0_tw").set_value("custom").run()
    assert not at.exception
    at.date_input(key="ws_0_e0_tw_start").set_value(datetime.date(2024, 1, 1)).run()
    assert not at.exception
    cfg = at.session_state["ws_slots"][0]["config"]
    assert cfg["time_window"] == "custom" and cfg["time_start"] == "2024-01-01"
    # 切回跟随顶部 → 清理子图窗口配置
    at.selectbox(key="ws_0_e0_tw").set_value("inherit").run()
    assert not at.exception
    cfg = at.session_state["ws_slots"][0]["config"]
    assert "time_window" not in cfg and "time_start" not in cfg and "time_end" not in cfg


def test_resolve_slot_range_semantics():
    """未设置 → 用顶部范围; 相对窗口/全历史/自定义 → 用子图配置."""
    from bizlens.ui.page_workspace import _resolve_slot_range

    gs, ge = pd.Timestamp("2024-01-01"), pd.Timestamp("2024-12-31")
    assert _resolve_slot_range({}, gs, ge) == (gs, ge)
    assert _resolve_slot_range({"time_window": "inherit"}, gs, ge) == (gs, ge)
    assert _resolve_slot_range({"time_window": "all"}, gs, ge) == (None, None)
    s, e = _resolve_slot_range({"time_window": "5y"}, gs, ge)
    assert e == pd.Timestamp.today().normalize() and s == e - pd.DateOffset(years=5)
    assert _resolve_slot_range(
        {"time_window": "custom", "time_start": "2024-02-01", "time_end": "2024-03-01"}, gs, ge
    ) == (pd.Timestamp("2024-02-01"), pd.Timestamp("2024-03-01"))