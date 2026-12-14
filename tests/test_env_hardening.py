"""批次1 (M5.1) 环境加固与关键 Bug 测试: ENV-2/3/4 · UI-7 epoch · UI-8 切页清理."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bizlens.cli.main import app
from bizlens.storage.db import ensure_writable_tempdir, make_engine

runner = CliRunner()
APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


# ---------------------------------------------------------------- ENV-2 临时目录

def test_temp_store_memory_pragma(engine):
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA temp_store").scalar() == 2  # MEMORY


def test_tempdir_fallback_when_unwritable(tmp_path, monkeypatch):
    bad = tmp_path / "not_a_dir"
    bad.write_text("x")  # 文件冒充目录 → 探测必失败
    monkeypatch.setattr(tempfile, "tempdir", str(bad))
    for var in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(var, str(bad))
    ok = ensure_writable_tempdir(tmp_path / "data")
    assert ok == str(tmp_path / "data" / "tmp")
    assert tempfile.gettempdir() == ok
    assert Path(ok).is_dir()


def test_tempdir_both_unwritable_returns_none(tmp_path, monkeypatch):
    bad = tmp_path / "not_a_dir"
    bad.write_text("x")
    monkeypatch.setattr(tempfile, "tempdir", str(bad))
    assert ensure_writable_tempdir(bad / "sub") is None


def test_make_engine_auto_fallback(tmp_path, monkeypatch):
    bad = tmp_path / "not_a_dir"
    bad.write_text("x")
    monkeypatch.setattr(tempfile, "tempdir", str(bad))
    for var in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(var, str(bad))
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    eng = make_engine(f"sqlite:///{data_dir / 'x.db'}")
    assert tempfile.gettempdir() == str(data_dir / "tmp")
    eng.dispose()


def test_sync_preflight_clear_message(cli_env, monkeypatch):
    monkeypatch.setattr("bizlens.cli.main.ensure_writable_tempdir", lambda fallback: None)
    result = runner.invoke(app, ["sync"])
    assert result.exit_code == 1
    assert "临时目录不可写" in result.output
    assert "set TEMP=" in result.output


# ---------------------------------------------------------------- ENV-4 GBK 控制台

def test_reconfigure_stdio_gbk_emoji():
    from bizlens.cli.main import _reconfigure_stdio

    stream = io.TextIOWrapper(io.BytesIO(), encoding="gbk")
    with pytest.raises(UnicodeEncodeError):
        stream.write("✅")
    _reconfigure_stdio(stream)
    stream.write("✅ 数据库已就绪")  # errors=replace 不再崩溃


def test_reconfigure_stdio_unsupported_stream():
    from bizlens.cli.main import _reconfigure_stdio

    _reconfigure_stdio(object())  # 无 reconfigure 属性 → 静默跳过


# ---------------------------------------------------------------- ENV-3 akshare 新旧名

def _value_em_df():
    import pandas as pd

    return pd.DataFrame({
        "数据日期": ["2024-07-10"], "当日收盘价": [20.0],
        "PE(静)": [15.0], "PE(TTM)": [14.0], "市净率": [2.0], "总市值": [5e11],
    })


def _hist_df():
    import pandas as pd

    return pd.DataFrame({
        "日期": ["2024-07-10"], "开盘": [20.1], "收盘": [20.0],
        "最高": [20.3], "最低": [19.9],
        "成交量": [12000], "成交额": [2.4e8], "换手率": [0.6],
    })


def test_hist_new_name_compat(monkeypatch):
    """akshare 1.20+ 仅有 stock_zh_a_hist_em 时量价补充仍成功."""
    from bizlens.sources.akshare_source import AkshareSource

    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_value_em", lambda symbol: _value_em_df())
    monkeypatch.delattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist", raising=False)
    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist_em",
                        lambda **kw: _hist_df(), raising=False)
    src = AkshareSource(interval=0, retries=0)
    rows = src.quotes("600900")
    assert rows[0]["volume"] == 12000
    assert src.pop_notes() == []


def test_hist_both_names_missing_not_blocking(monkeypatch):
    from bizlens.sources.akshare_source import AkshareSource

    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_value_em", lambda symbol: _value_em_df())
    monkeypatch.delattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist", raising=False)
    monkeypatch.delattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist_em", raising=False)
    src = AkshareSource(interval=0, retries=0)
    rows = src.quotes("600900")
    assert len(rows) == 1  # 主数据不受影响
    notes = src.pop_notes()
    assert len(notes) == 1 and "量价补充失败" in notes[0]


# ---------------------------------------------------------------- UI-7 epoch 隔离

def _seed(ui_env):
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db
    from bizlens.config import load_settings

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-01-02", "close": 20.0, "pe_ttm": 15.0, "total_mv": 5e11},
        {"trade_date": "2024-01-05", "close": 21.0, "pe_ttm": 15.5, "total_mv": 5.1e11},
    ])
    return repo


def test_slot_close_and_switch_take_effect(ui_env):
    """UI-7: 关闭槽位/换模板即时生效, epoch 递增隔离旧 widget 状态."""
    from streamlit.testing.v1 import AppTest

    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": "市场表现", "config": {"range": "all", "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    # 换模板 → 配置立即替换为新模板
    at.selectbox(key="ws_0_e0_switch").set_value("PE估值分析").run()
    assert not at.exception
    slot = at.session_state["ws_slots"][0]
    assert slot["preset"] == "PE估值分析"
    assert slot["config"]["module"] == "pe_valuation"
    assert at.session_state["ws_epochs"][0] == 1
    # 关闭 → 槽位清空, epoch 再递增 (旧 bands/switch 状态不会污染下次加载)
    at.button(key="ws_close_0").click().run()
    assert not at.exception
    assert at.session_state["ws_slots"][0] is None
    assert at.session_state["ws_epochs"][0] == 2
    # 重新加载模板 → 新 epoch key, 默认配置干净
    at.selectbox(key="ws_add_0").set_value("市场表现").run()
    assert not at.exception
    slot = at.session_state["ws_slots"][0]
    assert slot["preset"] == "市场表现"
    assert {sp["name"] for sp in slot["config"]["series"]} == {"close", "total_mv"}


# ---------------------------------------------------------------- UI-8 切页清理

def test_page_switch_cleans_widget_state(ui_env):
    """UI-8: 切页清理上页 widget key, 布局数据保留, 来回切换无异常."""
    from streamlit.testing.v1 import AppTest

    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "series": [
            {"category": "quotes", "name": "close", "freq": "D"}]}},
        None, None, None,
    ]
    at.run()
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    assert "ws_0_e0_sel_quotes" in at.session_state or at.session_state["ws_slots"][0]
    # 切到数据管理 → 工作台 widget 状态被清理, 布局保留
    at.sidebar.radio[0].set_value("📦 数据管理").run()
    assert not at.exception
    assert at.title[0].value == "📦 数据管理"
    assert "ws_0_e0_sel_quotes" not in at.session_state
    assert at.session_state["ws_slots"][0] is not None  # 布局跨页保留
    # 切回工作台 → 正常重建, 无残留异常
    at.sidebar.radio[0].set_value("📈 分析工作台").run()
    assert not at.exception
    assert at.session_state["ws_slots"][0]["config"]["series"][0]["name"] == "close"