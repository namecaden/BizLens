"""UI 冒烟测试 (streamlit AppTest): 三页面可运行 / 初始化 / 工作台渲染 / 报告生成."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bizlens.storage.db import make_engine
from bizlens.storage.repository import Repository

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


def _seed_file_db(ui_env):
    from bizlens.ui.common import init_db

    init_db()
    from bizlens.config import load_settings

    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-01-02", "close": 20.0, "pe_ttm": 15.0, "total_mv": 5e11},
        {"trade_date": "2024-01-05", "close": 21.0, "pe_ttm": 15.5, "total_mv": 5.1e11},
    ])
    repo.upsert_financial_items("600900", [
        {"period": "2023-12-31", "statement_type": "income", "item_name": "OPERATE_INCOME", "value": 100.0},
        {"period": "2024-03-31", "statement_type": "income", "item_name": "OPERATE_INCOME", "value": 110.0},
    ])
    return repo


def test_app_uninitialized_and_init(ui_env):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.sidebar.warning  # 未初始化提示
    at.sidebar.button(key="sidebar_init").click().run()
    assert not at.exception
    from bizlens.config import load_settings

    assert load_settings().db_path.exists()


def test_data_page(ui_env):
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "📦 数据管理"
    assert len(at.metric) == 4


def test_workspace_with_preset_slot(ui_env):
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "市场表现", "config": {
            "range": "all",
            "series": [
                {"category": "quotes", "name": "close", "freq": "D", "axis": "left", "style": "line"},
                {"category": "quotes", "name": "total_mv", "freq": "D", "axis": "right", "style": "line"},
            ],
        }},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    # 槽位1有图, 其余为空位选择器
    assert at.session_state["ws_slots"][0]["preset"] == "市场表现"


def test_workspace_free_overlay_panel(ui_env):
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "normalize": False, "series": []}},
        None, None, None,
    ]
    at.session_state["ws_edit_0"] = True
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    # 勾选收盘价序列 → 配置即时更新 (勾选即渲染)
    at.multiselect(key="ws_0_e0_sel_quotes").set_value(["close"]).run()
    assert not at.exception
    series = at.session_state["ws_slots"][0]["config"]["series"]
    assert any(sp["name"] == "close" for sp in series)


def test_workspace_save_and_restore_layout(ui_env):
    repo = _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "市场表现", "config": {"range": "all", "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    at.text_input(key="ws_save_name").set_value("测试布局").run()
    # 保存工作台按钮 (无 key, 按标签定位)
    save_btn = next(b for b in at.button if b.label == "💾 保存工作台")
    save_btn.click().run()
    assert not at.exception
    assert repo.preset_get("测试布局", type_="workspace") is not None


def test_workspace_pe_bands_selector(ui_env):
    """PE 估值模块: UI-4 参考线多选任意组合 → 配置即时更新 (布尔字典)."""
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "PE估值分析", "config": {"module": "pe_valuation", "range": "all", "bands": "both", "window": "all"}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    at.multiselect(key="ws_0_e0_bands").set_value(["mean", "sigma_up", "sigma_dn"]).run()
    assert not at.exception
    from bizlens.charts.modules import normalize_bands

    assert at.session_state["ws_slots"][0]["config"]["bands"] == normalize_bands("sigma")
    at.selectbox(key="ws_0_e0_window").set_value("5y").run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["window"] == "5y"


def test_workspace_ps_bands_selector(ui_env):
    """PS 估值模块: 与 PE 相同的多选参考线/窗口控件; 旧字符串配置读时归一化."""
    repo = _seed_file_db(ui_env)
    # PS(TTM) 首个可用日 = 2024-04-30 (2023 年报披露截止), 补充其后行情
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-04-30", "close": 22.0, "total_mv": 5.2e11},
        {"trade_date": "2024-05-06", "close": 22.5, "total_mv": 5.3e11},
    ])
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "市销率估值分析", "config": {"module": "ps_valuation", "range": "all", "bands": "both", "window": "all"}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    at.multiselect(key="ws_0_e0_bands").set_value(["p25", "p75"]).run()
    assert not at.exception
    bands = at.session_state["ws_slots"][0]["config"]["bands"]
    assert bands["p25"] and bands["p75"] and not bands["p50"] and not bands["mean"]


def test_workspace_exclude_panel(ui_env):
    """FR-17: UI 添加/移除屏蔽段 → 配置即时更新, 每图独立."""
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        {"preset": None, "config": {"range": "all", "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    import datetime

    at.date_input(key="ws_0_e0_exstart").set_value(datetime.date(2024, 1, 1)).run()
    at.date_input(key="ws_0_e0_exend").set_value(datetime.date(2024, 1, 31)).run()
    at.button(key="ws_0_exadd").click().run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["exclude"] == [
        {"start": "2024-01-01", "end": "2024-01-31"}]
    # 图2 不受图1 屏蔽影响 (每图独立)
    assert "exclude" not in at.session_state["ws_slots"][1]["config"]
    # 移除
    at.button(key="ws_0_exdel_0").click().run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["exclude"] == []


def test_valuation_guide_page(ui_env):
    """FR-18: 估值备忘录页可运行, 4 个 tab, 关注清单速览对缺数据公司显示 —."""
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    at.sidebar.radio[0].set_value("📚 估值备忘录").run()
    assert not at.exception
    assert at.title[0].value == "📚 估值备忘录"
    assert len(at.tabs) == 4
    # 速览表: 夹具公司无 PB/PS 数据 → 显示 —, 不报错
    assert len(at.dataframe) >= 2


def test_workspace_structure_editor(ui_env):
    """FR-19: 分组编辑器打开/点选模式分组/保存方案 → 槽位配置与库同步."""
    repo = _seed_file_db(ui_env)
    fin = []
    for p in ("2023-12-31", "2024-03-31"):
        fin += [
            {"period": p, "statement_type": "balance", "item_name": "SHORT_LOAN", "value": 100.0},
            {"period": p, "statement_type": "balance", "item_name": "LONG_LOAN", "value": 200.0},
            {"period": p, "statement_type": "balance", "item_name": "ACCOUNTS_PAYABLE", "value": 180.0},
        ]
    repo.upsert_financial_items("600900", fin)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"module": "structure_bar", "range": "all", "statement": "balance", "groups": []}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    # 打开编辑器 (默认拖拽模式在 AppTest 中返回初始值, 不应报错)
    at.button(key="ws_ge_btn_0").click().run()
    assert not at.exception
    # 切点选模式 → 添加组 → 多选科目
    at.checkbox(key="ge_0_click").check().run()
    assert not at.exception
    at.text_input(key="ge_0_newname").set_value("有息负债").run()
    at.button(key="ge_0_add").click().run()
    assert not at.exception
    at.multiselect(key="ge_0_ms_0").set_value(["SHORT_LOAN", "LONG_LOAN"]).run()
    assert not at.exception
    groups = at.session_state["ws_slots"][0]["config"]["groups"]
    assert groups == [{"name": "有息负债", "items": ["SHORT_LOAN", "LONG_LOAN"]}]
    # 保存方案 → 入库 + 槽位改为 mapping 引用
    at.text_input(key="ge_0_save_name").set_value("我的负债方案").run()
    at.button(key="ge_0_save").click().run()
    assert not at.exception
    assert repo.mapping_get("我的负债方案") is not None
    assert at.session_state["ws_slots"][0]["config"]["mapping"] == "我的负债方案"
    # 关闭编辑器
    at.button(key="ws_ge_btn_0").click().run()
    assert not at.exception


def test_workspace_structure_builtin_preset(ui_env):
    """内置「资产负债结构」预设可加载; 缺科目公司显示警告而非崩溃."""
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "资产负债结构", "config": {"module": "structure_bar", "range": "all", "mapping": "负债结构示例"}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception  # 夹具无负债叶子科目 → 渲染警告, 不抛异常


def test_report_page_generate(ui_env):
    _seed_file_db(ui_env)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value("📄 报告导出").run()
    assert not at.exception
    gen = next(b for b in at.button if b.label == "生成报告")
    gen.click().run()
    assert not at.exception
    assert at.session_state.get("rp_result") is not None
    md = at.session_state["rp_result"][0]
    assert "长江电力" in md and "## 2. 关键财务指标" in md