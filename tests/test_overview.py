"""总览页测试 (v1.12): 默认落地 / 指标卡与分位徽章 / 深链跳转 / 空态 / 同步 / 切页清理."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from bizlens.storage.db import make_engine
from bizlens.storage.repository import Repository
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


def _seed(ui_env, codes=("600900",)):
    from bizlens.ui.common import init_db

    init_db()
    from bizlens.config import load_settings

    repo = Repository(make_engine(load_settings().db_url))
    for i, code in enumerate(codes):
        repo.stock_upsert(code, name=f"公司{code}")
        repo.watchlist_add(code)
        # pe_ttm 递增序列 → 当前值处于高分位; 第二家公司递减 → 低分位
        pe_vals = [10.0 + j * 0.5 for j in range(10)]
        if i % 2 == 1:
            pe_vals = pe_vals[::-1]
        repo.upsert_quotes(code, [
            {"trade_date": f"2024-01-{j + 2:02d}", "close": 20.0 + j,
             "pe_ttm": pe_vals[j], "pb": 2.0, "dv_ratio": 3.0, "total_mv": 5e11}
            for j in range(10)
        ])
    return repo


def _badges(at):
    # 排除 CSS 注入块 (含 .bl-badge 选择器文本), 只取徽章 HTML
    return [m.value for m in at.markdown if '<span class="bl-badge' in m.value]


def test_overview_is_default_landing(ui_env):
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "🏠 总览"
    # 分组导航按钮齐全
    for key in ("nav_overview", "nav_workspace", "nav_guide", "nav_data", "nav_filings", "nav_report"):
        assert at.sidebar.button(key=key)


def test_overview_empty_watchlist(ui_env):
    from bizlens.ui.common import init_db

    init_db()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.info  # 空态引导
    at.button(key="ov_goto_data").click().run()
    assert not at.exception
    assert at.title[0].value == "📦 数据管理"


def test_overview_cards_and_badges(ui_env):
    _seed(ui_env, codes=("600900", "600036"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    # 每公司 3 个 metric (PE/PB/股息率)
    assert len(at.metric) == 6
    badges = _badges(at)
    assert len(badges) == 2
    assert any("高位" in b for b in badges)  # 递增序列当前=最高 → 高分位
    assert any("低位" in b for b in badges)  # 递减序列当前=最低 → 低分位
    assert any("bl-badge-low" in b for b in badges)
    assert any("bl-badge-high" in b for b in badges)


def test_overview_deep_link_to_workspace(ui_env):
    _seed(ui_env, codes=("600900", "600036"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="ov_goto_600036").click().run()
    assert not at.exception
    assert at.title[0].value == "📈 分析工作台"
    assert at.session_state["_page"] == "📈 分析工作台"
    assert at.selectbox(key="ws_code").value == "600036"  # 深链预选公司


def test_overview_sync_all_uses_pipeline(ui_env, monkeypatch):
    _seed(ui_env, codes=("600900", "600036"))
    calls = {}

    def fake_run_sync(repo, targets):
        calls["targets"] = list(targets)

    monkeypatch.setattr("bizlens.ui.page_data._run_sync", fake_run_sync)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="ov_sync_all").click().run()
    assert not at.exception
    assert calls["targets"] == ["600900", "600036"]


def test_overview_switch_cleans_ov_state(ui_env):
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    goto_page(at, "📦 数据管理")
    assert not at.exception
    assert not any(k.startswith("ov_") for k in at.session_state.keys())
    goto_page(at, "🏠 总览")
    assert not at.exception
    assert at.title[0].value == "🏠 总览"