"""M4 收尾测试: 股息率/量价补齐 · 归母年化ROE · 金融提示 · export · ui 自动浏览器."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from bizlens.cli.main import app
from bizlens.sources.akshare_source import AkshareSource, dividend_events, dv_ttm_series
from tests.conftest import FakeSource
from tests.helpers import goto_page

runner = CliRunner()


# ---------------------------------------------------------------- 股息率纯函数

def _fhps_df():
    return pd.DataFrame({
        "报告期": ["2023-12-31", "2024-06-30", "2024-12-31", "2025-12-31"],
        "现金分红-现金分红比例": [10.0, 4.0, 12.0, 99.0],  # 每10股派息
        "除权除息日": ["2024-07-10", "2025-01-15", "2025-07-10", None],
        "方案进度": ["实施分配", "实施分配", "实施分配", "董事会决议通过"],
    })


def test_dividend_events_filter():
    events = dividend_events(_fhps_df())
    assert len(events) == 3  # 未实施 (无除息日) 被过滤
    assert events[0] == (pd.Timestamp("2024-07-10"), 1.0)  # 10派10 → 每股1元
    assert events[1][1] == pytest.approx(0.4)


def test_dv_ttm_single_dividend():
    closes = pd.Series(
        [20.0] * 3,
        index=pd.to_datetime(["2024-07-09", "2024-07-10", "2025-07-11"]),
    )
    events = [(pd.Timestamp("2024-07-10"), 1.0)]
    dv = dv_ttm_series(closes, events)
    assert dv.iloc[0] == pytest.approx(0.0)  # 除息前
    assert dv.iloc[1] == pytest.approx(5.0)  # 1/20 = 5%
    assert dv.iloc[2] == pytest.approx(0.0)  # 超过365天滚出窗口


def test_dv_ttm_multiple_dividends_accumulate():
    """一年多次分红 (中期+年度) 在窗口内累加."""
    closes = pd.Series([25.0], index=pd.to_datetime(["2025-07-10"]))
    events = [
        (pd.Timestamp("2025-01-15"), 0.4),
        (pd.Timestamp("2025-07-10"), 1.2),
    ]
    dv = dv_ttm_series(closes, events)
    assert dv.iloc[0] == pytest.approx(1.6 / 25.0 * 100.0)


def test_dv_ttm_no_events_zero():
    closes = pd.Series([20.0], index=pd.to_datetime(["2024-07-10"]))
    assert dv_ttm_series(closes, []).iloc[0] == 0.0
    assert dv_ttm_series(pd.Series(dtype=float), []).empty


# ---------------------------------------------------------------- 适配器补数

def _value_em_df():
    return pd.DataFrame({
        "数据日期": ["2024-07-09", "2024-07-10"],
        "当日收盘价": [20.0, 20.0],
        "PE(静)": [15.0, 15.0], "PE(TTM)": [14.0, 14.0],
        "市净率": [2.0, 2.0], "总市值": [5e11, 5e11],
    })


def _hist_df():
    return pd.DataFrame({
        "日期": ["2024-07-09", "2024-07-10"],
        "开盘": [19.5, 20.1], "收盘": [20.0, 20.0],
        "最高": [20.2, 20.3], "最低": [19.4, 19.9],
        "成交量": [10000, 12000], "成交额": [2e8, 2.4e8], "换手率": [0.5, 0.6],
    })


@pytest.fixture
def patched_ak(monkeypatch):
    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_value_em", lambda symbol: _value_em_df())
    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist",
                        lambda **kw: _hist_df())
    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_fhps_detail_em",
                        lambda symbol: _fhps_df())


def test_quotes_supplements(patched_ak):
    src = AkshareSource(interval=0, retries=0)
    rows = src.quotes("600900")
    assert len(rows) == 2
    r = rows[1]  # 2024-07-10 除息日
    assert r["open"] == 20.1 and r["volume"] == 12000 and r["turnover_rate"] == 0.6
    assert r["dv_ratio"] == pytest.approx(5.0)  # 每股1元 / 20元
    assert rows[0]["dv_ratio"] == pytest.approx(0.0)
    assert src.pop_notes() == []


def test_quotes_supplement_failure_not_blocking(monkeypatch, patched_ak):
    def boom(**kw):
        raise ConnectionError("hist down")

    monkeypatch.setattr("bizlens.sources.akshare_source.ak.stock_zh_a_hist", boom)
    src = AkshareSource(interval=0, retries=0)
    rows = src.quotes("600900")
    assert len(rows) == 2  # 主数据不受影响
    assert rows[0]["volume"] is None
    assert rows[1]["dv_ratio"] == pytest.approx(5.0)  # 分红补充仍成功
    notes = src.pop_notes()
    assert len(notes) == 1 and "量价补充失败" in notes[0]
    assert src.pop_notes() == []  # 取后清空


def test_pipeline_logs_supplement_notes(repo, monkeypatch):
    from bizlens.pipeline import fetch_and_store

    class NotedSource(FakeSource):
        def pop_notes(self):
            return ["股息率补充失败: fake"]

    fetch_and_store(repo, NotedSource(), "600900", "quotes")
    log = repo.fetch_log_recent(1)[0]
    assert log.status == "success"
    assert "股息率补充失败" in log.message


# ---------------------------------------------------------------- 迁移与取数

def test_migration_0003_to_0004(tmp_path):
    from alembic import command

    from bizlens.storage.db import make_engine
    from bizlens.storage.migrate import _alembic_config, current_revision, ensure_schema, head_revision
    from bizlens.storage.repository import Repository

    db_url = f"sqlite:///{tmp_path / 'old.db'}"
    command.upgrade(_alembic_config(db_url), "0003")
    assert current_revision(db_url) == "0003"
    ensure_schema(db_url)
    assert current_revision(db_url) == head_revision()
    repo = Repository(make_engine(db_url))
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-07-10", "close": 20.0, "dv_ratio": 5.0,
         "volume": 12000, "amount": 2.4e8, "turnover_rate": 0.6,
         "open": 20.1, "high": 20.3, "low": 19.9},
    ])
    from bizlens.series.access import get_series

    assert get_series(repo, "600900", "quotes", "volume").iloc[0] == 12000
    assert get_series(repo, "600900", "quotes", "dv_ratio").iloc[0] == 5.0
    assert get_series(repo, "600900", "quotes", "turnover_rate").iloc[0] == 0.6
    repo.engine.dispose()


# ---------------------------------------------------------------- 年化 ROE

def test_roe_parent_annual(stocked_repo):
    from bizlens.metrics import compute_series

    s = compute_series(stocked_repo, "600900", "roe_parent_annual")
    assert len(s) == 8
    # 2023Q1: 归母 100*0.18=18, 年化×4=72, /380 → 18.95%
    assert s[pd.Timestamp("2023-03-31")] == pytest.approx(18 * 4 / 380 * 100)
    # 2023 年报: 130*0.18=23.4, ×1 /380
    assert s[pd.Timestamp("2023-12-31")] == pytest.approx(23.4 / 380 * 100)
    # 中报×2, Q3×4/3
    assert s[pd.Timestamp("2023-06-30")] == pytest.approx(19.8 * 2 / 380 * 100)
    assert s[pd.Timestamp("2023-09-30")] == pytest.approx(21.6 * 4 / 3 / 380 * 100)


# ---------------------------------------------------------------- 金融提示

def test_valuation_hint(stocked_repo):
    from bizlens.ui.common import valuation_hint

    assert valuation_hint(stocked_repo, "600900") is None  # 电力
    stocked_repo.stock_upsert("600036", name="招商银行", industry="")
    assert "PB" in valuation_hint(stocked_repo, "600036")  # 名称兜底
    stocked_repo.stock_upsert("601318", name="中国平安", industry="保险")
    assert "PB" in valuation_hint(stocked_repo, "601318")  # 行业优先
    stocked_repo.stock_upsert("600030", name="中信证券", industry="证券")
    assert valuation_hint(stocked_repo, "600030") is not None
    assert valuation_hint(stocked_repo, "999999") is None  # 未知公司


# ---------------------------------------------------------------- export CLI

@pytest.fixture
def mock_source(monkeypatch):
    source = FakeSource()
    monkeypatch.setattr("bizlens.cli.main.get_source", lambda settings: source)
    return source


def test_export_snapshot(cli_env, mock_source):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["add", "600900"])
    runner.invoke(app, ["sync"])
    result = runner.invoke(app, ["export"])
    assert result.exit_code == 0, result.output
    assert "快照已导出" in result.output
    snaps = list((cli_env / "data" / "export").glob("bizlens_*.db"))
    assert len(snaps) == 1
    # 快照可独立打开且数据一致
    conn = sqlite3.connect(snaps[0])
    n_quotes = conn.execute("SELECT COUNT(*) FROM market_quotes").fetchone()[0]
    n_presets = conn.execute("SELECT COUNT(*) FROM chart_presets").fetchone()[0]
    conn.close()
    from bizlens.charts.presets import BUILTIN_PRESETS

    assert n_quotes == 2 and n_presets == len(BUILTIN_PRESETS)


def test_export_csv_and_custom_dest(cli_env, mock_source):
    runner.invoke(app, ["init"])
    runner.invoke(app, ["add", "600900"])
    runner.invoke(app, ["sync"])
    dest = cli_env / "snap" / "my.db"
    result = runner.invoke(app, ["export", "--dest", str(dest), "--csv"])
    assert result.exit_code == 0, result.output
    assert dest.exists()
    csv_dir = dest.with_suffix("")
    for table in ("financial_items", "market_quotes", "business_segments"):
        assert (csv_dir / f"{table}.csv").exists()
    df = pd.read_csv(csv_dir / "market_quotes.csv")
    assert len(df) == 2


def test_export_no_db(cli_env):
    result = runner.invoke(app, ["export"])
    assert result.exit_code == 1
    assert "bizlens init" in result.output


# ---------------------------------------------------------------- ui 自动浏览器

def test_ui_opens_browser(cli_env, monkeypatch):
    calls = {}

    class FakeTimer:
        def __init__(self, delay, func, args=()):
            calls["timer"] = (delay, args)
            self.daemon = False

        def start(self):
            calls["started"] = True

    monkeypatch.setattr("threading.Timer", FakeTimer)
    monkeypatch.setattr(
        "subprocess.call",
        lambda cmd, env=None, cwd=None: calls.update(cmd=cmd, cwd=cwd) or 0,
    )
    result = runner.invoke(app, ["ui"])
    assert result.exit_code == 0, result.output
    assert calls["timer"][1] == ("http://localhost:8501",)
    assert calls["started"] is True
    assert "streamlit" in " ".join(calls["cmd"])
    assert "自动打开浏览器" in result.output
    # v1.12: cwd=项目根, 保证 .streamlit/config.toml 主题被加载
    from pathlib import Path

    root = Path(calls["cwd"])
    assert (root / ".streamlit" / "config.toml").exists()


# ---------------------------------------------------------------- UI 冒烟

def test_workspace_bank_hint(ui_env):
    from streamlit.testing.v1 import AppTest

    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    from bizlens.config import load_settings

    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600036", name="招商银行", industry="")
    repo.watchlist_add("600036")
    repo.upsert_quotes("600036", [
        {"trade_date": "2024-01-02", "close": 30.0, "pb": 0.9, "dv_ratio": 5.0},
    ])
    app_path = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception
    assert any("PB" in info.value for info in at.info)  # 银行估值提示


def test_workspace_quote_new_fields(ui_env):
    from streamlit.testing.v1 import AppTest

    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    from bizlens.config import load_settings

    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_quotes("600900", [
        {"trade_date": "2024-01-02", "close": 20.0, "dv_ratio": 3.5, "volume": 10000},
        {"trade_date": "2024-01-03", "close": 20.5, "dv_ratio": 3.4, "volume": 12000},
    ])
    app_path = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=30)
    at.session_state["ws_slots"] = [
        {"preset": None, "config": {"range": "all", "normalize": False, "series": [
            {"category": "quotes", "name": "dv_ratio", "freq": "D", "axis": "left", "style": "line"},
            {"category": "quotes", "name": "volume", "freq": "D", "axis": "right", "style": "bar"},
        ]}},
        None, None, None,
    ]
    at.run()
    goto_page(at, "📈 分析工作台")
    assert not at.exception  # 股息率+成交量自由叠图可渲染