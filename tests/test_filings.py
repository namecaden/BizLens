"""财报原件模块测试: 标题解析 / 摘要过滤 / PDF 直链 / 下载缓存 / 仓储 / 增量管线 / UI."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from bizlens import filings as fl
from bizlens.pipeline import DATA_TYPES, fetch_and_store
from tests.conftest import FakeSource
from tests.helpers import goto_page

APP = str(Path(__file__).resolve().parent.parent / "bizlens" / "ui" / "app.py")


# ---------------------------------------------------------------- 标题解析

@pytest.mark.parametrize("title,rtype,expected", [
    ("招商银行2023年度报告", "annual", "2023-12-31"),
    ("长江电力2024年半年度报告", "interim", "2024-06-30"),
    ("贵州茅台2024年第一季度报告", "q1", "2024-03-31"),
    ("工商银行2025年第三季度报告", "q3", "2025-09-30"),
    ("2023 年度报告 (更新后)", "annual", "2023-12-31"),
    ("关于回购股份的公告", "annual", None),  # 无年份 → 无法解析
])
def test_parse_filing_period(title, rtype, expected):
    assert fl.parse_filing_period(title, rtype) == expected


@pytest.mark.parametrize("title,full", [
    ("招商银行2023年度报告", True),
    ("招商银行2023年度报告摘要", False),
    ("2023 Annual Report (英文版)", False),
    ("2023年度报告(已取消)", False),
])
def test_is_full_report(title, full):
    assert fl.is_full_report(title) is full


def test_pdf_url_from_detail_date_string():
    url = ("http://www.cninfo.com.cn/new/disclosure/detail?stockCode=600036"
           "&announcementId=1219403503&orgId=gssh0600036&announcementTime=2024-03-26")
    aid, pdf = fl.pdf_url_from_detail(url)
    assert aid == "1219403503"
    assert pdf == "http://static.cninfo.com.cn/finalpage/2024-03-26/1219403503.PDF"


def test_pdf_url_from_detail_ms_timestamp():
    ts = int(pd.Timestamp("2024-03-26").timestamp() * 1000)
    url = f"http://www.cninfo.com.cn/new/disclosure/detail?announcementId=42&announcementTime={ts}"
    aid, pdf = fl.pdf_url_from_detail(url)
    assert aid == "42"
    assert pdf.startswith("http://static.cninfo.com.cn/finalpage/")
    assert pdf.endswith("/42.PDF")


# ---------------------------------------------------------------- 下载缓存

class _FakeResponse:
    def __init__(self, chunks, ctype="application/pdf", status_ok=True):
        self._chunks = chunks
        self.headers = {"Content-Type": ctype}
        self._ok = status_ok

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if not self._ok:
            raise ConnectionError("404")

    def iter_content(self, chunk_size):
        return iter(self._chunks)


def test_download_pdf_atomic(tmp_path, monkeypatch):
    dest = tmp_path / "reports" / "600900" / "2023-12-31_annual.pdf"
    monkeypatch.setattr(fl.requests, "get", lambda *a, **k: _FakeResponse([b"%PDF-1.7", b"body"]))
    size = fl.download_pdf("http://x/y.PDF", dest)
    assert size == 12
    assert dest.read_bytes() == b"%PDF-1.7body"
    assert not dest.with_suffix(".pdf.part").exists()


def test_download_pdf_rejects_html(tmp_path, monkeypatch):
    dest = tmp_path / "x.pdf"
    monkeypatch.setattr(fl.requests, "get", lambda *a, **k: _FakeResponse([b"<html>"], ctype="text/html"))
    with pytest.raises(ValueError, match="不是 PDF"):
        fl.download_pdf("http://x/y.PDF", dest)
    assert not dest.exists()  # 不留半成品
    assert not dest.with_suffix(".pdf.part").exists()


# ---------------------------------------------------------------- AkshareSource.filings

def _cninfo_df(rows):
    return pd.DataFrame(rows, columns=["代码", "简称", "公告标题", "公告时间", "公告链接"])


def _detail(aid, day="2024-03-26"):
    return ("http://www.cninfo.com.cn/new/disclosure/detail?stockCode=600900"
            f"&announcementId={aid}&orgId=gssh0600900&announcementTime={day}")


def test_akshare_filings_parse_filter(monkeypatch):
    from bizlens.sources import akshare_source as mod

    calls = []

    def fake_cninfo(symbol, market, category, start_date, end_date):
        calls.append(category)
        if category == "年报":
            return _cninfo_df([
                ["600900", "长江电力", "长江电力2023年度报告", "2024-03-26", _detail("101")],
                ["600900", "长江电力", "长江电力2023年度报告摘要", "2024-03-26", _detail("102")],
                ["600900", "长江电力", "2023年度报告(英文版)", "2024-03-26", _detail("103")],
            ])
        return _cninfo_df([])

    monkeypatch.setattr(mod.ak, "stock_zh_a_disclosure_report_cninfo", fake_cninfo)
    src = mod.AkshareSource(interval=0)
    rows = src.filings("600900", start="20240101", end="20241231")
    assert calls == ["年报", "半年报", "一季报", "三季报"]
    assert len(rows) == 1
    r = rows[0]
    assert r["announcement_id"] == "101" and r["report_type"] == "annual"
    assert r["period"] == "2023-12-31" and r["announce_date"] == "2024-03-26"
    assert r["pdf_url"] == "http://static.cninfo.com.cn/finalpage/2024-03-26/101.PDF"


def test_akshare_filings_best_effort(monkeypatch):
    """单类失败记 note 继续; 全部失败不抛异常 (不阻塞主数据)."""
    from bizlens.sources import akshare_source as mod

    def boom(**kwargs):
        raise ConnectionError("cninfo down")

    monkeypatch.setattr(mod.ak, "stock_zh_a_disclosure_report_cninfo", boom)
    src = mod.AkshareSource(interval=0)
    assert src.filings("600900") == []
    notes = src.pop_notes()
    assert len(notes) == 5  # 4 类失败 + 汇总提示


# ---------------------------------------------------------------- 仓储 + 迁移

def test_migration_0005_upgrade_path(tmp_path):
    from alembic import command
    from bizlens.storage.migrate import _alembic_config, current_revision, head_revision, upgrade_to_head

    db_url = f"sqlite:///{tmp_path / 'old.db'}"
    command.upgrade(_alembic_config(db_url), "0004")
    assert current_revision(db_url) == "0004"
    upgrade_to_head(db_url)  # 旧库升级到 0005
    assert current_revision(db_url) == head_revision()
    repo = _repo_at(db_url)
    assert repo.upsert_filings("600900", FakeSource().filings("600900")) == (1, 0)


def _repo_at(db_url):
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository

    return Repository(make_engine(db_url))


def test_filings_upsert_idempotent_preserves_cache(repo):
    rows = FakeSource().filings("600900")
    assert repo.upsert_filings("600900", rows) == (1, 0)
    repo.filing_mark_downloaded("600900", "1219403503", "reports/600900/x.pdf", 123)
    assert repo.upsert_filings("600900", rows) == (0, 1)  # 重复同步幂等
    f = repo.filing_get("600900", "1219403503")
    assert f["local_path"] == "reports/600900/x.pdf"  # 缓存字段不被源行覆盖
    assert f["size_bytes"] == 123
    repo.filing_mark_downloaded("600900", "1219403503", None, None)  # 清缓存
    assert repo.filing_get("600900", "1219403503")["local_path"] is None


def test_filing_path_posix_normalization(repo):
    """OPEN-1: Windows 反斜杠路径写入归一为 POSIX; 旧库反斜杠记录读取时也归一."""
    rows = FakeSource().filings("600900")
    repo.upsert_filings("600900", rows)
    repo.filing_mark_downloaded("600900", "1219403503", "reports\\600900\\2023-12-31_annual.pdf", 9)
    assert repo.filing_get("600900", "1219403503")["local_path"] == "reports/600900/2023-12-31_annual.pdf"
    # 模拟旧库遗留: 直接以反斜杠行 upsert (绕过 mark_downloaded)
    repo.upsert_filings("600900", [{**rows[0], "local_path": "reports\\600900\\legacy.pdf"}])
    assert repo.filings_list("600900")[0]["local_path"] == "reports/600900/legacy.pdf"


def test_filings_list_filter_order(repo):
    rows = FakeSource().filings("600900")
    rows.append({**rows[0], "announcement_id": "200", "report_type": "q1",
                 "period": "2024-03-31", "title": "公司6009002024年第一季度报告",
                 "announce_date": "2024-04-29"})
    repo.upsert_filings("600900", rows)
    assert [f["period"] for f in repo.filings_list("600900")] == ["2024-03-31", "2023-12-31"]
    assert len(repo.filings_list("600900", report_type="annual")) == 1
    assert len(repo.filings_list("600900", year="2024")) == 1
    assert repo.filings_list("000000") == []
    assert repo.filing_latest_announce("600900") == "2024-04-29"
    assert repo.filing_latest_announce("000000") is None


def test_summary_includes_filings(repo, fake_source):
    repo.stock_upsert("600900", name="长江电力")
    repo.upsert_filings("600900", fake_source.filings("600900"))
    assert repo.summary()["counts"]["report_filings"] == 1


# ---------------------------------------------------------------- 管线增量

def test_pipeline_filings_incremental_window(repo):
    assert "filings" in DATA_TYPES
    src = FakeSource()
    fetch_and_store(repo, src, "600900", "filings")
    call = [c for c in src.calls if c[0] == "filings"][0]
    today = pd.Timestamp.today().normalize()
    assert call[2] == (today - pd.DateOffset(years=8)).strftime("%Y%m%d")  # 首次近8年
    assert call[3] == today.strftime("%Y%m%d")
    fetch_and_store(repo, src, "600900", "filings")
    call2 = [c for c in src.calls if c[0] == "filings"][1]
    assert call2[2] == "20240326"  # 增量: 库内最新披露日起
    logs = repo.fetch_log_recent(5)
    assert logs[0].data_type == "filings" and logs[0].status == "success"


# ---------------------------------------------------------------- UI 集成

def _seed_filings(ui_env):
    from bizlens.config import load_settings
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")
    repo.upsert_filings("600900", FakeSource().filings("600900"))
    return repo


def _goto_filings(at):
    goto_page(at, "📑 财报原件")
    return at


def test_ui_filings_empty_watchlist(ui_env):
    from streamlit.testing.v1 import AppTest

    from bizlens.ui.common import init_db

    init_db()
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert at.info  # 关注清单为空提示


def test_ui_filings_list_and_filter(ui_env):
    from streamlit.testing.v1 import AppTest

    repo = _seed_filings(ui_env)
    rows = FakeSource().filings("600900")
    repo.upsert_filings("600900", [{**rows[0], "announcement_id": "200", "report_type": "q1",
                                    "period": "2024-03-31", "title": "公司6009002024年第一季度报告",
                                    "announce_date": "2024-04-29"}])
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert at.title[0].value == "📑 财报原件"
    assert at.selectbox(key="fr_code").value == "600900"
    assert len(at.selectbox(key="fr_pick").options) == 2
    # 类型筛选 → 只剩年报
    at.selectbox(key="fr_type").set_value("annual").run()
    assert not at.exception
    assert len(at.selectbox(key="fr_pick").options) == 1
    # 类型+年份组合筛选无匹配 (q1 只有 2024 年) → 报告选择器不渲染
    at.selectbox(key="fr_type").set_value("q1").run()
    at.selectbox(key="fr_year").set_value("2023").run()
    assert not at.exception
    assert not [w for w in at.selectbox if w.key == "fr_pick"]


def test_ui_filings_no_list_hint(ui_env):
    from streamlit.testing.v1 import AppTest

    from bizlens.config import load_settings
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.stock_upsert("600900", name="长江电力")
    repo.watchlist_add("600900")  # 有公司但未同步清单
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert any("bizlens sync" in i.value for i in at.info)


def test_ui_filings_download_flow(ui_env, monkeypatch):
    """点「获取原件」→ mock 下载 → 缓存标记 + 下载按钮出现 (不依赖网络)."""
    from streamlit.testing.v1 import AppTest

    from bizlens.config import load_settings

    repo = _seed_filings(ui_env)
    monkeypatch.setattr(
        "bizlens.ui.page_filings.download_pdf",
        lambda url, dest, timeout=120: (dest.parent.mkdir(parents=True, exist_ok=True),
                                        dest.write_bytes(b"%PDF-fake"), 9)[2],
    )
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    at.button(key="fr_fetch").click().run()
    assert not at.exception
    f = repo.filing_get("600900", "1219403503")
    assert f["local_path"] == "reports/600900/2023-12-31_annual.pdf"
    assert f["size_bytes"] == 9
    assert (load_settings().data_dir / f["local_path"]).exists()
    assert at.download_button(key="fr_dl")  # 已缓存 → 下载按钮出现
    # 清除缓存
    at.button(key="fr_uncache").click().run()
    assert not at.exception
    assert repo.filing_get("600900", "1219403503")["local_path"] is None
    assert not (load_settings().data_dir / "reports/600900/2023-12-31_annual.pdf").exists()


def test_ui_page_switch_cleans_fr_state(ui_env):
    from streamlit.testing.v1 import AppTest

    _seed_filings(ui_env)
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    assert "fr_type" in at.session_state
    goto_page(at, "📦 数据管理")
    assert not at.exception
    assert "fr_type" not in at.session_state  # 切页清理 fr_ 前缀


def _cache_fake_pdf(repo, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(
        "bizlens.ui.page_filings.download_pdf",
        lambda url, dest, timeout=120: (dest.parent.mkdir(parents=True, exist_ok=True),
                                        dest.write_bytes(b"%PDF-fake"), 9)[2],
    )
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    at.button(key="fr_fetch").click().run()
    assert not at.exception
    return at


def test_ui_filings_fullscreen_toggle(ui_env, monkeypatch):
    """右上「⛶ 全屏」→ 隐藏侧边栏 CSS + 退出按钮; 退出还原列表视图."""
    repo = _seed_filings(ui_env)
    at = _cache_fake_pdf(repo, monkeypatch)
    assert at.button(key="fr_full_btn")
    at.button(key="fr_full_btn").click().run()
    assert not at.exception
    assert at.session_state["fr_full"] is True
    assert at.button(key="fr_full_exit")
    assert not [w for w in at.selectbox if w.key == "fr_pick"]  # 全屏不渲染筛选/清单
    css = "\n".join(m.value for m in at.markdown if "<style>" in m.value)
    assert 'section[data-testid="stSidebar"] { display: none; }' in css
    at.button(key="fr_full_exit").click().run()
    assert not at.exception
    assert at.session_state["fr_full"] is False
    assert at.button(key="fr_full_btn")
    assert at.selectbox(key="fr_pick")


def test_ui_filings_statements_quick_view(ui_env, monkeypatch):
    """PDF 下方三表原始科目 tab 速览; 无数据时给同步引导."""
    repo = _seed_filings(ui_env)
    at = _cache_fake_pdf(repo, monkeypatch)
    # 未同步三表 → 引导文案
    assert any("库内无 2023-12-31 三表数据" in m.value for m in at.caption)
    repo.upsert_financial_items("600900", [
        {"period": "2023-12-31", "statement_type": "balance",
         "item_name": "MONETARYFUNDS", "value": 1.2e9},
        {"period": "2023-12-31", "statement_type": "income",
         "item_name": "TOTAL_OPERATE_INCOME", "value": 7.8e10},
        {"period": "2023-12-31", "statement_type": "cashflow",
         "item_name": "NETCASH_OPERATE", "value": 6.0e10},
    ])
    at.run()
    assert not at.exception
    assert len(at.tabs) == 3
    assert [t.label for t in at.tabs] == ["资产负债表", "利润表", "现金流量表"]
    dfs = [d.value for d in at.dataframe if "科目" in d.value.columns]
    assert len(dfs) == 3
    assert dfs[0].iloc[0]["科目"] == "货币资金"
    assert dfs[0].iloc[0]["金额(元)"] == 1.2e9


# ---------------------------------------------------------------- OPEN-5 搜索/批量

def _add_q1(repo):
    rows = FakeSource().filings("600900")
    repo.upsert_filings("600900", [{**rows[0], "announcement_id": "200", "report_type": "q1",
                                    "period": "2024-03-31", "title": "公司6009002024年第一季度报告",
                                    "announce_date": "2024-04-29",
                                    "pdf_url": "http://static.cninfo.com.cn/finalpage/2024-04-29/200.PDF"}])


def test_ui_filings_search(ui_env):
    from streamlit.testing.v1 import AppTest

    repo = _seed_filings(ui_env)
    _add_q1(repo)
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    at.text_input(key="fr_search").set_value("2024").run()
    assert not at.exception
    assert len(at.selectbox(key="fr_pick").options) == 1  # 只剩 2024Q1
    at.text_input(key="fr_search").set_value("季度").run()
    assert len(at.selectbox(key="fr_pick").options) == 1
    at.text_input(key="fr_search").set_value("不存在关键词").run()
    assert not [w for w in at.selectbox if w.key == "fr_pick"]


def test_ui_filings_batch_download(ui_env, monkeypatch):
    """OPEN-5: 批量获取 → 成功/失败混合, 失败不中断, 明细可重试, 已缓存跳过."""
    from streamlit.testing.v1 import AppTest

    repo = _seed_filings(ui_env)
    _add_q1(repo)

    def fake_download(url, dest, timeout=120):
        if url.endswith("1219403503.PDF"):  # 年报模拟失败
            raise ConnectionError("cninfo 抖动")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"%PDF-fake")
        return 9

    monkeypatch.setattr("bizlens.ui.page_filings.download_pdf", fake_download)
    at = _goto_filings(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    # shown 倒序: idx0=2024Q1, idx1=2023年报
    at.multiselect(key="fr_batch").set_value([0, 1]).run()
    at.button(key="fr_batch_btn").click().run()
    assert not at.exception
    res = at.session_state["fr_batch_result"]
    assert res["ok"] == 1 and len(res["failures"]) == 1 and res["skipped"] == 0
    assert repo.filing_get("600900", "200")["local_path"] == "reports/600900/2024-03-31_q1.pdf"
    assert repo.filing_get("600900", "1219403503")["local_path"] is None
    assert at.warning  # 失败明细提示
    # 重试失败项 (恢复网络) → 成功
    monkeypatch.setattr(
        "bizlens.ui.page_filings.download_pdf",
        lambda url, dest, timeout=120: (dest.parent.mkdir(parents=True, exist_ok=True),
                                        dest.write_bytes(b"%PDF-fake"), 9)[2],
    )
    at.multiselect(key="fr_batch").set_value([1]).run()
    at.button(key="fr_batch_btn").click().run()
    assert not at.exception
    res = at.session_state["fr_batch_result"]
    assert res["ok"] == 1 and res["failures"] == []
    assert repo.filing_get("600900", "1219403503")["local_path"] is not None
    # 再选已缓存项 → 跳过不重复下载
    at.multiselect(key="fr_batch").set_value([0, 1]).run()
    at.button(key="fr_batch_btn").click().run()
    res = at.session_state["fr_batch_result"]
    assert res["ok"] == 0 and res["skipped"] == 2


def test_ui_builtin_presets_auto_upgrade(ui_env):
    """OPEN-2: 旧库废弃内置名 → 打开 UI 即自动清理升级, 无需手工 init."""
    from streamlit.testing.v1 import AppTest

    from bizlens.config import load_settings
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository
    from bizlens.ui.common import init_db

    init_db()
    repo = Repository(make_engine(load_settings().db_url))
    repo.preset_save("价格vs营收(近8年)", {"range": "8y", "series": []}, builtin=True)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert repo.preset_get("价格vs营收(近8年)") is None
    assert repo.preset_get("价格vs营收") is not None
    assert repo.preset_get("PB估值分析") is not None