"""总览页测试 (v1.12.1 信号主表): 落地 / KPI / 主表排序与搜索 / 深链 / 空态 / 同步 / 切页清理."""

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
        # pe_ttm 递增序列 → 当前值 σ偏离 > +1 (高位); 第二家公司递减 → < −1 (低位)
        pe_vals = [10.0 + j * 0.5 for j in range(10)]
        if i % 2 == 1:
            pe_vals = pe_vals[::-1]
        repo.upsert_quotes(code, [
            {"trade_date": f"2024-01-{j + 2:02d}", "close": 20.0 + j,
             "pe_ttm": pe_vals[j], "pb": 2.0, "dv_ratio": 3.0, "total_mv": 5e11}
            for j in range(10)
        ])
    return repo


def _table(at):
    return at.dataframe[0].value


def test_overview_is_default_landing(ui_env):
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "🏠 总览"
    for key in ("nav_overview", "nav_workspace", "nav_guide", "nav_data", "nav_filings", "nav_report"):
        assert at.sidebar.button(key=key)
    # v1.12.2: 不要卡片视图, 只留表格 (KPI 计数并入状态行)
    assert len(at.metric) == 0
    assert any("低位 0 / 高位 1" in m.value for m in at.caption)


def test_overview_empty_watchlist(ui_env):
    from bizlens.ui.common import init_db

    init_db()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.info  # 空态引导
    at.button(key="ov_goto_data").click().run()
    assert not at.exception
    assert at.title[0].value == "📦 数据管理"


def test_overview_sorted_table_and_status(ui_env):
    _seed(ui_env, codes=("600900", "600036"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("低位 1 / 高位 1" in m.value for m in at.caption)
    df = _table(at)
    # 默认 PE σ偏离升序: 递减序列 (600036, σ偏离≈−1.49) 排第一
    assert len(df) == 2
    assert df.iloc[0]["公司"].startswith("600036")
    assert df.iloc[0]["信号"] == "低位"
    assert df.iloc[1]["信号"] == "高位"
    # σ偏离数值核对: 10..14.5 步进0.5, 均值12.25, 样本σ≈1.514 → z≈±1.486
    assert df.iloc[0]["PEσ偏离"] < -1.0
    assert df.iloc[1]["PEσ偏离"] > 1.0
    # 行内深链 URL 列
    assert df.iloc[0]["操作"] == "?goto=600036"
    assert set(df.columns) >= {"公司", "PE(TTM)", "PEσ偏离", "信号", "PB", "PBσ偏离", "股息率TTM", "操作"}
    assert "PE分位" not in df.columns  # v1.15.0: 分位列移除


def test_overview_search_filters_table(ui_env):
    _seed(ui_env, codes=("600900", "600036"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input(key="ov_search").set_value("600900").run()
    assert not at.exception
    df = _table(at)
    assert len(df) == 1
    assert df.iloc[0]["公司"].startswith("600900")
    # 名称子串同样可搜
    at.text_input(key="ov_search").set_value("公司600036").run()
    assert len(_table(at)) == 1
    # 无匹配兜底
    at.text_input(key="ov_search").set_value("不存在").run()
    assert not at.exception
    assert any("无匹配公司" in m.value for m in at.info)


def test_overview_deep_link_query_param(ui_env):
    _seed(ui_env, codes=("600900", "600036"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.query_params["goto"] = "600036"
    at.run()
    assert not at.exception
    assert at.title[0].value == "📈 分析工作台"
    assert at.selectbox(key="ws_code").value == "600036"
    assert at.query_params.get("goto") is None  # 参数已消费清除
    # 非法代码不跳页
    at2 = AppTest.from_file(APP, default_timeout=30).run()
    at2.query_params["goto"] = "999999"
    at2.run()
    assert not at2.exception
    assert at2.title[0].value == "🏠 总览"


def test_overview_sync_all_uses_pipeline(ui_env, monkeypatch):
    _seed(ui_env, codes=("600900", "600036"))
    calls = {}

    def fake_run_sync(repo, targets, **kwargs):
        calls["targets"] = list(targets)
        calls["with_market"] = kwargs.get("with_market", False)

    monkeypatch.setattr("bizlens.ui.page_data._run_sync", fake_run_sync)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="ov_sync_all").click().run()
    assert not at.exception
    assert calls["targets"] == ["600900", "600036"]
    assert calls["with_market"] is True  # v1.15.0: 同步全部附带市场PE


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