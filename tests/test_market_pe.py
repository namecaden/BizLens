"""v1.15.0 全 A 市场市盈率测试: 巨潮聚合 / 仓储 / 同步管线 / 图表 / 总览页 σ 信号.

测试用例设计方法 (gen_unitest): BVA 边界值 / EP 等价类 / RB 需求 / EG 错误猜测.
不依赖网络: 聚合用合成 DataFrame, 同步用 FakeSource, UI 用 AppTest + 种子库.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from bizlens.charts.modules import _BAND_GROUP_LABELS, market_pe_figure
from bizlens.pipeline import month_end_trade_dates, sync_market_pe
from bizlens.sources.akshare_source import aggregate_market_pe
from bizlens.storage.db import make_engine
from bizlens.storage.repository import Repository
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


def _cninfo_frame() -> pd.DataFrame:
    """合成巨潮行业市盈率: 一级行 (应被忽略) + 二级行含 J66 银行."""
    return pd.DataFrame([
        # 一级行业行 (聚合必须只用二级行, 否则双重计算)
        {"行业层级": 1.0, "行业编码": "J", "行业名称": "金融业",
         "总市值-静态": 1700.0, "净利润-静态": 200.0, "纳入计算公司数量": 100},
        {"行业层级": 2.0, "行业编码": "J66", "行业名称": "货币金融服务",
         "总市值-静态": 1200.0, "净利润-静态": 160.0, "纳入计算公司数量": 45},
        {"行业层级": 2.0, "行业编码": "J67", "行业名称": "资本市场服务",
         "总市值-静态": 300.0, "净利润-静态": 20.0, "纳入计算公司数量": 50},
        {"行业层级": 2.0, "行业编码": "A01", "行业名称": "农业",
         "总市值-静态": 200.0, "净利润-静态": 20.0, "纳入计算公司数量": 30},
    ])


# ----------------------------------------------------------------------
# 聚合纯函数
# ----------------------------------------------------------------------
def test_aggregate_market_pe_dual_caliber_EP():
    """Function: aggregate_market_pe(df, date)
    Purpose: 二级行业聚合双口径 (含/剔除银行), 一级行不参与
    Input: 合成巨潮表 (J66 银行 1200/160, 其余 500/40)
    Generate test cases method: EP
    Expected value: pe_all=1700/200=8.5, pe_ex_bank=500/40=12.5, n=125/80
    """
    row = aggregate_market_pe(_cninfo_frame(), "2026-12-18")
    assert row is not None
    assert row["date"] == "2026-12-18"
    assert row["pe_all"] == pytest.approx(8.5)
    assert row["pe_ex_bank"] == pytest.approx(12.5)
    assert row["n_all"] == 125
    assert row["n_ex_bank"] == 80


def test_aggregate_market_pe_empty_and_zero_BVA():
    """Function: aggregate_market_pe
    Purpose: 空表/仅一级行/净利润非正 → None (非交易日守卫)
    Input: 空 DataFrame / 仅一级行 / 净利润全 0
    Generate test cases method: BVA
    Expected value: 均返回 None
    """
    assert aggregate_market_pe(pd.DataFrame(), "2026-12-18") is None
    lv1_only = _cninfo_frame().iloc[[0]]
    assert aggregate_market_pe(lv1_only, "2026-12-18") is None
    zero = _cninfo_frame()
    zero["净利润-静态"] = 0.0
    assert aggregate_market_pe(zero, "2026-12-18") is None


def test_aggregate_market_pe_no_bank_and_nan_EG():
    """Function: aggregate_market_pe
    Purpose: 无银行行时双口径相等; NaN 市值/净利润按 0 处理不崩
    Input: 去掉 J66 行; 另造一行 NaN
    Generate test cases method: EG
    Expected value: pe_ex_bank == pe_all; NaN 行不污染合计
    """
    df = _cninfo_frame()
    no_bank = df[df["行业编码"] != "J66"]
    row = aggregate_market_pe(no_bank, "2026-12-18")
    assert row["pe_ex_bank"] == pytest.approx(row["pe_all"])
    assert row["n_ex_bank"] == row["n_all"] == 80
    # NaN 行: 农业市值/净利润缺失 → 按 0 计, 银行口径不变
    nan_df = df.copy()
    nan_df.loc[nan_df["行业编码"] == "A01", ["总市值-静态", "净利润-静态"]] = float("nan")
    row2 = aggregate_market_pe(nan_df, "2026-12-18")
    assert row2["pe_all"] == pytest.approx(1500.0 / 180.0)


# ----------------------------------------------------------------------
# 仓储
# ----------------------------------------------------------------------
def test_market_pe_upsert_and_query(repo):
    """Function: Repository.market_pe_upsert / market_pe_rows / market_pe_last_date
    Purpose: 按日期 upsert (新增/更新计数), 批内去重最后一条为准, 升序返回
    Input: 两批数据含重复日期
    Generate test cases method: RB
    Expected value: (2,0) → (1,1); rows 升序; last_date 最大
    """
    assert repo.market_pe_rows() == []
    assert repo.market_pe_last_date() is None
    added, updated = repo.market_pe_upsert([
        {"date": "2024-01-31", "pe_all": 15.0, "pe_ex_bank": 20.0},
        {"date": "2023-12-29", "pe_all": 14.0, "pe_ex_bank": 19.0},
        {"date": "2024-01-31", "pe_all": 15.5, "pe_ex_bank": 20.5},  # 批内重复
    ])
    assert (added, updated) == (2, 0)
    added, updated = repo.market_pe_upsert([
        {"date": "2024-01-31", "pe_all": 16.0, "pe_ex_bank": 21.0},
        {"date": "2024-02-29", "pe_all": 16.5, "pe_ex_bank": 21.5},
    ])
    assert (added, updated) == (1, 1)
    rows = repo.market_pe_rows()
    assert [r["date"] for r in rows] == ["2023-12-29", "2024-01-31", "2024-02-29"]
    assert rows[1]["pe_all"] == 16.0
    assert repo.market_pe_last_date() == "2024-02-29"
    assert repo.summary()["counts"]["market_pe"] == 3


# ----------------------------------------------------------------------
# 同步管线 (FakeSource, 冻结 today=2024-03-15)
# ----------------------------------------------------------------------
_CALENDAR = [
    "2023-06-30", "2023-07-31", "2023-08-31", "2023-09-28", "2023-10-31",
    "2023-11-30", "2023-12-29", "2024-01-31", "2024-02-29",
    "2024-03-01", "2024-03-08", "2024-03-15",
]


@pytest.fixture
def frozen_today(monkeypatch):
    monkeypatch.setattr(
        "bizlens.pipeline.pd.Timestamp.today",
        staticmethod(lambda: pd.Timestamp("2024-03-15")),
    )


def _fake_pe_source(fake_source, skip=()):
    fake_source.calendar = list(_CALENDAR)
    fake_source.pe_by_date = {
        d: {"date": d, "pe_all": 15.0 + i, "pe_ex_bank": 20.0 + i,
            "n_all": 4000, "n_ex_bank": 3955}
        for i, d in enumerate(_CALENDAR) if d not in skip
    }
    return fake_source


def test_month_end_trade_dates_BVA():
    """Function: month_end_trade_dates(calendar, start, end)
    Purpose: 每月最后交易日采样, 起止边界包含
    Input: 跨 3 个月日历 + 边界日期
    Generate test cases method: BVA
    Expected value: 每月取最大交易日; start/end 当天可入选
    """
    cal = ["2023-06-01", "2023-06-30", "2023-07-03", "2023-07-31", "2023-08-01"]
    assert month_end_trade_dates(cal, "2023-06-01", "2023-07-31") == ["2023-06-30", "2023-07-31"]
    assert month_end_trade_dates(cal, "2023-06-30", "2023-06-30") == ["2023-06-30"]
    assert month_end_trade_dates(cal, "2024-01-01", "2024-12-31") == []


def test_sync_market_pe_first_backfill(repo, fake_source, frozen_today):
    """Function: sync_market_pe(repo, source)
    Purpose: 首次同步 = 2023-06 起月末采样 + 当月逐日; 无数据日跳过; 日志 MARKET
    Input: 12 交易日日历, 其中 2023-08-31 无数据
    Generate test cases method: RB
    Expected value: 查询 12 日期, 入库 11 行, fetch_log success
    """
    source = _fake_pe_source(fake_source, skip=("2023-08-31",))
    progress: list[str] = []
    added, updated = sync_market_pe(repo, source, progress=progress.append)
    assert (added, updated) == (11, 0)
    queried = [c[1] for c in source.calls if c[0] == "market_pe"]
    # 月末采样 9 个 (2023-06..2024-02) + 当月 3 个逐日
    assert queried == [
        "2023-06-30", "2023-07-31", "2023-08-31", "2023-09-28", "2023-10-31",
        "2023-11-30", "2023-12-29", "2024-01-31", "2024-02-29",
        "2024-03-01", "2024-03-08", "2024-03-15",
    ]
    assert len(progress) == 12
    log = repo.fetch_log_recent(1)[0]
    assert (log.code, log.data_type, log.status) == ("MARKET", "market_pe", "success")
    assert log.rows_added == 11


def test_sync_market_pe_incremental(repo, fake_source, frozen_today):
    """Function: sync_market_pe
    Purpose: 已有数据时只查 last_date 之后的交易日 (增量)
    Input: 库内最新 2024-03-08
    Generate test cases method: RB
    Expected value: 仅查询 2024-03-15, 新增 1
    """
    repo.market_pe_upsert([{"date": "2024-03-08", "pe_all": 15.0, "pe_ex_bank": 20.0}])
    source = _fake_pe_source(fake_source)
    added, updated = sync_market_pe(repo, source)
    assert (added, updated) == (1, 0)
    queried = [c[1] for c in source.calls if c[0] == "market_pe"]
    assert queried == ["2024-03-15"]


def test_sync_market_pe_up_to_date(repo, fake_source, frozen_today):
    """Function: sync_market_pe
    Purpose: 数据已是最新 → 零查询零入库, 仍记 success
    Input: 库内最新 = today
    Generate test cases method: BVA
    Expected value: (0,0), 无 market_pe 调用
    """
    repo.market_pe_upsert([{"date": "2024-03-15", "pe_all": 15.0, "pe_ex_bank": 20.0}])
    source = _fake_pe_source(fake_source)
    assert sync_market_pe(repo, source) == (0, 0)
    assert not any(c[0] == "market_pe" for c in source.calls)
    assert repo.fetch_log_recent(1)[0].status == "success"


def test_sync_market_pe_failure_logged(repo, fake_source, frozen_today):
    """Function: sync_market_pe
    Purpose: 网络失败 → 记 failed 日志后抛出 (不静默)
    Input: fail=True 假数据源
    Generate test cases method: EG
    Expected value: ConnectionError 上抛, fetch_log failed
    """
    fake_source.fail = True
    with pytest.raises(ConnectionError):
        sync_market_pe(repo, fake_source)
    log = repo.fetch_log_recent(1)[0]
    assert (log.code, log.status) == ("MARKET", "failed")


# ----------------------------------------------------------------------
# 图表
# ----------------------------------------------------------------------
def _market_frame(n=10) -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    return pd.DataFrame(
        {"pe_all": [15.0 + i for i in range(n)],
         "pe_ex_bank": [20.0 + i for i in range(n)]},
        index=idx,
    )


def test_market_pe_figure_bands_RB():
    """Function: market_pe_figure(df, exclude_bank)
    Purpose: 主线 + 均值/±1σ 三条参考线; 剔银行口径切换数据列
    Input: 10 点双口径序列
    Generate test cases method: RB
    Expected value: 1 trace + 3 shapes + 3 annotations; y 值随口径切换
    """
    df = _market_frame()
    fig = market_pe_figure(df)
    assert len(fig.data) == 1
    assert fig.data[0].name == "全A加权PE"
    assert list(fig.data[0].y) == list(df["pe_all"])
    assert len(fig.layout.shapes) == 3
    assert len(fig.layout.annotations) == 3
    fig2 = market_pe_figure(df, exclude_bank=True)
    assert fig2.data[0].name == "全A加权PE(剔银行)"
    assert list(fig2.data[0].y) == list(df["pe_ex_bank"])


def test_market_pe_figure_single_point_BVA():
    """Function: market_pe_figure
    Purpose: 单点序列 σ=0 → 只画均值线 (不画 ±1σ 重合线)
    Input: 1 点
    Generate test cases method: BVA
    Expected value: 1 shape (均值)
    """
    fig = market_pe_figure(_market_frame(n=1))
    assert len(fig.layout.shapes) == 1


def test_market_pe_figure_empty_EG():
    """Function: market_pe_figure
    Purpose: 空表/全 NaN 列 → ValueError (UI 层转警告)
    Input: 空 DataFrame; pe_ex_bank 全 NaN
    Generate test cases method: EG
    Expected value: 抛 ValueError
    """
    with pytest.raises(ValueError):
        market_pe_figure(pd.DataFrame(columns=["pe_all", "pe_ex_bank"]))
    df = _market_frame()
    df["pe_ex_bank"] = float("nan")
    with pytest.raises(ValueError):
        market_pe_figure(df, exclude_bank=True)


# ----------------------------------------------------------------------
# 总览页 UI (σ 信号 + 市场温度计)
# ----------------------------------------------------------------------
def _seed(ui_env, with_market=True):
    from bizlens.config import load_settings
    from bizlens.ui.common import init_db

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_quotes("600900", [
        {"trade_date": f"2024-01-{j + 2:02d}", "close": 20.0 + j,
         "pe_ttm": 10.0 + j * 0.5, "pb": 2.0, "dv_ratio": 3.0, "total_mv": 5e11}
        for j in range(10)
    ])
    if with_market:
        repo.market_pe_upsert([
            {"date": d, "pe_all": 15.0 + i, "pe_ex_bank": 20.0 + i}
            for i, d in enumerate(["2023-12-29", "2024-01-31", "2024-02-29"])
        ])
    return repo


def _market_fig(at):
    """AppTest PlotlyChart.value 不反序列化 figure, 从 proto.spec JSON 取."""
    import json

    charts = at.get("plotly_chart")
    assert len(charts) == 1
    return json.loads(charts[0].proto.spec)


def test_overview_market_chart_and_toggle(ui_env):
    """Function: page_overview._market_pe_section
    Purpose: 市场图落地 + 剔除银行开关切换口径
    Input: 种子库含 3 点市场数据
    Generate test cases method: RB
    Expected value: plotly_chart 存在; toggle 默认关; 开启后 trace 换剔银行列
    """
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    fig = _market_fig(at)
    assert fig["data"][0]["name"] == "全A加权PE"
    assert at.toggle(key="ov_ex_bank").value is False
    at.toggle(key="ov_ex_bank").set_value(True).run()
    assert not at.exception
    assert _market_fig(at)["data"][0]["name"] == "全A加权PE(剔银行)"


def test_overview_market_empty_state_sync(ui_env, monkeypatch):
    """Function: page_overview._market_pe_section
    Purpose: 无市场数据 → 引导信息 + 同步按钮 (点击走管线, 不触网)
    Input: 种子库无 market_pe 行; 打桩 _run_market_sync
    Generate test cases method: EG
    Expected value: info 提示; 按钮点击调用桩
    """
    _seed(ui_env, with_market=False)
    calls = []
    monkeypatch.setattr(
        "bizlens.ui.page_overview._run_market_sync", lambda repo: calls.append(1),
    )
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("暂无市场市盈率数据" in m.value for m in at.info)
    at.button(key="ov_sync_market").click().run()
    assert not at.exception
    assert calls == [1]


def test_overview_market_ex_bank_all_nan_warns(ui_env):
    """Function: page_overview._market_pe_section
    Purpose: 剔银行口径全缺失 → 警告兜底而非异常
    Input: pe_ex_bank 全 None
    Generate test cases method: EG
    Expected value: 开启开关后出 warning, 无 exception
    """
    repo = _seed(ui_env, with_market=False)
    repo.market_pe_upsert([
        {"date": "2024-01-31", "pe_all": 15.0, "pe_ex_bank": None},
    ])
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.toggle(key="ov_ex_bank").set_value(True).run()
    assert not at.exception
    assert any("无市场市盈率数据" in m.value for m in at.warning)


def test_signal_word_sigma_boundaries_BVA():
    """Function: page_overview._signal_word(z)
    Purpose: ±1σ 阈值边界判定 (等于阈值算中位)
    Input: None / −1.01 / −1 / 0 / +1 / +1.01
    Generate test cases method: BVA
    Expected value: — / 低位 / 中位 / 中位 / 中位 / 高位
    """
    from bizlens.ui.page_overview import _signal_word

    assert _signal_word(None) == "—"
    assert _signal_word(-1.01) == "低位"
    assert _signal_word(-1.0) == "中位"
    assert _signal_word(0.0) == "中位"
    assert _signal_word(1.0) == "中位"
    assert _signal_word(1.01) == "高位"


def test_band_group_label_terminology_RB():
    """Function: _BAND_GROUP_LABELS
    Purpose: v1.15.0 术语: 「方差线」全站改「标准差线」
    Input: sigma 组标签
    Generate test cases method: RB
    Expected value: 含「标准差」不含「方差」
    """
    assert "标准差" in _BAND_GROUP_LABELS["sigma"]
    assert "方差" not in _BAND_GROUP_LABELS["sigma"]


def test_overview_market_section_survives_page_switch(ui_env):
    """Function: app 切页清理
    Purpose: ov_ex_bank 会话态切页清理 (ov_ 前缀), 回来默认关
    Input: 开启开关 → 切数据管理 → 回总览
    Generate test cases method: RB
    Expected value: 无异常; 开关复位 False
    """
    _seed(ui_env)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.toggle(key="ov_ex_bank").set_value(True).run()
    goto_page(at, "📦 数据管理")
    assert not at.exception
    goto_page(at, "🏠 总览")
    assert not at.exception
    assert at.toggle(key="ov_ex_bank").value is False